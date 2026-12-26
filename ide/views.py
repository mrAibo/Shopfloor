"""То, что окно показывает о прогоне, — только чтение."""
import os
import re
import sys
from pathlib import Path

for _folder in (str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import engine  # noqa: E402
import model_router  # noqa: E402
import run_core  # noqa: E402

COLUMNS = ("id", "title", "difficulty", "model", "effort", "advised_model", "advised_effort", "reviewer", "reason",
           "status")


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
