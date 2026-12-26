"""Первая проверка: чего не хватает, чтобы начать, и что именно сделать. Модель не вызывается, ключи не спрашиваются."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import executors  # noqa: E402
from executors import claude  # noqa: E402
import strings_ru as ui  # noqa: E402


def _git(project, *args):
    try:
        r = subprocess.run(["git", "-C", project, *args], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""


def repo(project):
    """Папка внутри репозитория git: `.git` в ней самой или выше."""
    real = Path(os.path.realpath(project))
    return any((p / ".git").exists() for p in (real, *real.parents))


def _repo_todo(project):
    if not repo(project):
        return ui.NOT_REPO
    top = _git(project, "rev-parse", "--show-toplevel")
    if not top:
        return ui.UNREADABLE_REPO
    return "" if os.path.samefile(top, project) else ui.NOT_REPO_ROOT + top


def _key_todo(project, login):
    """Поля для ключа нет: хватает входа в Claude Code. Мешать могут настройки проекта, меняющие, чем платить."""
    try:
        claude._check_project(project)
    except executors.ExecutorError as exc:
        return str(exc)
    return "" if login else ui.NO_KEY_NEEDED


def check(project, find=None):
    """→ [(что проверено, пройдено, что сделать)]; у пройденного — пусто."""
    project = os.path.realpath(project)
    rows = [("Python", "" if sys.version_info >= (3, 11) else ui.OLD_PYTHON),
            ("Git", "" if shutil.which("git") else ui.GIT_TODO)]
    if not rows[1][1]:
        rows += [(ui.REPOSITORY, _repo_todo(project))]
        rows += [("Git " + key, "" if _git(project, "config", key) else ui.SIGNATURE_TODO % (key, example))
                 for key, example in ui.SIGNATURE]
    probe = executors.get("claude", find).probe(project)
    rows += [(ui.CLAUDE_LOGIN, probe.problem or ""), (ui.KEYS, _key_todo(project, not probe.problem))]
    return [(name, not todo, todo) for name, todo in rows]
