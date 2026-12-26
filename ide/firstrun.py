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

GIT = "поставь Git (https://git-scm.com/downloads; на Windows — `winget install Git.Git`) и запусти IDE снова"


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
        return "это не репозиторий git: нажми «Создать репозиторий» — без него сборку не проверить и не откатить"
    top = _git(project, "rev-parse", "--show-toplevel")
    if not top:
        return "git не читает этот репозиторий: выполни в папке проекта `git status` и исправь, что он назовёт"
    return "" if os.path.samefile(top, project) else "папка — не корень репозитория: укажи в --project корень " + top


def _key_todo(project, login):
    """Поля для ключа нет: хватает входа в Claude Code. Мешать могут настройки проекта, меняющие, чем платить."""
    try:
        claude._check_project(project)
    except executors.ExecutorError as exc:
        return str(exc)
    return "" if login else "вводить ключ не нужно, IDE его не спрашивает и не хранит: хватит входа в Claude"


def check(project, find=None):
    """→ [(что проверено, пройдено, что сделать)]; у пройденного — пусто."""
    project = os.path.realpath(project)
    rows = [("Python", "" if sys.version_info >= (3, 11) else "нужен Python 3.11 или новее: https://www.python.org/downloads"),
            ("Git", "" if shutil.which("git") else GIT)]
    if not rows[1][1]:
        rows += [("Репозиторий", _repo_todo(project))]
        rows += [("Git " + key, "" if _git(project, "config", key) else
                  "git не знает, кем подписать коммит: выполни `git config --global %s \"%s\"`" % (key, example))
                 for key, example in (("user.name", "Твоё имя"), ("user.email", "твоя почта"))]
    probe = executors.get("claude", find).probe(project)
    rows += [("Вход в Claude", probe.problem or ""), ("Ключи", _key_todo(project, not probe.problem))]
    return [(name, not todo, todo) for name, todo in rows]
