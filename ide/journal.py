"""Журнал запусков в папке IDE (spec §6.8): начало пишется до запуска, конец после — так виден оборванный.

Файл `journal.jsonl`, строка JSON на событие, сразу на диске. Значения, похожие на секреты, вырезаются.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))

import run_core  # noqa: E402


def _clean(value):
    if isinstance(value, str):
        return run_core.redact_secrets(value)[0]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


class Journal:
    def __init__(self, home):
        self.path = Path(home) / "journal.jsonl"

    def add(self, event, **fields):
        """Дописать строку и сбросить на диск; не записалось — OSError: без записи о начале запускать нельзя."""
        line = json.dumps(_clean(dict(fields, at=run_core.now(), event=event))).encode("ascii") + b"\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a+b") as f:
            if f.seek(0, os.SEEK_END):
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    line = b"\n" + line                  # оборванная строка не склеится с новой
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

    def read(self):
        """Все целые записи по порядку; оборванная строка пропускается."""
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return []
        rows = []
        for line in data.split(b"\n"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and "event" in row:
                rows.append(row)
        return rows

    def unfinished(self):
        """Запись `start` запуска без `end` или None. Запуски идут по одному: решает последняя из этих двух."""
        for row in reversed(self.read()):
            if row["event"] in ("start", "end"):
                return row if row["event"] == "start" else None
        return None
