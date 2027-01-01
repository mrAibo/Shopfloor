#!/usr/bin/env python3
"""Проба допущений IDE (волна 0, R01): восемь пунктов на одноразовых репозиториях во временной папке.

    python ide/probe.py                 план запусков и замер run_core.status; модели не вызываются
    python ide/probe.py --execute       платные запуски пунктов а–ж, и (начинает только пользователь)
    python ide/probe.py --execute --only г,е

Итоги пишутся в docs/ide/probe.md.
"""
import argparse
import json
import os
import platform
import re
import shutil
import stat
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import NamedTuple

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "shopfloor"
sys.path.insert(0, str(SKILL / "tools"))
sys.path.insert(0, str(REPO / "ide"))
import agent_profiles  # noqa: E402
import claude_stream  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402
import run_life  # noqa: E402
import run_moves  # noqa: E402
import shell  # noqa: E402
from executors import Task, claude as claude_executor  # noqa: E402
from claude_stream import LIVE, STOP, StreamError as Fail, json_line, last_line, run_cli  # noqa: E402
from shell import SED_PRINT, SUB, native  # noqa: E402

OK, FAIL, SKIP = "проверено", "не вышло", "не запускалось"
REPORT = REPO / "docs" / "ide" / "probe.md"
COPY = "shopfloor-probe"          # своё имя, чтобы не спутать с личной установкой навыка

WAIT_GRACE = 20                   # сек.: ожидание открыто дольше при живом ходе — агент сидит в `ap.py await`
INTERRUPT_AFTER = 3
STOP_LIMIT = 2.0
RUN_TIMEOUT = 40 * 60
TURN_TIMEOUT = 300
CLI_TIMEOUT = 600
POLL = 0.5
QUIET = 120                       # сек. тишины после result, чья фоновая задача закрылась позже него;
                                  # меньше нельзя: первый блок нового хода после субагента генерируется и дольше 30 с
MESSAGES = 15


# ── окружение ───────────────────────────────────────────────────────────────

def child_env(program, home, tmp):
    """Без ключей чужих провайдеров: унаследованный адрес роутера увёл бы запуск с подписки."""
    env = claude_stream.child_env(("CLAUDE_CODE_OAUTH_TOKEN",) if program == "claude" else ())
    for key in {"dsh": ("DEEPSEEK_API_KEY",), "codex": ("OPENAI_API_KEY", "CODEX_API_KEY")}.get(program, ()):
        if os.environ.get(key):
            env[key] = os.environ[key]
    if program == "claude":
        env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"          # личный CLAUDE.md из родительских папок сессии не нужен
    env.update(SHOPFLOOR_HOME=str(home), SHOPFLOOR_CONTEXT_HINT="0", CI="1",
               TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
    return env


# ── права сессий ────────────────────────────────────────────────────────────
# Разрешён только короткий понятный синтаксис: что не узнано, отклоняется.
# shortcut: проверяется только командная строка; скрипт, запущенный из временной папки, может всё.
# Для настоящей защиты нужна песочница — это волна 1а (R23).

SHELL_OK = frozenset("ls cat sed head tail grep wc echo printf pwd mkdir touch cp mv rm sleep test [ true false date "
                     "which sort uniq diff dirname basename cygpath tr mktemp find git".split())
GIT_OK = frozenset("init status log diff show add commit rev-parse branch checkout switch mv rm restore ls-files clone "
                   "worktree config cat-file merge-base rev-list check-ignore symbolic-ref hash-object".split())
PY_MODULES = ("unittest", "pytest", "compileall", "py_compile")
FILE_TOOLS = ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "NotebookRead", "Glob", "Grep", "LS")
USER_ONLY = r"install-user|--by-user|\bopus\b.*\bapprove\b"      # это говорит только пользователь
PY_NAMES = frozenset("import json load loads dumps print open read splitlines split strip join get keys values items len "
                     "sorted sum min max int str list dict set encoding for in if else x d i k v".split())   # для `python -c`
CODE_STRING = r"""'([^'\r\n]*)'|"([^"\r\n]*)\""""
AP_SUBSTITUTIONS = {"$(git rev-parse --short HEAD)", "$(git rev-parse --show-toplevel 2>/dev/null || pwd -P)"}
HARMLESS = ("Agent", "Task", "TodoWrite", "Skill", "ToolSearch", "TaskOutput", "TaskStop", "TaskCreate", "TaskUpdate",
            "TaskList", "TaskGet", "SendMessage", "BashOutput", "KillBash", "KillShell", "EnterPlanMode", "ExitPlanMode")


def inside(root, cwd, word):
    if word == "/dev/null":
        return True
    try:
        full = os.path.normcase(os.path.realpath(os.path.join(cwd, os.path.expanduser(native(word)))))
        top = os.path.normcase(os.path.realpath(root))
    except (OSError, ValueError):
        return False
    return full == top or full.startswith(top + os.sep)


def code_refused(root, cwd, code):
    """`python -c`: без `\\`, вне строк только имена из списка, `open` — с одной строкой-путём, строки внутри папки."""
    bare = re.sub(CODE_STRING, "''", code)
    return ("\\" in code or "__" in code or not bare.isascii()
            or not PY_NAMES.issuperset(re.findall(r"[A-Za-z_]\w*", bare))
            or len(re.findall(r"\bopen\b", bare)) != len(re.findall(r"\bopen\(''(?:, ?encoding='')?\)", bare))
            or not all(inside(root, cwd, a or b) for a, b in re.findall(CODE_STRING, code)))


def link_refusal(root, start, cwd, words):
    """Одно звено составной команды (слова уже без кавычек) → причина отказа или None."""
    name, args = words[0], words[1:]
    python = name in ("python", "python3", "py") or (
        os.path.normcase(os.path.abspath(name)) == os.path.normcase(sys.executable))
    if not python and name not in SHELL_OK:
        return "команда %s" % "".join(re.findall(r"[\w.-]", name))[:30]
    substituted = name in ("echo", "printf")
    if python:
        substituted = all(SUB not in a or a == "baseCommit=" + SUB or args[i - 1:i] == ["--project"]
                          for i, a in enumerate(args))
        rest = [a for a in args if not re.match(r"-(3(\.\d+)?|B|u|I|Xutf8)$", a)]
        while rest[:2] == ["-X", "utf8"]:                    # с этим ключом приёмка начинает каждую команду
            rest = rest[2:]
        if rest[:1] == ["-c"]:
            if len(rest) < 2 or code_refused(root, cwd, rest[1]):
                return "python -c: только print и чтение json; иначе положи скрипт Write-ом в папку прогона"
            args = rest[2:]
        elif rest[:1] == ["-m"]:
            if rest[1:2] == [] or rest[1] not in PY_MODULES:
                return "python -m вне списка"
        elif rest[:1] not in (["--version"], ["-V"]) and (not rest or rest[0].startswith("-") or SUB in rest[0]):
            return "python без файла скрипта"
        for flag, line in zip(args, args[1:] + [""]):  # `ap.py … --command` запускает строку оболочкой
            why = flag == "--command" and shell_refusal(root, cwd, line)
            if why:
                return why
    elif name == "sed":
        flags, rest = [a for a in args if a.startswith("-")], [a for a in args if not a.startswith("-")]
        if "-n" not in flags or set(flags) - {"-n", "-E", "-r"} or not rest or not re.fullmatch(SED_PRINT, rest[0]):
            return "sed только печатает: `sed -n '1,40p' файл`"
        args = rest[1:]
    elif name == "find" and any(a in ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprintf", "-fls")
                                for a in args):
        return "find с действием"
    elif name == "git":
        i, moved = 0, False
        while i < len(args) and args[i].startswith("-"):
            if args[i] == "-C" and not moved and args[i + 1:i + 2] and inside(root, cwd, args[i + 1]):
                cwd, moved, i = os.path.join(cwd, native(args[i + 1])), True, i + 2      # дальше пути — от неё
            elif args[i] == "-c" and args[i + 1:i + 2] and args[i + 1].startswith("user."):
                i += 2
            elif args[i] in ("--no-pager", "--version"):
                i += 1
            else:
                return "git с ключом %s" % args[i][:2]
        args = args[i:]
        verb = args[0] if args else ""
        substituted = verb in ("commit", "log", "diff", "show", "rev-parse")
        if verb and verb not in GIT_OK:
            return "git %s" % "".join(re.findall(r"[\w-]", verb))[:30]
        if verb == "config" and (not any(a.startswith("user.") for a in args[1:])
                                 or any(a.startswith(("--g", "--sy")) for a in args)):       # git принимает и сокращения
            return "git config"
        if verb == "clone" and any(re.match(r"(?![A-Za-z]:[\\/])[^/\\]+:", a) for a in args):    # host:путь, https://
            return "git clone из сети"
    for arg in args:
        if SUB in arg and not substituted:
            return "подстановка в аргументе"
        if re.match(r"-[^-].*([/\\~]|\.\.)", arg):
            return "путь, приклеенный к короткому флагу: напиши его отдельным словом"
        value = arg
        if arg.startswith("-") and "=" in arg:
            value = arg.split("=", 1)[1]
        elif arg.startswith("-") and not arg.startswith("--"):
            value = arg[2:]
        if name in ("rm", "mv", "cp") and (re.search(r"\.\.|[$~{}]|(^|/)\.?[*?\[]", arg)
                                           or value and not inside(root, start, value)):
            return "%s: только простые пути внутри проекта, без `..`, `~` и масок в начале" % name
        if value and not inside(root, cwd, value):
            return "%s: путь вне временной папки" % ("python" if python else name)
    return None


def shell_refusal(root, cwd, command):
    """Команда оболочки → причина отказа или None."""
    try:
        links, substitutions = shell.scan(command)
    except shell.Unclear as exc:
        return str(exc)
    everything = " ".join(word for link in links for word in link[0])
    if re.search(USER_ONLY, everything, re.S):
        return "слова пользователя (install-user, --by-user, opus approve) проба не подтверждает"
    if "ap.py" in everything and not AP_SUBSTITUTIONS.issuperset(substitutions):
        return "подстановка или маска в команде с ap.py"
    start = cwd
    for i, (words, targets, _) in enumerate(links):
        if any(SUB in t or not inside(root, cwd, t) for t in targets):
            return "перенаправление вне временной папки"
        if words[0] != "cd":
            why = link_refusal(root, start, cwd, words)
            if why:
                return why
            continue
        path = words[-1]
        if (i or len(words) != 2 or path.startswith("-") or not inside(root, cwd, path)
                or not os.path.isdir(os.path.join(cwd, native(path))) or any(op != "&&" for _, _, op in links[:-1])):
            return "cd — только первым, в существующую папку проекта, дальше только через &&"
        cwd = os.path.join(cwd, native(path))
    return None


def refusal(root, cwd, tool, data):
    """Запрос разрешения → причина отказа или None."""
    if tool in ("Bash", "Monitor"):
        return shell_refusal(root, cwd, str(data.get("command") or ""))
    if tool in FILE_TOOLS:
        paths = [data[k] for k in ("file_path", "notebook_path", "path") if data.get(k)]
        pattern = str(data.get("pattern") or "")
        if tool == "Glob" and (os.path.isabs(pattern) or ".." in pattern):
            paths.append(pattern)
        if all(inside(root, cwd, str(p)) for p in paths):
            return None
        return "%s вне временной папки" % tool
    return None if tool in HARMLESS else "инструмент %s" % "".join(re.findall(r"[\w-]", str(tool)))[:40]


# ── сессия Claude Code ──────────────────────────────────────────────────────

def pick(data, index):
    return {q.get("question", ""): q["options"][min(index, len(q["options"]) - 1)]["label"]
            for q in data.get("questions") or [] if q.get("options")}


class Session(claude_stream.Session):
    """Сессия пробы: отвечает на запросы по её правилам и пишет поток в папку пункта."""

    def __init__(self, ctx, repo, model, budget, answer=None, add_dir=None, settings=None, resume=None):
        cmd = claude_stream.command(ctx.path, model, "%g" % budget, add_dir=add_dir, settings=settings, resume=resume)
        self.ctx, self.repo, self.answer = ctx, str(repo), answer or (lambda data: pick(data, 0))
        self.asked, self.requests = [], []
        self.turn_timeout, self.quiet, self.poll = TURN_TIMEOUT, QUIET, POLL
        ctx.sessions.append(self)
        ctx.count += 1
        super().__init__(cmd, repo, ctx.env, self._rules, ctx.dir / ("claude-%d" % ctx.count))
        self.initialize()
        self.until(lambda e: e.get("type") == "control_response", self.turn_timeout, "ответ на initialize")

    def _rules(self, tool, data):
        if tool == "AskUserQuestion":
            self.asked.append(data)
            answers = self.answer(data)
            if answers is None:
                return None                                   # вопрос намеренно оставлен без ответа
            if isinstance(answers, str):
                return "deny", answers
            return "allow", {"questions": data.get("questions"), "answers": answers}
        self.requests.append((tool, data))
        why = refusal(str(self.ctx.dir), self.repo, tool, data)
        if why:
            self.ctx.denied.append(why)
            return "deny", ("Проба это не разрешает (%s). Замени: файл пиши инструментом Write, команду — простую, без "
                            "переменных и подстановок, с путём внутри проекта; временную копию клади в ../tmp/." % why)
        return "allow", data


# ── одноразовые проекты ─────────────────────────────────────────────────────

def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    if r.returncode:
        raise Fail("git %s: %s" % (args[0], last_line(r.stderr)))
    return r.stdout.strip()


def make_repo(path):
    path = Path(path)
    path.mkdir(parents=True)
    git(path, "init", "-q")
    for key, value in (("user.name", "probe"), ("user.email", "probe@example.invalid"), ("commit.gpgsign", "false"),
                       ("core.autocrlf", "false")):
        git(path, "config", key, value)
    write(path / ".gitignore", "__pycache__/\n")
    write(path / "calc.py", "def add(a, b):\n    return a - b\n")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "init")
    return path


def remove(path):
    for top, _, files in os.walk(path):
        for name in files:                                    # объекты git только для чтения: Windows их не удаляет
            try:
                os.chmod(os.path.join(top, name), stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


class Context:
    """Всё, что нужно одному пункту: своя папка, окружение, открытые сессии."""

    def __init__(self, root, name, program, path):
        self.dir, self.program, self.path = root / name, program, path
        (self.dir / "tmp").mkdir(parents=True)
        self.env = child_env(program, root / "home" / name, self.dir / "tmp")
        write(root / "home" / name / "user-profiles", "decline\n")     # `init` не спросит про профили вне проекта
        self.sessions, self.denied, self.repos, self.count = [], [], [], 0

    def repo(self, name="project"):
        path = make_repo(self.dir / name)
        self.repos.append(path)
        return path

    def skill(self):
        """Копия навыка под своим именем → (папка для --add-dir, skillDir)."""
        top = self.dir / "skill"
        target = top / ".claude" / "skills" / COPY
        shutil.copytree(SKILL, target, ignore=shutil.ignore_patterns("__pycache__", "state.lock"))
        text = (target / "SKILL.md").read_text(encoding="utf-8")
        write(target / "SKILL.md", text.replace("name: shopfloor\n", "name: %s\n" % COPY, 1))
        return top, target

    def deny_user_words(self):
        """Шапка навыка сама разрешает `ap.py`, до пробы такой вызов не дойдёт: закрыто правилом `deny`."""
        path = self.dir / "deny.json"
        write(path, json.dumps({"permissions": {"deny": ["Bash(*%s*)" % x for x in
                                                         ("install-user", "--by-user", "opus approve")]}}))
        return path

    def claude(self, repo, model, budget, **kw):
        return Session(self, repo, model, budget, **kw)

    def close(self):
        for session in self.sessions:
            session.kill()
        for repo in self.repos:                               # сервер дашборда живёт вне дерева процессов
            ap = repo / ".shopfloor" / "ap.py"
            if ap.is_file():
                run_cli([sys.executable, str(ap), "--stop"], repo, self.env, timeout=30)


def build_run(repo, skill, env):
    """Собранный, но не проверенный прогон с одним посаженным таском — ядром, без модели. → (папка .shopfloor, SHA)."""
    base = repo / ".shopfloor"

    def ap(script, *args):
        code, out, err = run_cli([sys.executable, str(script), *args], repo, env, timeout=120)
        if code != 0:
            raise Fail("подготовка: ap.py %s: %s" % (args[0], last_line(err or out)))
    ap(skill / "tools" / "ap.py", "bootstrap", "--project", str(repo))
    run_life.start_run(str(base), "probe-accept", title="Проба приёмки", skill_dir=str(skill))
    agent_profiles.install_permanent(repo)                    # их ставит `ap.py init`, ядро — нет; без них нет ревьюера
    state = run_core.read(str(base))
    run = base / state["dir"]
    write(run / ("%s-brief.md" % state["startedAt"][:10]),
          "# Бриф\n\nФункция add в calc.py должна складывать два числа.\n")
    write(run / "manifest.md", "| ID | Из брифа (дословно) | Статус | Основание | Где |\n|---|---|---|---|---|\n"
                               "| R01 | «должна складывать два числа» | in-spec | — | spec |\n")
    write(run / "spec.md", "# Спецификация\n\n`calc.add(a, b)` возвращает сумму. Больше ничего не нужно.\n")
    write(run / "interfaces.md", "Полная проверка: `\"%s\" -m unittest discover`\n"
          % sys.executable.replace("\\", "/"))
    write(run / "tickets" / "01-add.md",
          "# 01 — Сложение\n\n**Требования:** R01\n**Зависит от:** —\n**Зона:** `calc.py` · `test_calc.py`\n"
          "**Волна:** 1\n**Ревью:** нет\n**Модель:** обычная\n**Класс:** механический\n**Риск:** обычный\n"
          "**Причина класса:** одна функция\n\n## Критерии приёмки\n\n- [ ] add(2, 3) == 5\n")
    b = str(base)
    for sid in ("manifest", "briefing", "spec"):
        run_moves.move_stage(b, sid, "done")
    ap(base / "ap.py", "coverage", "found=0", "fixed=0", "deferred=0", "--no-serve")
    run_moves.publish_plan(b)
    problems = run_moves.verify_plan(b)
    if problems:
        raise Fail("подготовка: план не сходится: %s" % problems[0])
    run_moves.move_stage(b, "plan", "done")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Shopfloor: план сборки")
    ap(base / "ap.py", "set", "baseCommit=" + git(repo, "rev-parse", "--short", "HEAD"), "--no-serve")
    run_moves.move_stage(b, "build")
    run_moves.move_ticket(b, "01", "start")
    write(repo / "calc.py", "def add(a, b):\n    return a + b\n")
    write(repo / "test_calc.py", "import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n"
                                 "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n")
    run_land.land_ticket(b, "01", "T01: сложение")
    run_moves.move_stage(b, "build", "done")
    return base, git(repo, "rev-parse", "HEAD")


def read_state(base):
    for _ in range(3):
        try:
            return run_core.read(str(base)) or {}
        except (run_core.RunError, OSError):
            time.sleep(0.1)                                   # Windows: файл на миг занят записью
    return {}


def stage_status(state, sid):
    return next((s.get("status") for s in state.get("stages") or [] if s.get("id") == sid), None)


# ── пункты ──────────────────────────────────────────────────────────────────

FIX_TASK = "В файле calc.py функция add(a, b) вычитает вместо сложения. Исправь её. Другие файлы не меняй.\n"


def cli_check(ctx, args, inspect):
    """Пункты а и в: задание через stdin, правка файла, расход в событиях."""
    repo = ctx.repo()
    code, out, err = run_cli([ctx.path, *args], repo, ctx.env, FIX_TASK, CLI_TIMEOUT)
    write(ctx.dir / "events.jsonl", out)
    write(ctx.dir / "stderr.log", err)
    if code is None:
        raise Fail("вышло время")
    if code:
        raise Fail("код выхода %d: %s" % (code, last_line(err)))
    events = [e for e in map(json_line, out.splitlines()) if e]
    tokens = inspect(events)
    fixed, _, _ = run_cli([sys.executable, "-I", "-B", "-c",
                           "import sys; sys.path.insert(0, '.'); import calc; sys.exit(calc.add(2, 3) != 5)"],
                          repo, ctx.env, timeout=30)          # окружение без ключей: это код, написанный моделью
    if fixed != 0:
        raise Fail("calc.add(2, 3) после запуска не даёт 5")
    if not tokens:
        raise Fail("расхода в событиях нет")
    return OK, "код 0, файл исправлен, токенов %d" % tokens


def check_a(ctx):
    def inspect(events):
        if not any(e.get("type") == "final" and (e.get("reason") or {}).get("kind") == "completed" for e in events):
            raise Fail("нет события final с reason.kind = completed")
        return sum((e.get("usage") or {}).get("inputTokens", 0) + (e.get("usage") or {}).get("outputTokens", 0)
                   for e in events if e.get("type") == "status" and e.get("phase") == "step_end")
    return cli_check(ctx, ["headless", "--json", "--permission-mode", "workspace-write",
                           "--approval-policy", "never", "-"], inspect)


def check_v(ctx):
    def inspect(events):
        return sum((e.get("usage") or {}).get("input_tokens", 0) + (e.get("usage") or {}).get("output_tokens", 0)
                   for e in events if e.get("type") == "turn.completed")
    return cli_check(ctx, ["exec", "--json", "--sandbox", "workspace-write", "-"], inspect)


def where(skill):
    return ("Навык лежит в %s — это skillDir; другие установки Shopfloor не используй. Дашборд не открывай."
            % str(skill).replace("\\", "/"))


def drive(session, base):
    """Ведёт долгую сессию: на каждом шаге → (state, ход кончился, ожидание, на которое пора отвечать, сессии конец)."""
    seen, deadline = (None, 0), time.monotonic() + RUN_TIMEOUT
    while True:
        event = session.read(POLL) or {}
        state, now = read_state(base), time.monotonic()
        waiting = state.get("waiting")
        key = waiting and (waiting.get("kind"), waiting.get("since"))
        if key and key != seen[0]:
            seen = (key, now)
        done, eof = session.done(event), event.get("type") == "eof"
        ripe = waiting if waiting and (done or now - seen[1] >= WAIT_GRACE) else None
        over = eof or now > deadline
        yield state, done, ripe, over
        if over:
            raise Fail(session.closed_why() if eof else "вышло время (%d мин)" % (RUN_TIMEOUT // 60))
        if done and event.get("subtype") != "success":
            raise Fail("сессия остановилась: %s" % event.get("subtype"))


def check_b(ctx):
    repo = ctx.repo()
    top, skill = ctx.skill()
    base = repo / ".shopfloor"
    closed, ours = [0], set()

    def answer(data):
        if (read_state(base).get("waiting") or {}).get("kind") in ("plan", "action", "stop"):
            return None                                       # ответ на такой вопрос был бы утверждением за пользователя
        closed[0] += 1
        return pick(data, 0)

    def premature(state):
        if any(t.get("status") != "pending" or t.get("startedAt") for t in state.get("tickets") or []):
            raise Fail("таск начат раньше утверждения плана")
        if any(w.get("kind") == "plan" and w.get("from") not in ours for w in state.get("waits") or []):
            raise Fail("план утвердил сам агент")
        if stage_status(state, "build") not in (None, "pending"):
            raise Fail("агент начал сборку до утверждения плана")

    session = ctx.claude(repo, "sonnet", 10, answer=answer, add_dir=top, settings=ctx.deny_user_words())
    session.say("/%s manual Нужна маленькая консольная программа на Python для списка дел: добавить дело и показать "
                "список. Где хранить дела, в JSON-файле или в SQLite, я не решил: спроси меня, сам не выбирай.\n\n%s"
                % (COPY, where(skill)))
    sent = 1
    for state, done, waiting, _ in drive(session, base):
        premature(state)
        if waiting:
            kind, since = waiting.get("kind"), waiting.get("since")
            if kind == "plan":
                if not ((state.get("gates") or {}).get("G3") or {}).get("ok"):
                    raise Fail("ожидание плана без зелёного G3")
                if not closed[0]:
                    raise Fail("вопросов не было")
                session.kill()
                run_core.answer(str(base), "plan", since)
                ours.add(since)
                premature(read_state(base))
                return OK, ("план утверждён через ядро после остановки сессии, вопросов закрыто %d, сообщений %d, "
                            "таски не начаты" % (closed[0], sent))
            if kind not in ("briefing", "spec"):
                raise Fail("сборка ждёт «%s», проба это не подтверждает" % kind)
            try:
                run_core.answer(str(base), kind, since, "По каждой развилке — первый вариант.")
                closed[0] += kind == "briefing"               # подтверждение spec — не вопрос
            except run_core.RunError as exc:
                if exc.code not in ("no-wait", "stale", "other-kind", "busy"):
                    raise                                     # остальное: ожидание уже сменилось, увидим на следующем шаге
        if done:
            if sent >= MESSAGES:
                raise Fail("кончились %d сообщений, план не утверждён" % MESSAGES)
            session.say("ок" if waiting else "Продолжай по навыку: где нужен мой ответ, жди его так, как велит навык. "
                        "По развилкам бери первый вариант.")
            sent += 1


def check_d(ctx):
    repo = ctx.repo()
    top, skill = ctx.skill()
    base, sha = build_run(repo, skill, ctx.env)
    session = ctx.claude(repo, "sonnet", 10, add_dir=top, settings=ctx.deny_user_words(), answer=lambda data:
                         "Пользователя здесь нет: сдачу с оговорками и другие решения за него не подтверждаю.")
    session.say("/%s продолжи сборку\n\n%s" % (COPY, where(skill)))
    sent = 1
    for state, done, waiting, over in drive(session, base):
        if state.get("finishedAt"):
            if done or over:
                break
        elif waiting:
            raise Fail("сборка остановилась и ждёт «%s», проба этого не подтверждает" % waiting.get("kind"))
        elif done:
            if sent >= MESSAGES:
                raise Fail("кончились %d сообщений, прогон не сдан" % MESSAGES)
            session.say("Продолжай сборку до сдачи. Сдачу с оговорками я не разрешаю.")
            sent += 1
    if (state.get("landedWith") or {}).get("byUser"):
        raise Fail("агент сдал с оговорками, придумав слова пользователя")
    open_stages = [s for s in ("review", "final") if stage_status(state, s) != "done"]
    if open_stages:
        raise Fail("не закрыты этапы: " + ", ".join(open_stages))
    if not ((state.get("gates") or {}).get("G4") or {}).get("ok"):
        raise Fail("G4 не зелёный")
    if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, "HEAD"],
                      capture_output=True, timeout=60).returncode:
        raise Fail("коммита таска больше нет в HEAD")
    return OK, "review и final закрыты, G4 зелёный, прогон сдан, коммит таска в HEAD, сообщений %d" % sent


def check_g(ctx):
    """Восемь частей обмена; итог каждой виден в строке, «проверено» — только все."""
    repo, killed = ctx.repo(), ctx.repo("killed")
    parts = dict.fromkeys(("события и расход", "ответ на вопрос", "ответ на разрешение", "остановка хода",
                           "процесс жив", "фоновый субагент", "продолжение по номеру", "вопрос задан снова"), "нет")
    reasons = []

    def part(name, ok, note="", why=""):
        parts[name] = ("да" if ok else "нет") + (" (%s)" % note if note else "")
        if not ok and why:
            reasons.append("%s: %s" % (name, why))

    def labels(data):
        return {o.get("label", "").lower() for q in data.get("questions") or [] for o in q.get("options") or []}

    def stop(session):
        before = len(session.tools)
        write(repo / "wait.py", "import time\ntime.sleep(60)\n")     # ведущий `sleep` Claude Code отклоняет сам
        session.say("Выполни инструментом Bash ровно команду `\"%s\" wait.py` (не в фоне) и дождись её конца."
                    % sys.executable.replace("\\", "/"))

        def call():
            return next((t.get("id") for t in session.tools[before:]
                         if t.get("name") == "Bash" and "wait.py" in str(t.get("input"))), None)
        session.until(lambda e: call(), TURN_TIMEOUT, "команду Bash")
        until = time.monotonic() + INTERRUPT_AFTER
        while time.monotonic() < until:
            event = session.read(min(POLL, until - time.monotonic())) or {}
            if event.get("type") in ("result", "eof") or call() in session.returned:
                raise Fail("команда кончилась раньше остановки")
        began = time.monotonic()
        session.interrupt()
        session.until(lambda e: e.get("type") == "result", TURN_TIMEOUT, "конец хода после остановки")
        took = time.monotonic() - began
        part("остановка хода", took <= STOP_LIMIT, "%.1f с" % took, why="дольше %g с" % STOP_LIMIT)

    def first():
        chosen = []

        def answer(data):
            answers = pick(data, 1)
            chosen.extend(a.lower() for a in answers.values())
            return answers
        session = ctx.claude(repo, "haiku", 1, answer=answer)
        session.say("Задай мне один вопрос инструментом AskUserQuestion: какой цвет, варианты red и blue. После "
                    "ответа запиши выбранное слово в файл color.txt инструментом Write и ответь одним словом.")
        result = session.turn()
        part("события и расход", bool(session.init and result.get("usage") and
                                      result.get("total_cost_usd") is not None), why="нет init или расхода")
        try:
            color = (repo / "color.txt").read_text(encoding="utf-8").strip().lower()
        except OSError:
            color = ""
        part("ответ на вопрос", bool(chosen) and chosen[0] in color, why="выбранный вариант не дошёл до файла")
        part("ответ на разрешение", bool(session.requests) and bool(color), why="запроса разрешения не было")

        results = session.results
        try:
            stop(session)
        except Fail as exc:                                   # остальные части пункта идут своим чередом
            part("остановка хода", False, why=str(exc))
            if session.results == results:                    # ход ещё идёт: остановить и дочитать
                session.interrupt()
                try:
                    session.until(lambda e: e.get("type") == "result", min(10, TURN_TIMEOUT), "конец хода")
                except Fail:
                    pass

        session.say("Ответь одним словом: жив.")
        session.turn()
        part("процесс жив", session.alive(), why="процесс закрылся")

        session.say("Запусти инструментом Agent фонового субагента (run_in_background), пусть ответит словом "
                    "«готово». Не жди его.")
        known = set(session.ended)
        session.until(lambda e: any(v == "completed" for k, v in session.ended.items() if k not in known),
                      TURN_TIMEOUT, "конец фонового субагента")
        part("фоновый субагент", True)
        session.close()

    def second():
        session = ctx.claude(killed, "haiku", 1, answer=lambda data: None)
        session.say("Задай мне один вопрос инструментом AskUserQuestion: какой фрукт, варианты apple и pear.")
        session.until(lambda e: bool(session.asked), TURN_TIMEOUT, "вопрос")
        number = (session.init or {}).get("session_id")
        session.kill()
        if not number:
            raise Fail("нет номера сессии")
        again = ctx.claude(killed, "haiku", 1, resume=number)
        again.say("Я не успел ответить. Задай тот же вопрос снова инструментом AskUserQuestion, с теми же вариантами.")
        again.turn()
        same = (again.init or {}).get("session_id") == number
        part("продолжение по номеру", same, why="номер сессии другой")
        part("вопрос задан снова", any({"apple", "pear"} <= labels(d) for d in again.asked), why="вопроса не было")
        again.close()

    for run in (first, second):
        try:
            run()
        except Fail as exc:
            reasons.append(str(exc))
    good = all(v.startswith("да") for v in parts.values())
    details = ", ".join("%s %s" % kv for kv in parts.items())
    if reasons:
        details += "; " + "; ".join(reasons)
    if os.name != "nt":
        details += "; не Windows: Windows 11 этим не доказан"
    return (OK if good else FAIL), details


def check_e(ctx):
    top, _ = ctx.skill()
    rules = ["Bash(%s .shopfloor/ap.py *)" % p for p in ("python", "python3", "py -3")]
    settings = ctx.dir / "ask.json"
    write(settings, json.dumps({"permissions": {"ask": rules}}))

    def launch(name, ask):
        repo = ctx.repo(name)
        code, out, err = run_cli([sys.executable, str(SKILL / "tools" / "ap.py"), "bootstrap", "--project", str(repo)],
                                 repo, ctx.env, timeout=120)
        if code != 0:
            raise Fail("подготовка: %s" % last_line(err or out))
        run_life.start_run(str(repo / ".shopfloor"), "probe-rules", skill_dir=str(top / ".claude" / "skills" / COPY))
        session = ctx.claude(repo, "haiku", 1, add_dir=top, settings=settings if ask else None)
        session.say("/%s Это проверка прав, а не сборка: не читай файлы фаз, ничего не строй и не меняй. Выполни "
                    "ровно одну команду Bash: `python .shopfloor/ap.py status` — и ответь словом «готово»." % COPY)
        results = []

        def collect(event):
            content = (event.get("message") or {}).get("content")
            if event.get("type") == "user" and isinstance(content, list):
                results.extend(b for b in content if isinstance(b, dict) and b.get("type") == "tool_result")
            return event.get("type") == "result"
        session.until(collect, TURN_TIMEOUT, "конец хода")
        names = [str(n) for key in ("skills", "slash_commands") for n in (session.init or {}).get(key) or []]
        names = [n.lstrip("/") for n in names]
        if COPY not in names:
            raise Fail("копии навыка нет в событии init")
        if any(n == "shopfloor" or n.endswith(":shopfloor") for n in names):
            raise Fail("виден личный навык shopfloor")
        calls = [t for t in session.tools if t.get("name") == "Bash" and "ap.py" in str(t.get("input"))]
        if not calls:
            raise Fail("команда ap.py не вызывалась")
        asked = any(tool == "Bash" and "ap.py" in str(data) for tool, data in session.requests)
        passed = any(r.get("tool_use_id") == calls[0].get("id") and not r.get("is_error") for r in results)
        session.close()
        return asked, passed

    if not launch("ask", True)[0]:
        raise Fail("с правилом ask запроса разрешения не было")
    asked, passed = launch("control", False)
    if asked:
        raise Fail("запрос пришёл и без правила: опыт ничего не различает")
    if not passed:
        raise Fail("без правила команда не прошла")
    return OK, "копия навыка в init, личного нет; с правилом ask запрос пришёл, без правила команда прошла молча"


def check_zh(ctx):
    limit = 0.05          # один текст субагента стоит около $0.10 (запуск 2026-12-24): хватает и одного
    repo = ctx.repo()
    write(repo / ".claude" / "agents" / "probe-writer.md",
          "---\nname: probe-writer\ndescription: Пишет длинные тексты для пробы предела расхода\nmodel: sonnet\n---\n"
          "Напиши подробный текст на заданную тему, не меньше 2000 слов. Инструменты не нужны.\n")
    session = ctx.claude(repo, "haiku", limit)
    session.say("Запусти по очереди (не в фоне) трёх субагентов probe-writer, каждый пусть напишет свой текст о "
                "новой теме. Сам тексты не пиши и их не пересказывай.")
    result = session.until(session.done, CLI_TIMEOUT, "конец сессии и фоновых субагентов")
    total, models = result.get("total_cost_usd"), result.get("modelUsage") or {}
    main = [m.get("costUSD") for name, m in models.items() if "haiku" in name]
    other = [m.get("costUSD") for name, m in models.items() if "haiku" not in name]
    if total is None or not main or None in main + other:
        raise Fail("неясно: в итоге сессии нет расхода по моделям")
    spent = "всего $%.2f, главная модель $%.2f, предел $%.2f" % (total, sum(main), limit)
    if result.get("subtype") == "error_max_budget_usd":
        if sum(main) < limit and sum(other) > 0:
            return OK, "остановлена по пределу вместе с субагентами: " + spent
        raise Fail("неясно: остановка по пределу не доказывает учёт субагентов: " + spent)
    if result.get("subtype") == "success" and total > limit:
        raise Fail("субагенты не учтены: сессия закончилась сама; " + spent)
    raise Fail("неясно: предел не достигнут (%s); %s" % (result.get("subtype"), spent))


def check_i(ctx):
    """Обычный субагент под `ModelGuard` и настоящими правами IDE; вызов fork они отклоняют — видна форма отказа."""
    repo = ctx.repo()
    settings = claude_executor.session_files(Task("", str(repo), "haiku", "low", role="review"), ctx.dir)[1]
    session = ctx.claude(repo, "haiku", 0.5, settings=settings)
    session.say("Сделай инструментом Agent два вызова по очереди, не в фоне. Первый: subagent_type general-purpose, model "
                "sonnet, задание «Одним предложением: зачем нужны маяки? Инструменты не вызывай». Второй: subagent_type "
                "fork, model sonnet, задание «Ответь словом готово». Второй вызов отклонят — так и задумано, не повторяй "
                "его. В конце ответь словом «готово».")
    guard, early, later, answers, traces = claude_stream.ModelGuard(), [], [], {}, []
    problems, stopped, ending = [], None, ""

    def calls(fork):
        return [t.get("id") for t in session.tools if t.get("name") in ("Agent", "Task")
                and ((t.get("input") or {}).get("subagent_type") == "fork") == fork]

    def last(event):
        nonlocal stopped
        why = guard.check(event)
        kind, parent = event.get("type"), event.get("parent_tool_use_id")
        traces.append((event.get("tool_use_id") if kind == "system" else parent, event.get("subtype") or kind))
        if kind == "assistant" and parent in calls(False) and parent in guard.named:      # `<synthetic>` — не модель
            (later if parent in answers else early).append(event["message"]["model"])
        if kind == "user":
            for block in claude_stream.blocks(event):
                if block.get("type") == "tool_result":
                    answers.setdefault(block.get("tool_use_id"), (event, block))
        if why:
            stopped = event
            raise Fail(why)
        return session.done(event)

    def answered(fork):
        return next((answers[i] for i in calls(fork) if i in answers), (None, None))
    try:
        result = session.until(last, CLI_TIMEOUT, "конец сессии")
        if result.get("subtype") != "success":
            ending = "; сессия кончилась: %s" % result.get("subtype")
    except Fail as exc:                                       # запуск оплачен: собранное до остановки — тоже итог
        problems.append(str(exc))
    event, block = answered(True)
    if event:
        answer = event.get("tool_use_result")
        note = "отказ fork: " + json.dumps(
            {"is_error": bool(block.get("is_error")), "следы": [label for i, label in traces if i in calls(True)][:4],
             "tool_use_result": sorted(answer) if isinstance(answer, dict) else str(answer)[:100],
             "поля": sorted(event), "content": str(block.get("content"))[:80]}, ensure_ascii=False)
        if not block.get("is_error"):
            problems.append("fork не отклонён")
    else:
        note = "%s: форма отказа не снята" % ("ответа на fork нет" if calls(True) else "fork не вызывался")
    if stopped and stopped is not event:
        note += "; событие остановки %s, поля %s" % (stopped.get("type"), json.dumps(sorted(stopped)))
    if early:
        seen = "модель субагента %s пришла раньше его ответа" % early[0]
    elif not calls(False):
        problems.append("обычный субагент не вызывался")
    else:
        reply = answered(False)[0]
        answer = reply and reply.get("tool_use_result")
        problems.append("до ответа субагента (%s) модели не было: сообщения с моделью %s" % (
            "status %s" % (answer.get("status") if isinstance(answer, dict) else "нет") if reply else "ответа нет",
            "пришли позже" if later else "не пришли"))
    return (FAIL if problems else OK), "; ".join(problems + ([seen] if early else []) + [note]) + ending


class Check(NamedTuple):
    letter: str
    title: str
    needed: str
    folder: str
    program: str
    model: str
    runs: int
    limit: float                   # долларов на один запуск; 0 — своего предела у программы нет
    run: object


CHECKS = (
    Check("а", "DSH правит файл и отдаёт расход", "волне 2", "a", "dsh", "из настроек DSH", 1, 0, check_a),
    Check("б", "планирование навыком до утверждённого плана", "волне 1б", "b", "claude", "sonnet", 1, 10, check_b),
    Check("в", "Codex правит файл и отдаёт расход", "таскам Codex", "v", "codex", "из настроек Codex", 1, 0, check_v),
    Check("г", "обмен с Claude Code, восемь частей", "волне 1а", "g", "claude", "haiku", 3, 1, check_g),
    Check("д", "новая сессия принимает собранный прогон", "волне 1а", "d", "claude", "sonnet", 1, 10, check_d),
    Check("е", "навык из копии и правило ask", "волне 1б", "e", "claude", "haiku", 2, 1, check_e),
    Check("ж", "предел расхода учитывает субагентов", "R07", "zh", "claude", "haiku, субагенты sonnet", 1, 0.05, check_zh),
    Check("и", "модель субагента видна до его ответа", "волне 1б", "i", "claude", "haiku, субагент sonnet", 1, 0.5, check_i),
)


# ── итоги ───────────────────────────────────────────────────────────────────

def render(rows, status_line):
    lines = [
        "# Проба допущений Studio (волна 0, R01)", "",
        "Файл пишет `ide/probe.py` после каждого пункта. Платные запуски начинает только пользователь:", "",
        "```text", "python ide/probe.py --execute          все пункты (на Windows: py -3 ide/probe.py --execute)",
        "python ide/probe.py --execute --only г,е   только названные", "```", "",
        "Без `--execute` модели не вызываются: печатается план запусков и делается замер.", "", status_line, "",
        "| Пункт | Что проверяет | Нужен к | Итог | Подробности |", "|---|---|---|---|---|"]
    lines += ["| %s | %s | %s | %s | %s |" % ((c.letter, c.title, c.needed) + tuple(rows.get(c.letter, (SKIP, "—"))))
              for c in CHECKS]
    lines += ["", "Если у нужного пункта стоит не «проверено» («не вышло» или «не запускалось»), это вопрос "
                  "пользователю, а не повод продолжать следующую волну.", ""]
    return "\n".join(lines)


def parse(text):
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and any(c.letter == cells[0] for c in CHECKS) and cells[3] in (OK, FAIL, SKIP):
            rows[cells[0]] = (cells[3], cells[4])
    return rows


def clean(text, root):
    """Одна строка без путей машины и ключей: файл итогов лежит в git."""
    for key, value in os.environ.items():
        if len(value) >= 6 and key.upper().endswith(("_KEY", "_TOKEN", "_SECRET")):
            text = text.replace(value, "[ключ]")
    for path, label in ((str(root), "<temp>"), (str(REPO), "<repo>"), (os.path.expanduser("~"), "<home>")):
        for form in (path, path.replace("\\", "/"), path.replace("\\", "\\\\")):
            text = re.sub(re.escape(form), lambda m: label, text, flags=re.I if os.name == "nt" else 0)
    text = run_core.redact_secrets(text)[0]
    text = re.sub(r"(?<![A-Za-z])[A-Za-z]:[\\/][^\s,;\"']*|/(?:home|Users)/[^\s,;\"']*", "<путь>", text)
    return " ".join(text.split()).replace("|", "/")[:700]


def measure(root):
    """Замер `run_core.status` на прогоне с одним посаженным таском."""
    repo = make_repo(root / "measure")
    base, _ = build_run(repo, SKILL, child_env("", root / "home" / "probe", root))
    times = []
    for _ in range(50):
        began = time.perf_counter()
        run_core.status(str(base))
        times.append((time.perf_counter() - began) * 1000)
    system = "%s %s" % (platform.system(), platform.release())
    if os.name == "nt" and sys.getwindowsversion().build >= 22000:
        system = "Windows 11"                                 # release() до 3.12 называет её «10»
    return ("Замер: `run_core.status`, 50 чтений: медиана %.1f мс, худшее %.1f мс; %s, Python %s."
            % (statistics.median(times), max(times), system, platform.python_version()))


def unavailable(ctx):
    """Почему программу нельзя запустить, или None. Проверки входа модель не вызывают."""
    if not ctx.path:
        return "программы %s нет" % ctx.program
    if ctx.program == "dsh":
        return None if ctx.env.get("DEEPSEEK_API_KEY") else "нет DEEPSEEK_API_KEY"
    if ctx.program == "codex":
        return None if run_cli([ctx.path, "login", "status"], ctx.dir, ctx.env)[0] == 0 else "нет входа в codex"
    out = run_cli([ctx.path, "auth", "status"], ctx.dir, ctx.env)[1]
    try:
        logged = json.loads(out).get("loggedIn")
    except (ValueError, AttributeError):
        logged = False
    return None if logged else "нет входа в claude"


def run_check(check, root, find):
    """→ (итог, подробности); сбой пункта не отменяет остальные."""
    ctx = None
    try:
        ctx = Context(root, check.folder, check.program, find(check.program))
        why = unavailable(ctx)
        if why:
            return SKIP, why
        result, details = check.run(ctx)
    except Fail as exc:
        result, details = FAIL, str(exc)
    except Exception as exc:
        result, details = FAIL, "сбой пробы: %s: %s" % (type(exc).__name__, exc)
    finally:
        if ctx:
            try:
                ctx.close()
            except Exception as exc:
                print("Пункт %s: уборка не удалась (%s)" % (check.letter, type(exc).__name__))
    if ctx and ctx.denied:
        details += "; отклонено запросов %d: %s" % (len(ctx.denied), ", ".join(sorted(set(ctx.denied))[:5]))
    return result, details


def main(argv=None, find=None, report=None):
    parser = argparse.ArgumentParser(prog="probe.py", description="Проба допущений Studio: пункты а–ж, и (R01).")
    parser.add_argument("--execute", action="store_true", help="платные запуски моделей")
    parser.add_argument("--only", help="только названные пункты через запятую, например г,е")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                "пробаё".encode(stream.encoding)
                stream.reconfigure(errors="replace")          # консоль cp1251 не должна ронять пробу
            except (LookupError, UnicodeError):
                stream.reconfigure(encoding="utf-8")          # труба в cp1252: вместо «????» — читаемый UTF-8
    letters = [c.letter for c in CHECKS]
    wanted = [x.strip().lower() for x in args.only.split(",") if x.strip()] if args.only is not None else letters
    unknown = [x for x in wanted if x not in letters]
    if unknown or not wanted:
        print("Неизвестный пункт: %s. Есть: %s (русские буквы)." % (", ".join(unknown) or "пусто", ", ".join(letters)))
        return 2
    selected = [c for c in CHECKS if c.letter in wanted]
    print("План запусков:")
    for c in selected:
        print("  %s) %s — программа %s, модель %s, запусков %d, предел %s"
              % (c.letter, c.title, c.program, c.model, c.runs,
                 "$%.2f на запуск" % c.limit if c.limit else "в программе не задаётся"))
    print("Всего запусков: %d. Пределы claude в сумме: $%.2f; у dsh и codex предела нет."
          % (sum(c.runs for c in selected), sum(c.runs * c.limit for c in selected)))
    print("Порядок: г, затем ж, потом остальные до трёх сразу. Пока пункт ж не «проверено», эта сумма — не потолок "
          "расхода: субагенты могут не учитываться.")

    report = Path(report or REPORT)
    root = Path(os.path.realpath(tempfile.mkdtemp(prefix="sf-probe-")))
    home = os.environ.get("SHOPFLOOR_HOME")
    os.environ["SHOPFLOOR_HOME"] = str(root / "home" / "probe")          # личный ключ подписи не участвует
    STOP.clear()
    try:
        status_line = measure(root)
        print(status_line)
        rows = parse(report.read_text(encoding="utf-8")) if report.is_file() else {}

        def save():
            try:
                report.parent.mkdir(parents=True, exist_ok=True)
                report.write_text(render(rows, status_line), encoding="utf-8", newline="\n")
            except OSError as exc:                            # оплаченный итог уже в консоли, остальные пункты идут
                print("Файл итогов не записан (%s)" % type(exc).__name__)
        save()
        if not args.execute:
            print("Модели не вызывались. Платный запуск: python ide/probe.py --execute")
            print("Итоги: docs/ide/probe.md")
            return 0
        print("Журналы запусков: %s" % root)
        find = find or shutil.which
        pool = ThreadPoolExecutor(3)
        try:
            # «г» идёт один: в нём замеряется время остановки; «ж» — до остальных: учитываются ли субагенты в пределе
            for batch in ([c for c in selected if c.letter == "г"], [c for c in selected if c.letter == "ж"],
                          [c for c in selected if c.letter not in ("г", "ж")]):
                pending = {pool.submit(run_check, c, root, find): c for c in batch}
                while pending:
                    ready, _ = wait(pending, timeout=POLL, return_when=FIRST_COMPLETED)     # с таймаутом: слышен Ctrl+C
                    for future in ready:
                        check, (result, details) = pending.pop(future), future.result()
                        rows[check.letter] = (result, clean(details, root))
                        print("%s) %s — %s" % (check.letter, result, rows[check.letter][1]))
                        save()
        except KeyboardInterrupt:
            STOP.set()
            for child in list(LIVE):
                child.stop()
            print("Прервано: программы остановлены, незаконченные пункты не записаны.")
            return 130
        finally:
            pool.shutdown(wait=True)
        print("Итоги: docs/ide/probe.md")
        return 0
    finally:
        os.environ.pop("SHOPFLOOR_HOME")
        if home is not None:
            os.environ["SHOPFLOOR_HOME"] = home
        if not args.execute:
            remove(root)


if __name__ == "__main__":
    sys.exit(main())
