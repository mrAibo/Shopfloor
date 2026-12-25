"""План в окне IDE. Здесь — его утверждение: запись самой IDE, а не `state.js`, поэтому ни одна команда агента
(`answered`, `stage build`, `set mode=full`) план не утверждает. План, сделанный в чате, утверждается так же.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import home  # noqa: E402
import run_core  # noqa: E402
import run_moves  # noqa: E402
import state_io  # noqa: E402
import watch  # noqa: E402

FILE = "approval.json"              # в папке IDE: {прогон: отпечаток утверждённого}


class PlanError(Exception):
    pass


def _read(project):
    base = os.path.join(os.path.realpath(project), brand.FOLDER)
    state = run_core.read(base)
    if state is None:
        raise PlanError("прогона нет: утверждать нечего")
    return base, state


def digest(project):
    """Отпечаток того, что утверждает человек: исходные таски, `spec.md`, строки проверки. F-таски ревью и записи о
    построенном в `interfaces.md` в него не входят."""
    base, state = _read(project)
    run = run_core.run_dir(base, state.get("dir"))
    tickets = {os.path.basename(p): state_io.ticket_fingerprint(Path(p).read_bytes())
               for p in run_core.ticket_files(run, "*.md") if not re.match(r"F\d+[-_.]", os.path.basename(p))}
    if not tickets:
        raise PlanError("в плане нет ни одного таска: утверждать нечего")
    spec = Path(run, "spec.md")
    planned = [t for t in state.get("tickets") or [] if not re.fullmatch(r"F\d+", str(t.get("id")))]
    parts = [sorted(tickets.items()), state_io.ticket_fingerprint(spec.read_bytes()) if spec.is_file() else None,
             watch.check_lines(base, dict(state, tickets=planned))]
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
