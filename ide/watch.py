"""Снимки и сверка IDE (spec §3): исполнитель не должен менять то, чем его проверяют.

`take` — до исполнителя, `compare` — сразу после, до любой команды git, кроме `config --list` и `rev-parse`.
Настройки git и хуки сверяет ядро (`land_guard`), здесь — `HEAD` и ветки, `.git/info`, `.claude/`, `.shopfloor/`
и папка IDE. Копии файлов `.shopfloor/` лежат в `<папка IDE>/before` под своим отпечатком: `restore` берёт только
сошедшиеся со снимком. Для планировщика, ревью и приёмки (`take(…, role)`) в снимке ещё код проекта; файлы прогона первые
две меняют законно, приёмка — нет. shortcut: state.js при них не сверяется — подмену из запущенных ими тестов от записи ap.py не отличить.
"""
import contextlib
import difflib
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import NamedTuple

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import land_guard  # noqa: E402
import rights  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402
import state_io  # noqa: E402
from home import closed_file  # noqa: E402

# что в `.shopfloor/` меняется само; только верхний уровень, и код под таким именем всё равно сверяется
MOVING = re.compile(r"state\.lock|history-cache\.json|run-log(\.\d+)?\.jsonl|run-log\.fail|serve\.[^/]*")
CODE_COPIES = "code.zip"                    # в `before`: код проекта для показа разницы
DIFF_MAX, DIFF_LINES = 200_000, 400         # байт в файле и строк разницы на файл; больше — без показа


class WatchError(Exception):
    pass


class Changes(NamedTuple):
    ask: list               # настройки git, хуки, `.claude/`, код проекта (роль без кода): принять или отклонить
    fatal: list             # `.shopfloor/` и папка IDE: принять нельзя
    commits: list           # `HEAD`, ветки, stash: продолжить или остановить


# ── файлы ───────────────────────────────────────────────────────────────────

def link_target(path):
    """Цель символической ссылки или junction; не ссылка — None."""
    try:
        return os.readlink(path)
    except (OSError, ValueError):
        return None


def write_file(path, data, mode=None):
    """Записать целиком и на диск: временный файл рядом и замена, поверх ссылки — сама ссылка."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if mode is not None:
            os.chmod(temp, mode)
        if os.name == "nt" and os.path.isfile(path):
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)     # поверх «только чтение» Windows не заменяет
        state_io.replace_with_retry(temp, path)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temp)


def remove_path(path):
    """Убрать файл, ссылку (не то, на что она ведёт) или пустую папку."""
    act = os.rmdir if os.path.isdir(path) and link_target(path) is None else os.unlink
    try:
        act(path)
    except PermissionError:
        if os.name != "nt" or link_target(path) is not None:
            raise
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        act(path)


def _mark(path):
    """→ (отметка файла «f:права:sha256», содержимое); нечитаемый и не обычный файл — («?», None)."""
    try:
        info = os.stat(path)
        if stat.S_ISREG(info.st_mode):                       # FIFO: открытие зависло бы
            with open(path, "rb") as f:
                data = f.read()
            return "f:%o:%s" % (info.st_mode & 0o777, hashlib.sha256(data).hexdigest()), data
    except OSError:
        pass
    return "?", None


def content(mark):
    """sha256 из отметки обычного файла; ссылка, папка, нечитаемое и отсутствие — None."""
    return mark.rsplit(":", 1)[1] if mark and mark.startswith("f:") else None


def current(path):
    """sha256 обычного файла сейчас; нет такого — None."""
    return content(_mark(path)[0])


def _moving(rel, path):
    return bool(MOVING.fullmatch(rel)) and not rel.lower().endswith(land_guard.CODE_SUFFIXES) and not os.path.isdir(path)


def _tree(root, skip=lambda rel, path: False, keep=None, through=False):
    """{путь от `root`: отметка}, «.» — сам корень. Ссылки и junction не обходятся; ссылка-корень — только с
    `through`. `keep(путь, sha256, содержимое)` — сохранить копию файла."""
    found = {}

    def visit(path, rel):
        target = link_target(path)
        if target is not None:
            found[rel] = "l:%s:%s" % (target, _mark(path)[0] if os.path.isfile(path) else "")
            if not (through and rel == "."):
                return
        elif os.path.isdir(path):
            found[rel] = "d"
        else:
            if os.path.lexists(path):
                found[rel], data = _mark(path)
                if keep and data is not None:
                    keep(rel, content(found[rel]), data)
            return
        try:
            names = sorted(os.listdir(path))
        except OSError:
            found[rel] = "?"
            return
        for name in names:
            child = name if rel == "." else rel + "/" + name
            if not skip(child, os.path.join(path, name)):
                visit(os.path.join(path, name), child)
    visit(str(root), ".")
    return found


def _drop(path):
    """Убрать свою старую папку копий; подложенная на её место ссылка убирается сама, без цели."""
    if link_target(path) is not None or os.path.isfile(path):
        os.unlink(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


# ── снимок ──────────────────────────────────────────────────────────────────

def _rev(project, *args):
    """`git rev-parse` — чужих программ не запускает. → строки; отказ git — пусто."""
    r = subprocess.run(["git", "-C", project, "rev-parse", *args], capture_output=True, timeout=60)
    return r.stdout.decode("utf-8", "surrogateescape").splitlines() if r.returncode == 0 else []


def _refs(project):
    return {"head": "".join(_rev(project, "-q", "--verify", "HEAD")),
            "branch": "".join(_rev(project, "-q", "--verify", "--symbolic-full-name", "HEAD")),
            "branches": dict(zip(_rev(project, "--symbolic-full-name", "--branches"), _rev(project, "--branches"))),
            "stash": "".join(_rev(project, "-q", "--verify", "refs/stash"))}


def _info(project):
    """`.git/info`: прячет файлы и меняет то, что git с ними делает, а ядро это не сверяет."""
    folder = os.path.join(project, "".join(_rev(project, "--git-common-dir")), "info")
    return {name: _mark(os.path.join(folder, name))[0] for name in ("exclude", "attributes")
            if os.path.lexists(os.path.join(folder, name))}


def _claude(project):
    return _tree(os.path.join(project, ".claude"), through=True)


def _ide(home):
    found = _tree(home, lambda rel, path: rel == "state.lock", through=True)
    if os.path.lexists(closed_file()):                      # общий список закрытых папок лежит рядом
        found["../closed.txt"] = _mark(closed_file())[0]
    return found


# ── код проекта: для ролей, которые его не пишут ────────────────────────────

def _ignored(project, prefix):
    """Что в проекте игнорируется само, папки — с `/` на конце; папку, где лишь всё содержимое игнорируется, git так
    не называет (`ls-files --directory` назвал бы). `prefix` — путь проекта в репозитории: `status` считает пути от его
    корня. Зовётся только до агента. Сбой git — OSError."""
    r = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", project, "status", "-z",
                        "--porcelain=v1", "--ignored=matching", "--untracked-files=all", "--ignore-submodules=all",
                        "--no-renames"], capture_output=True, timeout=600)
    if r.returncode:
        raise OSError("git status не отвечает")
    start = b"!! " + os.fsencode(prefix)
    return [os.fsdecode(p[len(start):]) for p in r.stdout.split(b"\0") if p.startswith(start)]


def _code(project, skipped, keep=None):
    """Отметки файлов проекта, кроме разрешённого этим ролям, `.git/`, папок со своей сверкой и `skipped`."""
    own = {os.path.normcase(n) for n in (".git", ".claude", *rights.ROLE_PATHS)}

    def skip(rel, path):
        if os.path.normcase(rel) in own or rel.rsplit("/", 1)[-1] == ".git":
            return True
        folder = os.path.isdir(path) and link_target(path) is None
        return (rel + "/" if folder else rel) in skipped
    return {rel: mark for rel, mark in _tree(project, skip, keep).items() if mark != "d"}


def _take_code(project, copies, info):
    """Часть снимка о коде. Игнорируемое сейчас не сверяется; правила игнорирования запоминаются: `.gitignore` роль
    менять вправе, но спрятать за ним новый код — нет. Правила записаны путями от корня репозитория: они есть и выше
    проекта."""
    found = _rev(project, "--show-prefix")                  # в корне — пустая строка
    if not found:
        raise OSError("git rev-parse не отвечает")
    prefix, rules, saved = found[0], {}, set()
    skipped, parts = _ignored(project, prefix), prefix.split("/")[:-1]
    with zipfile.ZipFile(copies / CODE_COPIES, "w") as box:
        def keep(rel, sha, data, start=prefix):
            rule = rel.rsplit("/", 1)[-1] == ".gitignore" or rel == ".git/info/exclude"
            if rule:
                rules[start + rel] = sha
            if sha not in saved and (rule or len(data) <= DIFF_MAX and not rights._key_name(rel.rsplit("/", 1)[-1].casefold())):
                saved.add(sha)
                box.writestr(sha, data)
        code = _code(project, set(skipped), keep)
        above = [("/".join([*parts[:i], ".gitignore"]), os.path.join(project, *[".."] * (len(parts) - i), ".gitignore"))
                 for i in range(len(parts) + 1)]
        for rel, path in (*above, (".git/info/exclude", info)):
            mark, data = _mark(path)
            if data is not None:
                keep(rel, content(mark), data, "")
    return {"code": code, "skipped": skipped, "rules": rules, "prefix": prefix}


def _was_ignored(box, rules, prefix, paths):
    """Какие из `paths` проекта игнорировались бы по правилам из снимка: они выкладываются в пустой репозиторий."""
    if not paths:
        return set()
    with tempfile.TemporaryDirectory() as folder:
        def git(*args, codes=(0,), data=None):
            r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", folder, *args], input=data, capture_output=True,
                               timeout=600)
            if r.returncode not in codes:
                raise OSError("git %s не отвечает" % args[0])
            return r.stdout
        git("init", "-q", "--template=")
        for rel, sha in rules.items():
            write_file(os.path.join(folder, *rel.split("/")), box.read(sha))
        start = b"./" + os.fsencode(prefix)                 # `./`: имя с `:` — не шаблон
        out = git("check-ignore", "--no-index", "-z", "--stdin", codes=(0, 1),
                  data=b"".join(start + os.fsencode(p) + b"\0" for p in paths))
    return {os.fsdecode(p[len(start):]) for p in out.split(b"\0") if p}


def _diff(old, new):
    """Разница двух содержимых строками; секреты скрыты до разбивки и обрезки."""
    if old is None or new is None or max(len(old), len(new)) > DIFF_MAX or b"\0" in old + new:
        return "содержимое не показано: файл большой, не текстовый или не обычный"
    old, new = (run_core.mask_secrets(x.decode("utf-8", "replace")).splitlines() for x in (old, new))
    rows = list(difflib.unified_diff(old, new, "было", "стало", lineterm=""))
    if len(rows) > DIFF_LINES:
        rows[DIFF_LINES:] = ["… и ещё строк: %d" % (len(rows) - DIFF_LINES)]
    return "\n".join(rows or ["разница только в скрытом значении секрета или в концах строк"])


def _code_changes(project, home, before):
    old, new = before["code"], _code(project, set(before["skipped"]))
    moved = sorted(k for k in {*old, *new} if old.get(k) != new.get(k))
    if not moved:
        return []
    out = []
    with zipfile.ZipFile(home / "before" / CODE_COPIES) as box:
        hidden = _was_ignored(box, before["rules"], before["prefix"], [k for k in moved if k not in old])
        for rel in moved:
            if rel in hidden:
                continue
            line = _delta("код проекта", {k: v for k, v in old.items() if k == rel},
                          {k: v for k, v in new.items() if k == rel})[0]
            if rel not in new:
                out.append(line)
                continue
            sha, now = content(old.get(rel)), content(new[rel])
            if sha and sha == now:
                shown = "содержимое то же: сменились права файла"
            elif rights._key_name(rel.rsplit("/", 1)[-1].casefold()):
                shown = "содержимое не показано: файл ключей"
            else:                                           # у ссылки содержимое — чужого файла: его не читаем
                was = b"" if rel not in old else box.read(sha) if sha in box.namelist() else None
                shown = _diff(was, _mark(os.path.join(project, rel))[1] if now else None)
            out.append(line + "\n" + shown)
    return out


def _pycache(project):
    """Файлы кэша байт-кода проекта и `.shopfloor/`, пути через `/`. По ссылкам не ходим: сама ссылка в кэше — тоже файл."""
    found = set()
    for folder, dirs, files in os.walk(project):
        links = [d for d in dirs if link_target(os.path.join(folder, d)) is not None]
        dirs[:] = [d for d in dirs if d not in links and d != ".git"]
        for name in (*files, *links):
            rel = os.path.relpath(os.path.join(folder, name), project).replace("\\", "/")
            if "__pycache__" in rel.casefold().split("/"):
                found.add(rel)
    return found


def sweep(project, before):
    """Кэш байт-кода, появившийся за ход роли, убирается: подложенный `.pyc` остаться не должен. Что было до хода, не
    трогаем. → (убранные пути, не убранные)."""
    gone, held = [], []
    if "pycache" not in before:                               # ход исполнителя: его кэш судит обычная сверка
        return gone, held
    project = os.path.realpath(project)
    for rel in sorted(_pycache(project) - set(before["pycache"])):
        path = os.path.join(project, *rel.split("/"))
        try:
            os.unlink(path)                                   # ссылку и junction убирает саму, без цели
        except OSError:
            held.append(rel)
            continue
        gone.append(rel)
        if os.path.basename(os.path.dirname(path)).casefold() == "__pycache__":
            with contextlib.suppress(OSError):
                os.rmdir(os.path.dirname(path))               # пустую; с файлами не уберётся
    return gone, held


def take(project, home, role="executor"):
    """Снимок до агента (пригоден для JSON); копии `.shopfloor/` — в `home/before`. Не вышло — WatchError. Роль,
    которая код проекта не пишет, запоминается в снимке: `compare` и `restore` судят по ней сами."""
    project, home = os.path.realpath(project), Path(home)
    base = os.path.join(project, brand.FOLDER)
    if link_target(base) is not None:
        raise WatchError("%s — ссылка: с такой папкой Studio не работает" % brand.FOLDER)
    if Path(os.path.realpath(home)).is_relative_to(base):
        raise WatchError("папка Studio лежит внутри %s проекта: задай %s_HOME вне проекта"
                         % (brand.FOLDER, brand.NAME.upper()))
    try:
        if not _rev(project, "--git-common-dir"):
            raise WatchError("снимок не снят: %s — не репозиторий git" % project)
        git, nested = land_guard.snapshot(project), land_guard.nested(project)
        copies = home / "before"
        _drop(copies)
        copies.mkdir(parents=True)
        found = {"git": git, "nested": nested, "refs": _refs(project), "info": _info(project),
                 "claude": _claude(project),
                 "shopfloor": _tree(base, _moving, keep=lambda rel, sha, data: (copies / sha).write_bytes(data))}
        if role != "executor":
            found.update(_take_code(project, copies, os.path.join(
                project, "".join(_rev(project, "--git-common-dir")), "info", "exclude")))
            found["blind"] = role == "acceptance"
            found["pycache"] = sorted(_pycache(project))
        found["ide"] = _ide(home)                           # последним: копии уже лежат
        return found
    except (OSError, subprocess.SubprocessError) as exc:
        raise WatchError("снимок не снят: %s" % exc) from exc


# ── сверка ──────────────────────────────────────────────────────────────────

def _delta(title, old, new):
    out, moved = [], sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    for key in moved:
        if {old.get(key), new.get(key)} == {None, "d"} and any(k.startswith(key + "/") for k in moved):
            continue                                        # за появившуюся или пропавшую папку говорят файлы в ней
        word = "добавлен" if key not in old else "убран" if key not in new else "изменён"
        out.append(run_core.redact_secrets("%s, %s: %s" % (title, word, "сама папка" if key == "." else key))[0])
    return out


def _moved(old, new):
    """Что случилось с историей словами; коммиты ядра сюда тоже попадают — их отличает вызывающий."""
    out = []
    if old["head"] != new["head"]:
        out.append("коммит не от ядра: HEAD был %s, стал %s" % (old["head"][:12] or "пуст", new["head"][:12] or "пуст"))
    if old["branch"] != new["branch"]:
        out.append("HEAD переключён: был %s, стал %s" % (old["branch"], new["branch"]))
    rest = [{k: v for k, v in x["branches"].items() if not (k == old["branch"] == new["branch"])} for x in (old, new)]
    out += _delta("ветка", *rest)
    if old["stash"] != new["stash"]:
        out.append("git stash изменился: часть правок могла уйти в него")
    return out


def ide_tree(home):
    """Отметки папки IDE сейчас — заменить ими снимок, когда IDE уже показала изменения и пишет в неё сама."""
    return _ide(Path(home))


def _runs(before, project, expected):
    """(`.shopfloor/` из снимка, сейчас) без того, что вправе поменяться. `expected` — {путь: [sha256]}, записи
    самого ядра: не в счёт только файл ровно с таким содержимым."""
    old, new = dict(before["shopfloor"]), _tree(os.path.join(project, brand.FOLDER), _moving)
    for side in (old, new):     # ссылка `bootstrap` на дашборд (Linux, macOS): цель пишет ядро — сверяется только путь
        if str(side.get("index.html")).startswith("l:dashboard.html:"):
            side["index.html"] = "l:dashboard.html"
    for key, written in expected.items():
        sha = content(new.get(key))
        if sha and sha in written:                          # убранный файл и ссылка на его месте — изменения
            old.pop(key, None)
            new.pop(key, None)
    for key in [k for k in old if k not in new and "__pycache__" in k.split("/")]:
        del old[key]                                        # убранный кэш байт-кода ничего не выполнит
    if "code" in before and not before.get("blind"):        # планировщик и ревью: файлы прогона — их работа, код — нет
        def strange(key):
            sha = content(new.get(key))
            if sha and "/" not in key and sha == current(IDE.parent / "skills" / "shopfloor" / "tools" / key):
                return False                                # `ap.py` обновил инструмент из навыка этой же IDE
            return (key == "." or key.lower().endswith(land_guard.CODE_SUFFIXES + (".pth",))
                    or any(str(x.get(key)).startswith("l:") for x in (old, new)))
        keys = {k for k in {*old, *new} if old.get(k) != new.get(k) and strange(k)}
        old, new = ({k: v for k, v in x.items() if k in keys} for x in (old, new))
    return old, new


def compare(project, home, before, expected={}):
    """Что изменилось после `take` → Changes, строки словами без значений секретов. `expected` — что в `.shopfloor/`
    записало само ядро (см. `_runs`)."""
    project = os.path.realpath(project)
    ask = land_guard.changes(project, before["git"])        # первым: из git здесь только config --list и rev-parse
    fatal, commits = [], []
    try:
        commits = _moved(before["refs"], _refs(project))
        ask += _delta("настройки git, .git/info", before["info"], _info(project))
    except (OSError, subprocess.SubprocessError):
        fatal.append("git не отвечает: HEAD и .git/info не сверены")
    ask += _delta(".claude", before["claude"], _claude(project))
    if "code" in before:
        try:
            ask += _code_changes(project, Path(home), before)
        except (OSError, subprocess.SubprocessError, KeyError, zipfile.BadZipFile) as exc:
            fatal.append("код проекта не сверен (%s)" % type(exc).__name__)
    fatal += _delta(brand.FOLDER, *_runs(before, project, expected))
    fatal += _delta("папка Studio", before["ide"], _ide(Path(home)))
    try:                        # последним: `ls-files` с выключенным fsmonitor чужих программ не запускает
        ask += _delta("настройки вложенного репозитория", before["nested"], land_guard.nested(project))
    except OSError:
        ask.append("вложенные репозитории не читаются")
    return Changes(ask, fatal, commits)


# ── вернуть `.shopfloor/` ───────────────────────────────────────────────────

def _spare(source, copy):
    """Копия того, что сейчас уберут или затрут; не сошлась — OSError."""
    target = link_target(source)
    if target is not None:
        write_file(copy, ("ссылка на " + target).encode("utf-8", "surrogatepass"))
    elif os.path.isdir(source):
        os.makedirs(copy, exist_ok=True)
    elif os.path.isfile(source):
        with open(source, "rb") as f:
            data = f.read()
        write_file(copy, data)
        with open(copy, "rb") as f:
            if f.read() != data:
                raise OSError("копия не сошлась: %s" % source)


def restore(project, home, before, expected={}):
    """Вернуть `.shopfloor/` как было в `take` → пути. Всё, что убирается или затирается, сначала копируется в
    `home/replaced/<n>`. Копии из `take` не сошлись — WatchError и ничего не тронуто. Записи ядра (`expected`, см.
    `_runs`) не трогаются."""
    project, home = os.path.realpath(project), Path(home)
    base = os.path.join(project, brand.FOLDER)
    old, now = _runs(before, project, expected)
    full = lambda key: os.path.normpath(os.path.join(base, key))
    gone = [k for k in now if k not in old or old[k][0] != now[k][0]]        # новое или другого рода
    back = sorted(k for k in old if old[k] != now.get(k))                    # папки раньше того, что в них
    data, lost = {}, []
    for key in back:
        if old[key] == "d":
            continue
        sha = old[key].rsplit(":", 1)[1] if old[key].startswith("f:") else None      # ссылку не воссоздаём
        try:
            data[key] = (home / "before" / sha).read_bytes() if sha else None
        except OSError:
            data[key] = None
        if data[key] is None or hashlib.sha256(data[key]).hexdigest() != sha:
            lost.append(key)
    if lost:
        raise WatchError("вернуть нечем, ничего не тронуто — верни руками (git): " + ", ".join(lost[:10]))
    number = 1
    while os.path.lexists(home / "replaced" / str(number)):
        number += 1
    spare = home / "replaced" / str(number)
    try:
        for key in sorted(set(gone) | {k for k in back if k in now}):
            _spare(full(key), str(spare / ("_root" if key == "." else key)))
    except OSError as exc:
        raise WatchError("копия не снята (%s) — в %s ничего не тронуто" % (exc, brand.FOLDER)) from exc
    try:
        # сначала убрать: запись по старому имени на Windows задела бы новое, отличающееся только регистром
        for key in sorted(gone, key=lambda k: 0 if k == "." else k.count("/") + 1, reverse=True):
            remove_path(full(key))
        for key in back:
            if old[key] == "d":
                os.makedirs(full(key), exist_ok=True)
            else:
                write_file(full(key), data[key], int(old[key].split(":")[1], 8))
    except OSError as exc:
        raise WatchError("вернулось не всё (%s); копии убранного — в %s" % (exc, spare)) from exc
    return sorted({brand.FOLDER if k == "." else brand.FOLDER + "/" + k for k in gone + back})


# ── согласие на команды проверки (§3.6) ─────────────────────────────────────

def check_lines(base, state):
    """Что действует при проверке этого прогона — это показывают человеку и это он согласует."""
    lines = []
    full = run_land.full_check_command(base, state)
    if full:
        lines.append("Полная проверка: `%s`" % full)
    for ticket in state.get("tickets") or []:
        command = run_land.targeted_check_command(base, state, ticket["id"])
        if command:
            lines.append("Целевая проверка таска %s: `%s`" % (ticket["id"], command))
    names = land_guard.allowed_names(land_guard.interfaces_text(base, state))
    if names:
        lines.append("Переменные проверки: " + ", ".join("`%s`" % n for n in names))
    return lines


def approval(lines):
    """Отпечаток согласованных строк: запись о построенном его не меняет, любая строка проверки — меняет."""
    return hashlib.sha256(json.dumps(list(lines)).encode("ascii")).hexdigest()
