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
from executors.base import UNANSWERED  # noqa: E402
import home  # noqa: E402
import quota  # noqa: E402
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
import strings_ru as ui  # noqa: E402
import watch  # noqa: E402

SELF = (IDE, TOOLS)          # чем эта IDE проверяет: проект вокруг них — отказ (spec §6.0)
FRESH = 300                  # сек.: чужая запись в state.js моложе этого — прогон сейчас ведёт кто-то ещё
CONSENT = ui.CONSENT
DONE = ("DONE", "DONE_WITH_CONCERNS")
WORDS = ui.WORDS
WAITS = ui.WAITS
# (поле разрешения, вопрос, тип, предел по умолчанию от числа оставшихся тасков)
FIELDS = tuple((key, ui.FIELDS[key], kind, default) for key, kind, default in (
    ("runs", int, lambda n: max(3, 3 * n)), ("minutes", float, lambda n: 30 * n), ("tokens", int, lambda n: 3_000_000 * n),
    ("usd", float, lambda n: 5 * n), ("hours", float, lambda n: 24)))
# выше — опечатка, а не намерение: разрешение с таким числом ничего не ограничивает, а бесконечность его портит
CEILING = {"runs": 1000, "minutes": 100_000, "tokens": 10_000_000_000, "usd": 10_000, "hours": 8760}
RULES = ("Ты исполнитель одного таска. Работай только в зоне таска. Команды — по одной простой команде за раз, без "
         "`&&`, `;`, `|` и перенаправлений: на составную спросят человека. Не коммить: коммит делает IDE после "
         "проверки. Файлы в `.shopfloor/` не меняй. Ответ — по договору ниже, первой строкой `STATUS: …`.")
ALL_TESTS = (". Все тесты проекта не запускай, даже если это просит файл таска: полный прогон делает IDE, а в один запуск он "
             "может не поместиться.")
FOLLOWUP = ("Ответ не разобран. Ничего не переделывай: верни отчёт по договору — строки `STATUS:`, `FILES:`, `TESTS:`, "
            "`INTERFACES:`, `REQUIREMENTS:`, `CONCERNS:`, `BLOCKERS:`.")
REPLY = "reply.json"         # в `.run`: ответ модели, ещё не прошедший сверку, — обрыв не оплачивается второй раз
CONTINUE = "Запуск прервался до ответа. Проверь, что уже сделано в дереве, доделай и верни ответ по договору."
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


def _dsh_ids(state):
    """Не посаженные таски, чей маршрут отдан DeepSeek (исполнитель DSH)."""
    return [t["id"] for t in state.get("tickets") or []
            if t["status"] != "done" and (t.get("routing") or {}).get("provider") == "deepseek"]


def by_deepseek(state):
    """Посаженные таски, код которых писал DeepSeek."""
    return [t["id"] for t in state.get("tickets") or []
            if t["status"] == "done" and (t.get("routing") or {}).get("provider") == "deepseek"]


def advice(text):
    """Что советует программа по файлу таска → (модель, усилие)."""
    chosen = model_router.choose_route("anthropic", model_router.assess_ticket(text))
    return chosen["model"], chosen["effort"]


def route(state, tk, text):
    """Что возьмёт исполнитель таска → (модель, усилие, Opus подтверждён): маршрут таска, иначе оценка планировщика.
    `text()` — файл таска. Одна функция для движка и таблицы плана."""
    routing = tk.get("routing") or {}
    model, effort = routing.get("model"), routing.get("effort")
    if not (model and effort):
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


def _number(text, key, kind, default):
    """Набранный предел → число в границах или None; пусто — `default`."""
    try:
        value = kind(text.strip().replace(" ", "").replace(",", ".") or default)
    except ValueError:
        return None
    return value if 0 < value <= CEILING[key] else None


def defaults(state, more=0):
    """Пределы на сборку, которые предлагаются: по числу тасков, что ещё не посажены; `more` — прибавить к нему."""
    count = max(1, sum(t["status"] != "done" for t in state.get("tickets") or [])) + more
    return {key: default(count) for key, _, _, default in FIELDS}


# файлы зависимостей в корне проекта: их называет карточка согласия
DEPENDENCIES = re.compile(r"requirements[\w.-]*\.txt|pyproject\.toml|setup\.py|package\.json|Cargo\.toml|go\.mod")


LOW_USD = 1.0               # меньше — ход на остатке обрывается: первой предлагается «выдать новое»


def _usable(left):
    return bool(left and left["runs"] and left["minutes"] and left["tokens"]
                and (left["usd"] is None or left["usd"] >= 0.02) and left["hours"])


def _when(row):
    """Время сброса лимита словами."""
    at = quota.resets(row or {})
    return ui.NO_RESET if at is None else time.strftime("%d.%m %H:%M", time.localtime(at))


class Engine:
    refusals = (run_core.RunError, watch.WatchError, aside.AsideError, permits.PermitError, executors.ExecutorError,
                OSError, ValueError, subprocess.SubprocessError)

    def __init__(self, project, human, find=None, clock=time.time, stop=None):
        self.project = os.path.realpath(project)
        self.base = os.path.join(self.project, brand.FOLDER)
        self.human, self.clock, self.stop, self.find = human, clock, stop, find
        self.executor = executors.get("claude", find)      # вход, планирование, ревью и приёмка; таск — `_executor_of`
        self.home, self.side = home.folder(self.project), home.side(self.project)
        self.journal = journal.Journal(self.home)
        self.approved = set()                    # «да, до конца сборки» — на все запуски
        self.withdrawn = False                   # за этот запуск остановка сняла вопрос без ответа
        self.low_ok = False                      # на малый остаток разрешения человек уже ответил
        self.chose_rest = False                  # только что выбрал «использовать остаток»: про ход не переспрашивать
        self.agreed = {}                         # согласия на сборку; окно передаёт один словарь всем своим движкам
        self.auto = None                         # выбор на карточке согласия: «Авто» — True; None — согласия не было
        self.pause = 2.0                         # между повторами при занятом state.lock
        self.seen = self.armed = self.consent = self.permits = self.run_id = None
        self.deps = frozenset()                    # файлы зависимостей, на которые дано согласие
        self.own = []                            # отпечатки state.js, записанные самой IDE (копия state.sha)
        self.before = []                         # state.sha, каким его оставил прошлый запуск IDE
        self.concerns, self.spent, self.why = [], [], {}
        self.routes, self.limits = Routes(), None  # из окна: смены модели и пределы с кнопки запуска
        self.kind = "build"                      # из какого разрешения берутся запуски
        self.pressed = False                     # человек уже разрешил платные запуски в этом процессе
        self.stopped = ui.TICKET_STAYS
        self.left = None                         # остаток разрешения: окно показывает его, не читая папку IDE
        self.billing = None                      # "subscription" | "key": из `probe()`, None — ещё не спрашивали
        self.rates = []                          # события лимита этого запуска: в журнал — после сверки
        self.allowed = set()                     # лимиты, при которых человек уже сказал «продолжить»
        self.overage_ok = False                  # согласие на работу за доплату сверх подписки
        self.resumed = False                     # «продолжить» после лимита уже нажато: второй кнопки не нужно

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
        """Строки, на которые человек даст согласие → спрятано ли в них что-то (секрет); прячется только значение."""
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
            self.say(ui.STOP_PREFIX % exc)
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
            raise Stop(ui.NO_PROJECT % self.project)
        if not shutil.which("git"):
            raise Stop(ui.NO_GIT)
        self._not_myself()
        if Path(os.path.realpath(brand.home())).is_relative_to(self.project):
            raise Stop(ui.HOME_INSIDE % (brand.home(), brand.NAME.upper()))
        if home.closed(self.project):
            raise Stop(ui.FOLDER_CLOSED % home.closed_file())
        os.makedirs(self.side, exist_ok=True)
        try:
            held.enter_context(run_core.locked(str(self.side), timeout=0))
        except run_core.RunError as exc:
            if exc.code != "busy":
                raise
            self._show()
            raise Stop(ui.OTHER_IDE) from exc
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
                raise Stop(ui.FRESH_STATE % time.strftime("%H:%M", time.localtime(written + FRESH + 60)))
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
                raise Stop(ui.IDE_INSIDE % real)

    def _show(self):
        with contextlib.suppress(run_core.RunError, OSError):
            state = run_core.status(self.base)
            self.say(ui.RUN_LINE % (state["run"].get("title") or state["run"].get("slug"),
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
            raise Stop(ui.STATE_CHANGED)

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
                        self._core(run_moves.route_ticket, [key[1]], model=model, effort=effort, reason=ui.CHOSEN,
                                   planned=True)
                    except run_core.RunError as exc:
                        if exc.code == "busy":
                            raise
                        self.say(ui.ROUTE_REFUSED % (key[1], exc))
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
        swept, held = watch.sweep(self.project, before)
        if swept:
            self.say(ui.SWEPT % (len(swept), run_core.redact_secrets(", ".join(swept[:10]))[0]))
        found = watch.compare(self.project, self.home, before, wrote)
        if held:
            found.fatal.append(ui.SWEEP_FAILED % run_core.redact_secrets(", ".join(held[:10]))[0])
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
        self.say(ui.SESSIONS_CHANGED if self.armed["phase"] in SESSIONS else ui.TICKET_CHANGED % self.armed["ticket"])
        for line in lines:
            self.say("  " + line)

    def _foreign(self):
        return ui.FOREIGN % (self.home, home.closed_file(), self.side / "armed.json")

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
            self.say(ui.NEVER_ACCEPTED % (self.side / "armed.json"))
            back = self.human.ask(ui.RESTORE_ASK, list(ui.RESTORE_OPTIONS))
            if back == ui.RESTORE_OPTIONS[0]:
                wrote = self.armed["wrote"]
                paths = watch.restore(self.project, self.home, before, wrote)
                self._remember()
                self.say(ui.RESTORED % (", ".join(paths) or ui.NOTHING, self.home / "replaced"))
                left = watch.compare(self.project, self.home, dict(before, ide=watch.ide_tree(self.home)), wrote)
                if not any(left) and not self.armed.get("foreign"):
                    self._disarm()
            if self.armed and self.armed.get("foreign"):
                self.say(self._foreign())
            return "stop"
        if found.ask and self.armed["phase"] in ("review", "acceptance"):      # чинит только F-таск, кнопкой не принять
            self.say(ui.CODE_UNTOUCHABLE)
            return "stop"
        if self.armed["phase"] in OWN_ROLES and any(PARTLY.search(run_core.redact_secrets(line)[0]) for line in found.ask):
            self.say(ui.PARTLY_SHOWN % watch.DIFF_LINES)
            return "stop"
        if found.ask and self.human.ask(ui.ACCEPT_OWN if self.armed["phase"] in OWN_ROLES else ui.ACCEPT_EXECUTOR,
                                        list(ui.CHANGE_OPTIONS)) != ui.CHANGE_OPTIONS[0]:
            self.say(ui.REJECTED_OWN if self.armed["phase"] in OWN_ROLES else ui.REJECTED_EXECUTOR)
            return "stop"
        if found.commits and self.human.ask(ui.HISTORY_CHANGED, [ui.GO, ui.STOP]) != ui.GO:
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
            self.say(ui.COMPARE_FAILED % type(exc).__name__)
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
            raise Stop(ui.BROKEN_SNAPSHOT % path) from exc
        self.armed.setdefault("wrote", {})                  # снимок прежней версии IDE
        self._drop_own_tmp()
        if self.armed.get("foreign"):
            self.say(ui.STOPPED_BEFORE % self.armed["ticket"])
            for line in self.armed["foreign"]:
                self.say("  " + line)
            raise Stop(self._foreign())
        if self.armed.get("reported"):
            self.armed["snapshot"]["ide"] = watch.ide_tree(self.home)
        self.say(ui.NOT_COMPARED % self.armed["ticket"])
        if self._judge() == "stop":
            raise Stop(ui.STILL_NOT_COMPARED)
        self._recover_reply()

    def _interrupted(self):
        self._quiet()
        with contextlib.suppress(OSError):
            self.journal.add("stopped", run=self.run_id, note=ui.JOURNAL_STOPPED)
        self.say(ui.STOPPED + self.stopped)

    # ── допуск, согласие, разрешение ────────────────────────────────────────

    def _admit(self, unsigned=False):
        """Можно ли вести этот прогон. `unsigned` — план ещё не утверждён: его ожидание не отказ."""
        state = run_core.read(self.base)
        if state is None:
            old = os.path.isfile(os.path.join(self.project, "." + brand.OLD_NAME, "state.js"))
            raise Stop(ui.NO_RUN + (ui.MIGRATE_FIRST if old else ""))
        self.run_id = run_moves.run_id(state)
        tickets = state.get("tickets") or []
        for bad, why in (
                (state.get("finishedAt"), ui.FINISHED),
                (state.get("strictRouting") or state.get("gateSigned") or state.get("gateMark"),
                 ui.STRICT_RUN),
                (state.get("sequentialHost"), ui.SEQUENTIAL_RUN),
                (state.get("isolateTickets") or any(t.get("worktree") for t in tickets),
                 ui.ISOLATED_RUN),
                (not tickets or not ((state.get("gates") or {}).get("G3") or {}).get("ok"),
                 ui.PLAN_NOT_CHECKED),
                (state.get("waiting") and not (unsigned and state["waiting"].get("kind") == "plan")
                 and not self._own_wait(state), self._waits(state.get("waiting") or {})),
                (kinds.of_state(state) == "bug" and any(t.get("repro") and not t.get("redproof") for t in tickets),
                 ui.NO_REDPROOF)):
            if bad:
                raise Stop(why)
        top = self._git("rev-parse", "--show-toplevel")
        if not top or not os.path.samefile(top, self.project):
            raise Stop(ui.NOT_ROOT)
        for tk in tickets:
            if tk["status"] != "done" and not (run_land.full_check_command(self.base, state)
                                               or run_land.targeted_check_command(self.base, state, tk["id"])):
                raise Stop(ui.NO_CHECK_LINE)
        return state

    def _own_wait(self, state):
        """Ожидание открыла сессия, которую ведёт сама IDE: на него отвечают здесь."""
        return False

    def _waits(self, waiting):
        kind, note = waiting.get("kind"), waiting.get("note")
        return ui.WAITING_CHAT % (WAITS.get(kind, kind), ui.QUOTED_NOTE % note if note else "", self.project)

    def _file(self, state, ident):
        run = run_core.run_dir(self.base, state["dir"])
        found = run_core.ticket_files(run, ident + "-*.md") or run_core.ticket_files(run, ident + ".md")
        if not found:
            raise Stop(ui.NO_TICKET_FILE % ident)
        return run, found[0], Path(found[0]).read_text(encoding="utf-8-sig")

    def _executor_of(self, tk):
        """Кто запускает таск: исполнитель по провайдеру его маршрута, без маршрута — Claude (`self.executor`)."""
        provider = (tk.get("routing") or {}).get("provider")
        return self.executor if provider in (None, "anthropic") else executors.for_provider(provider, self.find)

    def _route(self, state, tk):
        """`route`, но модель, которую так не запустить, — стоп."""
        provider = (tk.get("routing") or {}).get("provider")
        taken = tk["status"] != "done"                 # сданный таск провайдер не проверяет
        if taken and provider not in (None, *executors.PROVIDERS):
            raise Stop(ui.NO_EXECUTOR % (tk["id"], provider))
        model, effort, opus = route(state, tk, lambda: self._file(state, tk["id"])[2])
        if taken and provider == "deepseek":           # «модель Claude» — не для него; закрытые имена и ядро отказывает
            if run_moves.is_external_premium(model):
                raise Stop(ui.WRONG_MODEL % (tk["id"], model))
            return model, effort, False
        if taken and not model_router.is_allowed_subagent_model(model, premium_ok=opus):
            raise Stop(ui.WRONG_MODEL % (tk["id"], model))
        return model, effort, opus

    def _dsh_probe(self):
        """Проба DSH до согласия и до запуска: нет программы или ключа — стоп с причиной."""
        probe = executors.for_provider("deepseek", self.find).probe(self.project)
        if probe.problem:
            raise Stop(probe.problem)
        return probe

    def _dsh_gate(self, state, probe=None):
        """Перед первым запуском DSH: что уйдёт в DeepSeek и как он работает — строками, потом «да/нет». Согласие одно
        на сборку и на источник ключа; сменился источник или появился таск DeepSeek, которого оно не называло, —
        спрашивается снова. Ключа на экране нет, только откуда он."""
        named = _dsh_ids(state)
        if not named:
            return
        probe = probe or self._dsh_probe()
        source = executors.dsh.key_source(self.project)
        key = ("dsh", self.run_id, source)
        known = self.agreed.get(key) or frozenset()
        if set(named) <= known:
            return
        ways = []
        for ident in named:
            routing = _ticket(state, ident).get("routing") or {}
            ways.append("%s: %s/%s" % (ident, routing.get("model") or "—", routing.get("effort") or "—"))
        for line in (ui.DSH_SENDS % (", ".join(named), probe.version or "?"), ui.DSH_NO_ASK, ui.DSH_SANDBOX,
                     ui.DSH_KEY % ui.DSH_KEYS.get(source, "?"), ui.DSH_MODEL % "; ".join(ways), ui.DSH_USAGE,
                     *probe.warnings):
            self.say(line)
        answer = self.human.ask(ui.DSH_ASK % ", ".join(named), [ui.YES, ui.NO])
        if answer != ui.YES:
            raise Stop(ui.DSH_NO_CONSENT + ("" if answer else ui.CONSOLE_ONLY))
        self.agreed[key] = known | frozenset(named)

    def _agree(self, lines):
        if any(run_core.mask_secrets(line) != line for line in lines):
            raise Stop(ui.SECRET_IN_CHECK)
        found = self._deps()
        answer = self.human.ask(CONSENT % (", ".join(found) or ui.NO_DEPS), [ui.AUTO, ui.ASK_MODE, ui.NO])
        if answer not in (ui.AUTO, ui.ASK_MODE):
            raise Stop(ui.NO_CONSENT + ("" if answer else ui.CONSOLE_ONLY))
        self.consent, self.pressed, self.auto = watch.approval(lines), True, answer == ui.AUTO
        self.deps = frozenset(found)
        self.agreed[self._agreement(lines)] = self.auto

    def _deps(self):
        """Файлы зависимостей в корне проекта сейчас."""
        return tuple(n for n in sorted(os.listdir(self.project)) if DEPENDENCIES.fullmatch(n))

    def _agreement(self, lines):
        """На что человек сказал «да»: то же самое в этом окне второй раз не спрашивается."""
        return (self.run_id, watch.approval(lines), tuple(rights.project_rules(self.project).allow), self.billing,
                self._deps())

    # ── вход и лимит подписки ──

    def _money(self):
        """Вход по ключу API или не определён: предел в долларах обязателен. По подписке его нет."""
        if self.billing is None:
            self.billing = self.executor.probe(self.project).billing
        return self.billing != "subscription"

    def _permits(self):
        return permits.Permits(self.home, self.run_id, self.clock, money=self._money())

    def _fields(self):
        return [field for field in FIELDS if field[0] != "usd" or self._money()]

    def _rates(self):
        return [r for r in self.journal.read() if r["event"] == "rate"] + list(self.rates)

    def _limit_seen(self, row):
        """Пришло событие лимита подписки → прервать ли запуск: идёт доплата, а согласия на неё нет."""
        self.rates.append(dict(row, seen=self.clock()))
        return not self._money() and quota.overage(row) and not self.overage_ok

    def _rate_gate(self):
        """Между запусками по подписке: доплата, кончившийся лимит, резерв — запуск только по кнопке."""
        if self._money():
            return
        rows, now = self._rates(), self.clock()
        last = quota.newest([r for r in rows if not r.get("unified")])
        if last and quota.overage(last) and not quota.stale(last, now) and not self.overage_ok:
            self._ask_overage()
        while found := quota.concern(rows, quota.reserve(self.side), now, self.allowed):      # окон может быть несколько
            self._ask_rate(*found)

    def _ask_rate(self, kind, row):
        row = row or {}
        share = quota.used(row)
        why = ui.RATE_WHY[kind] % (ui.RATE_NO_SHARE if share is None else ui.RATE_LEFT % round((1 - share) * 100))
        if self.human.ask(ui.RATE_ASK % (why, _when(row)), [ui.RATE_WAIT, ui.RATE_GO]) != ui.RATE_GO:
            raise Stop(ui.RATE_STOPPED % _when(row))
        for covered in ("rejected", "reserve", "warning") if kind == "rejected" else (kind,):
            self.allowed.add(quota.key(covered, row))      # «кончился» и продолжают — об остатке того же окна не спрашивать
        self.pressed = True

    def _ask_overage(self):
        if self.human.ask(ui.OVERAGE_ASK, [ui.OVERAGE_STOP, ui.OVERAGE_GO]) != ui.OVERAGE_GO:
            raise Stop(ui.OVERAGE_STOPPED)
        self.overage_ok = self.pressed = True

    def _limit_stop(self, ended):
        """Запуск упёрся в лимит подписки или в доплату: не ошибка таска. «Продолжить» ведёт ту же сессию."""
        if ended == "overage":
            return self._ask_overage()
        refused = [r for r in quota.latest(self._rates()) if quota.exhausted(r)]
        self._ask_rate("rejected", quota.newest(refused))

    def _consent(self, state):
        probe = self.executor.probe(self.project)
        if probe.problem:
            raise Stop(probe.problem)
        self.billing = probe.billing
        rules = rights.project_rules(self.project)
        if rules.hooks_off:
            raise Stop(ui.HOOKS_OFF)
        lines = watch.check_lines(self.base, state)
        named = _dsh_ids(state)
        dsh = self._dsh_probe() if named else None         # нет dsh или ключа — стоп до вопросов
        key = self._agreement(lines)
        if key in self.agreed:
            self.consent, self.pressed, self.auto = watch.approval(lines), True, self.agreed[key]
            self.deps = frozenset(self._deps())
            self.say(ui.SAME_CONSENT)
            self._dsh_gate(state, dsh)
            return
        self.say(ui.PLAN_HEAD)
        for tk in state["tickets"]:
            model, effort, _ = self._route(state, tk)
            text = self._file(state, tk["id"])[2]
            facts = [(re.search(r"(?m)^\*\*%s:\*\*(.*)$" % name, text) or [None, " —"])[1].strip()
                     for name in ui.FACTS]
            self.say((ui.PLAN_ROW_DSH if tk["id"] in named else ui.PLAN_ROW)
                     % (tk["id"], WORDS.get(tk["status"], tk["status"]), tk.get("title", ""), model, effort, *facts))
        if dsh:
            self.say(ui.CODE_GOES_DSH % (probe.version or "?", probe.auth, dsh.version or "?", dsh.auth, ", ".join(named)))
        else:
            self.say(ui.CODE_GOES % (probe.version or "?", probe.auth))
        self.say(ui.WILL_RUN)
        self._say_lines(lines)
        if rules.allow:                                    # по одному: скрытое в правиле не прячет следующие
            self.say(ui.RULES_ALLOW)
            if self._say_lines(rules.allow):
                raise Stop(ui.SECRET_IN_RULE)
        for warning in probe.warnings:
            self.say(warning)
        self.say(ui.LIMITS)
        if not self._money():
            self.say(ui.BY_PLAN)
        self.say(ui.FOLDERS_NOTE % (self.home, home.closed_file()))
        self._agree(lines)
        self._dsh_gate(state, dsh)

    def _reconsent(self):
        state = run_core.read(self.base)
        if self.consent is None:                       # начали с открытой карточки: согласие — перед первым кодом модели
            return self._consent(state)
        lines = watch.check_lines(self.base, state)
        fresh = [n for n in self._deps() if n not in self.deps]
        if fresh:
            self.say(ui.DEPS_NEW % ", ".join(fresh))
        if watch.approval(lines) != self.consent:
            self.say(ui.CHECKS_CHANGED)
            self._say_lines(lines)
        if fresh or watch.approval(lines) != self.consent:
            self._agree(lines)

    def _permit(self):
        self.permits = self._permits()
        try:
            left = self.permits.left("build")
        except permits.PermitError:
            left = None
        self.left = left
        if _usable(left) and not self._offer("build", left):
            self.limits = None
            return
        self._grant()

    def _offer(self, kind, left):
        """Разрешение с остатком есть: брать его или выдать новое → True — новое. Остаток меньше $1 — первым
        предлагается новое: ход на нём обрывается, а деньги за него уходят."""
        usd = left["usd"]
        text = ui.PERMIT_LEFT if usd is not None else ui.PERMIT_LEFT_PLAN
        self.say(text % tuple(left[k] for k in ("runs", "minutes", "tokens", "usd", "hours") if left[k] is not None))
        use, new, stop = ui.PERMIT_OPTIONS
        question, options = ui.PERMIT_EXISTS % permits.KINDS[kind], [use, new, stop]
        low = usd is not None and usd < LOW_USD
        if low:
            question = ui.PERMIT_LOW % (usd, usd * permits.SHARE) + "\n" + question
            options = [new, use, stop]
        answer = self.human.ask(question, options)
        if answer not in (use, new):
            raise Stop(ui.PERMIT_KEPT)
        self.low_ok = low
        if answer == use:
            self.chose_rest = self.pressed = True
        return answer == new

    def _grant(self):
        """Новое разрешение — только из ответов человека: пределы с кнопки запуска (один раз) или набранные на
        вопросы."""
        values, self.limits = self.limits, None
        if not values:
            values = self._numbers(self._defaults(run_core.read(self.base)))
            if self.human.ask(ui.GRANT_ASK, [ui.YES, ui.NO]) != ui.YES:
                raise Stop(ui.NO_PERMIT)
        self.permits.grant("build", **values)
        self.low_ok = False
        self._count_left()

    _defaults = staticmethod(defaults)

    def _numbers(self, defaults):
        """Пределы, которые набрал человек; пусто — как в `defaults`. Окну (`human.form`) — одна карточка со всеми
        полями, консоли — по вопросу на поле. По подписке предела в долларах нет."""
        if getattr(self.human, "form", None):
            return self._form(defaults)
        values = {}
        for key, words, kind, _ in self._fields():
            for _ in range(3):
                text = self.human.text(ui.NUMBER_ASK % (words, defaults[key]))
                if text is None:
                    raise Stop(ui.NO_HUMAN)
                values[key] = _number(text, key, kind, defaults[key])
                if values[key] is not None:
                    break
                self.say(ui.NUMBER_WRONG % CEILING[key])
            else:
                raise Stop(ui.PERMIT_NOT_GIVEN)
        return values

    def _form(self, defaults):
        asked = self._fields()
        fields = [{"name": key, "label": words, "value": str(defaults[key]), "whole": kind is int, "max": CEILING[key]}
                  for key, words, kind, _ in asked]
        for _ in range(3):
            typed = self.human.form(ui.LIMITS_FORM, ui.LIMITS_SEND, fields)
            values = {key: _number(typed.get(key, ""), key, kind, defaults[key]) for key, _, kind, _ in asked}
            wrong = [(words, CEILING[key]) for key, words, _, _ in asked if values[key] is None]
            if not wrong:
                return values
            self.say("%s — %s" % (wrong[0][0], ui.NUMBER_WRONG % wrong[0][1]))
        raise Stop(ui.PERMIT_NOT_GIVEN)

    def _count_left(self):
        with contextlib.suppress(permits.PermitError):
            self.left = self.permits.left(self.kind)

    def _take(self, priced=True):
        """Запуск из разрешения. `priced=False` (DSH) — без долларов: ни малого остатка суммы, ни лимита подписки Claude
        этот запуск не ждёт."""
        if priced:
            self._rate_gate()
        while True:
            try:
                left = self.permits.left(self.kind)
                # остаток стал малым по ходу работы (выданное маленьким с начала — выбор человека)
                if (priced and not self.low_ok and _usable(left) and left["usd"] is not None
                        and left["usd"] < LOW_USD <= self.permits.size(self.kind)):
                    if self._offer(self.kind, left):
                        self._grant()
                launch = self.permits.take(self.kind, priced=priced)
                self.chose_rest = False
                return launch
            except permits.PermitError as exc:
                self.say(ui.PERMIT_NEEDED % exc)
                self._grant()

    def _say_held(self):
        """Что числится за прерванным запуском прошлого раза: IDE сняли посреди хода или он не дошёл до конца."""
        last = next((r for r in reversed(self.journal.read()) if r["event"] in ("start", "end", "held")), {})
        held = last.get("usd") if last.get("event") == "held" and last.get("run") == self.run_id else 0
        with contextlib.suppress(permits.PermitError):
            held = permits.Permits(self.home, self.run_id, self.clock).held() or held
        if held:
            self.say(ui.HELD % held)

    # ── цикл ────────────────────────────────────────────────────────────────

    def _build(self):
        state = self._admit()
        if self.journal.unfinished():
            self.say(ui.LAUNCH_CUT)
        self._say_held()
        self._built_notes()
        self._apply_routes()
        state = run_core.read(self.base)
        if self._work_left(state):
            self._allow(state)
        else:
            self.say(ui.NOTHING_TO_TAKE)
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
            self._route(state, tk)                      # чужой исполнитель — стоп до того, как таск взят
            if tk["status"] == "pending" and self._executor_of(tk).priced:
                self._rate_gate()                      # резерв подписки (Claude) — до того, как таск взят в работу
            step = self._resume(ident) if tk["status"] == "in-progress" else self._start(ident)
            if step != "held":
                continue
            skipped.add(ident)
            following = self._next(run_core.read(self.base), skipped)
            if not following:
                break
            if aside.changed(self.project):
                self.say(ui.NEXT_HELD % ident)
                break
            if self.human.ask(ui.NEXT_ASK % following["id"], [ui.YES, ui.NO]) != ui.YES:
                break

    def _rows(self, ident=None):
        return [r for r in self.journal.read()
                if r.get("run") == self.run_id and (ident is None or r.get("ticket") == ident)]

    def _leftovers(self, ident, dirty):
        """Незакоммиченное от прошлой попытки этого таска: оставить исполнителю или отложить."""
        self.say(ui.LEFTOVERS % ident)
        for status, path in dirty[:20]:
            self.say("  %s %s" % (status, path))
        answer = self.human.ask(ui.LEFTOVERS_ASK % ident, list(ui.LEFTOVERS_OPTIONS))
        if answer == ui.LEFTOVERS_OPTIONS[1]:
            folder = aside.put_aside(self.project, self.home, ident)
            self.say(ui.PUT_ASIDE % (folder, ident))
        elif answer != ui.LEFTOVERS_OPTIONS[0]:
            raise Stop(ui.UNTOUCHED)

    def _start(self, ident):
        dirty = aside.changed(self.project)
        if dirty:
            owner = next((r.get("ticket") for r in reversed(self._rows()) if r["event"] == "start"), None)
            if owner != ident:
                raise Stop(ui.FOREIGN_EDITS + "\n".join("  %s %s" % row for row in dirty[:20]))
            self._leftovers(ident, dirty)
        try:
            with self.routes.lock:                             # смена модели не вклинится между записью и стартом
                self._apply_routes()
                self._core(run_moves.move_ticket, [ident], "start")
        except run_core.RunError as exc:
            self.say(ui.NOT_TAKEN % (ident, exc))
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
        answer = self.human.ask(ui.IN_WORK_ASK % (ident, "" if landable else ui.PAID), list(ui.IN_WORK_OPTIONS))
        go, again, skip, _ = ui.IN_WORK_OPTIONS
        if answer == skip:
            self.why[ident] = ui.SKIPPED
            return "held"
        if answer == again:
            if dirty:
                self._leftovers(ident, dirty)
            return self._work(ident, self._task(ident), None)
        if answer != go:
            raise Stop(ui.STAYS_IN_WORK % ident)
        if landable:
            return self._finish(ident, last.get("note"))        # ответ уже есть: платный запуск не повторяется
        session = last.get("session")
        prompt = CONTINUE if session else (self._task(ident)
                                           + "\n\nЧасть работы уже может быть в дереве: прочитай её и доделай.")
        if session and last.get("withdrawn"):
            prompt += " " + UNANSWERED
        if last.get("status") in ("BLOCKED", "NEEDS_CONTEXT"):
            words = self._words(ui.ASK_BLOCKED % ident)
            if not words:
                return "held"
            prompt = "Ответ человека: " + words
            if not session:                                      # без сессии (DSH) агент задания не помнит: целиком
                prompt = self._task(ident) + "\n\n" + prompt
        return self._work(ident, prompt + (self._now(ident) if session else ""), session)

    def _check_note(self, state, ident):
        targeted = run_land.targeted_check_command(self.base, state, ident)
        return "Проверка, которую IDE прогонит при посадке: `%s`" % (
            targeted or run_land.full_check_command(self.base, state)) + (ALL_TESTS if targeted else "")

    def _now(self, ident):
        """Хвост задания для прежней сессии: пока она стояла, таск могли поправить, а сама она помнит старый текст."""
        state = run_core.read(self.base)
        _, path, text = self._file(state, ident)
        return "\n\nФайл таска сейчас (%s); отличается от прежнего — верен этот:\n\n%s\n\n%s" % (
            os.path.relpath(path, self.project), text, self._check_note(state, ident))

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
                 self._check_note(state, ident)]
        memo = [n for n in ("AGENTS.md", "CLAUDE.md") if os.path.isfile(os.path.join(self.project, n))]
        if memo:
            parts.append("Памятка проекта — прочитай: " + ", ".join(memo))
        return "\n\n".join(parts)

    def _launch(self, ident, prompt, session):
        """Один платный запуск исполнителя → (итог, сверка)."""
        self._halted()
        self._mine()
        state = run_core.read(self.base)
        tk = _ticket(state, ident)
        model, effort, opus = self._route(state, tk)
        executor = self._executor_of(tk)
        if isinstance(executor, executors.Dsh):
            self._dsh_gate(state)                      # маршрут мог появиться после согласия на сборку
        checks = tuple(c for c in (run_land.full_check_command(self.base, state),
                                   run_land.targeted_check_command(self.base, state, ident)) if c)
        task = executors.Task("Таск %s. %s" % (ident, prompt), self.project, model, effort, checks=checks,
                              session=session, approved=self.approved, opus=opus, auto=bool(self.auto),
                              granted=self.auto is not None)
        difficulty = model_router.ticket_headers(self._file(state, ident)[2])[0]
        return self._session(ident, task, self._take(priced=executor.priced), difficulty=difficulty, executor=executor)

    def _session(self, ident, task, launch, difficulty=None, executor=None, **hooks):
        """Взятый запуск: журнал → снимок → модель → сверка → расход. → (итог, сверка). `hooks` — в `Claude.run`;
        `executor` — не Claude, если таск отдан другому."""
        executor = executor or self.executor
        self._drop_reply()
        self.withdrawn = False
        task = task._replace(before=self._spent_by(task.session))
        # класс, модель и роль — для прогноза по истории (`forecast.py`)
        self.journal.add("start", run=self.run_id, ticket=ident, launch=launch.ident, model=task.model,
                         effort=task.effort, role=task.role, difficulty=difficulty, billing=self.billing)
        outcome, verdict = None, "stop"
        try:
            self._arm(ident, task.role)
            try:
                outcome = executor.run(task, launch, ask=self._agent_asks, stop=self.stop, on_rate=self._limit_seen,
                                       feed=getattr(self.human, "feed", self.say), **hooks)
            finally:
                if task.role in OWN_ROLES:
                    self._remember()                   # state.js эта роль меняет законно, через ap.py
            self._replied(outcome)
            self._save_reply(dict(self._row(ident, launch.ident, outcome), seconds=outcome.usage.seconds,
                                  rejected=False, kind=launch.kind, priced=executor.priced))
            verdict = self._quiet() if outcome.ended == "stopped" else self._judge()
        finally:
            if self.armed and not self.armed["reported"]:
                self._quiet()                          # в папку IDE пишется только после сверки
            self._end(ident, launch, outcome, verdict, priced=executor.priced)
        if verdict == "stop" and outcome.ended != "stopped":
            raise Stop(ui.AFTER_COMPARE)
        self._apply_routes()                           # сверено: отложенные из окна смены можно писать
        return outcome, verdict

    def _spent_by(self, session):
        """Сколько журнал уже записал по этой сессии Claude; повторная запись `end` того же запуска — одна."""
        ends = {r.get("launch"): r for r in self.journal.read()
                if r["event"] == "end" and session and r.get("session") == session}.values()
        return permits.Usage(*(sum(r.get(key) or 0 for r in ends) for key in ("tokens", "usd")))

    def _replied(self, outcome):
        """Ответ модели получен, сверки ещё не было."""

    def _agent_asks(self, question, options):
        """Вопрос агента человеку. Остановка здесь — «без ответа»: программа ещё успеет сообщить расход."""
        try:
            return self.human.ask(question, options)
        except KeyboardInterrupt:
            self.withdrawn = True                        # не отказ: при продолжении агенту так и скажут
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
                    tokens=usage.tokens if usage else None, usd=usage.usd if usage else None,
                    seconds=usage.seconds if usage else None)

    def _end(self, ident, launch, outcome, verdict, priced=True):
        """`priced=False` — у исполнителя нет цены (DSH): в разрешении за запуском доллары не числятся."""
        if outcome and outcome.usage:
            self.spent.append(outcome.usage)
        clean = verdict != "stop"
        self.journal.add("end", clean=clean, withdrawn=self.withdrawn, **self._row(ident, launch.ident, outcome))
        while self.rates:                        # после сверки; из списка — по одной: окно читает оба места
            self.journal.add("rate", **self.rates[0])
            del self.rates[0]
        held = self.permits.close(launch, outcome.usage if outcome else None,
                                  free=bool(outcome) and outcome.ended == "rate", priced=priced)
        if held and (not outcome or outcome.ended != "done"):
            self.say(ui.HELD % held)
            self.journal.add("held", run=self.run_id, ticket=ident, usd=held)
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
        seconds, rejected, kind = saved["seconds"], saved.pop("rejected"), saved.pop("kind", "build")
        priced = saved.pop("priced", True)                   # запись `end` в журнале его не несёт
        if not any(r["event"] == "end" and r.get("launch") == saved["launch"] and r.get("clean")
                   for r in self.journal.read()):
            self.journal.add("end", clean=not rejected, **saved)
        with contextlib.suppress(permits.PermitError):       # испорченный файл разрешений спросит новое сам
            permits.Permits(self.home, saved["run"], self.clock).close(
                permits.Launch(saved["launch"], kind, 0, 0),
                permits.Usage(saved["tokens"], saved["usd"], seconds), free=saved.get("ended") == "rate",
                priced=priced)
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
            if outcome.ended in ("rate", "overage"):   # не ошибка таска: ни повтора, ни отметки в отчёте
                self._limit_stop(outcome.ended)
                prompt = again(CONTINUE) + (self._now(ident) if session else "")
            elif outcome.ended != "done":
                self.say(ui.LAUNCH_FAILED % (ident, outcome.ended, run_core.redact_secrets(outcome.text)[0][:500]))
                if self.human.ask(ui.REPEAT_ASK % ident, list(ui.REPEAT_OPTIONS)) != ui.REPEAT_OPTIONS[0]:
                    self.why[ident] = ui.LAUNCH_FAILED_WHY + outcome.ended
                    return "held"
                prompt = again(CONTINUE) + (self._now(ident) if session else "")
            elif reply is None and not followed:
                followed, prompt = True, again(FOLLOWUP)
            elif reply is None:
                words = self._words(ui.BAD_REPLY_ASK % ident)
                if not words:
                    self.why[ident] = ui.BAD_REPLY_WHY
                    return "held"
                prompt = again("Ответ человека: %s\n\nВерни отчёт по договору." % words)
            elif reply.status not in DONE:
                why = run_core.redact_secrets(reply.blockers or reply.concerns or outcome.text)[0]   # до обрезки
                self.say(ui.AGENT_STOPPED % (ident, reply.status, why))
                words = self._words(ui.ASK_BLOCKED % ident)
                if not words:
                    self.why[ident] = "%s: %s" % (reply.status, why[:200])
                    return "held"
                prompt = again("Ответ человека: " + words)
            else:
                if reply.concerns:
                    self.say(ui.AGENT_NOTES % (ident, reply.concerns))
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
                return ui.VERIFY_FAILED % type(exc).__name__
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
                raise Stop(ui.AFTER_COMPARE)
            if not exc:
                self._note(ident, note)
                return "done"
            if exc.commit:
                return self._ask_close(ident, exc.commit)       # коммит уже есть: посадка не повторяется
            if exc.step == "сверка" and verdict == "accepted":
                continue
            if exc.step in ("сверка", "состояние"):
                raise Stop(ui.LANDING_STOPPED)
            if exc.step == "проверка" and _ticket(run_core.read(self.base), ident).get("lastCheck"):
                return self._send_back(ident, "tests", exc)
            if exc.step == "вне зоны" and exc.files:       # чьи это правки, знает только человек
                self.say(ui.OUTSIDE_ZONE % ident)
                if self._say_lines(exc.files) or self.human.ask(ui.OUTSIDE_ASK % ident, [ui.YES, ui.NO]) != ui.YES:
                    self.why[ident] = ui.OUTSIDE_LEFT
                    return "held"
                return self._send_back(ident, "unknown", exc)
            answer = self.human.ask(ui.LAND_ASK % ident, list(ui.LAND_OPTIONS))
            if answer == ui.LAND_OPTIONS[0]:
                return self._send_back(ident, "unknown", exc)
            if answer != ui.LAND_OPTIONS[1]:
                raise Stop(ui.NOT_LANDED % ident)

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
            self.say(ui.FAILED % (ident, refused, ident))
            self.why[ident] = ui.FAILED_WHY + error.splitlines()[0]
            return "held"
        return "IDE не посадила таск:\n%s\nИсправь и верни отчёт по договору." % error

    def _ask_close(self, ident, commit):
        if self.human.ask(ui.CLOSE_ASK % (ident, commit[:12]), list(ui.CLOSE_OPTIONS)) != ui.CLOSE_OPTIONS[0]:
            raise Stop(ui.CLOSE_REFUSED % commit[:12])
        self._reconsent()
        note = next((r.get("note") for r in reversed(self._rows(ident)) if r["event"] in ("land", "end")), "")
        exc, verdict, lines = self._guarded(ident, note, lambda verify: self._core(
            run_land.finish_landed, ident, commit, verify=verify, own_state=True))
        if exc:
            raise Stop(ui.CLOSE_FAILED % exc)
        for line in lines:
            self.say(line)
        if verdict == "stop":
            raise Stop(ui.AFTER_COMPARE)
        self._note(ident, note)
        return "done"

    def _note(self, ident, note):
        if note:
            try:
                self._core(run_land.note_built, ident, note)
            except run_core.RunError as exc:
                self.say(ui.NOTE_FAILED % (ident, exc))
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
        self.say(ui.SUMMARY)
        review, built = [], {t["id"] for t in state["tickets"] if t["status"] == "done"}
        for tk in state["tickets"]:
            waits = [d for d in tk.get("blockedBy") or [] if d not in built] if tk["status"] == "pending" else []
            why = self.why.get(tk["id"]) or (waits and ui.WAITS_FOR + ", ".join(waits)) or ""
            done = tk["status"] == "done"
            self.say(ui.SUMMARY_ROW % (tk["id"], WORDS.get(tk["status"], tk["status"]),
                                       " " + str(tk.get("commit") or "") if done else (": " + why if why else "")))
            if done and re.search(r"(?m)^\*\*Ревью:\*\*\s*да", self._file(state, tk["id"])[2]):
                review.append(tk["id"])
        for ident, text in self.concerns:
            self.say(ui.CONCERNS % (ident, text))
        tokens = [u.tokens for u in self.spent]
        self.say((ui.SPENT_PLAN if self.billing == "subscription" else ui.SPENT)
                 % (len(self.spent), sum(t or 0 for t in tokens), sum(u.usd or 0 for u in self.spent),
                             ui.SPENT_PARTLY if None in tokens else ""))
        self._say_reviews(state, review)
        if not self.armed:                             # до сверки git проекта не трогаем
            dirty = aside.changed(self.project)
            if dirty:
                self.say(ui.DIRTY + ", ".join(path for _, path in dirty[:20]))
        self._say_next(state)

    def _say_reviews(self, state, review):
        if state.get("targetedLands"):
            self.say(ui.TARGETED % ", ".join(state["targetedLands"]))
        if review:
            self.say(ui.REVIEWS_WAIT + ", ".join(review))

    def _say_next(self, state):
        self.say(ui.NEXT_CHAT)

    def _return(self, ref):
        """`--return NN`: упавший таск возвращается только словами человека."""
        state = self._admit()
        ident = run_core.dep_id(str(ref), [t["id"] for t in state["tickets"]])
        tk = _ticket(state, ident)
        if not tk or tk["status"] != "failed":
            raise Stop(ui.NOT_FAILED % ref)
        words = self._words(ui.RETURN_ASK % ident)
        if not words:
            raise Stop(ui.RETURN_NO_WORDS)
        self._core(run_moves.move_ticket, [ident], "reset", by_user=words)
        self.say(ui.RETURNED % ident)

    def _restore(self, ref):
        ident = str(ref).zfill(2) if str(ref).isdigit() else str(ref)
        paths = aside.restore(self.project, self.home, ident)
        self.say(ui.PUT_BACK + (", ".join(paths) or ui.ALL_IN_PLACE))
