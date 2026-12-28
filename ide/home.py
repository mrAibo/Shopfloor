"""Папка IDE вне проекта (spec §7.3): разрешения, журнал, отложенное. Здесь же список закрытых папок."""
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))

import brand  # noqa: E402
import shell  # noqa: E402


def folder(project):
    """Папка IDE этого проекта: `~/.shopfloor/ide/<отпечаток пути>` (или в `$SHOPFLOOR_HOME`)."""
    path = os.path.normcase(os.path.realpath(project))
    return brand.home() / "ide" / hashlib.sha256(path.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def side(project):
    """Служебное самой IDE рядом с её папкой — замок, снимок перед кодом модели, отпечаток state.js: пишется и тогда,
    когда папка IDE под сверкой."""
    path = folder(project)
    return path.with_name(path.name + ".run")


def closed_file():
    """Один список на все проекты: строки вписывает человек, изначально файла нет."""
    return brand.home() / "ide" / "closed.txt"


def closed(project):
    """Строки closed.txt, закрывающие `project`: сама папка или любая над ней. Не читается — ValueError."""
    try:
        text = closed_file().read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeError) as exc:
        raise ValueError("%s не читается (%s): сохрани в utf-8" % (closed_file(), type(exc).__name__)) from exc
    real = Path(os.path.realpath(project))
    chain = [p for p in (real, *real.parents) if p.exists()]
    found = []
    for line in text.splitlines():
        line = line.strip().strip('"')                        # «Копировать как путь» даёт кавычки
        if not line:
            continue
        path = os.path.expanduser(shell.native(line))
        if not os.path.isabs(path):
            raise ValueError("%s: нужен полный путь, а не «%s»" % (closed_file(), line))
        if os.path.isdir(path) and any(os.path.samefile(p, path) for p in chain):
            found.append(line)                                # samefile: регистр, ссылки и `/c/…` не обходят список
    return found
