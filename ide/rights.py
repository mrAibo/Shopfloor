"""Права агента IDE, все правила здесь (spec §4): `decide(scene, tool, data)` → можно, спросить или нельзя.

Решает по тексту запроса и файлам на диске. Чего не узнал — «спросить», явное запретное — «нельзя». Это защита от
ошибки, а не от умысла: код тестов может всё, последний рубеж — сверка §3.
"""
import contextlib
import fnmatch
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "skills" / "shopfloor" / "tools"
SKILL = os.path.realpath(TOOLS.parent)              # навык самой IDE: читать его можно, он вне проекта
for _folder in (str(HERE), str(TOOLS)):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import run_core  # noqa: E402
import shell  # noqa: E402
from land_guard import CODE_SUFFIXES, HOOK_NAMES  # noqa: E402
from model_router import is_allowed_subagent_model, is_opus_model  # noqa: E402

ROLES = ("planner", "review", "executor", "acceptance")    # acceptance — слепая приёмка: корень — копия проекта


class Scene(NamedTuple):
    root: str
    cwd: str
    role: str
    checks: tuple = ()          # согласованные человеком команды проверки
    words: tuple = ()           # что решил человек, дословно
    opus: bool = False          # пользователь подтвердил Opus
    answers: tuple = ()         # на какие ожидания он ответил: пары (вид, since)
    readable: tuple = ()        # папки вне проекта, которые можно читать (копия навыка)
    scratch: str = ""           # своя временная папка сессии вне проекта: читать и писать
    round: int = 0              # сколько кругов приёмки IDE уже отдала этому ревью
    auto: bool = False          # человек выбрал «Авто»: код проекта запускается без вопроса
    granted: bool = False       # человек согласился: приёмка ставит зависимости и запускает свою копию без вопроса


class Decision(NamedTuple):
    verdict: str                # allow | ask | deny
    reason: str


class Rules(NamedTuple):
    allow: tuple                # разрешающие правила проекта
    hooks_off: bool             # disableAllHooks: наш хук не сработает


class _Ctx(NamedTuple):
    scene: Scene
    root: str
    cwd: str
    wait: tuple = None          # открытое ожидание: (вид, since)
    waiting: bool = False       # на него пользователь ещё не ответил


# ── файлы ключей: одно место (spec §4.12) ───────────────────────────────────

KEY_NAMES = ("id_rsa", "id_ed25519")                     # ещё `.env`, `.env.*` и KEY_SUFFIXES
KEY_SUFFIXES = (".pem", ".key")                          # `gate.key` сюда же
ENV_EXAMPLE = ".env.example"
DEPS = ("node_modules", ".venv", "venv")                 # сертификаты пакетов — не ключи: там ищем только `.env`
RG_PLAIN = frozenset("c cpp csharp css go html java js json kotlin md php py ruby rust sql swift toml ts txt xml "
                     "yaml".split())                     # типы rg, в которых файлов ключей нет
WALK_LIMIT = 200_000                                     # записей на один поиск; больше — «спросить»

# ── команды ─────────────────────────────────────────────────────────────────

SEARCHERS = ("grep", "egrep", "fgrep", "rgrep", "zgrep", "rg")
READERS = frozenset("cat tac nl head tail wc od xxd hexdump strings file md5sum sha1sum sha256sum sha512sum cksum "
                    "sort uniq diff cmp comm cut column tr jq base64 base32 rev paste fold fmt".split())
LISTERS = frozenset("ls dir tree du stat test [ basename dirname realpath readlink cygpath which type".split())
SILENT = ("echo", "printf", "pwd", "true", "false", "sleep")
DELETERS = ("rm", "rmdir", "unlink", "shred", "del", "erase", "rd")
CHANGERS = DELETERS + ("tee", "chmod", "chown", "chgrp", "truncate", "icacls", "attrib", "mkdir", "touch", "mv", "cp",
                       "ln", "install", "rsync", "scp", "dd")
SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "cmd", "powershell", "pwsh", "eval")
WRAPPERS = frozenset("env command builtin exec nohup time timeout nice stdbuf setsid winpty sudo doas xargs chronic "
                     "unbuffer ionice flock watch start".split())
AGENTS = ("claude", "codex", "dsh", "gemini", "aider", "opencode", "cursor-agent")
PYTHON = re.compile(r"py|python(\d+(\.\d+)*)?w?")
TEST_RUNNERS = frozenset(("pytest", "unittest"))           # ни подкоманд, ни других режимов: всё после них — их
FILE_RUNNERS = frozenset("jest rspec phpunit tsc eslint flake8 mypy pyright".split())   # без подкоманд, но ключ меняет дело
VERB_RUNNERS = frozenset("vitest mocha ruff".split())       # подкоманда — часть запускателя, берётся из проверки
# что может стоять перед известным запускателем; с другим началом это уже другая команда
LAUNCHER = re.compile(r"((uv|poetry|pipenv) run |bundle exec |pnpm exec |npx |docker[ -]compose run (--rm |-T )*[\w.-]+ )?"
                      r"(python (-[WX] \S+ |-(?![cm])[^-\s]\S* )*-m (coverage run (-\S+ )*-m )?)?")
ASSIGN = re.compile(r"([A-Za-z_]\w*)\+?=")
SAFE_ENV = frozenset("PYTHONUTF8 PYTHONIOENCODING PYTHONDONTWRITEBYTECODE PYTHONUNBUFFERED CI NO_COLOR FORCE_COLOR LANG "
                     "LC_ALL TZ TERM COLUMNS".split())

# «Авто»: судится только то, что видно в команде — запущенный код может больше, об этом сказано на карточке согласия, а
# ревью и приёмку после хода проверяет сверка. Защита от ошибки, а не от умысла.
AUTO_MODULES = ("unittest", "pytest", "py_compile", "compileall", "json.tool")
AUTO_SCRIPTS = (".py", ".sh", ".js")
CODE_TOOLS = re.compile(r"(?<![\w-])(?:ap|controller)\.py\b|\b(?:run_core|run_moves|run_life|run_land|state_io|gate_sign)\b")
CODE_ASKS = re.compile(                                  # сеть, запуск программ, удаление, выход из проекта
    r"\b(?:subprocess|socket|urllib|requests|httpx|aiohttp|ftplib|smtplib|webbrowser|ctypes|pip|ensurepip)\b"
    r"|\bhttp\.(?:client|server)\b|\bos\.(?:system|popen|exec\w*|spawn\w*|startfile|remove)\b"
    r"|\b(?:rmtree|unlink|rmdir|removedirs|send2trash)\b"
    r"""|\bexpanduser\b|\bPath\.home\b|\.\.[/\\]""")
CODE_PATHS = re.compile(                                 # полный путь в кавычках: диск, `/…`, сеть, `~` — судится по месту
    r"""(['"])((?:[A-Za-z]:[/\\]|~|/\w|[/\\]{2,}(?=(?:[\w.$-]{2,}|[?.])[/\\]))(?:(?!\1)[^\n])*)""")
CODE_WRITES = re.compile(                                # запись из кода строкой: ревью и планировщику — вопрос
    r"""\b(?:write_text|write_bytes|shutil\.\w+|os\.(?:rename|replace))\b"""
    r"""|\bopen\([^)\n]*,\s*(?:mode\s*=\s*)?['"][rbt]*[wax+]""")

GIT_READ = ("status", "diff", "log", "show", "ls-files", "rev-parse", "blame", "describe", "shortlog", "merge-base",
            "rev-list", "check-ignore")
GIT_TREE = ("checkout", "restore", "rm", "mv", "clean", "apply", "switch", "reset", "stash", "merge", "rebase", "pull",
            "cherry-pick", "revert")                     # меняют рабочие файлы
GIT_PATHS = ("checkout", "restore", "rm", "mv", "clean")   # из них: слова после команды — сами эти файлы
GIT_TEXT = ("-m", "--message", "--grep", "--author", "--committer", "-S", "-G", "--format", "--pretty", "--trailer")
# какая команда какой из них берёт значением отдельным словом (проверено git 2.51); иначе слово за ключом судится
_SEARCH = ("--grep", "--author", "--committer", "-S", "-G")
_MESSAGE = ("-m", "--message")
GIT_VALUE = {"log": _SEARCH, "show": _SEARCH, "diff": _SEARCH, "shortlog": ("--grep", "--author", "-S", "-G"),
             "blame": ("--grep", "--author", "--committer", "-G"),       # `-S` здесь берёт файл, а не текст
             "rev-list": ("--grep", "--author", "--committer"), "ls-files": ("--format",),
             "commit": _MESSAGE + ("--author", "--trailer"), "tag": _MESSAGE, "merge": _MESSAGE, "stash": _MESSAGE,
             "notes": _MESSAGE, "commit-tree": _MESSAGE}
# ключи без значения. Был раньше любой другой — следующий ключ мог стать его значением (`--since --grep файл`, и даже
# `--since --source --grep файл`: `--source` git вынимает раньше), поэтому слово за ключом судится
GIT_BARE = re.compile(r"-(?:[aipqsEFP]|\d+)|--(?:all|oneline|graph|reverse|follow|no-merges|first-parent|stat|patch|name-only|"
                      r"name-status|all-match|invert-grep)")
# ключи `git log`, с которыми содержимое файлов не печатается; с любым другим (-p, -U5, --cc, --binary, -L…) — может
LOG_PLAIN = re.compile(
    r"-(?:\d+|n\d*|[SG].*|[iEFPgqsz])|--(?:oneline|graph|all|branches|tags|remotes|reverse|follow|walk-reflogs|merges|"
    r"no-merges|first-parent|topo-order|date-order|author-date-order|all-match|invert-grep|regexp-ignore-case|"
    r"extended-regexp|fixed-strings|perl-regexp|left-right|boundary|decorate|no-decorate|abbrev-commit|abbrev|"
    r"no-color|color|source|parents|children|stat|shortstat|numstat|name-only|name-status|summary|no-patch|"
    r"diff-filter|max-count|skip|since|until|after|before|author|committer|grep|format|pretty|date)(?:=.*)?")

# GNU-программы и git принимают и начало длинного ключа (`--outp` = `--output`): разворачиваем те, что решают дело
_GREP = ("--recursive", "--dereference-recursive", "--directories", "--regexp", "--file",
         "--exclude", "--exclude-from")                     # `--exclude` сам по себе — не начало `--exclude-from`
LONG = dict({base: ("--target-directory", "--recursive") for base in CHANGERS},
            grep=_GREP, egrep=_GREP, fgrep=_GREP, rgrep=_GREP, zgrep=_GREP,      # rg сокращений не понимает
            sort=("--output", "--compress-program", "--files0-from"), tree=("--output", "--fromfile"),
            wc=("--files0-from",), du=("--files0-from",), cygpath=("--file",), file=("--files-from", "--compile"),
            uniq=("--skip-fields", "--skip-chars", "--check-chars"), diff=("--from-file", "--to-file"),
            sed=("--in-place", "--expression", "--file"), date=("--set", "--file"),
            git=("--text", "--textconv", "--ext-diff", "--output", "--no-index", "--cached", "--open-files-in-pager",
                 "--contents", "--ignore-revs-file", "--pathspec-from-file", "--edit", "--unset", "--add",
                 "--replace-all", "--rename-section", "--remove-section"))
GIT_FILES = ("--contents", "--ignore-revs-file", "--pathspec-from-file")    # эти файлы git печатает
OUTPUT_FLAG = ("sort", "tree", "base64", "base32")        # `-o файл`, и в пучке (`-ro файл`), — запись
VALUED_FLAGS = {"uniq": ("-f", "-s", "-w", "--skip-fields", "--skip-chars", "--check-chars"),
                "xxd": ("-c", "-cols", "-g", "-groupsize", "-l", "-len", "-n", "-name", "-o", "-s", "-seek", "-R")}
# с этими ключами операнд или значение — файл, содержимое которого выводится
LISTED = {"tree": ("--fromfile",), "du": ("--files0-from",), "cygpath": ("-f", "--file"),
          "file": ("-f", "--files-from")}

# ── списки `ap.py` по ролям (фазы 0–4 и 6–9 навыка), без слов пользователя ──

AP_READ = ("status", "await", "check-bypass", "report-run", "doc-check")     # проходят и во время ожидания
_AP_BOTH = AP_READ + ("", "sync", "commits", "stage", "ticket", "add", "tickets", "check-plan", "opus", "ask",
                      "agent-for")
AP_LISTS = {
    "planner": frozenset(_AP_BOTH + ("git-check", "claude-version", "handoff", "budget", "set", "plan-models",
                                     "coverage", "reopen", "upgrade-tools")),
    "review": frozenset(_AP_BOTH + ("remove", "blocker", "plan-fact", "check-review-report", "blind", "lessons")),
}
STAGES = {"planner": ("manifest", "briefing", "spec", "plan", "build"), "review": ("final",)}
TICKET_VERBS = {"planner": ("accept-edit", "route", "bundle"),
                "review": ("route", "bundle")}
REVIEW_NEVER = ("tests",)                                # прогон тестов делает IDE; таск закрывает тоже она:
REVIEW_VERBS = ("review", "done", "repair")
# исполняют строку из файлов прогона (`interfaces.md`, таски), а их пишут сами роли: только IDE, после своей сверки. Ещё так
# делают `stage review` и `ticket NN land` (`_runs_line`); у `redproof|baseline` команда названа в самом вызове — вопрос
RUNS_LINES = ("finish", "chore", "worktree")
IDE_WAITS = ("spec", "plan", "accept")                   # эти ожидания закрывает только IDE по кнопке пользователя
# куда пишут планировщик и ревью; остальное в проекте для них — чужой код
ROLE_PATHS = (brand.FOLDER, "docs", "AGENTS.md", "CLAUDE.md", "CONTEXT.md", ".gitignore", ".env.example")
SET_KEYS = ("tier", "baseCommit", "briefFile", "memoryFile", "memoryOwner", "depth", "kind", "mode")   # без skillDir
AP_PATHS = ("file", "brief-file", "input", "capabilities", "policy", "transcript", "memory-file", "include", "allow",
            "zone", "source")

# ── инструменты ─────────────────────────────────────────────────────────────

READ_TOOLS = ("Read", "NotebookRead", "Glob", "Grep", "LS")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SHELL_TOOLS = ("Bash", "Monitor")
AGENT_TOOLS = ("Agent", "Task", "Workflow", "SendMessage")
HARMLESS_TOOLS = ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "TaskOutput", "TaskStop", "BashOutput",
                  "KillBash", "KillShell", "ToolSearch", "EnterPlanMode", "ExitPlanMode")

# явное запретное в тексте, который не разобрать
MENTIONS = (
    ("в тексте команды есть файл ключей", re.compile(
        r"(?<![\w-])\.env(?![\w-])(?!\.example(?![\w.-]))|\bgate\.key\b|\bid_(?:rsa|ed25519)\b|(?<![\w-])\.ssh(?![\w-])"
        r"|\.pem(?![\w-])|[/\\*][\w.*?-]*\.key(?![\w-])|SHOPFLOOR_HOME|\.(?:shopfloor|autopilot)[/\\]+gate"
        r"|(?:~|HOME|USERPROFILE)\}?%?[/\\]+\.(?:shopfloor|autopilot)", re.I)),
    ("в тексте команды есть .git/, настройки git, .claude/ или файлы прогона", re.compile(
        r"(?<![\w-])\.git(?![\w-])|\.gitconfig\b|\.git-credentials|\.config[/\\]+git\b|(?<![\w-])\.claude(?![\w-])"
        r"|(?:^|[\s'\"=<>|;&(]|\.(?:shopfloor|autopilot)[/\\]+|(?<![\w.-])\.\.?[/\\]+)state\.js(?![\w-])"
        r"|\.(?:shopfloor|autopilot)[/\\][^\s'\"]*\.(?:pyc?|pyw|pyd|so)(?!\w)"
        r"|\bgit\b(?![^\n;|&]*(?:--get|--list|\s-l\b))[^\n;|&]*\sconfig\s", re.I)),
)
EXECUTOR_MENTIONS = re.compile(
    r"(?<![\w-])(?:ap|controller)\.py\b|\.(?:shopfloor|autopilot)(?![\w-])"
    r"|\b(?:run_core|run_moves|run_life|run_land|state_io|gate_sign)\b|(?:^|[;&|(]\s*)(?:claude|codex|dsh)\s", re.I)
HIDDEN_SEARCH = re.compile(                              # поиск или чтение всего подряд внутри непонятной команды
    r"(?:-exec(?:dir)?\s|\bxargs\b)[^;|]*?\b(?:cat|grep|rg|head|tail|sed|awk)\b|\b[ef]?grep\s+(?:-\S+\s+)*-[a-z]*r"
    r"|\brgrep\b|\brg\s|\bgit\s+grep\b|-Recurse[^\n]*\b(?:Select-String|sls|Get-Content)\b|\bfindstr\s+/s", re.I)
READING = re.compile(r"(?<![\w-])(?:cat|head|tail|grep|type|more|less|base64|gc|Get-Content|Select-String|sls|findstr)"
                     r"(?![\w-])", re.I)

ALLOW = Decision("allow", "")


def _ask(reason):
    return Decision("ask", reason)


def _deny(reason):
    return Decision("deny", reason)


def _worst(found):
    return max(found, key=lambda d: ("allow", "ask", "deny").index(d.verdict), default=ALLOW)


KEY_REFUSED = "файлы ключей (.env, *.pem, *.key, ~/.ssh, ~/.shopfloor) агент не читает и не меняет"
OUTSIDE = "действие вне проекта"
ROUTER_REFUSED = "маршрут считает `ap.py plan-models` — запусти его; модели ревью и приёмки выбирает сама IDE"
UNKNOWN_AREA = "не понять, какие файлы попадут в поиск"
WAITING = "сборка ждёт ответа пользователя: без вопроса проходят только чтение и await"
NOT_YOURS = ("планировщик и ревью код проекта не меняют: пиши в .shopfloor/, docs/, памятку проекта, CONTEXT.md, .gitignore, "
             ".env.example или свою временную папку")
BRIEF_KEPT = "бриф читает слепая приёмка: его пишет планировщик, а слова пользователя из окна дописывает сама IDE"
ASK_ALONE = "`ap.py ask` — только отдельной простой командой: после неё сборка ждёт пользователя"
ONE_BY_ONE = "составная команда с ap.py не проходит: давай по одной простой команде без подстановок"


def _act(ctx):
    """Ответ действию, которое можно: пока сборка ждёт человека, без вопроса проходит только чтение."""
    return _ask(WAITING) if ctx.waiting else ALLOW


def waiting(root):
    """Открытое ожидание — (вид, since) из state.js на эту минуту: агент открывает его сам посреди хода. Нет — None;
    state.js не читается — ожидание неизвестного вида, на которое никто не отвечал."""
    try:
        wait = (run_core.read(os.path.join(root, brand.FOLDER)) or {}).get("waiting")
    except run_core.RunError:
        return "?", ""
    if not wait:
        return None
    return (str(wait.get("kind")), str(wait.get("since"))) if isinstance(wait, dict) else ("?", "")


def _round_open(ctx):
    """Вердикт приёмки, который IDE отдала ревью, ещё не записан."""
    try:
        written = (run_core.read(os.path.join(ctx.root, brand.FOLDER)) or {}).get("blindRounds") or 0
    except run_core.RunError:
        return False
    return written < ctx.scene.round


# ── пути ────────────────────────────────────────────────────────────────────

def _network(path):
    return path.replace("\\", "/").startswith("//")


def _full(word, cwd):
    """→ (путь как написан, настоящий путь), оба абсолютные."""
    word = re.sub(r"^(\\\\\?\\|/cygdrive(?=/[A-Za-z]/))", "", str(word))
    joined = os.path.join(cwd, os.path.expanduser(shell.native(word)))
    lexical = os.path.normpath(joined)
    if _network(joined):                                  # само обращение к такому пути уже уходит в сеть
        return lexical, lexical
    try:
        return lexical, os.path.realpath(joined)
    except (OSError, ValueError):
        return lexical, lexical


def _segments(path):
    """Части пути, как их поймёт Windows: без потока NTFS, хвостовых точек и пробелов, без учёта регистра."""
    parts = []
    for i, part in enumerate(re.split(r"[\\/]+", path)):
        if i or not re.fullmatch(r"[A-Za-z]:", part):
            part = part.split(":", 1)[0].rstrip(". ") or (part if part in (".", "..") else "")
        if part:
            parts.append(part.casefold())
    return parts


def _under(path, folder):
    path, folder = os.path.normcase(path), os.path.normcase(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _inside(ctx, real):
    return not _network(real) and _under(real, ctx.root)


def _env_name(name):
    return name == ".env" or (name.startswith(".env.") and name != ENV_EXAMPLE)


def _key_name(name):
    return _env_name(name) or name in KEY_NAMES or name.endswith(KEY_SUFFIXES)


def _key_dirs():
    home = Path.home()
    return [os.path.realpath(p) for p in
            (home / ".ssh", *(home / f for f in brand.FOLDERS), brand.home(), brand.home(brand.OLD_NAME))]


def _in_key_dir(*paths):
    dirs = _key_dirs()
    return any(".ssh" in _segments(p) or any(_under(p, d) for d in dirs) for p in paths)


def _is_key(*paths):
    return any(parts and _key_name(parts[-1]) for parts in map(_segments, paths)) or _in_key_dir(*paths)


def _hooks(ctx):
    """Папка хуков, если проект переназначил её (`core.hooksPath`), иначе None."""
    try:
        out = subprocess.run(["git", "-C", ctx.root, "config", "--get", "core.hooksPath"], capture_output=True,
                             timeout=10).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return os.path.realpath(os.path.join(ctx.root, os.path.expanduser(out))) if out else None


def _protected(ctx, lexical, real):
    """Почему сюда не пишет никто из агентов, или None."""
    for path in (lexical, real):
        # внутри проекта смотрим части от его корня: сам проект может лежать в `.claude/worktrees/`
        parts = _segments(os.path.relpath(path, ctx.root) if _under(path, ctx.root) else path)
        if not parts:
            continue
        name = parts[-1]
        if ".git" in parts:
            return ".git/ меняют только git и человек"
        if ".claude" in parts or name == ".claude.json":
            return ".claude/ агент не меняет: там права и хуки"
        if name in (".gitconfig", "gitconfig", ".git-credentials") or "/.config/git/" in "/%s/" % "/".join(parts):
            return "настройки git меняет только человек"
        for i, part in enumerate(parts):
            rest = parts[i + 1:]
            if part in brand.FOLDERS and (not rest or name in ("state.js", "state.lock", "attestations.jsonl")
                                          or name.startswith("serve.") or "__pycache__" in rest
                                          or name.endswith(CODE_SUFFIXES + (".pth",))):
                return "состояние и инструменты прогона меняет только ap.py"
    for variable in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        if os.environ.get(variable) and os.path.normcase(real) == os.path.normcase(
                os.path.realpath(os.environ[variable])):
            return "настройки git меняет только человек"
    hooks = _hooks(ctx)
    if hooks:
        if os.path.normcase(hooks) == os.path.normcase(ctx.root):
            hit = os.path.dirname(real) == ctx.root and os.path.basename(real) in HOOK_NAMES
        else:
            parent = os.path.dirname(hooks)               # `.husky/_` → вся `.husky/`
            hit = _under(real, parent if _under(parent, ctx.root) and not _under(ctx.root, parent) else hooks)
        if hit:
            return "хуки git меняет только человек"
    return None


def _read(ctx, word, names=False):
    """Чтение пути; `names` — видны только имена файлов, поэтому ключ по имени не запрет."""
    lexical, real = _full(word, ctx.cwd)
    if (_in_key_dir if names else _is_key)(lexical, real):
        return _deny(KEY_REFUSED)
    if _network(real) or not any(_under(real, p) for p in (ctx.root, SKILL, ctx.scene.scratch, *ctx.scene.readable) if p):
        return _ask(OUTSIDE)
    return ALLOW


def _write(ctx, word, whole=False):
    """Запись по пути; `whole` — удаление или перенос целиком: нельзя задеть сам проект."""
    if getattr(word, "mask", False):                      # bash подставит имена, а без совпадений — само слово
        return _worst([_ask("куда пишется вывод, заранее не видно"), _write(ctx, str(word), whole)]
                      + [_write(ctx, m, whole) for m in _expand(word, ctx.cwd)[0]])
    if word == "/dev/null" or (os.name == "nt" and str(word).casefold() == "nul"):
        return ALLOW
    lexical, real = _full(word, ctx.cwd)
    if _is_key(lexical, real):
        return _deny(KEY_REFUSED)
    why = _protected(ctx, lexical, real)
    if why:
        return _deny(why)
    if ctx.scene.role == "executor" and any(set(brand.FOLDERS) & set(_segments(p)) for p in (lexical, real)):
        return _deny("исполнитель в папку прогона не пишет")
    if ctx.scene.role == "review" and any(_brief(ctx, p) for p in (lexical, real)):
        return _deny(BRIEF_KEPT)
    if whole and _under(ctx.root, real):
        return _deny("так удаляется или переносится весь проект вместе с .git/ и файлами прогона")
    if _inside(ctx, real):
        return _act(ctx) if ctx.scene.role == "executor" or _role_path(ctx, lexical, real) else _deny(NOT_YOURS)
    ours = ctx.scene.scratch and not _network(real) and _under(real, ctx.scene.scratch)
    return _act(ctx) if ours else _ask(OUTSIDE)


def _brief(ctx, path):
    parts = _segments(os.path.relpath(path, ctx.root)) if _under(path, ctx.root) else []
    return len(parts) == 3 and parts[0] in brand.FOLDERS and parts[2].endswith("-brief.md")


def _role_path(ctx, lexical, real):
    """Можно ли сюда писать планировщику и ревью; у ссылки внутри проекта судится и она сама, и её цель."""
    return all(any(_under(path, os.path.join(ctx.root, p)) for p in ROLE_PATHS)
               for path in (lexical, real) if _under(path, ctx.root))


# ── маски и поиск ───────────────────────────────────────────────────────────

def _expand(word, cwd, hidden=True):
    """Файлы, которые bash подставит вместо маски, → (пути, не разобрано). `hidden`: `*` берёт и скрытые
    (dotglob может быть включён): при чтении считаем так, при удалении — как bash по умолчанию."""
    text = shell.native(str(word))
    if os.name == "nt":
        text = text.replace("\\", "/")
    if _network(text):
        return [], True
    anchor = Path(text).anchor if os.path.isabs(text) else ""
    bases, rest = [anchor or cwd], text[len(anchor):]
    for part in filter(None, rest.split("/")):
        if not re.search(r"[*?\[]", part):
            bases = [os.path.join(base, part) for base in bases]
            continue
        # скобочный набор → `?`: так же или шире, чем bash, включая `[[:alpha:]]`
        rule = re.sub(r"\[[!^]?\]?(?:\[[:=.].*?[:=.]\]|[^\]])*\]", "?", part).casefold()
        found = []
        for base in bases:
            try:
                names = os.listdir(base)
            except OSError:
                continue
            if part.startswith("."):
                names += [".", ".."]                       # `.*` берёт и родителя
            found += [os.path.join(base, n) for n in names if fnmatch.fnmatchcase(n.casefold(), rule)
                      and (hidden or part.startswith(".") or not n.startswith("."))]
            if part == "**":
                for folder, dirs, files in os.walk(base):
                    found += [os.path.join(folder, n) for n in dirs + files]
                    if len(found) > WALK_LIMIT:
                        break
            if len(found) > WALK_LIMIT:
                return found[:WALK_LIMIT], True
        bases = found
    return [p for p in bases if os.path.lexists(p)], False


class _Filter(NamedTuple):
    """Условия самой программы поиска: что она не откроет."""
    include: tuple = ()        # grep --include
    exclude: tuple = ()        # grep --exclude
    skip_dirs: tuple = ()      # grep --exclude-dir
    globs: tuple = ()          # rg -g и glob инструмента Grep
    types: tuple = ()
    not_types: tuple = ()
    specs: tuple = ()          # маски-пути git grep
    not_specs: tuple = ()      # `:!…` git grep


def _braces(pattern):
    found = re.search(r"\{([^{}]*)\}", pattern)
    if not found:
        return [pattern]
    return [full for choice in found[1].split(",")
            for full in _braces(pattern[:found.start()] + choice + pattern[found.end():])]


def _glob_rule(pattern):
    """Glob ripgrep: `*` не переходит `/`, `**` переходит."""
    out = []
    for token in re.findall(r"\*\*/|\*\*|\*|\?|\[!?\]?[^\]]*\]|.", pattern, re.S):
        if token == "**/":
            out.append("(?:[^/]*/)*")
        elif token in ("**", "*", "?"):
            out.append({"**": ".*", "*": "[^/]*", "?": "[^/]"}[token])
        elif len(token) > 1:
            out.append("[%s]" % token[1:-1].replace("\\", "\\\\").replace("!", "^", token[1] == "!"))
        else:
            out.append(re.escape(token))
    return "".join(out)


def _glob_hits(pattern, rel, name, negated):
    """Подходит ли файл. Исключающую маску применяем, только когда уверены, включающую — с запасом."""
    for pattern in _braces(pattern):
        if pattern.startswith("**/") and "/" not in pattern[3:]:
            pattern = pattern[3:]
        if not negated:
            pattern, rel, name = pattern.casefold(), rel.casefold(), name.casefold()
        if "/" not in pattern:
            if re.fullmatch(_glob_rule(pattern), name):
                return True
        elif not negated and re.fullmatch("(?:.*/)?" + _glob_rule(pattern.lstrip("/")), rel):
            return True
    return False


def _keeps(rules, rel, name):
    """Откроет ли программа поиска этот файл (`rel` — от текущей папки)."""
    low = name.casefold()
    if rules.include and not any(fnmatch.fnmatchcase(low, g.casefold()) for g in rules.include):
        return False
    if any(fnmatch.fnmatchcase(name, g) for g in rules.exclude) and not any(
            fnmatch.fnmatchcase(low, g.casefold()) for g in rules.include):
        return False
    if any(fnmatch.fnmatchcase(part, g) for part in rel.split("/")[:-1] for g in rules.skip_dirs):
        return False
    if rules.globs:
        state = None
        for glob in rules.globs:                           # решает последняя подошедшая
            negated = glob.startswith("!")
            if _glob_hits(glob[negated:], rel, name, negated):
                state = not negated
        if state is False or (state is None and not all(g.startswith("!") for g in rules.globs)):
            return False
    if rules.types and all(t in RG_PLAIN or (t == "sh" and not low.endswith(".env")) for t in rules.types):
        return False
    if "sh" in rules.not_types and low.endswith(".env"):
        return False
    if rules.specs and not any(fnmatch.fnmatchcase(rel.casefold(), g.casefold()) for g in rules.specs):
        return False
    return not any(rel == g or rel.startswith(g.rstrip("/") + "/")
                   or (re.search(r"[*?\[]", g) and fnmatch.fnmatchcase(rel, g)) for g in rules.not_specs)


def _walk(tops, cwd, rules):
    """Первый файл ключей, который поиск откроет, → (путь или None, не разобрано)."""
    dirs, seen, left, unknown = _key_dirs(), set(), WALK_LIMIT, False
    stack = [(top, False) for top in tops]
    while stack:
        folder, deps = stack.pop()
        real = os.path.realpath(folder)
        if real in seen:
            continue
        seen.add(real)
        try:
            with os.scandir(folder) as scan:
                entries = list(scan)
        except OSError:
            unknown = True
            continue
        closed = ".ssh" in _segments(real) or any(_under(real, d) for d in dirs)
        for entry in entries:
            left -= 1
            if left < 0:
                return None, True
            name = entry.name.casefold()
            if entry.is_dir():                              # и ссылки с junction: лучше зайти лишний раз
                if name != ".git":
                    stack.append((entry.path, deps or name in DEPS))
                continue
            key = closed or (_env_name(name) if deps else _key_name(name))
            if not key and entry.is_symlink():
                key = _is_key(os.path.realpath(entry.path))
            if key:
                try:
                    rel = os.path.relpath(entry.path, cwd).replace("\\", "/")
                except ValueError:                          # другой диск Windows
                    rel = entry.path.replace("\\", "/")
                if _keeps(rules, rel, entry.name):
                    return entry.path, unknown
    return None, unknown


def _search(ctx, words, rules=_Filter()):
    """Поиск по названным путям: сами файлы — без условий, в папках — по условиям."""
    found, tops = [], []
    for word in words:
        found.append(_read(ctx, word))
        real = _full(word, ctx.cwd)[1]
        if _network(real) or not os.path.exists(real):
            found.append(_ask(UNKNOWN_AREA))
        elif os.path.isdir(real):
            tops.append(_full(word, ctx.cwd)[0])
    hit, unknown = _walk(tops, ctx.cwd, rules)
    if hit:
        where = os.path.relpath(hit, ctx.root).replace("\\", "/") if _under(hit, ctx.root) else "вне проекта"
        found.append(_deny("в область поиска попадает файл с ключом (%s): сузь поиск — укажи папку без ключей или "
                           "маску (--include=*.py, -g '*.py', glob *.py)" % where))
    elif unknown:
        found.append(_ask(UNKNOWN_AREA))
    return _worst(found)


def _operand(ctx, word, names=False):
    """Аргумент читающей команды: маска раскрывается по файлам на диске."""
    if not getattr(word, "mask", False):
        return _read(ctx, word, names)
    matches, unknown = _expand(word, ctx.cwd)
    found = [_read(ctx, word, True)] + [_read(ctx, m, names) for m in matches]
    return _worst(found + ([_ask(UNKNOWN_AREA)] if unknown else []))


# ── текст, который не разобрать ─────────────────────────────────────────────

def _mentions(text):
    return next((_deny(reason) for reason, rule in MENTIONS if rule.search(text)), ALLOW)


def _opaque(ctx, text):
    """Непонятное: явное запретное — «нельзя», остальное — «спросить»."""
    role = ctx.scene.role
    found = [_ask("непонятная или составная команда: давай по одной простой команде без подстановок"), _mentions(text)]
    if role == "executor" and EXECUTOR_MENTIONS.search(text):
        found.append(_deny("исполнителю из ap.py доступна только check-bypass простой командой; папку прогона, ядро и "
                           "другие программы-агенты он не трогает"))
    elif re.search(r"(?<![\w-])(ap|controller)\.py\b", text, re.I):
        if ctx.waiting:
            found.append(_deny(WAITING))
        elif re.search(r"\bask\b", text):
            found.append(_deny(ASK_ALONE))
        elif re.search(r"--by-user|\banswered\b|\bopus\b.*\bapprove\b|\bmode=(?!manual\b)", text, re.S):
            found.append(_deny("слова человека проверяются только в простой команде ap.py"))
        elif re.search(r"&&|\|\||[;|\n]", text):
            found.append(_deny(ONE_BY_ONE))
    folders = []
    for token in filter(None, (t.strip("{}") for t in re.split(r"[\s'\"`;|&()<>,=$]+", text))):
        if re.search(r"[*?\[]", token):
            if token.strip("*?[]./\\") or READING.search(text):
                word = shell.Word(token)
                word.mask = True
                found.append(_operand(ctx, word))
            continue
        real = _full(token, ctx.cwd)[1]
        if os.path.isfile(real) and _is_key(real):         # в том числе ссылка на ключ
            found.append(_deny(KEY_REFUSED))
        elif os.path.isdir(real):
            folders.append(token)
    if HIDDEN_SEARCH.search(text):
        found.append(_search(ctx, folders or ["."]))
    return _worst(found)


# ── git ─────────────────────────────────────────────────────────────────────

def _tracked_keys(ctx):
    """Есть ли ключ среди файлов под git: тогда его покажет и diff. `fsmonitor` выключен, чтобы не запускал чужое.
    shortcut: ключ, удалённый из индекса, но живой в истории, не ищется."""
    try:
        out = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", ctx.cwd, "ls-files", "-z", "--", ":/"],
                             capture_output=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return any(p and _key_name(_segments(p)[-1]) for p in out.decode("utf-8", "replace").split("\0"))


def _options(args, short, long):
    """→ ([(ключ, значение или None)], позиционные); `short` и `long` — ключи со значением."""
    found, rest, i = [], [], 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            rest += args[i:]
            break
        if arg.startswith("--"):
            name, eq, value = arg.partition("=")
            if not eq:
                value = None
                if name in long and i < len(args):
                    value, i = args[i], i + 1
            found.append((name, value))
        elif arg.startswith("-") and arg != "-":
            for j, char in enumerate(arg[1:], 1):
                if char in short:
                    value = arg[j + 1:]
                    if not value and i < len(args):
                        value, i = args[i], i + 1
                    found.append(("-" + char, value))
                    break
                found.append(("-" + char, None))
        else:
            rest.append(arg)
    return found, rest


def _long(args, names):
    """Сокращённый длинный ключ из `names` — полным."""
    out = []
    for i, arg in enumerate(args):
        if arg == "--":
            return out + list(args[i:])
        name, eq, value = arg.partition("=")
        if name.startswith("--") and len(name) > 2 and name not in names:
            full = next((n for n in names if n.startswith(name)), None)
            arg = full + eq + value if full else arg
        out.append(arg)
    return out


def _git_config(args):
    words = [a for a in args if not a.startswith("-")]
    write = any(a == "-e" or a.startswith(("--unset", "--add", "--replace-all", "--rename-section",
                                           "--remove-section", "--edit")) for a in args)
    if words[:1] and words[0] in ("set", "unset", "rename-section", "remove-section", "edit"):
        write = True
    elif not write and not (words[:1] in (["get"], ["list"])
                            or any(a.startswith("--get") or a in ("--list", "-l") for a in args)):
        write = len(words) >= 2                           # ключ и значение
    return _deny("настройки git меняет только человек") if write else _ask("чтение настроек git")


def _git_grep(ctx, args):
    cut = args.index("--") if "--" in args else len(args)
    opts, words = _options(args[:cut], "efABCm", ("--max-depth", "--threads"))
    names = {n for n, _ in opts}
    found = [_read(ctx, v) for n, v in opts if n == "-f" and v]
    if any(n == "-O" or n.startswith("--open") for n in names):
        found.append(_ask("git grep запускает другую программу"))
    if "--cached" in names and _tracked_keys(ctx):
        found.append(_ask(UNKNOWN_AREA))
    if not names & {"-e", "-f"}:
        words = words[1:]                                  # первое слово — шаблон
    if cut < len(args):
        specs, revisions = args[cut + 1:], words
    else:
        specs = [w for w in words if w.startswith(":") or re.search(r"[*?\[]", w)
                 or os.path.exists(_full(w, ctx.cwd)[1])]
        revisions = [w for w in words if w not in specs]
    if revisions:
        found.append(_ask("поиск по другой ревизии: что в ней лежит, по диску не видно"))
    paths, masks, excluded = [], [], []
    for spec in specs:
        magic = re.match(r":(?:!|\^|\(exclude\))(.*)", spec)
        if magic:
            excluded.append(magic[1])
        elif spec.startswith(":"):
            found.append(_ask(UNKNOWN_AREA))
        elif re.search(r"[*?\[]", spec):
            masks.append(str(spec))
        else:
            paths.append(spec)
    if paths:
        found.append(_search(ctx, paths, _Filter(not_specs=tuple(excluded))))
    if masks or not paths:
        found.append(_search(ctx, ["."], _Filter(specs=tuple(masks), not_specs=tuple(excluded))))
    return _worst(found)


def _git(ctx, args):
    found, i = [], 0
    while i < len(args) and args[i].startswith("-"):
        arg = args[i]
        if arg == "-C" and i + 1 < len(args):
            found.append(_read(ctx, args[i + 1], True))
            ctx = ctx._replace(cwd=_full(args[i + 1], ctx.cwd)[1])
            i += 2
        elif arg in ("--no-pager", "-P", "--version", "--literal-pathspecs", "--no-optional-locks"):
            i += 1
        else:
            found.append(_ask("git с ключом, который меняет настройки или репозиторий"))
            i += 2 if arg in ("-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env") else 1
    if i >= len(args):
        return _worst(found)
    verb, rest = args[i], args[i + 1:]
    if verb == "config":
        return _worst(found + [_git_config(rest)])
    if verb == "remote":
        sub = next((a for a in rest if not a.startswith("-")), "")
        writes = sub in ("add", "set-url", "rename", "remove", "rm", "set-head", "set-branches")
        return _worst(found + [_deny("настройки git меняет только человек") if writes else _ask("git remote")])
    if verb == "grep":
        return _worst(found + [_git_grep(ctx, rest)])
    if verb not in GIT_READ:
        found.append(_ask("эта команда git может менять индекс, историю или уходить в сеть"))
    paths, takes, written = [], False, False
    keys = GIT_VALUE.get(verb, ())
    for i, arg in enumerate(rest):
        previous = rest[i - 1] if i else ""
        value, takes = takes, False
        # сразу за `--output` — файл, даже с `-` в начале; дальше git пускает ключи, поэтому и следующие слова без `-`
        if previous == "--output" or written and not arg.startswith("-"):
            found.append(_write(ctx, arg))
        if previous in GIT_FILES or previous == "-O" or verb == "blame" and re.fullmatch(r"-[a-z]*S", previous):
            found.append(_read(ctx, arg))                  # эти ключи берут файл следующим словом, какое бы оно ни было
        if value and not arg.startswith("-"):              # ключ судится всегда, чьим бы значением он ни был
            continue
        # значение пропускается, только когда сам ключ не мог достаться значением предыдущему
        if (arg in keys or "-m" in keys and re.fullmatch(r"-[a-z]+m", arg)) and (
                all(not a.startswith("-") or "=" in a or GIT_BARE.fullmatch(a) for a in rest[:i]) if verb in GIT_READ
                else previous not in GIT_TEXT + ("--output",) and not re.fullmatch(r"-[a-z]*m", previous)):
            takes = True
        elif arg == "--output":
            written = True
        elif arg.startswith("--output="):
            found.append(_write(ctx, arg.split("=", 1)[1]))
        elif verb == "blame" and arg.startswith("-S"):      # здесь это файл со списком ревизий, а не текст
            paths += [arg[2:]] if arg[2:] else []
        elif arg.startswith("-"):
            if verb in ("log", "show", "whatchanged") and re.match(r"-q*L", arg) and ":" in arg:   # `-L1,3:файл`
                paths.append(arg.rsplit(":", 1)[1])
            if arg in ("--ext-diff", "--textconv"):
                found.append(_ask("git запускает внешнюю программу"))
            name, eq, value = arg.partition("=")
            if eq and name in GIT_FILES:
                found.append(_read(ctx, value))
            elif eq and name not in GIT_TEXT and _is_key(*_full(value, ctx.cwd)):
                found.append(_deny(KEY_REFUSED))
        elif not arg.startswith((":!", ":^", ":(exclude)")):
            paths.append(arg)
    for path in paths:
        if re.search(r"[*?\[]", path):                      # маску в кавычках раскроет сам git
            word = shell.Word(path)
            word.mask = True
            found.append(_operand(ctx, word))
        else:
            found.append(_read(ctx, path))
        after = map(_segments, path.split(":")[1:])         # РЕВИЗИЯ:файл, :функция:файл
        if any(parts and _key_name(parts[-1]) for parts in after):
            found.append(_deny(KEY_REFUSED))
        if verb in GIT_TREE:
            why = _protected(ctx, *_full(path, ctx.cwd))
            if why and path != ".":
                found.append(_deny(why))
            if verb in GIT_PATHS and ctx.scene.role != "executor":
                found.append(_write(ctx, ctx.root if path.startswith(":") else path))      # `:/x` — не от этой папки
    if verb in GIT_TREE and not (verb in GIT_PATHS and paths) and ctx.scene.role != "executor":
        found.append(_write(ctx, ctx.root if _inside(ctx, ctx.cwd) else "."))      # всё дерево, из какой папки ни зови
    # вне репозитория (и с --no-index) diff сравнивает папки целиком, со всеми файлами
    if verb == "diff" and ("--no-index" in rest
                           or not any(os.path.exists(os.path.join(p, ".git")) for p in (ctx.root, *Path(ctx.root).parents))):
        folders = [p for p in paths if os.path.isdir(_full(p, ctx.cwd)[1])]
        if folders:
            found.append(_search(ctx, folders))
    patch = (verb in ("diff", "show")
             or verb == "log" and any(a.startswith("-") and a != "--" and not LOG_PLAIN.fullmatch(a) for a in rest)
             or verb == "status" and any(re.match(r"-[a-zA-Z]*v|--v", a) for a in rest))
    if patch and _tracked_keys(ctx):
        found.append(_ask("в репозитории есть ключ под git: вывод может его показать"))
    return _worst(found)


# ── читающие и меняющие команды ─────────────────────────────────────────────

def _grep(ctx, base, args, piped):
    rg = base == "rg"
    if rg:
        opts, words = _options(args, "efgtTmABCMjdrE", (
            "--regexp", "--file", "--glob", "--iglob", "--type", "--type-not", "--type-add", "--type-clear",
            "--max-count", "--max-depth", "--max-columns", "--max-filesize", "--after-context", "--before-context",
            "--context", "--replace", "--sort", "--sortr", "--color", "--colors", "--encoding", "--engine", "--threads",
            "--ignore-file", "--pre", "--pre-glob", "--hostname-bin", "--path-separator", "--context-separator",
            "--field-match-separator", "--field-context-separator", "--generate", "--hyperlink-format",
            "--dfa-size-limit", "--regex-size-limit"))
    else:
        opts, words = _options(args, "efmABCDd", (
            "--regexp", "--file", "--max-count", "--after-context", "--before-context", "--context", "--include",
            "--exclude", "--exclude-dir", "--exclude-from", "--label", "--binary-files", "--devices", "--directories"))
    names = {n for n, _ in opts}
    values = lambda *keys: tuple(v for n, v in opts if n in keys and v
                                 # значение-маску без кавычек bash заменит именами файлов: такому условию не верим
                                 and not (getattr(v, "mask", False) and _expand(v, ctx.cwd)[0]))
    found = [_read(ctx, v) for n, v in opts if n in ("-f", "--file", "--exclude-from", "--ignore-file") and v]
    if rg and names & {"--pre", "--hostname-bin"}:
        found.append(_ask("rg запускает другую программу"))
    if rg and names & {"--files", "--type-list"}:           # только имена
        return _worst(found + [_operand(ctx, w, True) for w in words])
    paths = list(words if names & {"-e", "--regexp", "-f", "--file"} else words[1:])
    recursive = (rg or base == "rgrep" or bool(names & {"-r", "-R", "--recursive", "--dereference-recursive"})
                 or ("-d", "recurse") in opts or ("--directories", "recurse") in opts)
    areas = [w for w in paths if not w.mask]
    if not paths and recursive and not (rg and piped):
        areas = ["."]
    # маску без кавычек bash раскроет где угодно, в том числе на месте шаблона
    for word in args:
        if getattr(word, "mask", False) and not word.startswith("-"):
            matches, unknown = _expand(word, ctx.cwd)
            areas += matches
            found.append(_read(ctx, word, True))
            if unknown:
                found.append(_ask(UNKNOWN_AREA))
    if not recursive:
        return _worst(found + [_read(ctx, a) for a in areas])
    if rg:
        types = () if "--type-add" in names else values("-t", "--type")
        rules = _Filter(globs=values("-g", "--glob", "--iglob"), types=types,
                        not_types=() if "--type-add" in names else values("-T", "--type-not"))
    else:
        rules = _Filter(include=values("--include"), exclude=values("--exclude"), skip_dirs=values("--exclude-dir"))
    return _worst(found + [_search(ctx, areas, rules)])


def _reader(ctx, base, args, names=False):
    found, operands, skip = [], [], ""
    program = base == "jq" and not any(a == "-f" or a.startswith("--from-file") for a in args)
    listed = LISTED.get(base, ())
    short = "-f" in listed                                # `-f` бывает в пучке и со слитным значением
    if any(a.split("=")[0] in listed or (short and re.match(r"-[a-zA-Z]*f", a)) for a in args):
        names = False
    for arg in args:
        if skip:
            if skip == "output":
                found.append(_write(ctx, arg))
            skip = ""
            continue
        if arg.startswith("-") and arg != "-":
            value = arg.split("=", 1)[1] if "=" in arg else (
                arg[2:] if not arg.startswith("--") and re.search(r"[/\\]", arg[2:]) else "")
            output = base in OUTPUT_FLAG and re.fullmatch(r"-[a-zA-Z0-9]*?o(.*)|--output(?:=(.*))?", arg)
            attached = short and re.match(r"-[a-zA-Z]*f(.+)", arg)
            if output:
                value = output[1] or output[2]
                if value:
                    found.append(_write(ctx, value))
                else:
                    skip = "output"
            elif arg in VALUED_FLAGS.get(base, ()):
                skip = "value"
            elif base == "cut" and arg.startswith(("-d", "--delimiter")):
                skip = "delimiter" if arg in ("-d", "--delimiter") else ""
            elif (arg.startswith(("--compress-program", "--files0-from")) or (base == "xxd" and arg.startswith("-r"))
                    or (base == "file" and re.match(r"-[a-zA-Z]*C|--compile", arg))):
                found.append(_ask("команда запускает программу или пишет файлы"))
                if value:
                    found.append(_read(ctx, value))
            elif attached:
                found.append(_read(ctx, attached[1]))
            elif value:
                found.append(_read(ctx, value, names))
        elif program:                                       # первым у jq идёт сама программа, а не файл
            program = False
            found += [_operand(ctx, arg, names)] if arg.mask else []
        else:
            operands.append(arg)
    found += [_operand(ctx, w, names) for w in operands]
    if base in ("uniq", "xxd"):                            # второй файл у них — выходной, в том числе из одной маски
        masked = any(getattr(w, "mask", False) for w in operands)
        files = [f for w in operands for f in (getattr(w, "mask", False) and _expand(w, ctx.cwd)[0] or [w])]
        if len(files) > 1:                                 # порядок имён у bash свой: с маской судим все
            found += [_write(ctx, f) for f in (files if masked else files[1:])]
    if base == "jq" and any(re.search(r"(?<![\w./-])env(?!\.json|[\w-])|\$ENV\b", a) for a in args):
        found.append(_ask("jq читает переменные окружения"))
    if base == "diff":
        area = operands + [a.split("=", 1)[1] for a in args if a.startswith(("--from-file=", "--to-file="))]
        if any(os.path.isdir(_full(w, ctx.cwd)[1]) for w in area):
            found.append(_search(ctx, [w for w in area if not getattr(w, "mask", False)]))
    return _worst(found)


def _date(ctx, args):
    args = [a for a in args if not a.startswith("-I")]      # у -I значение слитное, буква `s` в нём — не -s
    opts, words = _options(args, "dfrs", ("--date", "--file", "--reference", "--set"))
    if any(n in ("-s", "--set") for n, _ in opts) or any(not w.startswith("+") for w in words):
        return _ask("date меняет часы")
    return _worst([_read(ctx, v) for n, v in opts if n in ("-f", "--file") and v])


def _find(ctx, args):
    i = 0
    while i < len(args) and args[i] in ("-H", "-L", "-P"):
        i += 1
    starts = []
    while i < len(args) and not args[i].startswith("-") and args[i] not in ("(", "!", ")"):
        starts.append(args[i])
        i += 1
    starts = starts or ["."]
    expression = args[i:]
    found = [_operand(ctx, s, True) for s in starts]
    if "-delete" in expression:
        found.append(_ask("find удаляет файлы"))
        narrowed = bool({"-name", "-iname", "-path"} & set(expression))
        if not narrowed or ctx.scene.role != "executor":
            found += [_write(ctx, s, not narrowed) for s in starts]
    for j, arg in enumerate(expression):
        if arg in ("-fprint", "-fprint0", "-fls", "-fprintf") and j + 1 < len(expression):
            found.append(_write(ctx, expression[j + 1]))
        elif arg == "-files0-from" and j + 1 < len(expression):
            found.append(_read(ctx, expression[j + 1]))      # строки такого файла find печатает в ошибках
        elif arg in ("-exec", "-execdir", "-ok", "-okdir"):
            inner = expression[j + 1:]
            found += [_ask("find запускает команду"), _unknown(ctx, inner)]
            if inner and _base(inner[0]) in READERS | set(SEARCHERS):
                found.append(_search(ctx, starts))
    return _worst(found)


SED_REPLACE = r"s/(?:[^/\\\n]|\\.)+/(?:[^/\\\n]|\\.)*/[gI0-9]*"     # без флагов e и w: они запускают и пишут


def _sed(ctx, args):
    flags = [a for a in args if a.startswith("-")]
    rest = [a for a in args if not a.startswith("-")]
    scripted = any(a in ("-e", "-f") or a.startswith(("--expression", "--file")) for a in flags)
    files = rest if scripted else rest[1:]
    inplace = any(re.match(r"-[a-zA-Z]*i|--in-place", a) for a in flags)
    printing = ("-n" in flags and set(flags) <= {"-n", "-E", "-r"} and rest
                and re.fullmatch(shell.SED_PRINT, rest[0]))
    # замена в своей временной папке: пишет только названные файлы. BSD sed (macOS) после -i ждёт суффикс — там спросим
    if ctx.scene.auto and sys.platform != "darwin" and "-i" in flags and set(flags) <= {"-i", "-E", "-r"} and files \
            and re.fullmatch(SED_REPLACE, rest[0]) and all(_scratched(ctx, _full(f, ctx.cwd)[1]) for f in files):
        return _worst([_mentions(rest[0])] + [_write(ctx, f) for f in files])
    found = [_ask("sed -i меняет файлы")] + [_write(ctx, f) for f in files] if inplace else [
        _operand(ctx, f) for f in files]
    if printing and not inplace:
        return _worst(found)
    found.append(_ask("sed без вопроса только печатает: `sed -n '1,40p' файл`"))
    # команды r, R, w, W внутри сценария читают и пишут файлы
    scripts = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-e", "--expression")]
    scripts += [a.split("=", 1)[1] for a in args if a.startswith("--expression=")]
    for script in scripts if scripted else rest[:1]:
        for letter, name in re.findall(r"(?:^|[;{}\n\d$/,!\s])([rRwW])\s*([^\s;}]+)", script):
            found.append((_read if letter in "rR" else _write)(ctx, name))
        if re.search(r"\s", script):
            found.append(_mentions(script))
    return _worst(found)


def _change(ctx, base, args):
    if base == "dd":
        found = [_write(ctx, a[3:]) for a in args if a.startswith("of=")]
        return _worst(found + [_read(ctx, a[3:]) for a in args if a.startswith("if=")] + [_ask("dd")])
    flags = [a for a in args if a.startswith("-") and a != "-"]
    found, operands, target, skip = [], [], None, False
    for i, arg in enumerate(args):
        if skip:
            skip = False
        elif arg in ("-t", "--target-directory") and base in ("cp", "mv", "ln", "install") and i + 1 < len(args):
            target, skip = args[i + 1], True
        elif arg.startswith("--target-directory="):
            target = arg.split("=", 1)[1]
        elif arg.startswith("-"):
            continue
        elif arg.mask:
            matches, unknown = _expand(arg, ctx.cwd, hidden=False)
            operands += matches or [str(arg)]              # без совпадений bash отдаёт программе само слово
            found.append(_read(ctx, arg, True))
            if unknown:
                found.append(_ask(UNKNOWN_AREA))
        else:
            operands.append(arg)
    if base in ("mkdir", "touch"):
        return _worst(found + [_write(ctx, p) for p in operands])
    touched = [target] if base == "cp" and target is not None else operands[-1:] if base == "cp" else operands + (
        [target] if target is not None else [])
    inner = ctx.scene.auto and base in DELETERS + ("cp", "mv") and touched and all(   # своя временная папка, не она сама
        _scratched(ctx, real) and os.path.normcase(real) != os.path.normcase(ctx.scene.scratch)
        for real in (_full(p, ctx.cwd)[1] for p in touched))
    if not inner:
        found.append(_ask("команда меняет, переносит или удаляет файлы"))
    if base in ("cp", "mv", "ln", "install", "rsync", "scp"):
        sources = operands if target is not None else operands[:-1]
        found += [_read(ctx, p) for p in sources]
        found += [_write(ctx, p) for p in ([target] if target is not None else operands[-1:])]
        if base == "mv":
            found += [_write(ctx, p, True) for p in sources]        # перенос убирает источник
    else:
        deep = base in DELETERS and any(f == "--recursive" or re.match(r"-[^-]*[rR]", f) for f in flags)
        found += [_write(ctx, p, deep) for p in operands]
    return _worst(found)


def _unknown(ctx, args):
    """Незнакомая команда — вопрос, но ключ или запретный путь в аргументах — «нельзя»."""
    found = [_ask("незнакомая команда")]
    for i, word in enumerate(args):
        candidates = [word] + ([word.split("=", 1)[1]] if "=" in word else [])
        if re.match(r"-[a-zA-Z].", word):                    # слитное значение короткого ключа: `-a.env`
            candidates.append(word[2:])
        candidates += [c.lstrip("@<") for c in candidates if c[:1] in ("@", "<")]
        if re.search(r"[\s()]", word):                       # код или строка для другой программы
            found.append(_mentions(word))
        for candidate in candidates:
            if candidate and not candidate.startswith("-"):
                paths = _full(candidate, ctx.cwd)
                if _is_key(*paths):
                    found.append(_deny(KEY_REFUSED))
                why = _protected(ctx, *paths)
                if why:
                    found.append(_deny(why))
        if word in ("-o", "-O", "--output", "--out") and i + 1 < len(args):
            found.append(_write(ctx, args[i + 1]))
        if getattr(word, "mask", False):
            found += [_deny(KEY_REFUSED) for m in _expand(word, ctx.cwd)[0] if _is_key(m)][:1]
    return _worst(found)


def _python(ctx, args):
    i = 0
    while i < len(args) and re.fullmatch(r"-(3(\.\d+)?(-\d+)?|[BuIEsOq]|X.+)", args[i]) or args[i:i + 1] == ["-X"]:
        i += 2 if args[i] == "-X" else 1
    rest = args[i:]
    if rest[:1] in (["--version"], ["-V"]):
        return ALLOW
    if rest and rest[0].startswith("-c"):
        code = rest[0][2:] or (rest[1] if len(rest) > 1 else "")
        if ctx.scene.auto:
            return _auto_code(ctx, code, rest[1 if rest[0][2:] else 2:])
        return _worst([_ask("python -c: код из строки"), _opaque(ctx, code), _unknown(ctx, rest[2:])])
    if ctx.scene.auto and rest:
        if rest[0].startswith("-m"):
            module, more = (rest[0][2:], rest[1:]) if rest[0][2:] else ("".join(rest[1:2]), rest[2:])
            if module in AUTO_MODULES or _own_module(ctx, module):
                return _auto_run(ctx, more)
        elif _own_script(ctx, rest[0]):
            return _auto_run(ctx, rest[1:])
    return _unknown(ctx, rest)


# ── «Авто»: код проекта без вопроса ─────────────────────────────────────────

def _scratched(ctx, real):
    return bool(ctx.scene.scratch) and not _network(real) and _under(real, ctx.scene.scratch)


def _own_script(ctx, word):
    """Файл кода проекта или своей временной папки: не инструмент прогона и не установленный пакет."""
    if word.startswith("-"):
        return False
    real = _full(word, ctx.cwd)[1]
    if _network(real) or not os.path.isfile(real):
        return False
    return _scratched(ctx, real) or _inside(ctx, real) and not (
        set(_segments(os.path.relpath(real, ctx.root))) & (set(brand.FOLDERS) | set(DEPS)))


def _own_module(ctx, module):
    if not re.fullmatch(r"\w+(\.\w+)*", module):
        return False
    parts = module.split(".")
    return any(_own_script(ctx, os.path.join(base, *parts) + ".py")
               or _own_script(ctx, os.path.join(base, *parts, "__main__.py")) for base in ("", "src"))


def _venv_python(ctx, name):
    path = _full(name, ctx.cwd)[0]                        # ссылка venv ведёт на системный Python: судится сама она
    return _under(path, ctx.root) and bool({".venv", "venv"} & set(_segments(os.path.relpath(path, ctx.root))))


def _auto_run(ctx, args):
    """Аргументы запуска: ключ и запретное — «нельзя», адрес и путь наружу — вопрос, остальное без вопроса."""
    refused = _unknown(ctx, args)
    if refused.verdict == "deny":
        return refused
    found = [_act(ctx)]
    for word in args:
        value = word.split("=", 1)[1] if "=" in word else word
        if re.match(r"-[a-zA-Z].", value):
            value = value[2:]
        if "://" in value:
            found.append(_ask("в аргументах адрес: это сеть"))
        elif value:
            real = _full(value, ctx.cwd)[1]
            if not (_inside(ctx, real) or _scratched(ctx, real)):
                found.append(_ask(OUTSIDE))
    return _worst(found)


def _code_path(ctx, path):
    """Полный путь, записанный в коде: в проекте и своей временной папке — можно, остальное — вопрос, ключ — «нельзя»."""
    drive = bool(re.match(r"[A-Za-z]:", path))
    if path.startswith("~") or _network(path) or drive != (os.name == "nt"):    # `/c/…` в коде Python — не диск C:
        return _ask(OUTSIDE)
    lexical, real = _full(path, ctx.cwd)
    if _is_key(lexical, real):
        return _deny(KEY_REFUSED)
    if _scratched(ctx, real):
        return ALLOW
    if not _inside(ctx, real):
        return _ask(OUTSIDE)
    kept = set(brand.FOLDERS) | {".git"}
    if any(kept & set(_segments(os.path.relpath(p, ctx.root))) for p in (lexical, real)):
        return _ask("в коде путь в папку прогона или .git/")
    return ALLOW


def _auto_code(ctx, code, args):
    found = [_act(ctx), _mentions(code), _auto_run(ctx, args)]
    if CODE_TOOLS.search(code):
        found.append(_deny("инструменты прогона из своего кода не зовут: ap.py — отдельной простой командой"))
    for literal in re.findall(r"""['"]([^'"\n]{1,200})['"]""", code):
        real = _full(literal, ctx.cwd)[1]
        if not _network(real) and os.path.isfile(real) and _is_key(real):
            found.append(_deny(KEY_REFUSED))
    found += [_code_path(ctx, match[2]) for match in CODE_PATHS.finditer(code)]
    if CODE_ASKS.search(code) or ctx.scene.role != "executor" and CODE_WRITES.search(code):
        found.append(_ask("в коде видны сеть, запуск программ, удаление, запись или выход из проекта"))
    return _worst(found)


# ── проверки проекта ────────────────────────────────────────────────────────

def _base(name):
    return re.sub(r"\.exe$", "", re.split(r"[\\/]", str(name))[-1].casefold())


def _outside(ctx, name):
    return os.path.isabs(shell.native(name)) and (
        not _inside(ctx, _full(name, ctx.cwd)[1]) or os.path.normcase(name) == os.path.normcase(sys.executable))


def _normal(ctx, words, folder):
    """Команда в одном виде для сравнения: `py -3 x.py` и `python x.py` — одно и то же, скрипт — полным путём."""
    name, rest = words[0], list(words[1:])
    script = lambda w: os.path.normcase(_full(w, folder)[1])
    plain = "/" not in name and "\\" not in name
    if PYTHON.fullmatch(_base(name)) and (plain or _outside(ctx, name)):
        while rest and re.fullmatch(r"-(3(\.\d+)?(-\d+)?|[BuIEsOq]|Xutf8)", rest[0]) or rest[:2] == ["-X", "utf8"]:
            del rest[:2 if rest[0] == "-X" else 1]
        if rest and not rest[0].startswith("-"):
            rest[0] = script(rest[0])
        return ["python"] + rest
    return [name if plain else script(name)] + rest


def _argument(word, previous):
    """Аргумент своего скрипта проверки: ключ, число после ключа или путь. Голое слово может быть целью,
    даже если такая папка есть на диске."""
    if word.startswith("-"):
        return not re.match(r"-+(ini|ins)", word, re.I)      # `--init` и `--install…` — уже не прогон тестов
    if word.isdigit():
        return previous.startswith("-")
    return ("/" in word or "\\" in word) and not word.startswith("@")


def _same_runner(mine, check):
    """`mine` — проверка `check` с другими аргументами того же запускателя тестов: другой код, подкоманда или цель — нет."""
    kinds = ["python" if PYTHON.fullmatch(_base(w)) else w for w in check]
    for i, word in enumerate(check):
        name = _base(word)
        if name in TEST_RUNNERS | FILE_RUNNERS and LAUNCHER.fullmatch("".join(w + " " for w in kinds[:i])):
            # у остальных новый ключ или `@файл` с ключами меняет дело: `tsc -init`, `mypy --ins`
            return mine[:i + 1] == check[:i + 1] and (name in TEST_RUNNERS or all(
                w in check[i + 1:] or not w.startswith(("-", "@")) for w in mine[i + 1:]))
    if kinds[0] in ("npm", "pnpm", "yarn"):                  # аргументы скрипту — только после `--`
        check = check if "--" in check else check + ["--"]
        start = len(check)
    else:
        if kinds[0] == "python":
            i = 1
            while i < len(check) and check[i].startswith("-") and not check[i].startswith(("-c", "-m")):
                i += 2 if check[i] in ("-W", "-X") else 1
            if check[i:i + 1] == ["-m"]:
                start = i + 2
            elif i < len(check) and not check[i].startswith("-"):
                start = i + 1                                # скрипт проекта
            else:
                return False
        elif os.path.isabs(check[0]) or _base(check[0]) in VERB_RUNNERS:
            start = 1
        else:
            return False                                     # make, docker, cargo…: только дословно
        while start < len(check) and re.fullmatch(r"\w[\w:-]*", check[start]):
            start += 1                                       # подкоманды из проверки — часть запускателя
    return mine[:start] == check[:start] and all(_argument(mine[i], mine[i - 1]) for i in range(start, len(mine)))


def _matches_check(ctx, words):
    if not _inside(ctx, ctx.cwd):
        return False
    mine = _normal(ctx, words, ctx.cwd)
    for check in ctx.scene.checks:
        for link in shell.split(check) or ():
            theirs = list(link.words)
            while theirs and ASSIGN.match(theirs[0]):
                del theirs[0]
            if not theirs:
                continue
            theirs = _normal(ctx, theirs, ctx.root)
            if mine == theirs or _same_runner(mine, theirs):
                return True
    return False


def _run_check(ctx, args):
    """Другие аргументы запускателя тестов: пути — внутри проекта, не ключи и не запретное."""
    found = [_act(ctx)]
    for word in args:
        value = word
        if word.startswith("-"):
            value = word.split("=", 1)[1] if "=" in word else (word[2:] if re.search(r"[/\\]", word) else "")
        elif ASSIGN.match(word):
            if re.search(r"[\s$%]", word):
                found.append(_ask("присваивание с командой в аргументе проверки"))
            value = word.split("=", 1)[1]
        if value:
            found.append(_operand(ctx, word) if getattr(word, "mask", False) else _read(ctx, value))
            why = _protected(ctx, *_full(value, ctx.cwd))
            if why:
                found.append(_deny(why))
    return _worst(found)


# ── ap.py ───────────────────────────────────────────────────────────────────

def _is_tool(ctx, word):
    """Инструмент Shopfloor: что угодно `.py` из папки прогона, `ap.py`/`controller.py` рядом с ядром или не найденный."""
    real = _full(word, ctx.cwd)[1]
    parts = _segments(real)
    if not parts:
        return False
    if parts[-1].endswith((".py", ".pyw", ".pyc")) and set(brand.FOLDERS) & set(parts[:-1]):
        return True
    return parts[-1] in ("ap.py", "controller.py") and (
        not os.path.isfile(real) or os.path.isfile(os.path.join(os.path.dirname(real), "run_core.py")))


def _tool_call(ctx, words):
    """→ (скрипт, аргументы), если это инструмент Shopfloor; для `-m` скрипт пустой."""
    name, args = words[0], words[1:]
    if not PYTHON.fullmatch(_base(name)):
        return (name, args) if _is_tool(ctx, name) else None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("-m"):
            module, rest = (arg[2:], args[i + 1:]) if len(arg) > 2 else (args[i + 1] if i + 1 < len(args) else "",
                                                                         args[i + 2:])
            return ("", rest) if module in ("ap", "controller") else None
        if arg == "-" or arg.startswith("-c"):
            return None
        if arg.startswith("-"):
            i += 2 if arg in ("-X", "-W") else 1
            continue
        return (arg, args[i + 1:]) if _is_tool(ctx, arg) else None
    return None


def _router(ctx, words):
    """Запуск маршрутизатора навыка: `python …/model_router.py` из папки прогона или навыка, `-m model_router`."""
    for i, word in enumerate(words[1:5], 1):
        if word == "-mmodel_router" or word == "model_router" and words[i - 1] == "-m":
            return True
        if _base(word) == "model_router.py":
            real = _full(word, ctx.cwd)[1]
            return (_is_tool(ctx, word) or not os.path.isfile(real)
                    or os.path.isfile(os.path.join(os.path.dirname(real), "run_core.py")))
    return False


def _said(scene, quote):
    return isinstance(quote, str) and bool(quote.strip()) and quote in scene.words


def _chose(scene, mode):
    return bool(mode.strip()) and any(str(w).strip().casefold() in (mode.casefold(), "mode=" + mode.casefold())
                                      for w in scene.words)


def _runs_line(cmd, pos):
    return cmd in RUNS_LINES or cmd == "stage" and "review" in pos[1:2] or cmd == "ticket" and "land" in pos[1:]


def _listed(role, cmd, pos, opt):
    if cmd not in AP_LISTS[role] or "check-update" in opt:
        return False
    if cmd == "stage":
        return len(pos) > 1 and pos[1] in STAGES[role]
    if cmd == "ticket":
        verbs = [p for p in pos[1:] if not re.fullmatch(r"F?\d+", p)]
        return len(verbs) == 1 and verbs[0] in TICKET_VERBS[role] and len(pos) > 2
    if cmd == "set":
        return all(p.partition("=")[0] in SET_KEYS for p in pos[1:])
    if cmd == "opus":
        return pos[1:] in (["propose"], ["status"])
    return not (cmd == "plan-models" and "apply" in opt)


def _ap(ctx, script, args, depth):
    import ap                                             # разбор опций — тот же, что в самой команде
    scene = ctx.scene
    legit = bool(script) and os.path.normcase(_full(script, ctx.cwd)[1]) in {
        os.path.normcase(os.path.realpath(p))
        for p in [os.path.join(ctx.root, f, "ap.py") for f in brand.FOLDERS] + [str(TOOLS / "ap.py")]}
    # эти три ap.py запускает раньше справки и пропускает только при `--help`: `-h` им не мешает
    helping = "--help" in args or args[:1] == ["help"] or (
        "-h" in args and args[:1] not in (["bootstrap"], ["doctor"], ["migrate"]))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            pos, opt, multi = ap.parse_args([str(a) for a in args])
    except SystemExit:
        pos, opt, multi = None, {}, {}
    if scene.role == "executor":
        if legit and pos and pos[0] == "check-bypass" and not helping:
            return ALLOW
        return _deny("исполнителю из ap.py доступна только check-bypass")
    if helping:
        return ALLOW if legit else _ask("это не ap.py этого проекта")
    if pos is None:
        return _ask("ap.py не поймёт эту команду")
    cmd = pos[0] if pos else ""
    if _runs_line(cmd, pos):
        return _deny("эта команда выполняет строку из файлов прогона: этапы, посадку, проверки и сдачу ведёт IDE")
    if "by-user" in opt and not all(_said(scene, q) for q in multi.get("by-user") or [""]):
        return _deny("слова для --by-user должны дословно совпадать со словами человека")
    modes = [p[5:] for p in pos[1:] if p.startswith("mode=")] if cmd == "set" else []
    if any(m != "manual" and not _chose(scene, m) for m in modes):
        return _deny("режим меняет только решение человека")
    if cmd == "answered" and (ctx.waiting or not ctx.wait):
        return _deny("это ожидание закрывает только пользователь кнопкой в окне" if ctx.wait and ctx.wait[0] in IDE_WAITS
                     else "`answered` — только после ответа пользователя на это самое ожидание")
    if cmd == "ask" and ctx.wait and not ctx.waiting and ctx.wait[0] in pos[1:]:      # иначе since и ответ остались бы прежними
        return _deny("на прошлый такой вопрос уже ответили: сначала закрой его отдельной командой `ap.py answered`, "
                     "потом спрашивай заново")
    if scene.role == "review":
        if cmd in REVIEW_NEVER or cmd == "ticket" and set(REVIEW_VERBS) & set(pos[1:]):
            return _deny("сдачу, прогон тестов и состояние тасков записывает IDE: просто кончи ход")
        if cmd == "blind" and not _round_open(ctx):
            return _deny("итог приёмки записывается один раз и только после вердикта, который передала IDE")
    approve = cmd == "opus" and pos[1:2] == ["approve"]
    if approve and "by-user" not in opt:
        return _deny("Opus подтверждает только пользователь: нужны его слова в --by-user")
    takes_words = (approve or (cmd == "ticket" and "reset" in pos)
                   or (cmd == "blocker" and pos[1:2] == ["confirm"])
                   or (cmd == "agents" and pos[1:2] == ["install-user"]))
    decided = (cmd == "answered" or ("by-user" in opt and takes_words)
               or (bool(modes) and len(modes) == len(pos) - 1 and any(m != "manual" for m in modes)))
    if ctx.waiting and cmd not in AP_READ:                # и со словами: они сказаны не об этом ожидании
        return _deny("сборка ждёт ответа пользователя: из ap.py проходят только status и await")
    found = []
    for key in AP_PATHS:
        found += [_read(ctx, part.strip()) for value in multi.get(key, []) for part in value.split(",") if part.strip()]
    found += [_write(ctx, value) for value in multi.get("output", [])]
    if cmd == "set":
        found += [_read(ctx, p.split("=", 1)[1]) for p in pos[1:]
                  if p.startswith(("briefFile=", "memoryFile=")) and p.split("=", 1)[1]]
    for command in multi.get("command", []):              # `--command` — это тоже команда
        inner = _shell(ctx, command, depth + 1)
        if inner.verdict == "deny":
            return inner
    for model in multi.get("model", []):
        if "fable" in model.casefold() or (is_opus_model(model) and not scene.opus):
            return _deny("Opus — только по подтверждению пользователя, Fable — никогда")
    if not legit:
        found.append(_ask("это не ap.py этого проекта"))
    elif not decided and not _listed(scene.role, cmd, pos, opt):
        found.append(_ask("этой команды ap.py нет в списке роли"))
    if any(getattr(a, "mask", False) for a in args):
        found.append(_ask("маска в команде ap.py"))
    return _worst(found)


# ── команда оболочки ────────────────────────────────────────────────────────

def _command(ctx, words, piped, depth):
    """Одна программа с аргументами."""
    if depth > 3:
        return _ask("слишком глубоко вложенная команда")
    name, args = words[0], words[1:]
    base = _base(name)
    if base == "rtk":                                      # прокси экономии токенов: суть — в том, что за ним
        flags = 0
        while flags < len(args) and args[flags].startswith("-"):
            flags += 1
        rest = list(args[flags:])
        found = [_ask("rtk запускает другую команду")] if flags or not rest or rest[0] in (
            "proxy", "test", "err", "summary", "env") else []
        if rest[:1] and rest[0] in ("proxy", "test", "err", "summary"):
            del rest[0]
        elif rest[:1] and rest[0] in ("read", "grep"):
            rest[0] = {"read": "cat", "grep": "rg"}[rest[0]]
        return _worst(found + ([_command(ctx, rest, piped, depth + 1)] if rest else []))
    if base in WRAPPERS:
        if base == "command" and args[:1] and args[0] in ("-v", "-V"):
            return ALLOW
        found = [_ask("команда запускает другую команду"), _unknown(ctx, args)]
        # где кончаются ключи обёртки, не гадаем: проверяется каждый хвост
        found += [_command(ctx, args[i:], piped, depth + 1) for i, a in enumerate(args[:12])
                  if not a.startswith("-") and not ASSIGN.match(a)]
        if base == "xargs" and any(_base(a) in READERS | set(SEARCHERS) for a in args):
            found.append(_search(ctx, ["."]))
        return _worst(found)
    if base in SHELLS:
        if ctx.scene.auto and base in ("sh", "bash") and args and _own_script(ctx, args[0]):
            return _auto_run(ctx, args[1:])
        found = [_ask("оболочка внутри команды"), _unknown(ctx, args)]
        if base == "eval":
            found.append(_shell(ctx, " ".join(args), depth + 1))
        else:
            for i, arg in enumerate(args):
                if re.fullmatch(r"-[a-z]*c|/[ck]|-Command", arg, re.I) and i + 1 < len(args):
                    if base in ("cmd", "powershell", "pwsh"):
                        found.append(_opaque(ctx, " ".join(args[i + 1:])))
                    else:
                        found.append(_shell(ctx, args[i + 1], depth + 1))
                    break
        return _worst(found)
    if base in AGENTS:
        if ctx.scene.role == "executor":
            return _deny("исполнителю субагенты запрещены")
        return _worst([_ask("запуск другой программы-агента"), _unknown(ctx, args)])
    if ctx.scene.role in ("planner", "review") and PYTHON.fullmatch(base) and _router(ctx, words):
        return _deny(ROUTER_REFUSED)                       # человека не спрашиваем: агенту это не нужно
    tool = _tool_call(ctx, words)
    if tool:
        return _ap(ctx, tool[0], tool[1], depth)
    plain = "/" not in name and "\\" not in name
    if base not in READERS | LISTERS | set(SEARCHERS) | set(CHANGERS) | {"git", "find", "sed", "cd"} \
            and _matches_check(ctx, words):
        return _run_check(ctx, args)
    result = _known(ctx, base, args, piped)
    if not plain and not (PYTHON.fullmatch(base) and _outside(ctx, name)):
        if ctx.scene.auto:
            if PYTHON.fullmatch(base) and _venv_python(ctx, name):
                return result
            if name.casefold().endswith(AUTO_SCRIPTS) and _own_script(ctx, name):
                return _auto_run(ctx, args)
        result = _worst([_ask("программа названа путём, а не из PATH"), result, _unknown(ctx, [name])])
    return result


def _known(ctx, base, args, piped):
    args = _long(args, LONG.get(base, ()))
    if base in ("cd", "pushd"):
        return _operand(ctx, args[-1], True) if args else _ask(OUTSIDE)
    if ctx.scene.auto:                                     # скрипты проекта не на Python
        if base == "node" and args and _own_script(ctx, args[0]):
            return _auto_run(ctx, args[1:])
        if (base in ("npm", "pnpm", "yarn") and (args[:1] in (["test"], ["start"]) or args[:1] == ["run"] and args[1:])
                and os.path.isfile(os.path.join(ctx.cwd, "package.json"))):
            return _auto_run(ctx, args[1:])
    if base == "git":
        return _git(ctx, args)
    if base in SEARCHERS:
        return _grep(ctx, base, args, piped)
    if base == "find":
        return _find(ctx, args)
    if base == "sed":
        return _sed(ctx, args)
    if base in READERS:
        return _reader(ctx, base, args)
    if base in LISTERS:
        return _reader(ctx, base, args, names=True)
    if base in SILENT:
        return ALLOW
    if base == "date":
        return _date(ctx, args)
    if base in CHANGERS:
        return _change(ctx, base, args)
    if PYTHON.fullmatch(base):
        return _python(ctx, args)
    return _unknown(ctx, args)


def _link(ctx, words, piped, depth):
    found = []
    while words and ASSIGN.match(words[0]):
        name, value = ASSIGN.match(words[0])[1], words[0].split("=", 1)[1]
        # разделитель списка путей: `;` или `:`, но не после буквы диска
        ours = ctx.scene.auto and name == "PYTHONPATH" and all(
            _inside(ctx, _full(p, ctx.cwd)[1])
            for p in re.split(r";|(?<!^[A-Za-z])(?<![;:][A-Za-z]):", value) if p)
        if name not in SAFE_ENV and not ours:
            found.append(_ask("переменная окружения перед командой"))
        words = words[1:]
    return _worst(found + [_command(ctx, words, piped, depth) if words else _ask("присваивание")])


def _calls_tool(ctx, words):
    """Зовёт ли звено инструмент Shopfloor — и за присваиваниями, обёртками и `rtk`."""
    for i, word in enumerate(words):
        if _tool_call(ctx, words[i:]):
            return True
        if not (ASSIGN.match(word) or word.startswith("-") or word.isdigit()
                or _base(word) in WRAPPERS | {"rtk", "proxy", "test", "err", "summary"}):
            break
    return False


def _shell(ctx, command, depth=0):
    try:
        links, substitutions = shell.scan(command)
    except shell.Unclear:
        return _opaque(ctx, command)
    if not links or depth > 3:
        return _ask("пустая или слишком вложенная команда")
    found, here, fed = [], ctx, False
    for i, link in enumerate(links):
        piped = i > 0 and links[i - 1].op == "|"
        for target in link.targets:
            found.append(_ask("куда пишется вывод, заранее не видно") if target.mask or shell.SUB in target
                         else ALLOW)
            found.append(_write(here, target))
        found.append(_link(here, list(link.words), piped, depth))
        words = link.words
        if len(links) > 1:
            if "ask" in words and any(_is_tool(here, w) for w in words):
                found.append(_deny(ASK_ALONE))
            elif _calls_tool(here, words):
                found.append(_deny(ONE_BY_ONE))
        if words[0] in ("cd", "pushd") and len(words) > 1:
            there = _full(words[-1], here.cwd)[1]
            # остальные части судятся из новой папки: переход должен случиться наверняка и в этой же оболочке
            if len(links) > 1 and (piped or link.op in ("|", "||") or i > 0 and links[i - 1].op == "||"
                                   or _network(there) or not os.path.isdir(there)):
                found.append(_ask("после такого `cd` не понять, где пойдут остальные части: убери его"))
            here = here._replace(cwd=there)
        fed = fed or (piped and len(words) == 1 and (_base(words[0]) in SHELLS
                                                     or bool(PYTHON.fullmatch(_base(words[0])))))
    if any(s.startswith("$(") for s in substitutions):
        found.append(_ask("подстановка в команде"))
    if fed:                                                # оболочка исполняет то, что ей передали по трубе
        found.append(_opaque(ctx, command))
    return _worst(found)


# ── решение ─────────────────────────────────────────────────────────────────

def _read_tool(ctx, tool, data):
    if tool in ("Read", "NotebookRead"):
        path = data.get("file_path") or data.get("notebook_path")
        return _read(ctx, path) if isinstance(path, str) else _ask("не назван файл")
    path = data.get("path") or "."
    if tool == "LS":
        return _read(ctx, path, True)
    if tool == "Glob":
        found = [_read(ctx, path, True)]
        for pattern in _braces(str(data.get("pattern") or "")):
            if os.path.isabs(shell.native(pattern)) or ".." in pattern:
                prefix = re.split(r"[*?\[{]", pattern)[0]
                found.append(_read(ctx, os.path.join(_full(path, ctx.cwd)[0], shell.native(prefix or ".")), True))
                if ".." in pattern[len(prefix):]:            # после маски `..` ведёт неизвестно куда
                    found.append(_ask(OUTSIDE))
        return _worst(found)
    globs = re.findall(r"(?:\{[^{}]*\}|[^\s,{}])+", str(data.get("glob") or ""))
    types = (str(data["type"]),) if data.get("type") else ()
    return _search(ctx, [path], _Filter(globs=tuple(globs), types=types))


# Приёмка. Точная грамматика разрешённого: чего в ней нет целиком — «нельзя», а не вопрос. Новую форму — только с тестом.
BLIND_FORMS = ("ls, cat, head, tail, wc, grep по своей копии (пути — относительные); npm install, npm ci, npm test, npm start, "
               "npm run <имя>; pip install -r <файл копии>, pip install -e .; python <файл копии> с простыми аргументами "
               "(без подстановок и путей наружу), python -m pytest, python -m unittest, pytest; cargo test, cargo build, cargo run; go test ./...; "
               "curl [-s -i -S] http://localhost:<порт>/<путь>; команда проверки из задания — дословно. "
               "Цепочку через `;`, `&&`, `||` и `|` — можно, если каждая часть из этого списка. Без присваиваний, обёрток и "
               "подстановок; перенаправления — только `2>/dev/null`, `>/dev/null` и `2>&1`")
BLIND_RUN = "приёмка ставит зависимости или запускает код своей копии"
# читающие программы и их ключи без значения; `grep -R` ходит по ссылкам наружу, поэтому его здесь нет
BLIND_READ = {"ls": r"-[1aAhlR]+", "cat": r"-n", "head": r"-[nc]|-[nc]?\d+", "wc": r"-[clmw]+",
              "grep": r"-[cEFhHiIlnorvwx]+"}
BLIND_READ["tail"] = BLIND_READ["head"]
BLIND_RUNS = frozenset(tuple(c.split()) for c in (
    "npm install", "npm ci", "npm test", "npm start", "pip install -e .", "pytest", "python -m pytest",
    "python -m unittest", "cargo test", "cargo build", "cargo run", "go test ./..."))
BLIND_WORD = r"""'[^'\n]*'|"[^"\\$`\n]*"|[\w./:=@+,%-]+"""       # целое слово, без того, что bash раскрывает
BLIND_LINE = re.compile(r"(?:%s)(?:[ \t]+(?:%s))*" % (BLIND_WORD, BLIND_WORD))
BLIND_REDIRECTS = re.compile(r"(?:[ \t]+(?:2>&1|2?>[ \t]*/dev/null))+\Z")
# имя в пути — без пробелов и `=,;+~\\`; `@` — только у вложенной папки (`node_modules/@types`)
BLIND_PATH = re.compile(r"(?:(?:[A-Za-z]:)?/)?(?:[\w.()\[\]-]+(?:/@?[\w.()\[\]-]+)*/?)?")
BLIND_URL = re.compile(r"http://localhost:\d+(/[\w./%?=&+-]*)?")
BLIND_GLOB = re.compile(r"(?:[\w .*?!@+,/-]|\[[\w-]+\])*")          # в наборе `[…]` — ни точки, ни `/`, ни отрицания


def _own(ctx, word):
    """Путь, который приёмке можно читать: относительный — в копии, временной папке или навыке; полный (и всё с `:`) —
    только в двух последних."""
    if not BLIND_PATH.fullmatch(word) or re.search(r"(^|/)\.\.+(/|$)", word):
        return False
    full = word.startswith("/") or ":" in word
    real = _full(word, ctx.cwd)[1]
    roots = (ctx.scene.scratch, SKILL, *ctx.scene.readable, "" if full else ctx.root)
    return not _network(real) and any(_under(real, p) for p in roots if p)


def _copy_file(ctx, word):
    """Файл самой копии, названный относительным путём."""
    real = _full(word, ctx.cwd)[1]
    return not word.startswith("-") and _own(ctx, word) and _inside(ctx, real) and os.path.isfile(real)


def _blind_arg(ctx, word):
    """Простой аргумент запуска своей копии: не адрес и не путь наружу."""
    value = word.split("=", 1)[-1]
    if re.match(r"-[a-zA-Z].", value):
        value = value[2:]
    if "://" in value or value.startswith("~") or re.search(r"(^|[/\\])\.\.([/\\]|$)", value):
        return False
    real = _full(value or ".", ctx.cwd)[1]
    if re.match(r"[A-Za-z]:|[/\\]", value):                 # полный путь — только своя временная папка
        return _scratched(ctx, real)
    return _inside(ctx, real) or _scratched(ctx, real)


def _deps_kept(ctx, command):
    """Согласие — на зависимости проекта: перед установкой их файлы должны быть такими, какими пришли в копию."""
    words = command.split()
    if "pip" in words[:1] and "install" in words:
        names = words[words.index("-r") + 1:][:1] if "-r" in words else ["setup.py", "setup.cfg", "pyproject.toml"]
    elif words[:2] in (["npm", "install"], ["npm", "ci"]):
        names = ["package.json"]
    else:
        return True
    names = [n.strip("'\"") for n in names]
    try:
        done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", ctx.cwd, "status", "--porcelain", "--ignored",
                               "--", *names], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return not done.returncode and not done.stdout.strip()


def _parts(command):
    return [p.strip() for p in shell.pieces(command)[::2] if p.strip()]


def _granted(ctx, command):
    """→ `allow` — чтение копии, `ask` — установка, проверка и запуск, None — такой команды в грамматике нет. Цепочка
    судится по частям, решает самая строгая; `cd` в списке нет, так что все части идут из одной папки."""
    if not _inside(ctx, ctx.cwd):
        return None
    command = command.strip()
    if command in (c.strip() for c in ctx.scene.checks):
        return _ask(BLIND_RUN)
    found = [_granted_part(ctx, part) for part in _parts(command)]
    return _worst(found) if found and None not in found else None


def _granted_part(ctx, command):
    if command in (c.strip() for c in ctx.scene.checks):
        return _ask(BLIND_RUN)
    line = BLIND_REDIRECTS.sub("", command)
    if not BLIND_LINE.fullmatch(line):
        return None
    words = [w[1:-1] if w[0] in "'\"" else w for w in re.findall(BLIND_WORD, line)]
    name, args = words[0], words[1:]
    if name in BLIND_READ:
        paths = [a for a in args if not a.startswith("-")][name == "grep":]      # первое слово grep — шаблон, а не путь
        keys = all(re.fullmatch(BLIND_READ[name], a) for a in args if a.startswith("-"))
        return ALLOW if keys and all(_own(ctx, p) for p in paths) else None
    if words[:2] == ["py", "-3"]:
        words = ["python", *words[2:]]
    elif name == "python3":
        words[0] = "python"
    urls = [a for a in words[1:] if not re.fullmatch(r"-[siS]+", a)]
    known = (tuple(words) in BLIND_RUNS
             or words[:-1] == ["npm", "run"] and re.fullmatch(r"\w[\w:.-]*", words[-1])
             or words[:1] == ["python"] and len(words) > 1 and _copy_file(ctx, words[1])
             and all(_blind_arg(ctx, w) for w in words[2:])
             or words[:-1] == ["pip", "install", "-r"] and _copy_file(ctx, words[-1])
             or words[0] == "curl" and urls and all(map(BLIND_URL.fullmatch, urls)))
    return _ask(BLIND_RUN) if known else None


def _own_glob(ctx, data):
    """Маска инструмента Glob не выходит из копии: ни `..`, ни полного пути, ни ссылки наружу в её начале."""
    base = str(data.get("path") or ".")
    return all(BLIND_GLOB.fullmatch(p) and not re.search(r"\.\.|^\s*/", p)
               and _read(ctx, os.path.join(base, re.split(r"[*?\[]", p)[0] or "."), True) == ALLOW
               for p in _braces(str(data.get("pattern") or "")))


def _blind(scene, tool, data):
    """Слепая приёмка: запреты исполнителя в своей копии, а сверх них — только грамматика. За пределы копии не выпускает и
    человек — там план, поэтому всё непонятное — «нельзя»."""
    if tool == "Skill":
        return _deny("приёмка навыки не вызывает")
    scene = scene._replace(role="executor")
    got = _decide(scene, tool, data)
    if got.verdict == "deny":
        return got
    if tool == "Bash":
        granted = _granted(_context(scene), str(data.get("command") or ""))
        if granted:                                        # запреты уже проверены: согласие снимает только вопрос
            if scene.granted and granted.verdict == "ask":
                if all(_deps_kept(_context(scene), p) for p in _parts(str(data.get("command") or ""))):
                    return ALLOW
                return _ask("файл зависимостей изменён после копирования проекта: согласие на карточке было не на него")
            return _worst([granted, got])
    elif tool not in SHELL_TOOLS and got.verdict == "allow" and (tool != "Glob" or _own_glob(_context(scene), data)):
        return got
    return _deny("приёмка работает только в своей копии проекта. Bash — команды из списка: %s. Файлы — Read, Grep, "
                 "Glob, Write" % BLIND_FORMS)


def _context(scene):
    root = os.path.realpath(scene.root)
    scene = scene._replace(scratch=scene.scratch and os.path.realpath(scene.scratch),
                           readable=tuple(os.path.realpath(p) for p in scene.readable if p))
    return _Ctx(scene, root, os.path.realpath(os.path.join(root, shell.native(scene.cwd))))


def _decide(scene, tool, data):
    if scene.role not in ROLES or not isinstance(data, dict):
        return _ask("неизвестная роль или запрос")
    ctx = _context(scene)
    scene, executor = ctx.scene, scene.role == "executor"
    wait = None if executor else waiting(ctx.root)
    answered = wait and wait[0] not in IDE_WAITS and wait in [tuple(a) for a in scene.answers]
    ctx = ctx._replace(wait=wait, waiting=bool(wait and not answered))
    if tool in SHELL_TOOLS:
        command = data.get("command")
        if not isinstance(command, str) or not command.strip():
            return _ask("пустая команда")
        if not executor and (tool == "Monitor" or data.get("run_in_background")) and re.search(
                r"(?<![\w-])ap\.py\b.*\bask\b", command, re.S):      # следующая команда обогнала бы запись ожидания
            return _deny(ASK_ALONE)
        return _shell(ctx, command)
    if tool == "PowerShell":                              # другой синтаксис: без вопроса не проходит
        return _opaque(ctx, str(data.get("command") or ""))
    if tool in READ_TOOLS:
        return _read_tool(ctx, tool, data)
    if tool in WRITE_TOOLS:
        path = data.get("file_path") or data.get("notebook_path")
        return _write(ctx, path) if isinstance(path, str) else _ask("не назван файл")
    if tool in AGENT_TOOLS:
        if executor:
            return _deny("исполнителю субагенты запрещены")
        if tool == "Workflow":                             # модели внутри скрипта не видны: прошли бы Opus и Fable
            return _deny("Workflow не запускается: его модели не проверить, субагента зови через Agent")
        if str(data.get("subagent_type") or "").strip().casefold() == "fork":      # model он не слушает
            return _deny("fork не запускается: он идёт на модели родителя; выбери другой subagent_type")
        if str(data.get("isolation") or "").strip().casefold() == "remote":
            return _deny("isolation remote не запускается: облачного субагента не остановить и расхода его не видно")
        model = data.get("model")
        if not model and tool != "SendMessage":            # без model субагент наследует модель сессии (бывает Opus)
            return _deny("укажи model явно: haiku или sonnet")
        if model and not is_allowed_subagent_model(model):    # scene.opus — модель самой сессии, не субагентов
            return _deny("субагенту — только haiku или sonnet: Opus подтверждён не для него, Fable — никогда")
        return _act(ctx)
    if tool == "Skill":
        return _ask("исполнитель навыки не вызывает") if executor else _act(ctx)
    if tool == "AskUserQuestion":
        return _deny("спросить некого: верни NEEDS_CONTEXT") if executor else ALLOW
    if tool in HARMLESS_TOOLS:
        return ALLOW
    return _ask("незнакомый инструмент")


def decide(scene, tool, data):
    """Одно решение на запрос агента: `Decision(allow|ask|deny, причина словами)`."""
    blind = scene.role == "acceptance"
    try:
        return (_blind if blind else _decide)(scene, tool, data)
    except Exception:                                      # сбой разбора не разрешение
        return (_deny if blind else _ask)("запрос не разобран")


# ── второй слой: настройки сессии и правила проекта ─────────────────────────

def session_settings(role, hook_command):
    """Словарь для `--settings`: хук зовёт `decide`, `deny` и `ask` страхуют его сбой."""
    if role not in ROLES:
        raise ValueError("неизвестная роль")
    keys = [".env", "*.pem", "*.key", *KEY_NAMES] + [".env." + x for x in (       # без `.env.*`: задел бы .env.example
        "local", "development", "development.local", "production", "production.local", "staging", "test", "dev", "prod")]
    homes = ["~/.ssh/**"] + ["~/%s/**" % f for f in brand.FOLDERS]
    deny = ["%s(%s)" % (kind, p) for kind in ("Read", "Edit") for p in ["**/" + k for k in keys] + homes]
    writes = ["**/.git/**", "**/.claude/**", "~/.claude/**", "~/.gitconfig", "~/.config/git/**"]
    for folder in brand.FOLDERS:
        writes += ["**/%s/state.js" % folder, "**/%s/*.py" % folder, "**/%s/**/*.py" % folder]
    if role in ("executor", "acceptance"):
        writes += ["**/%s/**" % f for f in brand.FOLDERS]
        deny += ["Agent", "Task"] + ["Skill"] * (role == "acceptance")
    deny += ["Workflow", "Agent(fork)"] + ["Edit(%s)" % p for p in writes]
    ask = ["%s(*%s*)" % (tool, name) for tool in ("Bash", "PowerShell", "Monitor") for name in ("ap.py", "controller.py")]
    ask += ["Bash(*git push*)", "Bash(*git commit*)"]
    return {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": hook_command,
                                                                 "timeout": 60}]}]},
            "permissions": {"deny": deny, "ask": ask}}


def project_rules(project):
    """Что разрешает `.claude/settings.json` проекта; не читается или не JSON — ValueError."""
    path = Path(project) / ".claude" / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return Rules((), False)
    except (OSError, ValueError) as exc:
        raise ValueError("%s не читается: %s" % (path.name, type(exc).__name__)) from exc
    if not isinstance(data, dict):
        raise ValueError("settings.json — не объект")
    permissions = data.get("permissions")
    allow = permissions.get("allow") if isinstance(permissions, dict) else None
    return Rules(tuple(str(x) for x in allow) if isinstance(allow, list) else (), bool(data.get("disableAllHooks")))
