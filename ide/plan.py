"""План в окне IDE: его утверждение, ход планировщика и общий ход сессии роли (`Planning`; ревью и приёмка — `review.py`).

Утверждение — запись самой IDE, а не `state.js`, поэтому ни одна команда агента (`answered`, `stage build`,
`set mode=full`) план не утверждает. План, сделанный в чате, утверждается так же.

Планировщик — сессия `claude -p`: один ход — один запуск из разрешения `plan`, следующий — `--resume` той же сессии. Где
она остановилась, помнит `<папка IDE>.run/session.json` (в саму папку IDE во время хода писать нельзя; у ревью и
приёмки — свои файлы рядом, `RECORDS`); запись
делается до карточки и до запуска, поэтому убитая IDE продолжает с того же места, ничего не оплачивая заново.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import agent_profiles  # noqa: E402
import aside  # noqa: E402
import brand  # noqa: E402
import engine  # noqa: E402
import executors  # noqa: E402
from executors.base import UNANSWERED  # noqa: E402
import firstrun  # noqa: E402
import home  # noqa: E402
import land_guard  # noqa: E402
import manifest_guard  # noqa: E402
import model_router  # noqa: E402
import permits  # noqa: E402
import review  # noqa: E402
import rights  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402
import run_life  # noqa: E402
import run_moves  # noqa: E402
import state_io  # noqa: E402
import strings_ru as ui  # noqa: E402
import watch  # noqa: E402

FILE = "approval.json"              # в папке IDE: {прогон: отпечаток утверждённого}
SESSION = "session.json"            # в `.run`: где остановилась сессия планировщика
RECORDS = {"planner": SESSION, "review": "review.json", "acceptance": "acceptance.json"}
NAMES = ui.NAMES
SKILL = "shopfloor-ide"             # своё имя копии навыка: установленный у пользователя или в проекте не подменит её
PLANNERS = {"sonnet": "Claude Sonnet", "opus": "Claude Opus"}
EFFORT = "high"
LIMITS = {"runs": 10, "minutes": 90, "tokens": 10_000_000, "usd": 10.0, "hours": 24}       # предлагаются на план
APPROVE = ui.APPROVE
# общее для планировщика и ревью: каждый ответ модели заново читает весь разговор, число ответов и есть расход
TOGETHER = """- Каждый твой ответ заново отправляет весь разговор: лишний ответ дороже лишнего чтения. Вызовы, которым не нужен
  результат друг друга (чтение, запись, правки, команды `ap.py`), отправляй вместе, одним ответом: команды и записи
  выполнятся по порядку. Отдельным ответом — то, чему нужен прежний результат, вопросы и `ap.py ask`.
- В одном вызове — одна простая команда, без `&&`, `;`, `|` и подстановок; к `ap.py` добавляй `--no-serve`."""
RULES = """Тебя запустила IDE: ты планировщик этого прогона, пользователь читает и отвечает в её окне. Правила IDE главнее
навыка.
- Подготовка сделана: `bootstrap`, `init` и режим manual. Прогон — `%(run)s`. Начинай с фазы 1; `bootstrap` и `init` не
  повторяй. Файлы навыка — в `%(skill)s`; другие установки Shopfloor не используй.
- Задача пользователя — дословно между строками «<<<» и «>>>» ниже: в бриф она идёт слово в слово.
- Вопросы задавай инструментом AskUserQuestion, до четырёх за раз, с описанием вариантов и советом. Можно и текстом:
  сначала `ap.py ask briefing --note "…"`, потом вопросы последним сообщением хода.
- После любой `ap.py ask …` сразу заканчивай ход. Ответ придёт следующим сообщением; ожидание закрывает IDE, `await` и
  `answered` не зови.
- Спецификация готова — `ap.py ask spec`. Таски готовы и `ap.py tickets`, `ap.py check-plan` зелёные — `ap.py ask plan`.
  Вернули с замечанием — исправь и спроси так же снова.
- %(redo)s
- Полного прогона тестов критерии таска не требуют: его делает IDE, а один запуск исполнителя — до 30 минут. Полная проверка
  дольше пяти минут — дай таску строку «Целевая проверка» с тестами его зоны, до десяти минут.
- План не коммить: его закоммитит IDE после утверждения. Сборку не начинай: `stage build` и таски ведёт IDE. На этом
  твоя работа кончается.
- Код проекта не меняй. Пиши в `.shopfloor/`, `docs/`, памятку проекта, CONTEXT.md, .gitignore, .env.example; временное —
  в `%(scratch)s`.
%(together)s
- Первым ответом прочитай сразу всё, что понадобится: `phases/short/1-manifest.md`, `phases/2-briefing.md`,
  `phases/2-adversarial.md`, `phases/short/3-spec.md`, `phases/short/4-plan.md`%(also)s. Полные `3-spec.md` и `4-plan.md`
  целиком не читай, из них нужны два куска: %(coverage)s — задание независимой сверки; %(ticket)s — образец таска и
  `interfaces.md`.
- Независимую сверку делает `shopfloor-reviewer` с `model` sonnet; `model_router.py` для этого не зови.
- Ответ с пометкой «Ответ агента пользователя» дала программа-посредник, а не сам пользователь: по нему требование не
  снимай, не откладывай и не цитируй его в манифесте как слова пользователя.
"""
REDO = ("Если после правки `ap.py check-plan` сбросил проверки (plan-changed), до `ap.py ask plan` повтори их: независимая "
        "сверка требований и `ap.py coverage …`, затем `ap.py stage spec done`.")
GO_ON = ("Прошлый ход оборвался. Посмотри, что уже сделано в файлах прогона, и продолжай с того же места по правилам IDE; "
         "не заданные до конца вопросы задай снова. Задание того хода — ещё раз, оно могло не дойти; сделанное по нему не "
         "переделывай:\n\n")
NEXT = "Ожидание закрыто. Продолжай по навыку и правилам IDE."
BY_AGENT = "Ответ агента пользователя: %s"             # так модель узнаёт, что ответил не сам человек
TASK_BY_AGENT = ("Задачу передал агент пользователя, а не сам пользователь: по ней требование не снимай и не откладывай — "
                 "это решает пользователь в окне.")
REPLAN = """Это не начало: план этого прогона уже написан и утверждался, задача — в брифе прогона (`*-brief.md`), заново она
не передаётся. Бриф и начатые таски не трогай. Пользователь не утвердил план и написал:
%s

Прочитай manifest.md, spec.md и таски, исправь что нужно, прогони `ap.py tickets`, `ap.py check-plan` и спроси
`ap.py ask plan`. """ + REDO


class Replan(Exception):
    """Карточку плана из окна вернули с замечанием, а сессии планировщика уже нет: дело, что шло, бросается, начинается
    новый ход планировщика."""

    def __init__(self, words, troubles):
        super().__init__(words)
        self.words, self.troubles = words, troubles        # слова пользователя и отдельно — что не сходится в плане


class PlanError(Exception):
    pass


def _read(project):
    base = os.path.join(os.path.realpath(project), brand.FOLDER)
    state = run_core.read(base)
    if state is None:
        raise PlanError(ui.NO_RUN_TO_APPROVE)
    return base, state


def _fix_file(path):
    return engine.is_fix(re.split(r"[-_.]", os.path.basename(path))[0])


def briefs(run):
    """Файлы брифа в папке прогона — задача, с которой сверяет сборку слепая приёмка."""
    return sorted(p for p in Path(run).iterdir() if p.name.casefold().endswith("-brief.md"))


def digest(project):
    """Отпечаток того, что утверждает человек: бриф, исходные таски, `spec.md`, строки проверки. F-таски ревью и записи
    о построенном в `interfaces.md` в него не входят."""
    base, state = _read(project)
    run = run_core.run_dir(base, state.get("dir"))
    tickets = {os.path.basename(p): state_io.ticket_fingerprint(Path(p).read_bytes())
               for p in run_core.ticket_files(run, "*.md") if not _fix_file(p)}
    if not tickets:
        raise PlanError(ui.EMPTY_PLAN)
    spec = Path(run, "spec.md")
    planned = [t for t in state.get("tickets") or [] if not engine.is_fix(t.get("id"))]
    parts = [sorted(tickets.items()), state_io.ticket_fingerprint(spec.read_bytes()) if spec.is_file() else None,
             watch.check_lines(base, dict(state, tickets=planned)),
             [(p.name, state_io.ticket_fingerprint(p.read_bytes())) for p in briefs(run)]]
    return hashlib.sha256(json.dumps(parts).encode("ascii")).hexdigest()


def _approvals(project):
    try:
        found = json.loads((home.folder(project) / FILE).read_text(encoding="ascii"))
    except (OSError, ValueError):
        return {}                                             # не читается — не утверждено
    return found if isinstance(found, dict) else {}


def approve(project):
    """Записать утверждение плана, какой он сейчас. Зовёт только кнопка пользователя, и только после сверки: пока есть
    снимок, запись в папку IDE сочлась бы чужой."""
    if (home.side(project) / "armed.json").exists():
        raise PlanError(ui.APPROVE_TOO_EARLY)
    found = dict(_approvals(project), **{run_moves.run_id(_read(project)[1]): digest(project)})
    watch.write_file(str(home.folder(project) / FILE), json.dumps(found).encode("ascii"))


def unapprove(project):
    """Пользователь вернул план: прежнее утверждение этого прогона больше не действует."""
    found = _approvals(project)
    if found.pop(run_moves.run_id(_read(project)[1]), None):
        watch.write_file(str(home.folder(project) / FILE), json.dumps(found).encode("ascii"))


def approved(project):
    """Утверждён ли план этого прогона, какой он сейчас. Чего не прочитать — не утверждено."""
    try:
        return _approvals(project).get(run_moves.run_id(_read(project)[1])) == digest(project)
    except (PlanError, run_core.RunError, OSError):
        return False


# ── сессия роли: запись, копия навыка ───────────────────────────────────────

def record(project, role="planner"):
    """Запись о незаконченной сессии роли: role, model, session, step (`ready` — задание `prompt` не отдано, `running` — идёт
    ход, `replied` — ход кончился: `ended`, `text`), `asked` — вопросы агента и ответы на них. Нет или не читается — None."""
    try:
        found = json.loads((home.side(project) / RECORDS[role]).read_text(encoding="ascii"))
        found["run"], found["role"], found["model"], found["session"], found["step"], found["room"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return found


def current(project, run, role="planner"):
    """`record`, если она об этом прогоне: `run` — `run_core.status()["run"]` или state."""
    found = record(project, role)
    return found if found and run and not run.get("finishedAt") and found["run"] == run_moves.run_id(run) else None


def skill_copy(folder):
    """Копия навыка этой IDE под именем `SKILL` → (папка для `--add-dir`, папка навыка). Каждый раз заново: прежнюю
    могли изменить."""
    target = Path(folder) / ".claude" / "skills" / SKILL
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(rights.SKILL, target, ignore=shutil.ignore_patterns("__pycache__", "state.lock"))
    text = (target / "SKILL.md").read_text(encoding="utf-8")
    if "\nname: shopfloor\n" not in text:
        raise PlanError(ui.NO_SKILL_NAME)
    (target / "SKILL.md").write_text(text.replace("\nname: shopfloor\n", "\nname: %s\n" % SKILL, 1), encoding="utf-8")
    return str(folder), str(target)


def part(phase, first, after=None):
    """Какие строки файла фазы прочитать: от заголовка `first` до заголовка `after` (None — до конца). Заголовка нет —
    ValueError: его переименовали в навыке."""
    lines = (Path(rights.SKILL) / "phases" / (phase + ".md")).read_text(encoding="utf-8").splitlines()

    def at(head):
        return next((n for n, line in enumerate(lines) if line.startswith(head)), None)
    start, end = at(first), at(after) if after else len(lines)
    if start is None or end is None or end <= start:
        raise ValueError("%s.md: нет раздела %s — %s" % (phase, first, after))
    return "`phases/%s.md` (Read: offset %d, limit %d)" % (phase, start + 1, end - start)


def _doc(title, text, shown=False):
    """`shown` — страница покажет текст сразу, не свёрнутым."""
    return {"title": title, "text": text.expandtabs(4).replace("\xa0", " "), "open": shown}


def drop_room(path):
    """Убрать временную папку сессии; в копии проекта бывают файлы только для чтения."""
    def again(function, name, _):
        with contextlib.suppress(OSError):
            os.chmod(name, 0o700)
            function(name)
    shutil.rmtree(path, onerror=again)


def _hidden(text):
    return run_core.mask_secrets(text) != text


# что формы ядра берут зря: имя константы, перечень слов, заглушка из .env.example, хеш из lock-файла
NOT_SECRET = {
    "DATABASE_URL": (r"password|passwd|pass|token|secret|\$\{\w+\}|<[\w .-]+>|\*+", ""),
    "API_KEY": (r"(?:sk|rk|pk)[-_](?:your|change|replace)(?:[-_][a-z]+)+", "x"),
    "SECRET": (r"[A-Z]+(?:_[A-Z]+)+(?:=\d{1,4})?|[a-z]{1,15}(?:/[a-z]{1,15})+|(?:your|change|replace)(?:[-_][a-z]+)+"
               r"|sha(?:1|256|384|512)-[A-Za-z0-9+/]+={0,2}", "x"),
}


def _real_secret(text):
    """`_hidden` без заведомо не секретных значений. Только для коммита: на карточке скрытое остаётся скрытым."""
    shapes = dict(run_core.SECRET_SHAPES)
    for kind, (harmless, mark) in NOT_SECRET.items():
        value = run_core.SECRET_VALUES.get(kind, shapes[kind])
        def drop(found):
            return mark if re.fullmatch(harmless, found[0]) else found[0]
        text = shapes[kind].sub(lambda m: value.sub(drop, m[0]), text)
    return _hidden(text)


def _secret(project, name):
    """Похоже ли, что в файле или его имени секрет. Нулевые байты убираются: так виден и текст в UTF-16."""
    path = os.path.join(project, name)
    if _hidden(name):
        return True
    if os.path.islink(path) or not os.path.isfile(path):      # в коммит идёт сама ссылка; удалённого нет
        return False
    with open(path, "rb") as f:
        tail = b""
        while chunk := f.read(1 << 22):                       # частями: в папке бывают и гигабайтные файлы
            if _real_secret((tail + chunk).decode("utf-8", "replace").replace("\0", "")):
                return True
            tail = chunk[-4096:]
    return False


BUTTONS, button_words = ui.BUTTONS, ui.plain                     # то, что окно говорит, — без ключей консоли и команд ядра


# ── ход сессии ────────────────────────────────────────────────────────

class Planning(engine.Engine):
    """Движок окна: всё, что умеет `Engine`, ещё планирование, ревью, приёмка и сдача; сборка — только по утверждённому
    плану.
    `human` — `web.Hub`: кроме договора консоли нужны `choose`, `survey`, `approve`."""

    book = None                                               # запись о сессии, пока она не закрыта
    turning = False                                           # идёт ход этой сессии, а не исполнителя таска
    landed = False                                            # прошлую сдачу только что доделали
    repo_made = staticmethod(lambda: None)                    # окно обновляет здесь первую проверку

    @property
    def refusals(self):                                       # свойство: `manifest_guard` сам импортирует этот модуль
        return engine.Engine.refusals + (PlanError, manifest_guard.GuardError)

    def say(self, text):
        super().say(button_words(str(text)))

    def _act(self, **action):
        try:
            self._do(**action)
        except Replan as asked:
            self._replan(asked.words, asked.troubles)

    def _do(self, plan=None, repo=False, **action):
        if repo:
            self._make_repo()
        elif plan is not None:
            self._plan(**plan)
        else:
            super()._act(**action)

    def _planned_here(self):
        """Делала ли план этого прогона сессия планировщика окна (в чате её нет и вернуть план некому)."""
        return any(self._rows(NAMES["planner"][0]))

    def _settle(self):
        super()._settle()
        if run_core.read(self.base):
            self._check_rows()
            self.landed = review.settle(self)

    # ── сборка: без кнопки не начинается ──

    def _build(self):
        if self.landed:
            return
        state = self._admit(unsigned=True)
        if current(self.project, state):
            raise engine.Stop(ui.PLANNING_OPEN)
        self._approve_first(state)
        super()._build()

    def _approve_first(self, state):
        if not approved(self.project):
            wait = state.get("waiting") or {}
            self._sign(wait if wait.get("kind") == "plan" else None)

    def _still_approved(self):
        if not approved(self.project):
            raise engine.Stop(ui.PLAN_CHANGED)

    def _reconsent(self):
        self._still_approved()
        super()._reconsent()

    def _agreement(self, lines):
        return (*super()._agreement(lines), digest(self.project))        # план — тоже часть того, на что согласились

    # ── ревью, приёмка, сдача ──

    _defaults = staticmethod(lambda state: review.defaults(state))

    def _own_wait(self, state):
        return review.opened(self.project, state)

    def _work_left(self, state):
        return super()._work_left(state) or review.due(self, state)

    def _allow(self, state):
        """Прерванную сессию начинаем с её карточки: согласие и разрешение — перед первым запуском. Пределы, набранные у
        кнопки, действуют и тогда."""
        if not review.opened(self.project, state):
            return super()._allow(state)
        if self.limits:
            return self._permit()
        self.permits = self._permits()
        self._count_left()

    def _between(self):
        review.point(self)

    def _finale(self):
        return review.land_run(self)

    def _say_reviews(self, state, review):
        """Их ведёт окно: ждать чата нечему."""

    def _say_next(self, state):
        if not state.get("finishedAt"):
            self.say(ui.NEXT_IN_WINDOW)

    # ── начало ──

    def _make_repo(self):
        if self._git("rev-parse", "--show-toplevel"):
            raise engine.Stop(ui.ALREADY_REPO)
        made = subprocess.run(["git", "-C", self.project, "init", "-q"], capture_output=True, timeout=60)
        if made.returncode:
            raise engine.Stop(ui.INIT_FAILED + run_land.last_line(made.stderr.decode("utf-8", "replace")))
        self.repo_made()                                      # до слов: по ним страница перечитывает состояние
        self.say(ui.REPO_MADE)
        self._first_commit()

    def _first_files(self):
        """Что лежит в папке до первого коммита → (файлы ключей, файлы с секретом, остальные)."""
        files = [path for _, path in aside.changed(self.project)]
        keys = [f for f in files if rights._key_name(f.rsplit("/", 1)[-1].casefold())]
        secret = [f for f in files if f not in keys and _secret(self.project, f)]
        out = {*keys, *secret}
        return keys, secret, [f for f in files if f not in out]

    def _first_commit(self):
        """Первый коммит — ровно тот список, который человек видел целиком."""
        found = self._first_files()
        while True:
            keys, secret, rest = found
            if keys:
                self.say(ui.KEY_FILES + ", ".join(keys))
            if secret:
                self.say(ui.SECRET % ", ".join(secret))
            files = sorted({*rest, *([".gitignore"] if keys and ".gitignore" not in secret else [])})
            if not files:
                return
            lines = [f + (ui.KEYS_GO_HERE if keys and f == ".gitignore" else "") for f in files]
            if _hidden("\n".join(lines)):          # «secret» в конце имени и длинное следующее — номера их разделяют
                lines = ["%d. %s" % numbered for numbered in enumerate(lines, 1)]
            shown = _doc(ui.FIRST_FILES % len(files), "\n".join(lines), shown=True)
            if self.human.ask(ui.FIRST_ASK, [ui.YES, ui.NO], [shown]) != ui.YES:
                self.say(ui.NOT_COMMITTED)
                return
            again = self._first_files()
            if again == found:
                break
            self.say(ui.FILES_CHANGED)
            found = again
        if keys:
            with open(os.path.join(self.project, ".gitignore"), "a+", encoding="utf-8", newline="\n") as f:
                f.seek(0)
                text = f.read()
                f.write(("\n" if text and not text.endswith("\n") else "")
                        + "".join("/%s\n" % re.sub(r"([\\\[\]*?!# ])", r"\\\1", k) for k in keys))
        for args, data in ((["add", "--pathspec-from-file=-", "--pathspec-file-nul"], b"\0".join(map(os.fsencode, files))),
                           (["commit", "-qm", "Начало проекта"], None)):
            done = subprocess.run(["git", "--literal-pathspecs", "-C", self.project, *args], input=data, capture_output=True,
                                  timeout=600)
            if done.returncode:
                raise engine.Stop(ui.FIRST_FAILED + run_core.redact_secrets(
                    run_land.last_line(done.stderr.decode("utf-8", "replace")))[0])
        self.say(ui.FIRST_DONE)

    def _plan(self, task="", model="sonnet"):
        self.kind = "plan"
        self.stopped = ui.PLAN_KEPT
        state = run_core.read(self.base)
        self.book = current(self.project, state)
        if self.book and (approved(self.project) or not self.book.get("replan")    # вернуть план можно и посреди сборки
                          and any(t.get("status") != "pending" for t in state.get("tickets") or [])):
            self._close_book()                                # IDE сняли сразу после утверждения, или сборку начал чат
            self.say(ui.PLAN_DONE)
            return
        ask = bool(self.book)
        if self.book:
            self.run_id = self.book["run"]
            self.permits = self._permits()
            self._count_left()
        else:
            self._begin(state, task, model)
        self._dialog(ask)

    def _dialog(self, ask):
        """Ходы открытой сессии, пока её работа не кончена; `ask` — первый платный запуск только по кнопке."""
        while True:
            broken = self.book["step"] == "running" or self.book.get("ended") not in (None, "done")
            prompt = self._prompt()
            if prompt is None:
                return
            self._write_book(step="ready", prompt=prompt, ended=None)
            chosen = self.chose_rest and self.book.get("before") is None     # отмену снятия предлагает только карточка
            if (ask or broken) and not self.resumed and not chosen and not self._go_on():
                if not self.book:                             # кроме снятия, сессии делать нечего
                    return
                ask = True                                    # отмена — не согласие на платный ход
                continue
            ask = self.resumed = False
            if self.book.get("dropping") and self.book["role"] != "planner":
                engine.Engine._reconsent(self)        # план меняется по словам пользователя: новый покажет `review._dropped`
            elif self.book["role"] != "planner":
                self._reconsent()
            self._turn(prompt)

    def _begin(self, state, task, model):
        """Проверка, разрешение, подготовка прогона (её делает IDE, не агент) и задание первого хода."""
        if state and not state.get("finishedAt"):
            raise engine.Stop(ui.CHAT_RUN)
        if not task.strip() or model not in PLANNERS:
            raise engine.Stop(ui.NO_TASK)
        bad = [(name, todo) for name, ok, todo in firstrun.check(self.project, self.executor.find) if not ok]
        if bad:
            raise engine.Stop(ui.FIX_FIRST + "\n".join("  %s — %s" % row for row in bad))
        dirty = [path for _, path in aside.changed(self.project)]
        if dirty:
            self.say(ui.DIRTY_TREE + "\n".join("  " + p for p in dirty[:20]))
            if self.human.ask(ui.PLAN_DIRTY_ASK, [ui.YES, ui.NO]) != ui.YES:
                raise engine.Stop(ui.COMMIT_FIRST)
        limits = self._ask_plan(model)
        by_agent = getattr(task, "by_agent", False)            # задачу передал агент (`agent_door`), а не сам человек
        self._prepare(task)
        state = run_core.read(self.base)
        self.run_id = run_moves.run_id(state)
        if by_agent:                                           # до записи сессии: обрыв между ними пометку не потеряет
            manifest_guard.handed_by_agent(self.project)
        else:
            manifest_guard.heard(self.project, task)
        self._open_planner(state, model, dirty, limits,
                           lambda rules: "%s\n<<<\n%s\n>>>%s" % (rules, task, "\n\n" + TASK_BY_AGENT if by_agent else ""))

    def _ask_plan(self, model):
        """Что увидит сессия планировщика и на каких пределах — до кнопки → пределы, на которые человек нажал."""
        probe = self.executor.probe(self.project)
        self.billing = probe.billing
        self.say(ui.PLANNER_READS % (probe.version or "?", probe.auth))
        self.say(ui.ONLY_PLANNING + ui.LIMITS)
        if not self._money():
            self.say(ui.BY_PLAN)
        return self._limits(model)

    def _open_planner(self, state, model, dirty, limits, prompt, **more):
        """Запись новой сессии планировщика и разрешение на неё. `prompt(rules)` — задание первого хода."""
        room = tempfile.mkdtemp(prefix="shopfloor-ide-")     # не в папке IDE: `~/.shopfloor` агенту закрыта целиком
        memo = [n for n in ("AGENTS.md", "CLAUDE.md") if os.path.isfile(os.path.join(self.project, n))]
        rules = RULES % {
            "run": "%s/%s" % (brand.FOLDER, state["dir"]), "scratch": os.path.join(room, "tmp").replace("\\", "/"),
            "skill": os.path.join(room, "skill", ".claude", "skills", SKILL).replace("\\", "/"),
            "redo": REDO,
            "together": TOGETHER, "also": ", памятку проекта (%s)" % ", ".join(memo) if memo else "",
            "coverage": part("3-spec", "## Gate G2", "## Showing it"),
            "ticket": part("4-plan", "## The ticket file", "## Gate G3")}
        self.book = dict({"run": self.run_id, "role": "planner", "model": model, "session": None, "room": room,
                          "dirty": dirty}, **more)
        self._write_book(step="ready", prompt="/%s manual\n\n%s" % (SKILL, prompt(rules)), ended=None, text="", asked=None)
        self.permits = self._permits()
        self.permits.grant("plan", opus=model_router.is_opus_model(model), **limits)
        self._count_left()

    def _replan(self, words, troubles):
        """Новый ход планировщика по замечанию к плану — той же моделью, по кнопке и разрешению."""
        self.kind, self.stopped = "plan", ui.PLAN_KEPT
        model = next((r["model"] for r in reversed(self._rows(NAMES["planner"][0])) if r["event"] == "start"), "sonnet")
        limits = self._ask_plan(model)
        unapprove(self.project)
        self._open_planner(run_core.read(self.base), model, [path for _, path in aside.changed(self.project)], limits,
                           lambda rules: rules + "\n" + REPLAN % (words + troubles), replan=True)
        manifest_guard.heard(self.project, words)
        self._dialog(False)

    def _prepare(self, task):
        made = subprocess.run([sys.executable, os.path.join(rights.SKILL, "tools", "ap.py"), "bootstrap", "--project",
                               self.project], capture_output=True, timeout=120, cwd=self.project,
                              env=dict(os.environ, PYTHONUTF8="1"))
        if made.returncode:
            raise engine.Stop(ui.TOOLS_FAILED + run_land.last_line(
                (made.stderr or made.stdout).decode("utf-8", "replace")))
        slug = "-".join(re.findall("[a-z0-9]+", os.path.basename(self.project).lower())) or "project"
        day, name, number = run_core.now()[:10], slug, 1
        while any(os.path.lexists(os.path.join(self.base, "%s-%s%s" % (day, name, end))) for end in ("", "--wip")):
            number += 1
            name = "%s-%d" % (slug, number)
        title = " ".join(run_core.redact_secrets(task)[0].split())
        self._core(run_life.start_run, name, mode="manual", skill_dir=rights.SKILL,
                   title=title if len(title) <= 60 else title[:59].rstrip() + "…")
        agent_profiles.install_permanent(self.project)       # как `ap.py init`: без них чат не продолжит прогон

    def _limits(self, model):
        """Пределы, на которые человек нажал кнопку; на ней — модель, область и число запусков."""
        limits = {key: LIMITS[key] for key, *_ in self._fields()}
        while True:
            button = ui.PERMIT_BUTTON % (PLANNERS[model], ui.runs(limits["runs"]))
            answer = self.human.ask(
                (ui.PERMIT_ASK if self._money() else ui.PERMIT_ASK_PLAN)
                % (ui.runs(limits["runs"]), *(limits[key] for key in ("minutes", "tokens", "usd", "hours") if key in limits)),
                [button, ui.CHANGE_LIMITS, ui.NO])
            if answer == button:
                return limits
            if answer != ui.CHANGE_LIMITS:
                raise engine.Stop(ui.NO_PERMIT)
            limits = self._numbers(limits)

    def _grant(self):
        if self.kind != "plan":
            return super()._grant()
        model = self.book["model"]
        self.permits.grant("plan", opus=model_router.is_opus_model(model), **self._limits(model))
        self._count_left()

    # ── один ход ──

    def _write_book(self, **fields):
        self.book.update(fields)
        watch.write_file(str(self.side / RECORDS[self.book["role"]]), json.dumps(self.book).encode("ascii"))

    def _close_book(self):
        if self.book.get("dropping"):
            manifest_guard.forget(self.project)
        drop_room(self.book["room"])
        (self.side / RECORDS[self.book["role"]]).unlink(missing_ok=True)
        self.book = None

    def _go_on(self):
        """Спросить о платном ходе; False — вместо него человек отменил снятие требования. Отмена есть, пока ход снятия не
        начинался (`before`): потом сессия могла изменить бриф, план и манифест, а отката у IDE нет."""
        try:
            left = ui.runs(self.permits.left(self.kind)["runs"])
        except permits.PermitError:
            left = ui.NO_LAUNCHES
        _, _, whose, what = NAMES[self.book["role"]]
        idents = ", ".join(self.book["dropping"]) if self.book.get("before") is not None else ""
        answer = self.human.ask(ui.GO_ON_ASK % (ui.SAME_SESSION + whose if self.book["session"] else what + ui.NEW_SESSION, left),
                                [ui.GO, ui.STOP] + ([ui.UNDROP + idents] if idents else []))
        if idents and answer == ui.UNDROP + idents:
            self._undrop(idents)
            return False
        if answer != ui.GO:
            raise engine.Stop(ui.STOPPED_KEPT)
        self.pressed = True
        return True

    def _undrop(self, idents):
        """Забыть о снятии, которое не начиналось: запись сессии — какой была, файлы прогона не трогаются."""
        if self.book.get("at") == "drop":
            self._close_book()
        else:
            manifest_guard.forget(self.project)
            self._write_book(**dict(self.book["before"], dropping=None, before=None))
        self.say(ui.UNDROPPED % idents)

    def _turn(self, prompt):
        launch = self._take()                                 # кончились запуски — новое разрешение; задание уже записано
        self._halted()
        self._mine()
        if run_core.read(self.base).get("waiting"):           # человек ответил, и его ответ уже в записанном задании
            self._core(self._close_wait)
        role, room = self.book["role"], Path(self.book["room"])
        room.mkdir(mode=0o700, parents=True, exist_ok=True)
        (room / "tmp").mkdir(exist_ok=True)
        folder = None if role == "acceptance" else skill_copy(room / "skill")[0]      # в навыке приёмке читать нечего
        full = role in ("review", "acceptance") and run_land.full_check_command(self.base, run_core.read(self.base))
        task = executors.Task(prompt, self.book.get("root") or self.project, self.book["model"], EFFORT, role=role,
                              checks=(full,) if full else (), opus=launch.opus, session=self.book["session"],
                              approved=self.approved, add_dir=folder, scratch=str(room / "tmp"),
                              round=self.book.get("round", 0), auto=role != "planner" and bool(self.auto),
                              granted=role == "acceptance" and self.auto is not None,
                              python=review.venv_python(self.book["root"]) if role == "acceptance" else "")
        manifest_guard.begin(self.project)
        before = self.book.get("before")
        self._write_book(step="running", asked=None, before=None)
        self.turning = True
        try:
            outcome, _ = self._session(NAMES[role][0], task, launch, survey=self._agent_surveys,
                                       opened=lambda ident: self._write_book(session=ident))
        except (executors.ExecutorError, permits.PermitError):
            if self.book["step"] == "running":                # "replied": ход отработал, отказало закрытие разрешения
                self._write_book(step="ready", before=before)     # модель не запускалась
            raise
        finally:
            self.turning = False
        if outcome.ended == "stopped":
            raise KeyboardInterrupt
        self._check_rows()
        if outcome.ended in ("rate", "overage"):              # сессия цела: следующий ход — по кнопке этой карточки
            self._limit_stop(outcome.ended)
            self.resumed = True
        elif role != "planner":
            review.judge(self, outcome)
        elif outcome.ended == "done" and self.book.get("dropping"):
            self._write_book(dropping=manifest_guard.left(self.project))

    def _replied(self, outcome):
        if self.turning:
            self._write_book(step="replied", ended=outcome.ended, session=outcome.session or self.book["session"],
                             text=run_core.redact_secrets(outcome.text)[0], withdrawn=self.withdrawn)

    def _agent_surveys(self, questions):
        """Вопросы агента человеку; остановка здесь — «без ответа», как в `_agent_asks`."""
        self._write_book(asked={"questions": questions, "answers": [None] * len(questions)})
        try:
            return self._ask_rest()
        except KeyboardInterrupt:
            if self.stop and self.stop.is_set():
                return None
            raise

    def _ordinary(self):
        """Вопрос модели этой сессии обычный (на него может ответить агент): сессия планировщика или ревью."""
        return self.book["role"] in ("planner", "review")

    def _ask_rest(self):
        """Неотвеченные вопросы из записи; каждый ответ сразу на диске. Ответ агента уходит модели с пометкой и словами
        пользователя не считается."""
        asked = self.book["asked"]
        rest = [i for i, answer in enumerate(asked["answers"]) if answer is None]

        def taken(place, value):
            question = asked["questions"][rest[place]]
            manifest_guard.heard(self.project, value, question)
            asked["answers"][rest[place]] = BY_AGENT % value if getattr(value, "by_agent", False) else value
            self._write_book(asked=asked)
        self.human.survey([asked["questions"][i] for i in rest], taken, ordinary=self._ordinary())
        return asked["answers"]

    def _check_rows(self):
        """Сверка манифеста после хода и первым делом после перезапуска: незаконная строка — человеку."""
        while True:
            found = manifest_guard.check(self.project)
            if not found:
                return
            shown = found[0]
            hidden = "[REDACTED:" in shown
            answer = self.human.ask(ui.ROW_CHANGED % (shown, ui.CANNOT_CONFIRM if hidden else ""),
                                    [ui.PUT_ROW_BACK] + ([] if hidden else [ui.CONFIRM_ROW]))
            try:
                if answer == ui.PUT_ROW_BACK:
                    manifest_guard.put_back(self.project, shown)
                elif answer:
                    words = self.human.text(ui.WHY_ROW % shown.ident)
                    signed = approved(self.project)
                    manifest_guard.confirm(self.project, shown, words)
                    if signed:                              # бриф дописала сама IDE: утверждение то же
                        approve(self.project)
                        if not self.book or self.book["role"] != "planner":
                            review.recheck(self)            # требования другие: ядро сверяет план и приёмку заново
                else:
                    raise engine.Stop(ui.ROW_LEFT)
            except manifest_guard.GuardError as exc:
                self.say(exc)

    # ── что дальше: карточка или задание следующего хода ──

    def _prompt(self):
        """Задание следующего хода; None — ходов больше не нужно."""
        book = self.book
        if book["step"] == "ready":
            return book["prompt"]
        wait = (run_core.read(self.base) or {}).get("waiting")
        if book["step"] == "replied" and book["ended"] == "done":
            return self._card(wait, book["text"])
        self.say(ui.TURN_CUT % (
            NAMES[book["role"]][2], " (%s)" % (book["text"] or book["ended"])[:500] if book["step"] == "replied" else ""))
        go_on = review.GO_ON if book["role"] == "acceptance" else GO_ON
        again = go_on + book["prompt"].removeprefix(go_on)    # дошло ли задание до модели, не узнать: слова человека — в нём
        if book.get("withdrawn") and book["session"] and UNANSWERED not in again:
            again += "\n\n" + UNANSWERED
        asked = book.get("asked")
        if asked and (None in asked["answers"] or not wait or wait.get("kind") == "briefing"):
            self._ask_rest()
            return again + "\n\nОтветы пользователя на твои вопросы:\n" + "\n".join(
                "- %s\n  %s" % (q.get("question", ""), a) for q, a in zip(asked["questions"], asked["answers"]))
        if not wait:
            return again if book["session"] else book["prompt"]
        words = self._card(wait, "")
        return words and again + "\n\n" + words

    def _card(self, wait, text):
        """Карточка того, чем кончился ход, → задание следующего; None — план утверждён или работа ревью сдана."""
        if self.book["role"] != "planner":
            return review.card(self, wait, text)
        if wait and wait.get("kind") == "spec":
            return self._spec()
        if wait and wait.get("kind") == "plan" or not wait and self._ready():
            return self._sign(wait)
        return self._talk(wait, text)

    @staticmethod
    def _close_wait(base):
        with run_core.change(base):
            """Любая запись ядра закрывает ожидание сама."""

    def _talk(self, wait, text):
        """Вопрос словами — к брифингу, действию, остановке или ход, который кончился ничем."""
        kind, note = (wait or {}).get("kind"), (wait or {}).get("note")
        self.say(text or ui.LOST_QUESTION)
        if note:
            self.say(ui.SHORT + note)
        who = NAMES[self.book["role"]][1]
        decide = {"options": [{"label": ui.YES}, {"label": ui.NO}]}
        agree = {"options": [ui.OK_OPTION]}
        question = dict({"briefing": agree, "action": decide, "stop": decide}.get(kind, {"options": []}), question=(
            ui.WAITS_ANSWER % (who, engine.WAITS.get(kind, kind)) if wait else
            ui.PLANNER_SILENT if self.book["role"] == "planner" else ui.NOT_HANDED % who))
        words = self.human.choose(question, ordinary=kind == "briefing" and self._ordinary())
        by_agent = getattr(words, "by_agent", False)
        if not by_agent:
            self.pressed = True                               # платный ход разрешает только человек
        manifest_guard.heard(self.project, words, question)
        return "%s\n\n%s" % (BY_AGENT % words if by_agent else "Ответ пользователя: %s" % words, NEXT)

    def _returned(self, what, words):
        manifest_guard.heard(self.project, words)
        return ("Пользователь вернул %s с замечанием:\n%s\n\nОжидание закрыто. Исправь и снова спроси утверждение по "
                "правилам IDE.%s" % (what, words, "\n" + REDO if what == "план" else ""))

    def _words(self, question):
        words = super()._words(question)
        if words:                                             # набранное посреди сборки — тоже слова пользователя
            manifest_guard.heard(self.project, words)
        return words

    # ── спецификация и план ──

    def _run_folder(self):
        return Path(run_core.run_dir(self.base, run_core.read(self.base)["dir"]))

    def _rows_doc(self):
        """Что из требований не будет сделано: сверка смысла не понимает, решает человек."""
        rows = [r for r in manifest_guard.rows(self.base) if r["status"] in ("deferred", "dropped")]
        return _doc(ui.ROWS_TITLE % len(rows), "\n".join(
            ui.ROW_LINE % (r["id"], ui.ROW_STATUSES[r["status"]], r["quote"], r["why"].strip(" —-") or ui.NOT_NAMED)
            for r in rows) or ui.ALL_ROWS, shown=bool(rows))

    def _files(self, names):
        return [_doc(name, (self._run_folder() / name).read_text(encoding="utf-8-sig", errors="replace"))
                for name in names if (self._run_folder() / name).is_file()]

    def _spec(self):
        show = lambda: [*self._files(["spec.md", "interfaces.md"]), self._rows_doc()]
        while True:
            docs = show()
            trouble = (ui.NO_SPEC if docs[0]["title"] != "spec.md" or not docs[0]["text"].strip() else
                       ui.HIDDEN_SECRET if any(_hidden(d["text"]) for d in docs) else "")
            if trouble:
                self.say(ui.CANNOT_APPROVE_SPEC % trouble)
            answer = self.human.approve(ui.SPEC_ASK, None if trouble else APPROVE["spec"], docs)
            if answer != APPROVE["spec"] or trouble:
                return self._returned("спецификацию", answer)
            if show() == docs:
                return "Пользователь утвердил спецификацию. " + NEXT
            self.say(ui.SPEC_CHANGED)

    def _ready(self):
        state = run_core.read(self.base)
        return bool(state.get("tickets")) and not self._troubles(state)

    def _troubles(self, state):
        """Почему план ещё нельзя утвердить, строками."""
        run = str(self._run_folder())
        found = []
        if (not ((state.get("gates") or {}).get("G3") or {}).get("ok")
                or state.get("planContractDigest") != run_core.plan_contract_digest(run)):
            found.append(ui.NOT_CHECKED)
        red = [g for g in ("G1", "G2") if not ((state.get("gates") or {}).get(g) or {}).get("ok")]
        if red:                                               # с такими ядро сборку не сдаст
            found.append(ui.GATES_RED % ", ".join(red))
        found += run_core.plan_problems(state, run)
        if not any(p.read_text(encoding="utf-8-sig", errors="replace").strip() for p in briefs(run)):
            found.append(ui.NO_PLAN_BRIEF)
        if not run_land.full_check_command(self.base, state):
            found.append(ui.NO_FULL_CHECK)
        return found + [ui.SECRET_FILE % path.relative_to(run).as_posix()
                        for path in sorted(Path(run).rglob("*.md"))
                        if _hidden(path.read_text(encoding="utf-8", errors="replace"))]

    def _plan_docs(self):
        state, run = run_core.read(self.base), self._run_folder()
        names = [Path(p).relative_to(run).as_posix() for p in sorted(run_core.ticket_files(str(run), "*.md"))
                 if not _fix_file(p)]
        return [self._rows_doc(), _doc(ui.CHECK_COMMANDS, "\n".join(watch.check_lines(self.base, state)) or ui.NO),
                *self._brief_docs(run), *self._files([*names, "spec.md"])]

    def _brief_docs(self, run):
        """Бриф — тоже утверждаемое. Разошёлся с последним коммитом — показан сразу: переписать его могла и сессия."""
        docs, name = [], lambda path: path.relative_to(self.project).as_posix()
        known = self._git("--literal-pathspecs", "log", "-1", "--format=%h", "--", name(run))
        for path in briefs(run):
            changed = bool(known and self._git("--literal-pathspecs", "status", "--porcelain", "--", name(path)))
            docs.append(_doc(path.name + (ui.BRIEF_CHANGED if changed else ""),
                             path.read_text(encoding="utf-8-sig", errors="replace"), shown=changed))
        return docs

    def _sign(self, wait):
        """Карточка плана: утверждён → None, возвращён → задание открытой сессии планировщика или `Replan`, если её уже
        нет. План из чата возвращают в чате."""
        while True:
            planning = bool(self.book) and self.book["role"] == "planner"
            window = planning or self._planned_here()
            state, docs, seen = run_core.read(self.base), self._plan_docs(), digest(self.project)
            troubles = self._troubles(state) if window else (
                [ui.HIDDEN_SECRET] if any(_hidden(d["text"]) for d in docs) else [])
            question = ui.PLAN_ASK % len(state.get("tickets") or [])
            if troubles:
                self.say(ui.CANNOT_APPROVE_PLAN + "\n".join("  " + t for t in troubles))
                if not window:
                    raise engine.Stop(ui.FIX_IN_CHAT)
                question = ui.PLAN_WRONG
            if window:
                answer = self.human.approve(question, None if troubles else APPROVE["plan"], docs)
            else:
                self.say(ui.REMARK_IN_CHAT)
                answer = self.human.ask(question, [APPROVE["plan"], ui.NOT_NOW], docs)
            if answer != APPROVE["plan"] or troubles:
                if not window:
                    raise engine.Stop(ui.NEEDS_APPROVAL)
                listed = "".join("\n- " + t for t in troubles)
                if planning:
                    return self._returned("план", answer) + listed
                raise Replan(answer, listed)
            if self._plan_docs() != docs or digest(self.project) != seen:
                self.say(ui.PLAN_MOVED)
                continue
            if wait:
                self._core(run_core.answer, "plan", wait["since"])
                wait = None
            if planning:
                self._commit_plan()
            if digest(self.project) == seen:                  # хук коммита мог поправить файлы плана
                break
            self.say(ui.COMMIT_MOVED)
        approve(self.project)
        if planning:
            self._close_book()
            self.say(ui.PLAN_COMMITTED)
        return None

    def _commit_plan(self):
        made = self._commit_own("Shopfloor: план сборки", brand.FOLDER)
        tickets = run_core.read(self.base).get("tickets") or []
        if made and all(t.get("status") == "pending" for t in tickets):     # начатые остаются в диффе сборки
            self._core(self._base_commit, made)
        left = [path for _, path in aside.changed(self.project)]
        if left:
            self.say(ui.LEFT_DIRTY + ", ".join(left[:20]))

    def _commit_own(self, message, *paths):
        """Коммит `paths` и того, что сессия поменяла рядом с прогоном; незакоммиченное до неё — не её. Нечего — None.
        Файл с секретом в коммит не идёт: человеку назван его путь."""
        state = run_core.read(self.base)
        beside = [path for _, path in aside.changed(self.project) if path not in self.book["dirty"]
                  and any(path == p or path.startswith(p + "/") for p in rights.ROLE_PATHS)]
        paths, changed = [*paths, *beside], run_land.porcelain(self.base)
        if changed is None:
            raise OSError(ui.NO_GIT_STATUS)
        mine = {path: codes for path, (codes, _) in changed.items() if run_land.covers(paths, path)}
        secret = [path for path in mine if _secret(self.project, path)]
        if secret:
            self.say(ui.SECRET % ", ".join(secret))
            # папка целиком взяла бы и его. shortcut: файлы — по одному в командной строке git, на сотнях путей Windows
            # упрётся в её длину; тогда звать `run_land.commit_paths` частями
            paths = [path for path, codes in mine.items() if path not in secret and codes != "D "]
        if not paths:
            return None
        env, _ = land_guard.check_env(self.base, state)
        return run_land.commit_paths(self.base, paths, message,
                                     ["Shopfloor-Run: " + run_land.run_key(state["dir"])], env=env)

    @staticmethod
    def _base_commit(base, sha):
        with run_core.change(base) as state:
            state["baseCommit"] = sha
