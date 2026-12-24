#!/usr/bin/env python3
"""Защита посадки (docs/adr/0039): окружение проверки без ключей и сверка настроек git и хуков. Без печати и выхода.

Проверка и хуки проекта исполняют код таска: он может вписать программу в настройки git или подложить хук, и первая же
команда git её запустит. Поэтому сверка идёт сразу после проверки, а из git до неё зовутся только `config --list` и
`rev-parse` — они чужих программ не запускают. В снимке лежат только отпечатки.
"""

import contextlib
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
from sys import path as import_path          # только он: ядро не выходит и не читает аргументы (tests/test_run_core.py)

import brand
import state_io
from run_core import NOCWD, NOCWD_ADDED, redact_secrets

KEY_PREFIXES = ("ANTHROPIC_", "OPENAI_", "DEEPSEEK_")
KEY_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET")
HOMES = tuple(n.upper() + "_HOME" for n in (brand.NEW_NAME, brand.OLD_NAME))    # строка «Переменные проверки» их не вернёт
SHOWN = ("core.hookspath", "core.fsmonitor", "core.autocrlf")                   # значения остальных настроек не показываются
SECRETISH = re.compile(r"(?i)token|secret|passw|bearer|key|[A-Za-z0-9+=_-]{24,}|[\r\n]")
HOOK_NAMES = ("applypatch-msg pre-applypatch post-applypatch pre-commit pre-merge-commit prepare-commit-msg commit-msg "
              "post-commit pre-rebase post-checkout post-merge pre-push pre-receive update proc-receive post-receive "
              "post-update reference-transaction push-to-checkout pre-auto-gc post-rewrite sendemail-validate "
              "fsmonitor-watchman p4-changelist p4-prepare-changelist p4-post-changelist p4-pre-submit post-index-change").split()
SKIPPED = ("__pycache__", "node_modules")               # пишутся самим запуском: их сверка давала бы ложный отказ
CODE_SUFFIXES = (".py", ".pyw", ".pyc", ".pyd", ".so")  # то, что процесс из `.shopfloor/` возьмёт при `import`
# всё, что инструменты импортируют по ходу команды: после проверки из папки проекта впервые не берётся ничего
LATE = ("agent_profiles dashboard_upgrade doc_check gate_sign kinds land_check lessons migrate model_router plan_items "
        "repo_doctor retry_policy review_checks scheduler silence test_evidence worktrees").split()


def interfaces_text(base, state):
    try:
        with open(os.path.join(base, state.get("dir") or "", "interfaces.md"), encoding="utf-8-sig") as f:
            return f.read()
    except OSError:
        return ""


# ── окружение ───────────────────────────────────────────────────────────────

def clean_env(allowed=()):
    """→ (окружение без ключей, имена убранных). `allowed` возвращает названные, кроме папки Shopfloor."""
    keep = {name.upper() for name in allowed}
    env, removed = {}, []
    for name, value in os.environ.items():
        up = name.upper()
        if NOCWD_ADDED and up == NOCWD.upper():
            continue                        # поставило само ядро: проверке не достаётся, `gradlew` из корня находится
        if up in HOMES or (up not in keep and (up.startswith(KEY_PREFIXES) or up.endswith(KEY_SUFFIXES))):
            removed.append(name)
        else:
            env[name] = value
    return env, sorted(removed)


def allowed_names(text):
    """Имена из строки «Переменные проверки: `A`, `B`» текста interfaces.md."""
    line = re.search(r"(?m)^[ \t>*-]*Переменные проверки(?:\*\*)?:(?:\*\*)?(.*)$", text)
    return re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", line.group(1)) if line else []


def check_env(base, state):
    return clean_env(allowed_names(interfaces_text(base, state)))


# ── снимок git ──────────────────────────────────────────────────────────────

def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _git(project, *args):
    """Только команды, не запускающие чужих программ. → байты; сбой — OSError."""
    try:
        r = subprocess.run(["git", "-C", project, *args], capture_output=True, timeout=60)
    except subprocess.SubprocessError as exc:
        raise OSError("git %s не отвечает" % args[0]) from exc
    if r.returncode:
        raise OSError("git %s не отвечает" % args[0])
    return r.stdout


def _safe(value):
    text = value.decode("utf-8", "replace")
    if "://" in text or "@" in text or len(text) > 200 or SECRETISH.search(text) or redact_secrets(text)[1]:
        return None
    return text


def _config(project):
    """→ ({отпечаток «файл + имя»: [файл, имя с закрытой серединой, отпечаток значений]}, {отпечаток: показываемое значение})."""
    parts = _git(project, "config", "--list", "--show-origin", "-z").split(b"\0")
    rows, shown = {}, {}
    for origin, entry in zip(parts[0::2], parts[1::2]):
        name, eol, value = entry.partition(b"\n")
        key = _sha(origin + b"\0" + name)
        words = name.decode("utf-8", "replace").split(".")
        plain = ".".join(words) if len(words) < 3 else "%s.<…>.%s" % (words[0], words[-1])   # в середине бывает адрес с паролем
        row = rows.setdefault(key, [origin.decode("utf-8", "replace"), plain, ""])
        row[2] = _sha(row[2].encode() + eol + value)
        if plain in SHOWN:
            shown[key] = _safe(value)
    return rows, {k: v for k, v in shown.items() if v is not None}


def _file(path):
    """Отпечаток файла из папки хуков: содержимое, право на запуск, цель ссылки."""
    link = os.readlink(path) if os.path.islink(path) else ""
    try:
        with open(path, "rb") as f:
            data = f.read()
        mode = os.stat(path).st_mode & 0o111
    except OSError:
        data, mode = b"", -1
    return _sha(b"%d\0" % mode + os.fsencode(link) + b"\0" + data)


def _inside(path, folder):
    path, folder = os.path.normcase(path), os.path.normcase(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _hooks(project):
    """→ (папка хуков, {путь: отпечаток}); проект не в репозитории — ("", {})."""
    try:
        out = _git(project, "rev-parse", "--show-toplevel", "--git-common-dir", "--git-dir", "--git-path", "hooks")
    except OSError:
        return "", {}
    top, common, gitdir, hooks = [os.path.realpath(os.path.join(project, line))
                                  for line in out.decode("utf-8", "surrogateescape").splitlines()]
    project = os.path.realpath(project)
    if _inside(project, hooks):                     # хуки — сам проект или папка над ним: только то, что git запустит
        paths = [os.path.join(hooks, name) for name in HOOK_NAMES]
        paths = [p for p in paths if os.path.lexists(p)]
    else:
        root, parent = hooks, os.path.dirname(hooks)
        # `.husky/_` → `.husky/`: скрипты рядом с папкой хуков; `.git/` и корень проекта целиком не берутся
        if _inside(hooks, top) and not _inside(hooks, common) and not _inside(hooks, gitdir) and not _inside(project, parent):
            root = parent
        paths = []
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIPPED]
            paths += [os.path.join(folder, n) for n in files + [d for d in dirs if os.path.islink(os.path.join(folder, d))]]
    shown = lambda p: (os.path.relpath(p, top) if _inside(p, top) else p).replace("\\", "/")
    return hooks, {shown(p): _file(p) for p in paths}


def _read(project):
    config, shown = _config(project)
    folder, hooks = _hooks(project)
    return {"config": config, "hooksDir": folder, "hooks": hooks}, shown


def snapshot(project):
    """Действующие настройки git и файлы хуков проекта — только отпечатки, пригодно для JSON. Сбой git — OSError."""
    return _read(project)[0]


def _word(key, old, new):
    return "добавлено" if key not in old else "убрано" if key not in new else "изменено"


def changes(project, before):
    """Что изменилось после `snapshot` — строки словами без значений секретов; пусто — то же самое."""
    try:
        now, shown = _read(project)
    except OSError:
        return ["настройки git не читаются: `git config --list` не отвечает"]
    out = []
    old, new = before["config"], now["config"]
    for key in sorted(set(old) | set(new), key=lambda k: (new.get(k) or old[k])[:2]):
        if old.get(key) != new.get(key):
            origin, name, _ = new.get(key) or old[key]
            value = "" if key not in new else " = " + shown[key] if key in shown else " — значение скрыто"
            out.append("настройки git, %s: %s%s (%s)" % (_word(key, old, new), name, value, origin))
    if before["hooksDir"] != now["hooksDir"]:
        out.append("хуки: git берёт их теперь из другой папки")
    old, new = before["hooks"], now["hooks"]
    out += ["хуки, %s: %s" % (_word(p, old, new), p) for p in sorted(set(old) | set(new)) if old.get(p) != new.get(p)]
    return [redact_secrets(line)[0] for line in out]


def nested(project):
    """{путь: отпечаток настроек и хуков} вложенных репозиториев из индекса: `git status` заходит в каждый и запускает
    его core.fsmonitor и хуки, а сверка самого проекта их не видит. Сбой git — OSError."""
    top = _git(project, "rev-parse", "--show-toplevel").decode("utf-8", "replace").strip()
    found, queue, seen = {}, [top], set()
    while queue:
        repo = queue.pop()
        for entry in _git(repo, "-c", "core.fsmonitor=false", "ls-files", "-s", "-z").split(b"\0"):
            if not entry.startswith(b"160000 "):
                continue
            sub = os.path.join(repo, os.fsdecode(entry.split(b"\t", 1)[1]))
            real = os.path.realpath(sub)
            if real not in seen and os.path.exists(os.path.join(sub, ".git")):
                seen.add(real)
                queue.append(sub)
                found[os.path.relpath(sub, top).replace("\\", "/")] = _sha(json.dumps(snapshot(sub), sort_keys=True).encode())
    return found


# ── одна посадка или проверка ───────────────────────────────────────────────

def _code(base):
    """{путь: отпечаток} кода в `.shopfloor/`: запущенный из этой папки процесс выполнит его при `import`."""
    found = {}
    for folder, dirs, files in os.walk(base):
        # не имя модуля (папка прогона), кэш и рабочие копии тасков внутри worktrees/ не импортируются
        dirs[:] = [] if os.path.basename(folder) == "worktrees" else [d for d in dirs if d.isidentifier() and d != "__pycache__"]
        links = [d for d in dirs if os.path.islink(os.path.join(folder, d))]
        for name in links + [n for n in files if n.lower().endswith(CODE_SUFFIXES)]:
            path = os.path.join(folder, name)
            found[os.path.relpath(path, base).replace("\\", "/")] = _file(path)
    return found


def _seal(project):
    """До проверки: нужные потом модули загружены, папки проекта убраны из sys.path — туда пишет код таска."""
    for name in LATE:
        with contextlib.suppress(Exception):        # нет копии модуля — откажет команда, которой он нужен
            importlib.import_module(name)
    project, stdlib = os.path.realpath(project), os.path.dirname(os.path.realpath(os.__file__))
    real = lambda entry: os.path.realpath(entry or ".")
    import_path[:] = [p for p in import_path if not _inside(real(p), project) or _inside(real(p), stdlib)]


def _bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


class Guard:
    """Окружение проверки и то, что было до неё. `own_state` — state.js во время проверки пишет только ядро;
    `verify() -> причина | None` — условие вызывающего."""

    def __init__(self, base, state, own_state=False, verify=None):
        self.base, self.project = base, os.path.dirname(base)
        self.env, self.removed = check_env(base, state)
        self.state_file = os.path.join(base, "state.js") if own_state else None
        self.verify, self.before, self.repos, self.code, self.written = verify, None, None, None, None

    def take(self):
        """Перед проверкой. Снимок git — один на всю посадку, запись ядра в state.js — свежая. Сбой git — OSError."""
        _seal(self.project)
        if self.before is None:
            self.before, self.repos, self.code = snapshot(self.project), nested(self.project), _code(self.base)
        if self.state_file:
            self.written = _bytes(self.state_file)

    def refusal(self):
        """Сразу после проверки и после коммита. → (шаг, слова) или None; подменённый state.js возвращается."""
        found = []
        lines = changes(self.project, self.before)
        if lines:
            found.append(("сверка", "настройки git или хуки изменились:" + "".join("\n  - " + x for x in lines[:20])))
        folder = os.path.basename(self.base)
        try:                                # подложенный .pyc сверкой не отличить от своего, а кэш пересоберётся
            shutil.rmtree(os.path.join(self.base, "__pycache__"))
        except FileNotFoundError:
            pass
        except OSError:
            found.append(("сверка", "не удаляется %s/__pycache__ — удали его до следующей команды ap.py" % folder))
        now = _code(self.base)
        moved = sorted(p for p in set(now) | set(self.code) if now.get(p) != self.code.get(p))
        if moved:
            found.append(("сверка", "код в %s/ изменился — убери это до следующей команды ap.py, она его выполнит:" % folder
                          + "".join("\n  - " + redact_secrets(p)[0] for p in moved[:20])))
        if self.state_file and self.written is not None and _bytes(self.state_file) != self.written:
            tmp = self.state_file + ".tmp"
            with open(tmp, "wb") as f:
                f.write(self.written)
            state_io.replace_with_retry(tmp, self.state_file)
            found.append(("состояние", "state.js изменён не ядром — возвращена запись ядра"))
        why = self.verify() if self.verify else None
        if why:
            found.append(("сверка", why))
        else:                                       # после verify: до него из git — только config и rev-parse
            try:
                now = nested(self.project)
                moved = sorted(p for p in set(now) | set(self.repos) if now.get(p) != self.repos.get(p))
            except OSError:
                moved = ["не читаются"]
            if moved:
                found.append(("сверка", "вложенные репозитории изменились (git status заходит в них и запускает их программы):"
                              + "".join("\n  - " + redact_secrets(p)[0] for p in moved[:20])))
        return (found[0][0], "\n".join(words for _, words in found)) if found else None
