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
import watch  # noqa: E402

FILE = "approval.json"              # в папке IDE: {прогон: отпечаток утверждённого}
SESSION = "session.json"            # в `.run`: где остановилась сессия планировщика
RECORDS = {"planner": SESSION, "review": "review.json", "acceptance": "acceptance.json"}
# роль: как названа в журнале, кто, чья сессия, что начинается заново
NAMES = {"planner": ("план", "Планировщик", "планировщика", "планирование"), "review": ("ревью", "Ревью", "ревью", "ревью"),
         "acceptance": ("приёмка", "Приёмка", "приёмки", "приёмку")}
SKILL = "shopfloor-ide"             # своё имя копии навыка: установленный у пользователя или в проекте не подменит её
PLANNERS = {"sonnet": "Claude Sonnet", "opus": "Claude Opus"}
EFFORT = "high"
LIMITS = {"runs": 10, "minutes": 90, "tokens": 10_000_000, "usd": 10.0, "hours": 24}       # предлагаются на план
APPROVE = {"spec": "Утвердить спецификацию", "plan": "Утвердить план"}
# чем фразы консоли о ключах `run.py` становятся в окне; названия кнопок — из `page/strings.ru.js`
BUTTONS = ((re.compile(r"--restore (\S+)"), r"кнопка «Вернуть на место:» \1"),
           (re.compile(r"--return (\S+)"), r"кнопка «Вернуть в очередь» у таска \1"),
           (re.compile("запусти IDE без --return"), "нажми «Начать сборку» или «Продолжить»"),
           (re.compile("укажи в --project корень"), "открой окно для корня"))
SECRET = "Похоже на секрет внутри, в коммит IDE это не войдёт: %s. Убери значение (настоящие — в .env) и закоммить сам."
AGREE = {"question": "", "options": [{"label": "ок", "description": "принять всё, что советует планировщик"}]}
DECIDE = {"question": "", "options": [{"label": "да"}, {"label": "нет"}]}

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
- План не коммить: его закоммитит IDE после утверждения. Сборку не начинай: `stage build` и таски ведёт IDE. На этом
  твоя работа кончается.
- Код проекта не меняй. Пиши в `.shopfloor/`, `docs/`, памятку проекта, CONTEXT.md, .gitignore, .env.example; временное —
  в `%(scratch)s`.
- Команды — по одной простой за раз, без `&&`, `;`, `|` и подстановок; к `ap.py` добавляй `--no-serve`: дашборд не нужен.
%(memo)s"""
GO_ON = ("Прошлый ход оборвался. Посмотри, что уже сделано в файлах прогона, и продолжай с того же места по правилам IDE; "
         "не заданные до конца вопросы задай снова. Задание того хода — ещё раз, оно могло не дойти; сделанное по нему не "
         "переделывай:\n\n")
NEXT = "Ожидание закрыто. Продолжай по навыку и правилам IDE."


class PlanError(Exception):
    pass


def _read(project):
    base = os.path.join(os.path.realpath(project), brand.FOLDER)
    state = run_core.read(base)
    if state is None:
        raise PlanError("прогона нет: утверждать нечего")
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
        raise PlanError("в плане нет ни одного таска: утверждать нечего")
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
        raise PlanError("прошлый запуск модели ещё не сверён: сначала сверка, потом утверждение")
    found = dict(_approvals(project), **{run_moves.run_id(_read(project)[1]): digest(project)})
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
        raise PlanError("в SKILL.md навыка нет строки `name: shopfloor`: копию не назвать своим именем")
    (target / "SKILL.md").write_text(text.replace("\nname: shopfloor\n", "\nname: %s\n" % SKILL, 1), encoding="utf-8")
    return str(folder), str(target)


def _runs(number):
    word = ("запуск" if number % 10 == 1 and number % 100 != 11 else
            "запуска" if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14 else "запусков")
    return "%d %s" % (number, word)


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
            if _hidden((tail + chunk).decode("utf-8", "replace").replace("\0", "")):
                return True
            tail = chunk[-4096:]
    return False


def button_words(text):
    for key, said in BUTTONS:
        text = key.sub(said, text)
    return text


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

    def _act(self, plan=None, repo=False, **action):
        if repo:
            self._make_repo()
        elif plan is not None:
            self._plan(**plan)
        else:
            super()._act(**action)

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
            raise engine.Stop("планирование не закончено: нажми «Продолжить планирование»")
        self._approve_first(state)
        super()._build()

    def _approve_first(self, state):
        if not approved(self.project):
            wait = state.get("waiting") or {}
            self._sign(wait if wait.get("kind") == "plan" else None)

    def _still_approved(self):
        if not approved(self.project):
            raise engine.Stop("бриф, план, спецификация или строки проверки изменились после утверждения. Правка не твоя — "
                              "верни файлы из git; твоя — запусти снова: покажу план для утверждения")

    def _reconsent(self):
        self._still_approved()
        super()._reconsent()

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
        self.permits = permits.Permits(self.home, self.run_id, self.clock)
        self._count_left()

    def _between(self):
        review.point(self)

    def _finale(self):
        return review.land_run(self)

    def _say_reviews(self, state, review):
        """Их ведёт окно: ждать чата нечему."""

    def _say_next(self, state):
        if not state.get("finishedAt"):
            self.say("Дальше: «Продолжить» в этом окне — ревью, приёмка и сдача тоже здесь.")

    # ── начало ──

    def _make_repo(self):
        if self._git("rev-parse", "--show-toplevel"):
            raise engine.Stop("эта папка уже в репозитории git")
        made = subprocess.run(["git", "-C", self.project, "init", "-q"], capture_output=True, timeout=60)
        if made.returncode:
            raise engine.Stop("git init не вышел: " + run_land.last_line(made.stderr.decode("utf-8", "replace")))
        self.repo_made()                                      # до слов: по ним страница перечитывает состояние
        self.say("Репозиторий создан.")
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
                self.say("Файлы ключей в коммит не войдут, впишу их в .gitignore: " + ", ".join(keys))
            if secret:
                self.say(SECRET % ", ".join(secret))
            files = sorted({*rest, *([".gitignore"] if keys and ".gitignore" not in secret else [])})
            if not files:
                return
            shown = _doc("Файлы первого коммита: %d" % len(files), "\n".join(
                f + (" — впишу сюда файлы ключей" if keys and f == ".gitignore" else "") for f in files), shown=True)
            if self.human.ask("Сохранить эти файлы первым коммитом? Без него сборка не начнётся.", ["да", "нет"],
                              [shown]) != "да":
                self.say("Файлы не закоммичены: сделай это сам до сборки.")
                return
            again = self._first_files()
            if again == found:
                break
            self.say("Пока ты читал, файлы в папке изменились: посмотри ещё раз.")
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
                raise engine.Stop("первый коммит не вышел: " + run_core.redact_secrets(
                    run_land.last_line(done.stderr.decode("utf-8", "replace")))[0])
        self.say("Первый коммит сделан.")

    def _plan(self, task="", model="sonnet"):
        self.kind = "plan"
        self.stopped = "Сессия планировщика и твои ответы сохранены: «Продолжить планирование» начнёт с того же места."
        state = run_core.read(self.base)
        self.book = current(self.project, state)
        if self.book and (approved(self.project)
                          or any(t.get("status") != "pending" for t in state.get("tickets") or [])):
            self._close_book()                                # IDE сняли сразу после утверждения, или сборку начал чат
            self.say("План уже утверждён или в работе. Дальше — «Начать сборку».")
            return
        ask = bool(self.book)
        if self.book:
            self.run_id = self.book["run"]
            self.permits = permits.Permits(self.home, self.run_id, self.clock)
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
            if (ask or broken) and not self._go_on():
                if not self.book:                             # кроме снятия, сессии делать нечего
                    return
                ask = True                                    # отмена — не согласие на платный ход
                continue
            ask = False
            if self.book["role"] != "planner":
                self._reconsent()
            self._turn(prompt)

    def _begin(self, state, task, model):
        """Проверка, разрешение, подготовка прогона (её делает IDE, не агент) и задание первого хода."""
        if state and not state.get("finishedAt"):
            raise engine.Stop("прогон уже идёт, а планировал его чат: продолжи там (/shopfloor) или начни сборку, если "
                              "план готов")
        if not task.strip() or model not in PLANNERS:
            raise engine.Stop("напиши задачу и выбери планировщика")
        bad = [(name, todo) for name, ok, todo in firstrun.check(self.project, self.executor.find) if not ok]
        if bad:
            raise engine.Stop("сначала исправь:\n" + "\n".join("  %s — %s" % row for row in bad))
        dirty = [path for _, path in aside.changed(self.project)]
        if dirty:
            self.say("Незакоммиченное в дереве:\n" + "\n".join("  " + p for p in dirty[:20]))
            if self.human.ask("План эти файлы не закоммитит, а сборка с ними не начнётся. Планировать всё равно?",
                              ["да", "нет"]) != "да":
                raise engine.Stop("остановлено: закоммить свои правки и начни снова")
        probe = self.executor.probe(self.project)
        self.say("Планировщик прочитает проект, код уйдёт: Anthropic (Claude Code %s; %s)" % (probe.version or "?", probe.auth))
        self.say("Это разрешение только на планирование: таски оно не запускает.\n" + engine.LIMITS)
        limits = self._limits(model)
        self._prepare(task)
        state = run_core.read(self.base)
        self.run_id = run_moves.run_id(state)
        room = tempfile.mkdtemp(prefix="shopfloor-ide-")     # не в папке IDE: `~/.shopfloor` агенту закрыта целиком
        memo = [n for n in ("AGENTS.md", "CLAUDE.md") if os.path.isfile(os.path.join(self.project, n))]
        prompt = "/%s manual\n\n%s\n<<<\n%s\n>>>" % (SKILL, RULES % {
            "run": "%s/%s" % (brand.FOLDER, state["dir"]), "scratch": os.path.join(room, "tmp").replace("\\", "/"),
            "skill": os.path.join(room, "skill", ".claude", "skills", SKILL).replace("\\", "/"),
            "memo": "- Памятка проекта — прочитай: %s.\n" % ", ".join(memo) if memo else ""}, task)
        self.book = {"run": self.run_id, "role": "planner", "model": model, "session": None, "room": room, "dirty": dirty}
        self._write_book(step="ready", prompt=prompt, ended=None, text="", asked=None)
        self.permits = permits.Permits(self.home, self.run_id, self.clock)
        self.permits.grant("plan", opus=model_router.is_opus_model(model), **limits)
        self._count_left()
        manifest_guard.heard(self.project, task)

    def _prepare(self, task):
        made = subprocess.run([sys.executable, os.path.join(rights.SKILL, "tools", "ap.py"), "bootstrap", "--project",
                               self.project], capture_output=True, timeout=120, cwd=self.project,
                              env=dict(os.environ, PYTHONUTF8="1"))
        if made.returncode:
            raise engine.Stop("инструменты не поставлены: " + run_land.last_line(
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
        limits = dict(LIMITS)
        while True:
            button = "%s, планирование, %s" % (PLANNERS[model], _runs(limits["runs"]))
            answer = self.human.ask(
                "Разрешить планирование? Пределы: %s, %g минут работы модели, %d токенов, $%g, срок %g ч."
                % (_runs(limits["runs"]), limits["minutes"], limits["tokens"], limits["usd"], limits["hours"]),
                [button, "изменить пределы", "нет"])
            if answer == button:
                return limits
            if answer != "изменить пределы":
                raise engine.Stop("без разрешения модель не запускается")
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
            left = _runs(self.permits.left(self.kind)["runs"])
        except permits.PermitError:
            left = "0 запусков: спрошу новое разрешение"
        _, _, whose, what = NAMES[self.book["role"]]
        idents = ", ".join(self.book["dropping"]) if self.book.get("before") is not None else ""
        answer = self.human.ask("Продолжить %s? Это новый платный запуск модели (осталось %s)."
                                % ("ту же сессию " + whose if self.book["session"] else
                                   what + " (прошлая сессия не успела открыться)", left),
                                ["продолжить", "остановить"] + (["не снимать " + idents] if idents else []))
        if idents and answer == "не снимать " + idents:
            self._undrop(idents)
            return False
        if answer != "продолжить":
            raise engine.Stop("остановлено: сессия и ответы сохранены")
        self.pressed = True
        return True

    def _undrop(self, idents):
        """Забыть о снятии, которое не начиналось: запись сессии — какой была, файлы прогона не трогаются."""
        if self.book.get("at") == "drop":
            self._close_book()
        else:
            manifest_guard.forget(self.project)
            self._write_book(**dict(self.book["before"], dropping=None, before=None))
        self.say("Снятие %s отменено: IDE ничего не меняла." % idents)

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
                              round=self.book.get("round", 0))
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
        if role != "planner":
            review.judge(self, outcome)
        elif outcome.ended == "done" and self.book.get("dropping"):
            self._write_book(dropping=manifest_guard.left(self.project))

    def _replied(self, outcome):
        if self.turning:
            self._write_book(step="replied", ended=outcome.ended, session=outcome.session or self.book["session"],
                             text=run_core.redact_secrets(outcome.text)[0])

    def _agent_surveys(self, questions):
        """Вопросы агента человеку; остановка здесь — «без ответа», как в `_agent_asks`."""
        self._write_book(asked={"questions": questions, "answers": [None] * len(questions)})
        try:
            return self._ask_rest()
        except KeyboardInterrupt:
            if self.stop and self.stop.is_set():
                return None
            raise

    def _ask_rest(self):
        """Неотвеченные вопросы из записи; каждый ответ сразу на диске."""
        asked = self.book["asked"]
        rest = [i for i, answer in enumerate(asked["answers"]) if answer is None]

        def taken(place, value):
            question = asked["questions"][rest[place]]
            manifest_guard.heard(self.project, value, question)
            asked["answers"][rest[place]] = value
            self._write_book(asked=asked)
        self.human.survey([asked["questions"][i] for i in rest], taken)
        return asked["answers"]

    def _check_rows(self):
        """Сверка манифеста после хода и первым делом после перезапуска: незаконная строка — человеку."""
        while True:
            found = manifest_guard.check(self.project)
            if not found:
                return
            shown = found[0]
            hidden = "[REDACTED:" in shown
            answer = self.human.ask("Требование изменено без твоих слов. %s%s" % (
                shown, "\nПодтвердить нельзя: в строке секрет, на экране он скрыт." if hidden else ""),
                ["вернуть как было"] + ([] if hidden else ["подтвердить своими словами"]))
            try:
                if answer == "вернуть как было":
                    manifest_guard.put_back(self.project, shown)
                elif answer:
                    manifest_guard.confirm(self.project, shown, self.human.text(
                        "Почему строка %s меняется? Напиши своими словами:" % shown.ident))
                else:
                    raise engine.Stop("пока строка требования не разобрана, IDE дальше не идёт")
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
        self.say("Ход %s оборвался%s. Запуск засчитан потраченным." % (
            NAMES[book["role"]][2], " (%s)" % (book["text"] or book["ended"])[:500] if book["step"] == "replied" else ""))
        go_on = review.GO_ON if book["role"] == "acceptance" else GO_ON
        again = go_on + book["prompt"].removeprefix(go_on)    # дошло ли задание до модели, не узнать: слова человека — в нём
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
        self.say(text or "Текст вопроса пропал вместе с оборванным ходом: можно попросить повторить его.")
        if note:
            self.say("Коротко: " + note)
        who = NAMES[self.book["role"]][1]
        question = dict({"briefing": AGREE, "action": DECIDE, "stop": DECIDE}.get(kind, {"options": []}), question=(
            "%s ждёт ответа — %s" % (who, engine.WAITS.get(kind, kind)) if wait else
            "Планировщик закончил ход и ничего не спросил. Что ему передать?" if self.book["role"] == "planner" else
            "%s: ход кончился, а работа не сдана. Что передать сессии? Ответ — новый платный запуск модели." % who))
        words = self.human.choose(question)
        self.pressed = True
        manifest_guard.heard(self.project, words, question)
        return "Ответ пользователя: %s\n\n%s" % (words, NEXT)

    def _returned(self, what, words):
        manifest_guard.heard(self.project, words)
        return ("Пользователь вернул %s с замечанием:\n%s\n\nОжидание закрыто. Исправь и снова спроси утверждение по "
                "правилам IDE." % (what, words))

    # ── спецификация и план ──

    def _run_folder(self):
        return Path(run_core.run_dir(self.base, run_core.read(self.base)["dir"]))

    def _rows_doc(self):
        """Что из требований не будет сделано: сверка смысла не понимает, решает человек."""
        rows = [r for r in manifest_guard.rows(self.base) if r["status"] in ("deferred", "dropped")]
        words = {"deferred": "отложено", "dropped": "снято"}
        return _doc("Отложенные и снятые требования: %d" % len(rows), "\n".join(
            "%s — %s: %s\n  Основание: %s" % (r["id"], words[r["status"]], r["quote"], r["why"].strip(" —-") or "не названо")
            for r in rows) or "Нет: в работе все требования.", shown=bool(rows))

    def _files(self, names):
        return [_doc(name, (self._run_folder() / name).read_text(encoding="utf-8-sig", errors="replace"))
                for name in names if (self._run_folder() / name).is_file()]

    def _spec(self):
        show = lambda: [*self._files(["spec.md", "interfaces.md"]), self._rows_doc()]
        while True:
            docs = show()
            trouble = ("файла spec.md нет или он пуст" if docs[0]["title"] != "spec.md" or not docs[0]["text"].strip() else
                       "в тексте секрет, на экране он скрыт" if any(_hidden(d["text"]) for d in docs) else "")
            if trouble:
                self.say("Утвердить нельзя: %s. Верни с замечанием." % trouble)
            answer = self.human.approve("Спецификация готова. Утвердить?", None if trouble else APPROVE["spec"], docs)
            if answer != APPROVE["spec"] or trouble:
                return self._returned("спецификацию", answer)
            if show() == docs:
                return "Пользователь утвердил спецификацию. " + NEXT
            self.say("Пока ты читал, спецификация изменилась: посмотри ещё раз.")

    def _ready(self):
        state = run_core.read(self.base)
        return bool(state.get("tickets")) and not self._troubles(state)

    def _troubles(self, state):
        """Почему план ещё нельзя утвердить, строками."""
        run = str(self._run_folder())
        found = []
        if (not ((state.get("gates") or {}).get("G3") or {}).get("ok")
                or state.get("planContractDigest") != run_core.plan_contract_digest(run)):
            found.append("`ap.py check-plan` не пройден, или план изменился после него")
        found += run_core.plan_problems(state, run)
        if not run_land.full_check_command(self.base, state):
            found.append("в interfaces.md нет строки «Полная проверка: `команда`»")
        return found + ["в файле %s похоже на секрет: в коммит он не должен попасть" % path.relative_to(run).as_posix()
                        for path in sorted(Path(run).rglob("*.md"))
                        if _hidden(path.read_text(encoding="utf-8", errors="replace"))]

    def _plan_docs(self):
        state, run = run_core.read(self.base), self._run_folder()
        names = [Path(p).relative_to(run).as_posix() for p in sorted(run_core.ticket_files(str(run), "*.md"))
                 if not _fix_file(p)]
        return [self._rows_doc(), _doc("Команды проверки", "\n".join(watch.check_lines(self.base, state)) or "нет"),
                *self._brief_docs(run), *self._files([*names, "spec.md"])]

    def _brief_docs(self, run):
        """Бриф — тоже утверждаемое. Разошёлся с последним коммитом — показан сразу: переписать его могла и сессия."""
        docs, name = [], lambda path: path.relative_to(self.project).as_posix()
        known = self._git("--literal-pathspecs", "log", "-1", "--format=%h", "--", name(run))
        for path in briefs(run):
            changed = bool(known and self._git("--literal-pathspecs", "status", "--porcelain", "--", name(path)))
            docs.append(_doc(path.name + (" — изменён с последнего коммита" if changed else ""),
                             path.read_text(encoding="utf-8-sig", errors="replace"), shown=changed))
        return docs

    def _sign(self, wait):
        """Карточка плана: утверждён → None, возвращён → задание. План из чата возвращают в чате."""
        while True:
            state, docs, seen = run_core.read(self.base), self._plan_docs(), digest(self.project)
            troubles = self._troubles(state) if self.book else (
                ["в тексте секрет, на экране он скрыт"] if any(_hidden(d["text"]) for d in docs) else [])
            question = "План готов: тасков %d. Утвердить?" % len(state.get("tickets") or [])
            if troubles:
                self.say("Утвердить план нельзя:\n" + "\n".join("  " + t for t in troubles))
                if not self.book:
                    raise engine.Stop("исправь план в чате и запусти сборку снова")
                question = "План не сходится. Что передать планировщику?"
            if self.book:
                answer = self.human.approve(question, None if troubles else APPROVE["plan"], docs)
            else:
                self.say("Нужна правка — скажи о ней в чате, где план делался.")
                answer = self.human.ask(question, [APPROVE["plan"], "не сейчас"], docs)
            if answer != APPROVE["plan"] or troubles:
                if self.book:
                    return self._returned("план", answer) + "".join("\n- " + t for t in troubles)
                raise engine.Stop("без утверждения плана сборка не начинается")
            if self._plan_docs() != docs or digest(self.project) != seen:
                self.say("Пока ты читал, план изменился: посмотри ещё раз.")
                continue
            if wait:
                self._core(run_core.answer, "plan", wait["since"])
                wait = None
            if self.book:
                self._commit_plan()
            if digest(self.project) == seen:                  # хук коммита мог поправить файлы плана
                break
            self.say("При коммите файлы плана изменились: посмотри ещё раз.")
        approve(self.project)
        if self.book:
            self._close_book()
            self.say("План утверждён и закоммичен, сессия планировщика закрыта. Дальше — «Начать сборку».")
        return None

    def _commit_plan(self):
        made = self._commit_own("Shopfloor: план сборки", brand.FOLDER)
        if made:
            self._core(self._base_commit, made)
        left = [path for _, path in aside.changed(self.project)]
        if left:
            self.say("Осталось незакоммиченным — закоммить или убери до сборки: " + ", ".join(left[:20]))

    def _commit_own(self, message, *paths):
        """Коммит `paths` и того, что сессия поменяла рядом с прогоном; незакоммиченное до неё — не её. Нечего — None.
        Файл с секретом в коммит не идёт: человеку назван его путь."""
        state = run_core.read(self.base)
        beside = [path for _, path in aside.changed(self.project) if path not in self.book["dirty"]
                  and any(path == p or path.startswith(p + "/") for p in rights.ROLE_PATHS)]
        paths, changed = [*paths, *beside], run_land.porcelain(self.base)
        if changed is None:
            raise OSError("git status не ответил: коммита нет")
        mine = {path: codes for path, (codes, _) in changed.items() if run_land.covers(paths, path)}
        secret = [path for path in mine if _secret(self.project, path)]
        if secret:
            self.say(SECRET % ", ".join(secret))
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
