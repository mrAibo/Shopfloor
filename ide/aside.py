"""«Начать заново» с отложенным (spec §6.9): копия в папку IDE, сверка копии, только потом чистка дерева.

Зовётся только после чистой сверки `watch`: здесь уже запускается git проекта. Чего нельзя вернуть как было
(ссылки, вложенные репозитории, игнорируемое на месте чужой правки), — отказ до первой правки. git на Windows
проходит сквозь junction и стирает игнорируемое в папке, занявшей место файла, поэтому это проверяется здесь.
"""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import run_core  # noqa: E402
import state_io  # noqa: E402
from watch import _drop, link_target, remove_path, write_file  # noqa: E402

RULES = (".gitignore", ".gitattributes")       # чистятся первыми: они решают, что git считает игнорируемым


class AsideError(Exception):
    pass


def _git(root, *args, codes=(0,), data=None, before=("--literal-pathspecs",)):
    """git в проекте, имена файлов — буквально. Код не из `codes` — AsideError."""
    try:
        r = subprocess.run(["git", *before, "-C", root, *args], input=data, capture_output=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AsideError("git не отвечает (%s)" % type(exc).__name__) from exc
    if r.returncode not in codes:
        why = run_core.redact_secrets(r.stderr.decode("utf-8", "replace").strip())[0]
        raise AsideError("git %s: %s" % (args[0], why[:300]))
    return r


def _root(project):
    root = os.path.realpath(project)
    top = _git(root, "rev-parse", "--show-toplevel").stdout.decode("utf-8", "surrogateescape").rstrip("\r\n")
    if not os.path.samefile(top, root):
        raise AsideError("папка проекта — не корень репозитория git")
    return root


def _head_tree(root):
    """{путь: (режим, номер объекта)} всего, что в HEAD."""
    if _git(root, "rev-parse", "-q", "--verify", "HEAD", codes=(0, 1)).returncode:
        return {}                                            # ещё нет ни одного коммита
    found = {}
    for entry in filter(None, _git(root, "ls-tree", "-r", "-z", "HEAD").stdout.split(b"\0")):
        meta, _, path = entry.partition(b"\t")
        mode, _, oid = meta.split()
        found[os.fsdecode(path)] = (mode, oid.decode("ascii"))
    return found


def _ignored(root, tree, paths):
    """Какие из `paths` игнорируются правилами HEAD (и `.git/info/exclude`). Рабочие `.gitignore` мог переписать
    исполнитель, поэтому читаются только те, что в HEAD, выложенные в пустую папку."""
    if not paths:
        return set()
    gitdir = _git(root, "rev-parse", "--absolute-git-dir").stdout.decode("utf-8", "surrogateescape").rstrip("\r\n")
    try:
        with tempfile.TemporaryDirectory() as rules:
            for path, (mode, oid) in tree.items():
                if path.rsplit("/", 1)[-1] == ".gitignore" and mode != b"120000":      # ссылку git не читает
                    copy = Path(rules, path)
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    copy.write_bytes(_git(root, "cat-file", "blob", oid).stdout)
            # `--no-index`: и добавленное силой; `./` — имя с `:` не особый шаблон (буквального режима тут нет)
            out = _git(rules, "check-ignore", "--no-index", "-z", "--stdin", codes=(0, 1),
                       data=b"".join(b"./" + os.fsencode(p) + b"\0" for p in paths),
                       before=("--git-dir=" + gitdir, "--work-tree=" + rules)).stdout
    except OSError as exc:
        raise AsideError("правила игнорирования из HEAD не прочитаны: %s" % exc) from exc
    return {os.fsdecode(p[2:]) for p in out.split(b"\0") if p}


def _negates(full):
    """В файле правил есть «!»: только такой может открыть git игнорируемое."""
    try:
        with open(full, "rb") as f:
            return any(line.startswith(b"!") for line in f.read().removeprefix(b"\xef\xbb\xbf").splitlines())
    except OSError:
        return False


def _status(root):
    """→ (что откладывается, что не трогается), то и другое {путь: {XY}}; без папок сборок, переименование —
    удалённый и новый. Не трогается игнорируемое по правилам HEAD, даже когда git показывает его из-за переписанных
    `.gitignore`: оно не копируется и не убирается."""
    out = _git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all").stdout
    found = {}
    for entry in out.split(b"\0"):
        if entry:
            path = os.fsdecode(entry[3:])
            if path.split("/")[0].casefold() not in brand.FOLDERS:
                found.setdefault(path, set()).add(entry[:2].decode("ascii"))     # «D » и «??» — два раза один путь
    tree = _head_tree(root)
    kept = {p: found.pop(p) for p in _ignored(root, tree, [p for p, codes in found.items() if _new(codes)])}
    # спрятавший себя `.gitignore` с «!», открывший git игнорируемое, — тоже правка исполнителя
    above = {"/".join(p.split("/")[:n] + [".gitignore"]) for p in kept for n in range(p.count("/") + 1)}
    rules = [r for r in above if r not in found and r not in tree and _negates(os.path.join(root, r))]
    found.update((r, {"??"}) for r in set(rules) - _ignored(root, tree, rules))
    return found, kept


def _indexed(kept):
    """Игнорируемое, добавленное в индекс силой: из индекса убирается, сам файл остаётся."""
    return [p for p, codes in kept.items() if codes != {"??"}]


def _new(codes):
    """Пути нет в HEAD."""
    return all(c[0] in "?A" or c[1] == "A" for c in codes)


def _conflict(codes):
    return any("U" in c or c in ("AA", "DD") for c in codes)


def changed(project):
    """Что не закоммичено, кроме папок сборок и игнорируемого: [(статус, путь)]."""
    root = _root(project)
    status, kept = _status(root)                # в списке всё, что видит git, и открытое переписанным правилом
    return [("конфликт" if _conflict(codes) else "новый" if _new(codes)
             else "изменён" if os.path.lexists(os.path.join(root, path)) else "удалён", path)
            for path, codes in sorted({**status, **kept}.items())]


# ── отказ до первой правки ──────────────────────────────────────────────────

def _fail(error):
    raise AsideError("папка не читается: %s" % error)


def _within(root, full):
    """Файлы и ссылки внутри папки путями от корня проекта; в ссылки не заходит."""
    for folder, dirs, names in os.walk(full, onerror=_fail):
        links = [d for d in dirs if link_target(os.path.join(folder, d)) is not None]
        dirs[:] = [d for d in dirs if d not in links]        # os.walk сам зашёл бы в junction
        for name in names + links:
            yield os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/")


def _folder_trouble(root, path, status):
    """Папка на месте файла: всё в ней должно быть в списке, иначе checkout сотрёт это без копии."""
    full = os.path.join(root, path)
    if path.endswith("/") or os.path.lexists(os.path.join(full, ".git")):
        return "вложенный репозиторий"
    for rel in _within(root, full):
        if ".git" in rel.split("/"):
            return "внутри вложенный репозиторий"
        if rel not in status:
            return "внутри есть то, чего git не показывает (игнорируемое): " + rel
    return None


def _trouble(root, home, path, status, links):
    """Почему этот путь нельзя отложить и вернуть как было, или None."""
    codes, parts = status[path], path.rstrip("/").split("/")
    full = os.path.join(root, *parts)
    if path in links:
        return "в репозитории это ссылка"
    if _conflict(codes):
        return "конфликт слияния"
    if any(c[0] not in " ?" and c[1] not in " ?" for c in codes):
        return "в индексе версия, отличная от рабочей"
    if os.name == "nt" and any(p != p.rstrip(". ") for p in parts):
        return "имя кончается точкой или пробелом"
    if Path(full).is_relative_to(home) or Path(home).is_relative_to(full):
        return "здесь лежит папка Studio"
    for depth in range(1, len(parts) + 1):
        step = os.path.join(root, *parts[:depth])
        if link_target(step) is not None:
            return "в пути ссылка или junction: " + "/".join(parts[:depth])
        if depth < len(parts) and os.path.isfile(step) and "/".join(parts[:depth]) not in status:
            return "на месте папки %s лежит файл, которого git не показывает" % "/".join(parts[:depth])
    if not os.path.lexists(full) and any(c == "??" or c[1] in "MTA" or c[1] == " " and c[0] in "MTA" for c in codes):
        return "git видит этот файл, а программа — нет (слишком длинный путь или особое имя)"    # копии не будет
    if os.path.isdir(full):
        return _folder_trouble(root, path, status)
    if os.path.lexists(full) and not os.path.isfile(full):
        return "не обычный файл"
    return None


def _refuse(root, home, status):
    if (os.name == "nt" or sys.platform == "darwin") and len({p.casefold() for p in status}) < len(status):
        raise AsideError("есть пути, отличающиеся только регистром: разберись с ними руками")
    home = os.path.realpath(home)
    links = {p for p, (mode, _) in _head_tree(root).items() if mode == b"120000"}
    for path in status:
        why = _trouble(root, home, path, status, links)
        if why:
            raise AsideError("отложить нельзя: %s — %s; разберись с ним руками" % (path, why))


# ── копия ───────────────────────────────────────────────────────────────────

def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _state(full):
    """→ ("file", содержимое) | ("dir", None) | ("absent", None)."""
    if os.path.isfile(full):
        with open(full, "rb") as f:
            return "file", f.read()
    return ("dir" if os.path.isdir(full) else "absent"), None


def _same(entry, full):
    """То же, что в копии: род, содержимое и право на запуск."""
    kind, data = _state(full)
    return kind == entry["state"] and (data is None or _sha(data) == entry["sha"]
                                       and os.stat(full).st_mode & 0o111 == entry["mode"] & 0o111)


def _write_manifest(folder, manifest):
    write_file(str(folder / "manifest.json"), json.dumps(manifest, indent=1).encode("ascii"))


def _save(folder, root, status, manifest):
    """Копии путей `status` в `folder` и сверка: копия == тому, что лежит в проекте сейчас."""
    blobs, added = folder / "files", []
    blobs.mkdir(parents=True, exist_ok=True)
    for path, codes in status.items():
        full = os.path.join(root, path)
        kind, data = _state(full)
        entry = {"path": path, "new": _new(codes), "state": kind}
        if data is not None:
            entry.update(sha=_sha(data), mode=os.stat(full).st_mode & 0o777)
            write_file(str(blobs / entry["sha"]), data)
        added.append(entry)
    for entry in added:
        if not _same(entry, os.path.join(root, entry["path"])) or (
                entry["state"] == "file" and _sha((blobs / entry["sha"]).read_bytes()) != entry["sha"]):
            raise AsideError("копия не сошлась с файлом " + entry["path"])
    manifest["files"] += added
    _write_manifest(folder, manifest)


def _folder(home, ident):
    if not re.fullmatch(r"\w[\w-]*(\.\d+)?", str(ident)):
        raise AsideError("странное имя отложенного: %r" % ident)
    return Path(home) / "aside" / str(ident)


# ── отложить ────────────────────────────────────────────────────────────────

def _prune(root, full):
    """Убрать опустевшие папки над убранным файлом."""
    folder = os.path.dirname(full)
    while len(folder) > len(root) and not os.listdir(folder):
        os.rmdir(folder)
        folder = os.path.dirname(folder)


def _clean(root, status, indexed):
    """Пути `status` — к состоянию HEAD, всё здесь уже скопировано и сверено; `indexed` — только из индекса."""
    new = [p for p, codes in status.items() if _new(codes)]
    for path in sorted(new, key=lambda p: p.count("/"), reverse=True):
        full = os.path.normpath(os.path.join(root, path))
        if os.path.isfile(full):
            remove_path(full)
            _prune(root, full)
    for args, paths in ((("rm", "--cached", "-f", "-q", "--ignore-unmatch"),
                         [p for p in new if status[p] != {"??"}] + indexed),
                        (("checkout", "-q", "HEAD"), [p for p in status if p not in new])):
        for start in range(0, len(paths), 100):             # длина командной строки Windows ограничена
            _git(root, *args, "--", *paths[start:start + 100])


def put_aside(project, home, ident):
    """Отложить все правки дерева (кроме папок сборок и игнорируемого по HEAD) в `home/aside/<ident>` → эта папка.
    Прежнее отложенное того же имени остаётся как `<ident>.<n>`."""
    root, folder = _root(project), _folder(home, ident)
    head = _git(root, "rev-parse", "--verify", "HEAD").stdout.decode("ascii").strip()
    status, kept = _status(root)
    if not status and not kept:
        raise AsideError("откладывать нечего: дерево чистое")
    _refuse(root, home, status)
    part = folder.with_name(folder.name + ".part")
    manifest = {"project": root, "head": head, "files": []}
    try:
        _drop(part)                             # остаток оборванной копии: дерево тогда ещё не трогали
        _save(part, root, status, manifest)
        if folder.exists():
            number = 1
            while folder.with_name("%s.%d" % (folder.name, number)).exists():
                number += 1
            state_io.replace_with_retry(folder, folder.with_name("%s.%d" % (folder.name, number)))
        state_io.replace_with_retry(part, folder)
    except (OSError, AsideError) as exc:
        _drop(part)
        raise AsideError("копия не снята, дерево не тронуто: %s" % exc) from exc
    try:
        done = set()
        while True:
            rules = {p: c for p, c in status.items() if p.rsplit("/", 1)[-1] in RULES and p not in done}
            _clean(root, rules or status, _indexed(kept))
            if not rules:
                break
            done.update(rules)
            status, kept = _status(root)        # по прежним правилам видно и спрятанное, и ставшее игнорируемым
            _refuse(root, home, status)
            known = {e["path"] for e in manifest["files"]}
            _save(folder, root, {p: c for p, c in status.items() if p not in known}, manifest)
        status, kept = _status(root)
        left = sorted({*status, *kept})
        if left:
            raise AsideError("после чистки остались правки: " + ", ".join(left[:5]))
    except (OSError, AsideError) as exc:
        raise AsideError("дерево очищено не полностью: %s. Копия в %s, вернуть: --restore %s" % (exc, folder, ident)
                         ) from exc
    finally:
        # в списке остаётся только изменённое чисткой: ставшее игнорируемым и нетронутое возвращать не нужно
        with contextlib.suppress(OSError):              # не переписался — прежний полный список тоже годится
            manifest["files"] = [e for e in manifest["files"] if not _same(e, os.path.join(root, e["path"]))]
            _write_manifest(folder, manifest)
    return folder


# ── вернуть ─────────────────────────────────────────────────────────────────

def _inner(path):
    """Путь из списка отложенного пишет диск, а пишется он в проект: наружу, в `.git` и в папки сборок нельзя."""
    parts = path.split("/") if isinstance(path, str) else [""]
    if (any(p in ("", ".", "..") or p.casefold() == ".git" for p in parts) or parts[0].casefold() in brand.FOLDERS
            or os.name == "nt" and any("\\" in p or ":" in p or p != p.rstrip(". ") for p in parts)):
        raise AsideError("в списке отложенного чужой путь %r — ничего не тронуто" % path)
    return path


def restore(project, home, ident):
    """Вернуть отложенное байт в байт → пути. Что-то с тех пор изменилось — AsideError, ничего не тронуто."""
    root, folder = _root(project), _folder(home, ident)
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="ascii"))
        head, files = str(manifest["head"]), list(manifest["files"])
        if not re.fullmatch(r"[0-9a-f]{40,64}", head) or not os.path.samefile(manifest["project"], root):
            raise ValueError("другой проект")
        listed = [(e, os.path.normpath(os.path.join(root, _inner(e["path"])))) for e in files]
        # вернуть нечего: уже так, или файла не было и его нет
        todo = [(e, full) for e, full in listed
                if not (_same(e, full) or e["state"] != "file" and not os.path.isfile(full))]
        mine = {e["path"] for e, _ in listed if e["state"] == "file"}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise AsideError("отложенное %s не читается: %s (%s)" % (ident, exc, folder)) from exc
    goes = {e["path"] for e, full in todo if e["state"] != "file"}       # эти файлы будут убраны
    # на месте файла лежала папка, а теперь в ней есть и не отложенное — это уже чья-то правка
    moved = [e["path"] for e, full in listed if e["state"] == "dir" and os.path.isdir(full)
             and link_target(full) is None and set(_within(root, full)) - mine]
    data = {}
    for entry, full in todo:
        path, parts = entry["path"], entry["path"].split("/")
        # чужой правкой считается всё, кроме состояния после чистки: версия того HEAD или отсутствие
        if entry["new"]:
            ours = not os.path.isfile(full)
        else:
            ours = os.path.isfile(full) and not _git(root, "diff", "--quiet", head, "--", path, codes=(0, 1)).returncode
        for depth in range(1, len(parts) + 1):
            step = os.path.join(root, *parts[:depth])
            above = "/".join(parts[:depth])
            if link_target(step) is not None or depth < len(parts) and os.path.isfile(step) and above not in goes:
                ours = False
        if entry["state"] == "file" and os.path.isdir(full) and link_target(full) is None:
            ours = ours and set(_within(root, full)) <= goes
        if not ours:
            moved.append(path)
        elif entry["state"] == "file":
            try:
                data[path] = (folder / "files" / entry["sha"]).read_bytes()
            except OSError:
                data[path] = None
            if data[path] is None or _sha(data[path]) != entry["sha"]:
                raise AsideError("копия %s испорчена — ничего не тронуто (%s)" % (path, folder))
    if moved:
        raise AsideError("с тех пор изменились: %s — ничего не тронуто; отложенное лежит в %s"
                         % (", ".join(moved[:10]), folder))
    try:
        for entry, full in sorted(todo, key=lambda x: x[0]["path"].count("/"), reverse=True):
            if entry["state"] != "file":
                remove_path(full)
                _prune(root, full)
        for entry, full in todo:
            if entry["state"] == "file":
                if os.path.isdir(full):                              # остались только пустые папки
                    for inside, _, _ in os.walk(full, topdown=False):
                        os.rmdir(inside)
                write_file(full, data[entry["path"]], entry["mode"])
    except OSError as exc:
        raise AsideError("вернулось не всё (%s): копия в %s, повтори --restore %s" % (exc, folder, ident)) from exc
    return sorted(e["path"] for e, _ in todo)
