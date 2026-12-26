"""То, что окно показывает о прогоне, — только чтение. Ещё `open_file`: файл проекта — в редакторе пользователя."""
import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

for _folder in (str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import engine  # noqa: E402
import manifest_guard  # noqa: E402
import model_router  # noqa: E402
import rights  # noqa: E402
import run_core  # noqa: E402
import watch  # noqa: E402

COLUMNS = ("id", "title", "difficulty", "model", "effort", "advised_model", "advised_effort", "reviewer", "reason",
           "status")
CHANGES = {"A": "added", "D": "deleted"}                      # остальное — changed
LIVE = ("open", "in-spec", "in-ticket")                       # требование ещё в работе: причина — его таски
SHOWN = 200                                                   # shortcut: разница первых стольких файлов таска, дальше — имена


class ViewError(Exception):
    """Показать или открыть нельзя; текст — для человека."""


def plan_rows(project):
    """Таблица плана: по строке на таск с полями `COLUMNS`. `model`/`effort` — то, что возьмёт движок (`engine.route`),
    `advised_*` — совет программы по файлу таска, `difficulty` — mechanical|normal|complex, `reviewer` — кто смотрит
    после посадки (пусто — только команда проверки)."""
    base = os.path.join(os.path.realpath(project), brand.FOLDER)
    state = run_core.read(base)
    if state is None:
        return []
    run = run_core.run_dir(base, state.get("dir"))
    rows = []
    for tk in state.get("tickets") or []:
        found = run_core.ticket_files(run, tk["id"] + "-*.md") or run_core.ticket_files(run, tk["id"] + ".md")
        text = Path(found[0]).read_text(encoding="utf-8-sig") if found else ""
        difficulty, _, why = model_router.ticket_headers(text)
        model, effort, _ = engine.route(state, tk, lambda: text)
        advised = engine.advice(text)
        review = re.search(r"(?m)^\*\*Ревью:\*\*\s*да", text)
        rows.append(dict(zip(COLUMNS, (tk["id"], tk.get("title", ""), difficulty, model, effort, *advised,
                                       "sonnet" if review else "",
                                       why or (tk.get("routing") or {}).get("reason", ""), tk["status"]))))
    return rows


# ── что сделано в таске ─────────────────────────────────────────────────────

@contextlib.contextmanager
def _objects(project, sha):
    """git над одними объектами проекта: `git(*args, data=None) -> bytes`. Настройки, хуки и ссылки репозитория он не
    видит: их мог сменить агент, а окно смотрит и до сверки."""
    def run(args, data=None, **env):
        try:
            r = subprocess.run(["git", *args], input=data, capture_output=True, timeout=60, env=dict(os.environ, **env))
        except (OSError, subprocess.SubprocessError):
            r = None
        if r is None or r.returncode:
            raise ViewError("git не прочитал коммит %s" % sha[:12])
        return r.stdout
    common = os.fsdecode(run(["-C", project, "rev-parse", "--git-common-dir"])).strip()
    with tempfile.TemporaryDirectory(prefix="shopfloor-view-", ignore_cleanup_errors=True) as empty:
        run(["init", "-q", "--bare", "--template=", *(["--object-format=sha256"] if len(sha) == 64 else []), empty])
        env = {"GIT_DIR": empty, "GIT_OBJECT_DIRECTORY": os.path.join(project, common, "objects")}
        yield lambda *args, data=None: run(args, data, **env)


def _blobs(data):
    """Вывод `cat-file --batch` → содержимое по порядку; объекта нет — None."""
    out, at = [], 0
    while at < len(data):
        end = data.index(b"\n", at)
        head, at = data[at:end].split(), end + 1
        if len(head) != 3:                                    # «<имя> missing»
            out.append(None)
            continue
        out.append(data[at:at + int(head[2])])
        at += int(head[2]) + 1
    return out


def ticket_detail(project, ident):
    """Что сделано в таске — из его коммита → {files: [{path, change}], diff: [{title, text}], tests: {passed, failed}|None,
    commit: {sha, subject, at}|None}; нет такого таска — None. Ещё не посажен — списки пусты."""
    project = os.path.realpath(project)
    state = run_core.read(os.path.join(project, brand.FOLDER)) or {}
    tk = next((t for t in state.get("tickets") or [] if t["id"] == ident), None)
    if not tk:
        return None
    sha, out = str(tk.get("commit") or ""), {"files": [], "diff": [], "tests": tk.get("tests") or None, "commit": None}
    if not re.fullmatch("[0-9a-f]{7,64}", sha):
        return out
    with _objects(project, sha) as git:
        raw = git("diff-tree", "-r", "--root", "-z", "--raw", "--no-renames", "--no-commit-id", sha).split(b"\0")
        rows = [(head.split(), os.fsdecode(path)) for head, path in zip(raw[::2], raw[1::2])]
        shown = [(head, path) for head, path in rows[:SHOWN]
                 if not rights._key_name(path.rsplit("/", 1)[-1].casefold())]
        found = _blobs(git("cat-file", "--batch", data=b"\n".join(
            [sha.encode(), *(oid for head, _ in shown for oid in head[2:4])]) + b"\n"))
    if found[0] is None:
        raise ViewError("git не прочитал коммит %s" % sha[:12])
    head, _, message = found[0].decode("utf-8", "replace").partition("\n\n")
    out["commit"] = {"sha": sha, "subject": message.partition("\n")[0],
                     "at": int(re.search(r"(?m)^committer .* (\d+) [+-]\d{4}$", head)[1])}
    texts = {path: watch._diff(b"" if set(head[2]) == {48} else old, b"" if set(head[3]) == {48} else new)     # 48 — «0»
             for (head, path), old, new in zip(shown, found[1::2], found[2::2])}
    for number, (head, path) in enumerate(rows):
        out["files"].append({"path": path, "change": CHANGES.get(head[4].decode()[:1], "changed")})
        if number < SHOWN:
            out["diff"].append({"title": path, "text": texts.get(path, "содержимое не показано: файл ключей")})
    return out


# ── отчёт по требованиям ────────────────────────────────────────────────────

def _read(*path):
    try:
        return Path(*path).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _variables(text):
    """Строки `ИМЯ=значение` → {имя: есть ли значение}; сами значения дальше не идут."""
    return {name: bool(value.split("#")[0].strip("\"' \t"))
            for name, value in re.findall(r"(?m)^[ \t]*(?:export[ \t]+)?([A-Za-z_]\w*)[ \t]*=(.*)$", text)}


def _start(text):
    """Раздел «Запустить» отчёта или памятки: от этой строки до следующего заголовка."""
    found = re.search(r"(?ims)^[ \t#*_-]*(?:как[ \t]+)?запус(?:тить|к)\b[ \t]*(?:[:*][:* \t]*|$)(.*?)(?=^#{2,6}[ \t]|\Z)", text)
    return found[1].strip("\n").rstrip() if found else ""


def _why(tickets, row):
    """Почему требование не закрыто: основание из манифеста, для незаконченного — его таски."""
    why = row["why"].strip(" —-")
    if why or row["status"] not in LIVE:
        return why
    mine = [t for t in tickets if t.get("status") != "done"
            and row["id"] in {r.split(".")[0] for r in t.get("requirements") or []}]
    return "; ".join("таск %s %s" % (t["id"], engine.WORDS.get(t.get("status"), t.get("status"))) for t in mine)


def report(project):
    """Отчёт по всем требованиям → {requirements: [{id, quote, status, why}], empty: [имена пустых переменных], start: как
    запустить, by_user: слова, с которыми сдано с оговорками}; прогона нет — None."""
    project = os.path.realpath(project)
    base = os.path.join(project, brand.FOLDER)
    state = run_core.read(base)
    if state is None:
        return None
    ready = _variables(_read(project, ".env"))
    return {
        "requirements": [{"id": r["id"], "quote": r["quote"], "status": r["status"],
                          "why": _why(state.get("tickets") or [], r)} for r in manifest_guard.rows(base)],
        "empty": [name for name, filled in _variables(_read(project, ".env.example")).items()
                  if not filled and not ready.get(name)],
        "start": next(filter(None, (_start(text) for text in (
            _read(run_core.run_dir(base, state.get("dir")), "report.md"), _read(project, "AGENTS.md"),
            _read(project, "CLAUDE.md")))), ""),
        "by_user": (state.get("landedWith") or {}).get("byUser") or ""}


# ── открыть файл ────────────────────────────────────────────────────────────

def _program(root, name):
    """Программа из PATH, но не из проекта: её мог положить агент."""
    folders = [p for p in os.environ.get("PATH", "").split(os.pathsep)
               if os.path.isabs(p) and not Path(os.path.realpath(p)).is_relative_to(root)]
    found = shutil.which(name, path=os.pathsep.join(folders))
    real = found and os.path.realpath(found)
    return real if real and os.path.isabs(found) and not Path(real).is_relative_to(root) else None


def _editor(root, path):
    """Команда редактора без имени файла: VS Code, иначе простой редактор системы."""
    code = None if path.casefold().endswith(".code-workspace") else _program(root, "code.cmd" if os.name == "nt" else "code")
    if code and os.name == "nt":                              # не через .cmd: cmd.exe выполнил бы `&` из имени файла
        code = os.path.join(os.path.dirname(os.path.dirname(code)), "Code.exe")
        code = code if os.path.isfile(code) and not Path(os.path.realpath(code)).is_relative_to(root) else None
    if code:
        return [code]
    if os.name == "nt":
        return [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "notepad.exe")]
    if sys.platform == "darwin":
        return ["/usr/bin/open", "-t"]
    with open(path, "rb") as f:                               # xdg-open выбирает программу по типу: программу он бы запустил
        if os.access(path, os.X_OK) or path.endswith(".desktop") or b"\0" in f.read(8192):
            raise ViewError("этот файл система могла бы запустить, а не показать: открой его в редакторе сам")
    found = _program(root, "xdg-open")
    if not found:
        raise ViewError("редактор не найден: поставь VS Code или xdg-utils")
    return [found]


def open_file(project, path):
    """Открыть файл проекта в редакторе пользователя. Файл не запускается: программу выбирает IDE, а не его тип."""
    root = os.path.realpath(project)
    # до обращения к диску: `//сервер/…` ушёл бы в сеть, `a.txt:поток` на Windows — не тот файл
    if (not isinstance(path, str) or not path or not path.isprintable() or os.path.isabs(path) or path[0] in "\\/"
            or os.path.splitdrive(path)[0] or ".." in re.split(r"[\\/]", path) or os.name == "nt" and ":" in path):
        raise ViewError("открыть можно только файл проекта")
    real = os.path.realpath(os.path.join(root, path))
    if not Path(real).is_relative_to(root):
        raise ViewError("открыть можно только файл проекта")
    if not os.path.isfile(real):
        raise ViewError("такого файла в проекте сейчас нет")
    # с этой переменной Code.exe — не редактор, а Node: он выполнил бы файл
    env = {k: v for k, v in os.environ.items() if k.upper() != "ELECTRON_RUN_AS_NODE"}
    subprocess.Popen([*_editor(root, real), real], cwd=Path(__file__).parent, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **(
                         {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                         if os.name == "nt" else {"start_new_session": True}))      # Ctrl+C в консоли его не закроет
