"""Цикл прогона IDE (spec §6): берёт таски плана по порядку, зовёт исполнителя по разрешению и сажает через ядро.

Код модели выполняется (исполнителем, проверкой, хуками) только под снимком `<папка IDE>.run/armed.json`: пока этот
файл есть, git проекта не идёт раньше сверки — и после обрыва тоже. Пока снимок не сверён, в папку IDE не пишется.
"""
import contextlib
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

IDE = Path(__file__).resolve().parent
TOOLS = IDE.parent / "skills" / "shopfloor" / "tools"
for _folder in (str(IDE), str(TOOLS)):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import aside  # noqa: E402
import brand  # noqa: E402
import executors  # noqa: E402
import home  # noqa: E402
import journal  # noqa: E402
import kinds  # noqa: E402
import land_guard  # noqa: E402
import model_router  # noqa: E402
import permits  # noqa: E402
import process_containment  # noqa: E402
import rights  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402
import run_moves  # noqa: E402
import watch  # noqa: E402

SELF = (IDE, TOOLS)          # чем эта IDE проверяет: проект вокруг них — отказ (spec §6.0)
FRESH = 300                  # сек.: чужая запись в state.js моложе этого — прогон сейчас ведёт кто-то ещё
CONSENT = "Согласен на сборку с этими командами проверки и отправкой кода?"
ASK_BLOCKED = "Агент не может продолжать таск %s. Что ему передать? (пусто — оставить таск):"
DONE = ("DONE", "DONE_WITH_CONCERNS")
WORDS = {"pending": "не начат", "in-progress": "в работе", "review": "на ревью", "repair": "на ремонте",
         "done": "посажен", "failed": "провален"}
WAITS = {"briefing": "вопросы по задаче", "spec": "утверждение спецификации", "plan": "утверждение плана",
         "accept": "приёмка сдачи", "action": "действие за тобой", "stop": "сборка остановлена до твоего решения"}
# (поле разрешения, вопрос, тип, предел по умолчанию от числа оставшихся тасков)
FIELDS = (("runs", "Запусков модели", int, lambda n: max(3, 3 * n)),
          ("minutes", "Минут работы модели", float, lambda n: 30 * n),
          ("tokens", "Токенов", int, lambda n: 3_000_000 * n),
          ("usd", "Долларов (оценка программы)", float, lambda n: 5 * n),
          ("hours", "Срок разрешения, часов", float, lambda n: 24))
# выше — опечатка, а не намерение: разрешение с таким числом ничего не ограничивает, а бесконечность его портит
CEILING = {"runs": 1000, "minutes": 100_000, "tokens": 10_000_000_000, "usd": 10_000, "hours": 8760}
RULES = ("Ты исполнитель одного таска. Работай только в зоне таска. Команды — по одной простой команде за раз, без "
         "`&&`, `;`, `|` и перенаправлений: на составную спросят человека. Не коммить: коммит делает IDE после "
         "проверки. Файлы в `.shopfloor/` не меняй. Ответ — по договору ниже, первой строкой `STATUS: …`.")
FOLLOWUP = ("Ответ не разобран. Ничего не переделывай: верни отчёт по договору — строки `STATUS:`, `FILES:`, `TESTS:`, "
            "`INTERFACES:`, `REQUIREMENTS:`, `CONCERNS:`, `BLOCKERS:`.")
PAID = " «продолжить» — это новый платный запуск модели."
CHOSEN = "выбрано в окне"    # `reason` маршрута, смененного из таблицы плана
REPLY = "reply.json"         # в `.run`: ответ модели, ещё не прошедший сверку, — обрыв не оплачивается второй раз
CONTINUE = "Запуск прервался до ответа. Проверь, что уже сделано в дереве, доделай и верни ответ по договору."
LIMITS = ("Пределы: один запуск может превысить остаток минут, токенов и долларов — предел программы мягкий; сумма в "
          "долларах — оценка программы, не потолок и не счёт; субагентов внутри сессии число запусков не видит. Не сообщила "
          "программа расход — это «нет данных», а не ноль.\n"
          "Границы защиты: файлы вне проекта и сеть полностью не закрыты; процесс, ушедший из своей группы, на Linux и "
          "macOS может уцелеть; `.env` проекта тесты прочитать могут; правки в файлах из `.gitignore` не видны; запрет "
          "команды по тексту — от ошибки, а не от умысла.\n"
          "Windows: программу из пакета Windows (`python`, `py` из Microsoft Store или PythonManager) Job Object не "
          "держит, IDE завершает её по дереву процессов; уцелеть может процесс, чей родитель прожил доли секунды, и "
          "всё, что шло вне Job, когда саму IDE сняли.")


class Stop(Exception):
    """Дальше идти нельзя; текст — причина и что делать."""


# в разнице не всё на экране (`watch._diff`): «принять» такое нельзя
PARTLY = re.compile(r"\[REDACTED:|^(?:… и ещё строк: |содержимое не показано|разница только в скрытом)", re.M)
OWN_ROLES = ("planner", "review")            # сами пишут в файлы прогона, код проекта — нет
SESSIONS = OWN_ROLES + ("acceptance",)       # код проекта не меняют; приёмка не пишет и в файлы прогона


def is_fix(ident):
    """F-таск ревью: в утверждённый план не входит."""
    return bool(re.fullmatch(r"F\d+", str(ident)))


def _ticket(state, ident):
    return next((t for t in state.get("tickets") or [] if t["id"] == ident), None)


def advice(text):
    """Что советует программа по файлу таска → (модель, усилие)."""
    chosen = model_router.choose_route("anthropic", model_router.assess_ticket(text))
    return chosen["model"], chosen["effort"]


def route(state, tk, text):
    """Что возьмёт исполнитель таска → (модель, усилие, Opus подтверждён): маршрут таска, иначе оценка планировщика.
    `text()` — файл таска. Одна функция для движка и таблицы плана."""
    routing = tk.get("routing") or {}
    model, effort = routing.get("model"), routing.get("effort")
    if not (model and effort) or routing.get("provider") not in (None, "anthropic"):
        model, effort = advice(text())
    opus = model_router.is_opus_model(model) and tk["id"] in (run_moves.opus_approval(state).get("tickets") or [])
    return model, effort, opus


class Routes:
    """Смены модели из окна, ещё не записанные: {(прогон, таск): (модель, усилие)}. Пишет их только движок. Замок
    держится и на «записать смену и взять таск»: правка из окна либо успевает до старта, либо видит начатый таск."""

    def __init__(self):
        self.lock, self.pending = threading.RLock(), {}


def _sections(spec, ticket):
    """Разделы spec.md, названные в таске (`§N`, «название»); не нашёлся хоть один — вся спецификация."""
    block = re.search(r"(?ms)^## Разделы спецификации[ \t]*$(.*?)(?=^## |\Z)", ticket)
    block = block[1] if block else ""
    wanted = re.findall(r"§\s*(\d+(?:\.\d+)*)", block) + re.findall(r"«([^»]+)»", block)
    lines = spec.splitlines()
    heads = [(i, len(m[1]), m[2].strip()) for i, m in ((i, re.match(r"(#{1,6})\s+(.*)", x))
                                                       for i, x in enumerate(lines)) if m]
    picked = []
    for ref in wanted:
        number = re.compile(r"(?:§\s*)?%s(?!\d)(?!\.\d)" % re.escape(ref)) if ref[0].isdigit() else None
        hit = next(((i, level) for i, level, title in heads
                    if (number.match(title) if number else title == ref)), None)
        if not hit:
            return spec
        end = next((i for i, level, _ in heads if i > hit[0] and level <= hit[1]), len(lines))
        picked.append("\n".join(lines[hit[0]:end]).strip())
    return "\n\n".join(picked) or spec


def defaults(state, more=0):
    """Пределы на сборку, которые предлагаются: по числу тасков, что ещё не посажены; `more` — прибавить к нему."""
    count = max(1, sum(t["status"] != "done" for t in state.get("tickets") or [])) + more
    return {key: default(count) for key, _, _, default in FIELDS}


class Engine:
    refusals = (run_core.RunError, watch.WatchError, aside.AsideError, permits.PermitError, executors.ExecutorError,
                OSError, ValueError, subprocess.SubprocessError)

    def __init__(self, project, human, find=None, clock=time.time, stop=None):
        self.project = os.path.realpath(project)
        self.base = os.path.join(self.project, brand.FOLDER)
        self.human, self.clock, self.stop = human, clock, stop
        self.executor = executors.get("claude", find)
        self.home, self.side = home.folder(self.project), home.side(self.project)
        self.journal = journal.Journal(self.home)
        self.approved = set()                    # «да, до конца сборки» — на все запуски
        self.pause = 2.0                         # между повторами при занятом state.lock
        self.seen = self.armed = self.consent = self.permits = self.run_id = None
        self.own = []                            # отпечатки state.js, записанные самой IDE (копия state.sha)
        self.before = []                         # state.sha, каким его оставил прошлый запуск IDE
        self.concerns, self.spent, self.why = [], [], {}
        self.routes, self.limits = Routes(), None  # из окна: смены модели и пределы с кнопки запуска
        self.kind = "build"                      # из какого разрешения берутся запуски
        self.pressed = False                     # человек уже разрешил платные запуски в этом процессе
        self.stopped = "Начатый таск остаётся в работе: при следующем запуске IDE спросит, что с ним делать."
        self.left = None                         # остаток разрешения: окно показывает его, не читая папку IDE

    def _halted(self):
        """«Остановить» в окне (`stop`) — то же, что Ctrl+C в консоли: дальше ни таска, ни запуска."""
        if self.stop and self.stop.is_set():
            raise KeyboardInterrupt

    @contextlib.contextmanager
    def _landing_programs(self, paths):
        """Программы, которые ядро запускает при посадке. `stop` прерывает проверку и коммит, остальной git короткий;
        от прерванного git не остаётся замков; секреты в выводе скрыты до того, как ядро его обрежет."""
        real = process_containment.run_contained

        def run(cmd, **kwargs):
            is_git = isinstance(cmd, list) and cmd[0] == "git"
            before = self._locks(paths) if is_git else set()
            stop = self.stop if not is_git or cmd[4] in ("add", "commit") else None      # cmd[:4] — git … -C папка
            try:
                done = real(cmd, stop=stop, **kwargs)
            except BaseException as exc:                       # дерево процессов уже завершено: замки держать некому
                if is_git:
                    self._drop_locks(self._locks(paths) - before)
                if isinstance(exc, process_containment.Stopped):
                    raise KeyboardInterrupt from None
                raise
            if done.returncode or not is_git:                  # удачный вывод git ядро разбирает: там пути
                self._hide_output(done)
            return done
        process_containment.run_contained = run
        try:
            yield
        finally:
            process_containment.run_contained = real

    @staticmethod
    def _hide_output(done):
        """Красной бывает и проверка с кодом 0, поэтому код не смотрим. Ключ без строки END скрыл бы всё до конца, в том
        числе число тестов, — тогда прячутся только значения."""
        said = done.stdout or "", done.stderr or ""
        hidden = [run_core.redact_secrets(x)[0] for x in said]
        if run_land.count_tests("\n".join(hidden)) != run_land.count_tests("\n".join(said)):
            hidden = [run_core.mask_secrets(x) for x in said]
        done.stdout, done.stderr = hidden

    def _lock_paths(self):
        """Шаблоны замков, которые ставит `git add` и `git commit`. Читает git: звать до снимка."""
        own = self._git("rev-parse", "--absolute-git-dir")
        common = os.path.join(self.project, self._git("rev-parse", "--git-common-dir"))
        branch = self._git("symbolic-ref", "-q", "HEAD")
        return ([(own, "index.lock"), (own, "next-index-*.lock*"), (own, "HEAD.lock")] if own else []) + (
            [(common, glob.escape(branch) + ".lock")] if own and branch else [])

    @staticmethod
    def _locks(paths):
        return {name for folder, pattern in paths for name in glob.glob(os.path.join(glob.escape(folder), pattern))}

    @staticmethod
    def _drop_locks(names):
        """Замок, стоявший до нашего git, сюда не попадает; чужой, взятый при нём, наш git бы не пустил."""
        for name in names:
            for _ in range(20):                                # Windows отпускает файл завершённого не сразу
                with contextlib.suppress(OSError):
                    os.unlink(name)
                if not os.path.lexists(name):
                    break
                time.sleep(0.05)

    def say(self, text):
        self.human.say(run_core.redact_secrets(str(text))[0])

    def _say_lines(self, lines):
        """Строки, на которые человек ответит «да» → спрятано ли в них что-то (секрет); прячется только значение."""
        hidden = False
        for line in lines:
            shown = run_core.mask_secrets(str(line))
            hidden = hidden or shown != str(line)
            self.human.say("  " + shown)
        return hidden

    # ── вход ────────────────────────────────────────────────────────────────

    def run(self, **action):
        """`action` — см. `_act`. → код выхода: 0 — сделано всё, что было можно; 1 — отказ или остановка; 130 — Ctrl+C."""
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"        # `.shopfloor/__pycache__` от исполнителя — ложная тревога
        try:
            with contextlib.ExitStack() as held:
                self._enter(held)
                try:
                    self._settle()
                    self._act(**action)
                    return 0
                except KeyboardInterrupt:
                    self._interrupted()
                    return 130
        except Stop as exc:
            self.say(exc)
        except KeyboardInterrupt:
            return 130
        except self.refusals as exc:
            self.say("стоп: %s" % exc)
        return 1

    def _act(self, return_ticket=None, restore=None):
        if restore:
            self._restore(restore)
        elif return_ticket:
            self._return(return_ticket)
        else:
            self._build()

    def _enter(self, held):
        """Отказы до первой записи (spec §6.0–6.2) и замок от второй IDE."""
        if not os.path.isdir(self.project):
            raise Stop("папки проекта нет: %s" % self.project)
        if not shutil.which("git"):
            raise Stop("git не найден: поставь его (https://git-scm.com/downloads) и запусти IDE снова")
        self._not_myself()
        if Path(os.path.realpath(brand.home())).is_relative_to(self.project):
            raise Stop("папка IDE (%s) лежит внутри проекта: задай %s_HOME вне проекта"
                       % (brand.home(), brand.NAME.upper()))
        if home.closed(self.project):
            raise Stop("папка закрыта для IDE — строка в %s" % home.closed_file())
        os.makedirs(self.side, exist_ok=True)
        try:
            held.enter_context(run_core.locked(str(self.side), timeout=0))
        except run_core.RunError as exc:
            if exc.code != "busy":
                raise
            self._show()
            raise Stop("с этим проектом уже работает другая IDE — дождись её или закрой") from exc
        self.seen = self._digest()
        try:
            known = (self.side / "state.sha").read_text(encoding="ascii").split()
        except FileNotFoundError:
            known = []
        self.before = known
        if self.seen and self.seen not in known:
            written = os.stat(os.path.join(self.base, "state.js")).st_mtime
            if self.clock() - written < FRESH and not self._own_session():
                self._show()
                raise Stop("state.js только что менял кто-то другой, не эта IDE (открытый чат?). Повтори после %s"
                           % time.strftime("%H:%M", time.localtime(written + FRESH + 60)))
        self.own = [self.seen] if self.seen else []

    def _own_session(self):
        """Прошлый запуск оборвался посреди хода планировщика или ревью: state.js менял через ap.py он."""
        try:
            return json.loads((self.side / "armed.json").read_text(encoding="ascii"))["phase"] in OWN_ROLES
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def _not_myself(self):
        top = self._git("rev-parse", "--show-toplevel") or self.project
        for mine in SELF:
            real = Path(os.path.realpath(mine))
            if any(p.exists() and os.path.samefile(p, top) for p in (real, *real.parents)):
                raise Stop("IDE лежит внутри этого проекта (%s): исполнитель правил бы программу, которая за ним "
                           "следит. Возьми другой проект или запусти IDE из другой копии Shopfloor" % real)

    def _show(self):
        with contextlib.suppress(run_core.RunError, OSError):
            state = run_core.status(self.base)
            self.say("Прогон %s. Таски: %s" % (state["run"].get("title") or state["run"].get("slug"),
                                               "; ".join("%s %s" % (t["id"], t["status"]) for t in state["tickets"])))

    def _git(self, *args):
        """Чтение git проекта; отказ — пусто. Кроме `rev-parse`, звать только после сверки."""
        r = subprocess.run(["git", "--no-replace-objects", "-c", "log.showSignature=false", "-C", self.project, *args],
                           capture_output=True, timeout=120)
        return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""

    # ── запись через ядро ───────────────────────────────────────────────────

    def _digest(self):
        try:
            return hashlib.sha256(Path(self.base, "state.js").read_bytes()).hexdigest()
        except FileNotFoundError:
            return None

    def _mine(self):
        if self._digest() != self.seen:
            raise Stop("state.js изменил кто-то другой (открытый чат?): сборка остановлена. Дождись его и запусти IDE "
                       "снова")

    def _remember(self):
        self.seen = self._digest()
        if self.seen:
            self._keep(self.seen)

    def _keep(self, *digests):
        self.own = list(digests)
        watch.write_file(str(self.side / "state.sha"), "\n".join(digests).encode("ascii"))

    def _core(self, call, *args, **kwargs):
        """Команда ядра: чужая запись в state.js — стоп, занято — до трёх повторов."""
        for attempt in range(4):
            self._mine()
            ours = True
            run_core.on_write = self._wrote
            try:
                return call(self.base, *args, **kwargs)
            except run_core.RunError as exc:
                ours = exc.code != "busy"                  # занято: ядро ничего не писало
                if ours or attempt == 3:
                    raise
            finally:
                run_core.on_write = None
                if ours:
                    self._drop_own_tmp()                   # прерванная запись: пока её отпечаток ещё помнится
                    self._remember()
            time.sleep(self.pause)

    def _drop_own_tmp(self):
        """`state.js.tmp` с тем, что писало само ядро, — след прерванной записи, а не подмена: убрать. Другое
        содержимое и ссылка остаются сверке."""
        path = os.path.join(self.base, "state.js.tmp")
        written = {*self.before, *self.own, *((self.armed or {}).get("wrote", {}).get("state.js") or ())} - {None}
        if watch.current(path) in written and watch.link_target(path) is None:
            with contextlib.suppress(OSError):
                os.unlink(path)

    def _apply_routes(self):
        """Записать смены модели из окна. Под снимком не пишется; при открытом вопросе прогона — тоже: любая запись
        ядра закрыла бы его без ответа человека."""
        with self.routes.lock:
            if self.armed or not self.routes.pending:
                return
            state = run_core.read(self.base)
            if not state or state.get("waiting"):
                return
            run = run_moves.run_id(state)
            for key, (model, effort) in list(self.routes.pending.items()):
                if key[0] == run:
                    try:
                        self._core(run_moves.route_ticket, [key[1]], model=model, effort=effort, reason=CHOSEN,
                                   planned=True)
                    except run_core.RunError as exc:
                        if exc.code == "busy":
                            raise
                        self.say("таск %s: модель не сменена — %s" % (key[1], exc))
                del self.routes.pending[key]

    def write_routes(self):
        """Прогон стоит: записать смены сейчас — под тем же замком и с той же проверкой чужой записи, что и запуск.
        Снимок не сверён — они дождутся сверки."""
        with contextlib.ExitStack() as held:
            self._enter(held)
            if not (self.side / "armed.json").exists():
                self._apply_routes()

    # ── снимок и сверка ─────────────────────────────────────────────────────

    def _arm(self, ident, phase):
        state = run_core.read(self.base)
        snapshot = watch.take(self.project, self.home, phase if phase in SESSIONS else "executor")
        self.armed = {"ticket": ident, "phase": phase, "dir": state["dir"], "reported": False, "snapshot": snapshot,
                      "wrote": {}}
        self._write_armed()

    def _write_armed(self):
        watch.write_file(str(self.side / "armed.json"), json.dumps(self.armed).encode("ascii"))

    def _wrote(self, path, data):
        """Ядро сейчас запишет `data` в `path`. Отпечаток state.js запоминается до записи: IDE, убитая посреди команды,
        узнаёт свою запись. Под снимком сверка не считает чужим только это и только поверх своего же — подменённое
        прямо перед записью остаётся изменением."""
        if os.path.basename(path) == "state.js":
            now = self._digest()
            if now in self.own:                     # прежнее — если запись не дойдёт
                self._keep(now, hashlib.sha256(data).hexdigest())
        if not self.armed:
            return
        rel = os.path.relpath(path, self.base).replace("\\", "/")
        known = self.armed["wrote"].get(rel) or [watch.content(self.armed["snapshot"]["shopfloor"].get(rel))]
        now = watch.current(path)
        if now in known:
            self.armed["wrote"][rel] = [now, hashlib.sha256(data).hexdigest()]   # прежнее — если запись не дойдёт
            self._write_armed()                                                  # до записи: убитая IDE это знает

    def _disarm(self):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.side / "armed.json")
        self.armed = None

    def _core_commit(self, head_before):
        """HEAD — коммит этого таска поверх снимка с пометками ядра → True."""
        head, _, message = self._git("cat-file", "commit", "HEAD").partition("\n\n")
        parents = [x.split()[1] for x in head.splitlines() if x.startswith("parent ")]
        marks = message.strip().split("\n\n")[-1].splitlines()
        return (parents == ([head_before] if head_before else [])
                and "Shopfloor-Ticket: " + self.armed["ticket"] in marks
                and "Shopfloor-Run: " + run_land.run_key(self.armed["dir"]) in marks)

    def _compare(self, commit=True):
        """Что изменилось с последнего снимка → (Changes, снимок). `commit=False` — коммита ядра ещё быть не может."""
        before, wrote = self.armed["snapshot"], self.armed["wrote"]
        found = watch.compare(self.project, self.home, before, wrote)
        if (self.armed["phase"] == "land" and commit and found.commits and not found.ask
                and self._core_commit(before["refs"]["head"])):
            before = dict(before, refs=dict(before["refs"], head=self._git("rev-parse", "--verify", "HEAD")))
            found = watch.compare(self.project, self.home, before, wrote)
        return found, before

    def _report_changes(self, found):
        lines = found.fatal + found.ask + found.commits
        if found.fatal:
            self._reject_reply()                   # до вопросов: «вернуть» снимает снимок, обрыв забыл бы отказ
        if watch.ide_tree(self.home) != self.armed["snapshot"]["ide"]:      # до первой своей записи в папку IDE
            self.armed["foreign"] = lines          # её IDE не возвращает: пока человек не разобрался, прогон стоит
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self.home / permits.FILE)
        self.armed["reported"] = True              # дальше IDE пишет в свою папку: прежний её снимок уже не годится
        self._write_armed()
        self.say("Планировщик, ревью и приёмка этого менять не должны:" if self.armed["phase"] in SESSIONS
                 else "Изменилось то, чем IDE проверяет таск %s:" % self.armed["ticket"])
        for line in lines:
            self.say("  " + line)

    def _foreign(self):
        return ("В папке IDE чужие изменения, сама она их не возвращает: проверь %s и %s (строки журнала и список "
                "закрытых папок), убери лишнее, потом удали %s и запусти IDE снова"
                % (self.home, home.closed_file(), self.side / "armed.json"))

    def _judge(self):
        """Сверка с вопросами человеку → "ok" (чисто), "accepted" (принято) или "stop"."""
        found, before = self._compare()
        if not any(found):
            self._disarm()
            return "ok"
        self._report_changes(found)
        if found.fatal:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self.home / permits.FILE)
            self.say("Это не принимается: таск в этом запуске не садится, разрешение снято. Если это ты сам продолжал "
                     "в чате — не возвращай, а удали %s и запусти IDE снова" % (self.side / "armed.json"))
            back = self.human.ask("Вернуть .shopfloor как было перед запуском?", ["вернуть", "оставить"])
            if back == "вернуть":
                wrote = self.armed["wrote"]
                paths = watch.restore(self.project, self.home, before, wrote)
                self._remember()
                self.say("Вернул: %s. Копии убранного — в %s" % (", ".join(paths) or "ничего", self.home / "replaced"))
                left = watch.compare(self.project, self.home, dict(before, ide=watch.ide_tree(self.home)), wrote)
                if not any(left) and not self.armed.get("foreign"):
                    self._disarm()
            if self.armed and self.armed.get("foreign"):
                self.say(self._foreign())
            return "stop"
        if found.ask and self.armed["phase"] in ("review", "acceptance"):      # чинит только F-таск, кнопкой не принять
            self.say("Ревью и приёмка код и настройки проекта не меняют. Посмотри сам (`git diff`), верни файлы руками и "
                     "запусти снова: ответ сессии сохранён, второй раз он не оплачивается.")
            return "stop"
        if self.armed["phase"] in OWN_ROLES and any(PARTLY.search(run_core.redact_secrets(line)[0]) for line in found.ask):
            self.say("Кнопкой это не принимается: разница показана не вся (в ней секрет, больше %d строк или это не текст). "
                     "Посмотри сам (`git diff`), верни файлы руками и запусти IDE снова." % watch.DIFF_LINES)
            return "stop"
        if found.ask and self.human.ask("Принять эти изменения? Это настройки git, хуки, .claude или код проекта"
                                        if self.armed["phase"] in OWN_ROLES else
                                        "Принять эти изменения? Это настройки git, хуки или .claude",
                                        ["принять", "отклонить"]) != "принять":
            self.say("Дальше не идём. Верни файлы проекта и настройки руками и запусти IDE снова."
                     if self.armed["phase"] in OWN_ROLES else
                     "Таск стоит. Верни это руками (git config, файлы хуков, .claude/) и запусти IDE снова.")
            return "stop"
        if found.commits and self.human.ask("Продолжить или остановить? История git изменена не ядром",
                                            ["продолжить", "остановить"]) != "продолжить":
            return "stop"
        self._disarm()
        return "accepted"

    def _quiet(self):
        """Сверка без вопросов (обрыв): чисто — снимок больше не нужен, иначе он дождётся следующего запуска."""
        if not self.armed:
            return "ok"
        if self.armed["reported"]:                     # уже показано: снимок ждёт следующего запуска
            return "stop"
        try:
            found = self._compare()[0]
            if not any(found):
                self._disarm()
                return "ok"
            self._report_changes(found)
        except Exception as exc:                       # сверка не должна прятать причину обрыва
            self.say("сверка не прошла (%s): повторю при следующем запуске" % type(exc).__name__)
        return "stop"

    def _settle(self):
        """Прошлый запуск оборвался до сверки или на ней: сначала она, потом всё остальное."""
        path = self.side / "armed.json"
        try:
            self.armed = json.loads(path.read_text(encoding="ascii"))
            self.armed["ticket"], self.armed["phase"], self.armed["dir"], self.armed["snapshot"]["ide"]
        except FileNotFoundError:
            self._drop_own_tmp()
            self._recover_reply()
            return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise Stop("снимок перед кодом модели не читается: проверь руками git status, .git/config, хуки, "
                       ".claude/ и .shopfloor/, потом удали %s" % path) from exc
        self.armed.setdefault("wrote", {})                  # снимок прежней версии IDE
        self._drop_own_tmp()
        if self.armed.get("foreign"):
            self.say("Прошлый запуск (таск %s) остановлен, тогда изменилось:" % self.armed["ticket"])
            for line in self.armed["foreign"]:
                self.say("  " + line)
            raise Stop(self._foreign())
        if self.armed.get("reported"):
            self.armed["snapshot"]["ide"] = watch.ide_tree(self.home)
        self.say("Прошлый запуск (таск %s) не сверен до конца: сначала сверка." % self.armed["ticket"])
        if self._judge() == "stop":
            raise Stop("пока не сверено, IDE дальше не идёт")
        self._recover_reply()

    def _interrupted(self):
        self._quiet()
        with contextlib.suppress(OSError):
            self.journal.add("stopped", run=self.run_id, note="остановлен")
        self.say("Остановлено. " + self.stopped)

    # ── допуск, согласие, разрешение ────────────────────────────────────────

    def _admit(self, unsigned=False):
        """Можно ли вести этот прогон. `unsigned` — план ещё не утверждён: его ожидание не отказ."""
        state = run_core.read(self.base)
        if state is None:
            old = os.path.isfile(os.path.join(self.project, "." + brand.OLD_NAME, "state.js"))
            raise Stop("прогона нет: спланируй проект в чате (/shopfloor)"
                       + (" — старый прогон сначала перенеси: `ap.py migrate`" if old else ""))
        self.run_id = run_moves.run_id(state)
        tickets = state.get("tickets") or []
        for bad, why in (
                (state.get("finishedAt"), "прогон уже сдан"),
                (state.get("strictRouting") or state.get("gateSigned") or state.get("gateMark"),
                 "это строгий прогон: IDE его не ведёт"),
                (state.get("sequentialHost"), "это прогон sequential-host: IDE его не ведёт"),
                (state.get("isolateTickets") or any(t.get("worktree") for t in tickets),
                 "это изолированный прогон (worktree): IDE его не ведёт"),
                (not tickets or not ((state.get("gates") or {}).get("G3") or {}).get("ok"),
                 "план не прошёл проверку (G3 не зелёный): доделай план в чате"),
                (state.get("waiting") and not (unsigned and state["waiting"].get("kind") == "plan")
                 and not self._own_wait(state), self._waits(state.get("waiting") or {})),
                (kinds.of_state(state) == "bug" and any(t.get("repro") and not t.get("redproof") for t in tickets),
                 "это баг, и у воспроизводящего таска нет redproof: сделай его в чате")):
            if bad:
                raise Stop(why)
        top = self._git("rev-parse", "--show-toplevel")
        if not top or not os.path.samefile(top, self.project):
            raise Stop("папка проекта — не корень репозитория git: укажи в --project корень")
        for tk in tickets:
            if tk["status"] != "done" and not (run_land.full_check_command(self.base, state)
                                               or run_land.targeted_check_command(self.base, state, tk["id"])):
                raise Stop("в interfaces.md прогона нет строки «Полная проверка: `команда`» — впиши её в чате")
        return state

    def _own_wait(self, state):
        """Ожидание открыла сессия, которую ведёт сама IDE: на него отвечают здесь."""
        return False

    def _waits(self, waiting):
        kind, note = waiting.get("kind"), waiting.get("note")
        return ("прогон ждёт ответа человека — %s%s\nПроект: %s\nОтветь в чате этого проекта и запусти IDE снова"
                % (WAITS.get(kind, kind), ": «%s»" % note if note else "", self.project))

    def _file(self, state, ident):
        run = run_core.run_dir(self.base, state["dir"])
        found = run_core.ticket_files(run, ident + "-*.md") or run_core.ticket_files(run, ident + ".md")
        if not found:
            raise Stop("файла таска %s нет в папке прогона" % ident)
        return run, found[0], Path(found[0]).read_text(encoding="utf-8-sig")

    def _route(self, state, tk):
        """`route`, но модель, которую так не запустить, — стоп."""
        model, effort, opus = route(state, tk, lambda: self._file(state, tk["id"])[2])
        if not model_router.is_allowed_subagent_model(model, premium_ok=opus):
            raise Stop("таск %s: модель %s так не запускается — смени маршрут в чате" % (tk["id"], model))
        return model, effort, opus

    def _agree(self, lines):
        if any(run_core.mask_secrets(line) != line for line in lines):
            raise Stop("в строке проверки секрет — на экране он скрыт, и «да» на невидимое не принимается. Вынеси "
                       "значение в переменную окружения, назови её в interfaces.md строкой «Переменные проверки: `ИМЯ`» "
                       "и запусти IDE снова")
        answer = self.human.ask(CONSENT, ["да", "нет"])
        if answer != "да":
            raise Stop("без согласия сборка не идёт" + ("" if answer else
                       " (отвечать можно только в консоли, не через перенаправленный ввод)"))
        self.consent, self.pressed = watch.approval(lines), True

    def _consent(self, state):
        probe = self.executor.probe(self.project)
        if probe.problem:
            raise Stop(probe.problem)
        rules = rights.project_rules(self.project)
        if rules.hooks_off:
            raise Stop("в .claude/settings.json проекта стоит disableAllHooks: хук прав не сработает — убери")
        self.say("План:")
        for tk in state["tickets"]:
            model, effort, _ = self._route(state, tk)
            text = self._file(state, tk["id"])[2]
            facts = [(re.search(r"(?m)^\*\*%s:\*\*(.*)$" % name, text) or [None, " —"])[1].strip()
                     for name in ("Ревью", "Причина класса")]
            self.say("  %s [%s] %s — %s/%s; ревью: %s; %s"
                     % (tk["id"], WORDS.get(tk["status"], tk["status"]), tk.get("title", ""), model, effort, *facts))
        self.say("Код проекта уйдёт: Anthropic (Claude Code %s; %s)" % (probe.version or "?", probe.auth))
        lines = watch.check_lines(self.base, state)
        self.say("При посадке выполнятся (действуют только после «да»):")
        self._say_lines(lines)
        if rules.allow:                                    # по одному: скрытое в правиле не прячет следующие
            self.say("Правила проекта разрешают агенту без вопроса:")
            if self._say_lines(rules.allow):
                raise Stop("в разрешающем правиле .claude/settings.json секрет — на экране он скрыт, и «да» на "
                           "невидимое не принимается. Убери значение из правила и запусти IDE снова")
        for warning in probe.warnings:
            self.say(warning)
        self.say(LIMITS)
        self.say("Папка IDE: %s. Закрыть папки от IDE — строки в %s" % (self.home, home.closed_file()))
        self._agree(lines)

    def _reconsent(self):
        state = run_core.read(self.base)
        if self.consent is None:                       # начали с открытой карточки: согласие — перед первым кодом модели
            return self._consent(state)
        lines = watch.check_lines(self.base, state)
        if watch.approval(lines) != self.consent:
            self.say("Команды проверки изменились после твоего согласия:")
            self._say_lines(lines)
            self._agree(lines)

    def _permit(self):
        self.permits = permits.Permits(self.home, self.run_id, self.clock)
        try:
            left = self.permits.left("build")
        except permits.PermitError:
            left = None
        self.left = left
        if left and left["runs"] and left["minutes"] and left["tokens"] and left["usd"] >= 0.02 and left["hours"]:
            self.say("Остаток разрешения: запусков %d, минут %d, токенов %d, $%.2f, часов %.1f"
                     % tuple(left[k] for k in ("runs", "minutes", "tokens", "usd", "hours")))
            answer = self.human.ask("Разрешение на сборку уже есть. Что делать?",
                                    ["использовать остаток", "выдать новое", "остановить"])
            if answer == "использовать остаток":
                self.limits = None
                return
            if answer != "выдать новое":
                raise Stop("остановлено: разрешение не тронуто")
        self._grant()

    def _grant(self):
        """Новое разрешение — только из ответов человека: пределы с кнопки запуска (один раз) или набранные на
        вопросы."""
        values, self.limits = self.limits, None
        if not values:
            values = self._numbers(self._defaults(run_core.read(self.base)))
            if self.human.ask("Выдать разрешение на эти пределы?", ["да", "нет"]) != "да":
                raise Stop("без разрешения модель не запускается")
        self.permits.grant("build", **values)
        self._count_left()

    _defaults = staticmethod(defaults)

    def _numbers(self, defaults):
        """Пределы, которые набрал человек; Enter — как в `defaults`."""
        values = {}
        for key, words, kind, _ in FIELDS:
            for _ in range(3):
                text = self.human.text("%s (Enter — %s):" % (words, defaults[key]))
                if text is None:
                    raise Stop("без разрешения человека модель не запускается: ответь в консоли")
                try:
                    values[key] = kind(text.strip().replace(" ", "").replace(",", ".") or defaults[key])
                    if 0 < values[key] <= CEILING[key]:
                        break
                except ValueError:
                    pass
                self.say("нужно число больше нуля и не больше %d" % CEILING[key])
            else:
                raise Stop("разрешение не выдано")
        return values

    def _count_left(self):
        with contextlib.suppress(permits.PermitError):
            self.left = self.permits.left(self.kind)

    def _take(self):
        while True:
            try:
                return self.permits.take(self.kind)
            except permits.PermitError as exc:
                self.say("%s — для следующего запуска нужно новое разрешение; сделанное остаётся" % exc)
                self._grant()

    # ── цикл ────────────────────────────────────────────────────────────────

    def _build(self):
        state = self._admit()
        if self.journal.unfinished():
            self.say("Прошлый запуск модели оборван: в разрешении он уже засчитан потраченным.")
        self._built_notes()
        self._apply_routes()
        state = run_core.read(self.base)
        if self._work_left(state):
            self._allow(state)
        else:
            self.say("Брать нечего: таски посажены, провалены или ждут чата.")
        try:
            self._loop()
        finally:
            with contextlib.suppress(Exception):       # отчёт не должен прятать причину остановки
                self._report()

    # ── что добавляет окно: ревью, приёмка, сдача (`plan.Planning`); из консоли их ведёт чат ──

    def _work_left(self, state):
        return bool(self._next(state, set()))

    def _allow(self, state):
        self._consent(state)
        self._permit()

    def _between(self):
        """Перед каждым таском."""

    def _finale(self):
        """Все таски посажены → True, если появились новые."""
        return False

    # ──

    def _next(self, state, skipped):
        tickets = state.get("tickets") or []
        done = {t["id"] for t in tickets if t["status"] == "done"}
        free = [t for t in tickets if t["id"] not in skipped]
        free.sort(key=lambda t: not is_fix(t["id"]))       # замечания ревью — раньше тасков, которые на этом строят
        return (next((t for t in free if t["status"] == "in-progress"), None)
                or next((t for t in free if t["status"] == "pending"
                         and all(d in done for d in t.get("blockedBy") or [])), None))

    def _stage(self, action):
        stages = {s["id"]: s.get("status") for s in run_core.read(self.base).get("stages") or []}
        if stages.get("review", "pending") != "pending":   # F-таски ветки сборку заново не открывают
            return
        if stages.get("build") != {"start": "active", "done": "done"}[action]:
            self._core(run_moves.move_stage, "build", action)

    def _loop(self):
        skipped = set()
        if self._next(run_core.read(self.base), skipped):
            self._stage("start")
        while True:
            self._apply_routes()
            self._between()
            state = run_core.read(self.base)
            tk = self._next(state, skipped)
            if not tk:
                if all(t["status"] == "done" for t in state["tickets"]):
                    self._stage("done")
                    if self._finale():
                        continue
                break
            self._halted()
            self._reconsent()
            ident = tk["id"]
            step = self._resume(ident) if tk["status"] == "in-progress" else self._start(ident)
            if step != "held":
                continue
            skipped.add(ident)
            following = self._next(run_core.read(self.base), skipped)
            if not following:
                break
            if aside.changed(self.project):
                self.say("Следующий таск не беру: в дереве незакоммиченные правки таска %s." % ident)
                break
            if self.human.ask("Брать следующий таск %s?" % following["id"], ["да", "нет"]) != "да":
                break

    def _rows(self, ident=None):
        return [r for r in self.journal.read()
                if r.get("run") == self.run_id and (ident is None or r.get("ticket") == ident)]

    def _leftovers(self, ident, dirty):
        """Незакоммиченное от прошлой попытки этого таска: оставить исполнителю или отложить."""
        self.say("Незакоммиченные правки прошлой попытки таска %s:" % ident)
        for status, path in dirty[:20]:
            self.say("  %s %s" % (status, path))
        answer = self.human.ask("Незакоммиченные правки таска %s: оставить исполнителю или отложить?" % ident,
                                ["оставить", "отложить", "остановить"])
        if answer == "отложить":
            folder = aside.put_aside(self.project, self.home, ident)
            self.say("Отложено в %s; вернуть: --restore %s" % (folder, ident))
        elif answer != "оставить":
            raise Stop("остановлено: правки не тронуты")

    def _start(self, ident):
        dirty = aside.changed(self.project)
        if dirty:
            owner = next((r.get("ticket") for r in reversed(self._rows()) if r["event"] == "start"), None)
            if owner != ident:
                raise Stop("в дереве незакоммиченные правки не от этого таска — закоммить или убери их сам:\n"
                           + "\n".join("  %s %s" % row for row in dirty[:20]))
            self._leftovers(ident, dirty)
        try:
            with self.routes.lock:                             # смена модели не вклинится между записью и стартом
                self._apply_routes()
                self._core(run_moves.move_ticket, [ident], "start")
        except run_core.RunError as exc:
            self.say("таск %s не взят: %s" % (ident, exc))
            self.why[ident] = str(exc)
            return "held"
        return self._work(ident, self._task(ident), None)

    def _commit_of(self, ident):
        state = run_core.read(self.base)
        start = _ticket(state, ident).get("startHead") or ""
        span = ["%s..HEAD" % start] if re.fullmatch(r"[0-9a-f]{4,64}", start) else ["-n", "50"]
        log = self._git("log", "--format=%H|%(trailers:key=Shopfloor-Ticket,valueonly,separator=%x2c)|"
                               "%(trailers:key=Shopfloor-Run,valueonly,separator=%x2c)", *span)
        for line in log.splitlines():
            sha, tickets, runs = (line.split("|") + ["", ""])[:3]
            if ident in tickets.split(",") and run_land.run_key(state["dir"]) in runs.split(","):
                return sha
        return None

    def _resume(self, ident):
        """Таск уже в работе (spec §6.8): коммит есть — закрыть по нему; иначе продолжить или начать заново."""
        commit = self._commit_of(ident)
        if commit:
            return self._ask_close(ident, commit)
        dirty = aside.changed(self.project)
        for row in dirty[:20]:
            self.say("  %s %s" % row)
        last = next((r for r in reversed(self._rows(ident)) if r["event"] in ("start", "end")), {})
        landable = last.get("event") == "end" and last.get("status") in DONE and last.get("clean")
        answer = self.human.ask("Таск %s в работе. Что делать?%s" % (ident, "" if landable else PAID),
                                ["продолжить", "начать заново", "пропустить", "остановить"])
        if answer == "пропустить":
            self.why[ident] = "пропущен по твоему ответу"
            return "held"
        if answer == "начать заново":
            if dirty:
                self._leftovers(ident, dirty)
            return self._work(ident, self._task(ident), None)
        if answer != "продолжить":
            raise Stop("остановлено: таск %s остаётся в работе" % ident)
        if landable:
            return self._finish(ident, last.get("note"))        # ответ уже есть: платный запуск не повторяется
        session = last.get("session")
        prompt = CONTINUE if session else (self._task(ident)
                                           + "\n\nЧасть работы уже может быть в дереве: прочитай её и доделай.")
        if last.get("status") in ("BLOCKED", "NEEDS_CONTEXT"):
            words = self._words(ASK_BLOCKED % ident)
            if not words:
                return "held"
            prompt = "Ответ человека: " + words
        return self._work(ident, prompt, session)

    def _task(self, ident):
        """Задание исполнителю целиком (spec §6.5)."""
        state = run_core.read(self.base)
        run, path, text = self._file(state, ident)
        spec = Path(run, "spec.md")
        parts = [RULES,
                 (TOOLS.parent / "prompts" / "executor.md").read_text(encoding="utf-8"),
                 "Файл таска %s:\n\n%s" % (os.path.relpath(path, self.project), text),
                 "Разделы спецификации (вся — %s):\n\n%s" % (os.path.relpath(spec, self.project),
                     _sections(spec.read_text(encoding="utf-8-sig") if spec.is_file() else "", text)),
                 "interfaces.md прогона:\n\n" + land_guard.interfaces_text(self.base, state),
                 "Зона (только эти пути): " + ", ".join(_ticket(state, ident).get("zone") or []),
                 "Проверка, которую IDE прогонит при посадке: `%s`"
                 % (run_land.targeted_check_command(self.base, state, ident)
                    or run_land.full_check_command(self.base, state))]
        memo = [n for n in ("AGENTS.md", "CLAUDE.md") if os.path.isfile(os.path.join(self.project, n))]
        if memo:
            parts.append("Памятка проекта — прочитай: " + ", ".join(memo))
        return "\n\n".join(parts)

    def _launch(self, ident, prompt, session):
        """Один платный запуск исполнителя → (итог, сверка)."""
        self._halted()
        self._mine()
        state = run_core.read(self.base)
        model, effort, opus = self._route(state, _ticket(state, ident))
        checks = tuple(c for c in (run_land.full_check_command(self.base, state),
                                   run_land.targeted_check_command(self.base, state, ident)) if c)
        task = executors.Task("Таск %s. %s" % (ident, prompt), self.project, model, effort, checks=checks,
                              session=session, approved=self.approved, opus=opus)
        return self._session(ident, task, self._take())

    def _session(self, ident, task, launch, **hooks):
        """Взятый запуск: журнал → снимок → модель → сверка → расход. → (итог, сверка). `hooks` — в `Claude.run`."""
        self._drop_reply()
        self.journal.add("start", run=self.run_id, ticket=ident, launch=launch.ident, model=task.model)
        outcome, verdict = None, "stop"
        try:
            self._arm(ident, task.role)
            try:
                outcome = self.executor.run(task, launch, ask=self._agent_asks, stop=self.stop,
                                            feed=getattr(self.human, "feed", self.say), **hooks)
            finally:
                if task.role in OWN_ROLES:
                    self._remember()                   # state.js эта роль меняет законно, через ap.py
            self._replied(outcome)
            self._save_reply(dict(self._row(ident, launch.ident, outcome), seconds=outcome.usage.seconds,
                                  rejected=False, kind=launch.kind))
            verdict = self._quiet() if outcome.ended == "stopped" else self._judge()
        finally:
            if self.armed and not self.armed["reported"]:
                self._quiet()                          # в папку IDE пишется только после сверки
            self._end(ident, launch, outcome, verdict)
        if verdict == "stop" and outcome.ended != "stopped":
            raise Stop("сборка остановлена после сверки")
        self._apply_routes()                           # сверено: отложенные из окна смены можно писать
        return outcome, verdict

    def _replied(self, outcome):
        """Ответ модели получен, сверки ещё не было."""

    def _agent_asks(self, question, options):
        """Вопрос агента человеку. Остановка здесь — «без ответа»: программа ещё успеет сообщить расход."""
        try:
            return self.human.ask(question, options)
        except KeyboardInterrupt:
            if self.stop and self.stop.is_set():
                return None
            raise

    def _row(self, ident, launch, outcome):
        """Запись `end` запуска, без итога сверки."""
        reply = outcome.reply if outcome else None
        usage = outcome.usage if outcome else None
        return dict(run=self.run_id, ticket=ident, launch=launch,
                    ended=outcome.ended if outcome else "crash", session=outcome.session if outcome else None,
                    status=reply.status if reply else None,
                    note=run_core.redact_secrets(self._note_of(reply))[0] if reply else "",
                    tokens=usage.tokens if usage else None, usd=usage.usd if usage else None)

    def _end(self, ident, launch, outcome, verdict):
        if outcome and outcome.usage:
            self.spent.append(outcome.usage)
        clean = verdict != "stop"
        self.journal.add("end", clean=clean, **self._row(ident, launch.ident, outcome))
        self.permits.close(launch, outcome.usage if outcome else None)
        self._count_left()
        if clean or (self._saved_reply() or {}).get("rejected"):
            self._drop_reply()                    # иначе ответ ждёт: человек разберётся, и он сядет без запуска

    # ── ответ, переживающий обрыв ──

    def _save_reply(self, saved):
        watch.write_file(str(self.side / REPLY), json.dumps(saved).encode("ascii"))

    def _saved_reply(self):
        """Сохранённый ответ; нет, не читается или не той формы — None."""
        try:
            saved = json.loads((self.side / REPLY).read_text(encoding="ascii"))
            saved["run"], saved["launch"], saved["seconds"], saved["rejected"], saved["tokens"], saved["usd"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return saved

    def _drop_reply(self):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.side / REPLY)

    def _reject_reply(self):
        saved = self._saved_reply()
        if saved:
            self._save_reply(dict(saved, rejected=True))

    def _recover_reply(self):
        """Запуск оборвался после ответа модели: запись `end` и расход — из сохранённого. Звать только без снимка:
        до сверки в папку IDE не пишется."""
        saved = self._saved_reply()
        if not saved:
            return
        seconds, rejected, kind = saved.pop("seconds"), saved.pop("rejected"), saved.pop("kind", "build")
        if not any(r["event"] == "end" and r.get("launch") == saved["launch"] and r.get("clean")
                   for r in self.journal.read()):
            self.journal.add("end", clean=not rejected, **saved)
        with contextlib.suppress(permits.PermitError):       # испорченный файл разрешений спросит новое сам
            permits.Permits(self.home, saved["run"], self.clock).close(
                permits.Launch(saved["launch"], kind, 0, 0),
                permits.Usage(saved["tokens"], saved["usd"], seconds))
        self._drop_reply()

    @staticmethod
    def _note_of(reply):
        files = "Файлы: " + ", ".join(reply.files) if reply.files else ""
        return "\n".join(x for x in (reply.interfaces, files) if x)

    def _words(self, question):
        words = self.human.text(question)
        return words if words and words.strip() else None

    def _work(self, ident, prompt, session):
        """Запуски таска до посадки или остановки → "done" или "held"."""
        followed = False

        def again(text):                               # без номера сессии модель задания не помнит
            return text if session else self._task(ident) + "\n\n" + text
        while True:
            outcome, _ = self._launch(ident, prompt, session)
            session = outcome.session or session
            if outcome.ended == "stopped":
                raise KeyboardInterrupt
            reply = outcome.reply
            if outcome.ended != "done":
                self.say("таск %s: запуск не дошёл до конца (%s): %s"
                         % (ident, outcome.ended, run_core.redact_secrets(outcome.text)[0][:500]))
                if self.human.ask("Повторить запуск таска %s?" % ident, ["повторить", "остановить"]) != "повторить":
                    self.why[ident] = "запуск не дошёл до конца: " + outcome.ended
                    return "held"
                prompt = again(CONTINUE)
            elif reply is None and not followed:
                followed, prompt = True, again(FOLLOWUP)
            elif reply is None:
                words = self._words("Ответ таска %s снова не по договору. Что передать агенту? (пусто — оставить таск):"
                                    % ident)
                if not words:
                    self.why[ident] = "ответ агента не по договору"
                    return "held"
                prompt = again("Ответ человека: %s\n\nВерни отчёт по договору." % words)
            elif reply.status not in DONE:
                why = run_core.redact_secrets(reply.blockers or reply.concerns or outcome.text)[0]   # до обрезки
                self.say("таск %s: агент остановился (%s): %s" % (ident, reply.status, why))
                words = self._words(ASK_BLOCKED % ident)
                if not words:
                    self.why[ident] = "%s: %s" % (reply.status, why[:200])
                    return "held"
                prompt = again("Ответ человека: " + words)
            else:
                if reply.concerns:
                    self.say("таск %s, замечания агента: %s" % (ident, reply.concerns))
                    self.concerns.append((ident, reply.concerns))
                step = self._land(ident, self._note_of(reply))
                if step in ("done", "held"):
                    return step
                prompt, followed = again(step), False

    def _finish(self, ident, note):
        """Посадка по уже полученному ответу (после обрыва); возврат исполнителю — новым запуском."""
        step = self._land(ident, note)
        if step in ("done", "held"):
            return step
        return self._work(ident, self._task(ident) + "\n\n" + step, None)

    # ── посадка ─────────────────────────────────────────────────────────────

    def _guarded(self, ident, note, call):
        """Посадка или закрытие под снимком: проверка и хуки выполняют код модели. `call(verify)` → строки ядра.
        → (отказ ядра, сверка, строки)."""
        self._halted()
        self.journal.add("land", run=self.run_id, ticket=ident, note=note)
        locks = self._lock_paths()                     # git проекта — до снимка
        self._arm(ident, "land")
        first = [True]

        def verify():
            try:
                found = self._compare(commit=not first[0])[0]
                first[0] = False
                return "; ".join((found.fatal + found.ask + found.commits)[:5]) or None
            except Exception as exc:
                return "сверка IDE не прошла (%s)" % type(exc).__name__
        try:
            with self._landing_programs(locks):
                lines = call(verify)
        except run_core.RunError as exc:
            return exc, self._judge(), []
        except BaseException:
            self._quiet()
            raise
        verdict = self._judge()                     # и после записей ядра: хуки и проверка уже отработали
        self._apply_routes()
        return None, verdict, lines

    def _land(self, ident, note):
        """Посадка через ядро (spec §6.6–6.7) → "done", "held" или текст, с которым таск уходит исполнителю."""
        while True:
            self._reconsent()
            message = "T%s: %s" % (ident, _ticket(run_core.read(self.base), ident).get("title", ""))
            exc, verdict, lines = self._guarded(ident, note, lambda verify: self._core(
                run_land.land_ticket, ident, message, verify=verify, own_state=True))
            for line in lines:
                self.say(line)
            if exc:
                self.say(exc)
            if verdict == "stop":
                raise Stop("сборка остановлена после сверки")
            if not exc:
                self._note(ident, note)
                return "done"
            if exc.commit:
                return self._ask_close(ident, exc.commit)       # коммит уже есть: посадка не повторяется
            if exc.step == "сверка" and verdict == "accepted":
                continue
            if exc.step in ("сверка", "состояние"):
                raise Stop("посадка остановлена защитой ядра")
            if exc.step == "проверка" and _ticket(run_core.read(self.base), ident).get("lastCheck"):
                return self._send_back(ident, "tests", exc)
            if exc.step == "вне зоны" and exc.files:       # чьи это правки, знает только человек
                self.say("Вне зоны таска %s изменены:" % ident)
                if self._say_lines(exc.files) or self.human.ask(
                        "Это точно не твои правки? Вернуть таск %s агенту, чтобы он их убрал?" % ident,
                        ["да", "нет"]) != "да":
                    self.why[ident] = "правки вне зоны оставлены как есть: убери или закоммить их сам"
                    return "held"
                return self._send_back(ident, "unknown", exc)
            answer = self.human.ask("Посадка таска %s не прошла. Что делать?" % ident,
                                    ["вернуть агенту", "повторить посадку", "остановить"])
            if answer == "вернуть агенту":
                return self._send_back(ident, "unknown", exc)
            if answer != "повторить посадку":
                raise Stop("таск %s не посажен" % ident)

    def _send_back(self, ident, cause, exc):
        """Красная проверка и правки вне зоны — исполнителю, не больше двух раз; потом таск провален."""
        self._halted()                                 # проверку мог оборвать тот же Ctrl+C: это не красная проверка
        error = run_core.redact_secrets(str(exc))[0]
        try:
            self._core(run_moves.move_ticket, [ident], "retry", cause=cause)
        except run_core.RunError as refused:
            if refused.code == "busy":
                raise
            self._core(run_moves.move_ticket, [ident], "fail",
                       note=("IDE: посадка не прошла после дозапросов: " + error.splitlines()[0])[:300])
            self.say("таск %s провален: %s\nВернуть в очередь: --return %s" % (ident, refused, ident))
            self.why[ident] = "провален: " + error.splitlines()[0]
            return "held"
        return "IDE не посадила таск:\n%s\nИсправь и верни отчёт по договору." % error

    def _ask_close(self, ident, commit):
        if self.human.ask("У таска %s уже есть коммит %s. Что делать с коммитом?" % (ident, commit[:12]),
                          ["закрыть по этому коммиту", "остановить"]) != "закрыть по этому коммиту":
            raise Stop("остановлено: коммит %s есть, а таск открыт — разберись в чате" % commit[:12])
        self._reconsent()
        note = next((r.get("note") for r in reversed(self._rows(ident)) if r["event"] in ("land", "end")), "")
        exc, verdict, lines = self._guarded(ident, note, lambda verify: self._core(
            run_land.finish_landed, ident, commit, verify=verify, own_state=True))
        if exc:
            raise Stop("закрыть по коммиту не вышло: %s\nРазберись в чате." % exc)
        for line in lines:
            self.say(line)
        if verdict == "stop":
            raise Stop("сборка остановлена после сверки")
        self._note(ident, note)
        return "done"

    def _note(self, ident, note):
        if note:
            try:
                self._core(run_land.note_built, ident, note)
            except run_core.RunError as exc:
                self.say("запись о построенном по таску %s не сделана: %s" % (ident, exc))
                return
        self.journal.add("built", run=self.run_id, ticket=ident)

    def _built_notes(self):
        """Посаженные таски без записи о построенном (обрыв после коммита): запись — из журнала."""
        state = run_core.read(self.base)
        rows = self._rows()
        noted = {r["ticket"] for r in rows if r["event"] == "built"}
        notes = {r["ticket"]: r.get("note") for r in rows if r["event"] == "land"}
        for ident, note in notes.items():
            tk = _ticket(state, ident)
            if tk and tk["status"] == "done" and ident not in noted:
                self._note(ident, note)

    # ── итог, возврат, отложенное ───────────────────────────────────────────

    def _report(self):
        state = run_core.read(self.base)
        self.say("Итог:")
        review, built = [], {t["id"] for t in state["tickets"] if t["status"] == "done"}
        for tk in state["tickets"]:
            waits = [d for d in tk.get("blockedBy") or [] if d not in built] if tk["status"] == "pending" else []
            why = self.why.get(tk["id"]) or (waits and "ждёт таски " + ", ".join(waits)) or ""
            done = tk["status"] == "done"
            self.say("  %s — %s%s" % (tk["id"], WORDS.get(tk["status"], tk["status"]),
                                       " " + str(tk.get("commit") or "") if done else (": " + why if why else "")))
            if done and re.search(r"(?m)^\*\*Ревью:\*\*\s*да", self._file(state, tk["id"])[2]):
                review.append(tk["id"])
        for ident, text in self.concerns:
            self.say("Замечания по таску %s: %s" % (ident, text))
        tokens = [u.tokens for u in self.spent]
        self.say("Расход за этот запуск IDE: запусков модели %d, токенов %d, оценка $%.2f%s"
                 % (len(self.spent), sum(t or 0 for t in tokens), sum(u.usd or 0 for u in self.spent),
                    "; у части запусков нет данных" if None in tokens else ""))
        self._say_reviews(state, review)
        if not self.armed:                             # до сверки git проекта не трогаем
            dirty = aside.changed(self.project)
            if dirty:
                self.say("Незакоммиченное в дереве: " + ", ".join(path for _, path in dirty[:20]))
        self._say_next(state)

    def _say_reviews(self, state, review):
        if state.get("targetedLands"):
            self.say("Таски %s посажены с целевой проверкой: полную прогонит чат перед ревью."
                     % ", ".join(state["targetedLands"]))
        if review:
            self.say("Ждут точечного ревью в чате: " + ", ".join(review))

    def _say_next(self, state):
        self.say("Дальше: открой чат в папке проекта и напиши /shopfloor — ревью, приёмка и сдача там.")

    def _return(self, ref):
        """`--return NN`: упавший таск возвращается только словами человека."""
        state = self._admit()
        ident = run_core.dep_id(str(ref), [t["id"] for t in state["tickets"]])
        tk = _ticket(state, ident)
        if not tk or tk["status"] != "failed":
            raise Stop("таск %s не провален: возвращать нечего" % ref)
        words = self._words("Почему возвращаешь таск %s? Напиши своими словами:" % ident)
        if not words:
            raise Stop("без твоих слов упавший таск не возвращается")
        self._core(run_moves.move_ticket, [ident], "reset", by_user=words)
        self.say("таск %s снова в очереди — запусти IDE без --return" % ident)

    def _restore(self, ref):
        ident = str(ref).zfill(2) if str(ref).isdigit() else str(ref)
        paths = aside.restore(self.project, self.home, ident)
        self.say("Вернул отложенное: " + (", ".join(paths) or "всё уже на месте"))
