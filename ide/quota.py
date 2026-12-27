"""Лимит подписки (ADR 0038): что сообщает `rate_limit_event` Claude Code и когда из-за этого спросить человека.

Берутся только поля ниже. Все, кроме статуса, необязательные: нет поля — «нет данных», а не ноль. Незнакомые поля не
берутся и ничему не мешают. Строка лимита — поля события и `seen`, когда оно получено (секунды Unix).
"""
import json
import math
from pathlib import Path

WORDS = ("status", "rateLimitType", "overageStatus", "overageDisabledReason", "errorCode")
NUMBERS = ("resetsAt", "utilization", "overageResetsAt")
FLAGS = ("isUsingOverage", "overageEnabled")
RESERVE = 10                        # процентов окна, пока человек не назвал своё
RESERVE_FILE = "reserve.json"       # в `.run`: окно пишет его и по ходу запуска, сверка туда не смотрит


def fields(event):
    """Известные поля события → dict; нет статуса — None."""
    info = event.get("rate_limit_info") if isinstance(event, dict) else None
    if not isinstance(info, dict):
        return None
    found = {k: info[k][:40] for k in WORDS if isinstance(info.get(k), str)}
    found.update((k, info[k]) for k in NUMBERS if type(info.get(k)) in (int, float) and 0 <= info[k] < math.inf)
    found.update((k, info[k]) for k in FLAGS if type(info.get(k)) is bool)
    return found if "status" in found else None


def overage(row):
    """Идёт ли работа за доплату сверх подписки."""
    return (row.get("isUsingOverage") is True
            or row.get("rateLimitType") == "overage" and row["status"] != "rejected"
            or row["status"] == "rejected" and row.get("overageStatus") in ("allowed", "allowed_warning"))


def exhausted(row):
    """Лимит кончился и доплатой не перекрыт."""
    return row["status"] == "rejected" and not overage(row)


def used(row):
    """Занятая доля окна 0..1 или None. По документации это доля; число больше 1 — проценты."""
    share = row.get("utilization")
    return None if share is None else min(share / 100 if share > 1 else share, 1.0)


def resets(row):
    """Когда сброс, секунды Unix, или None. Число больше 10^11 — миллисекунды."""
    at = row.get("resetsAt")
    return None if at is None else at / 1000 if at > 1e11 else at


def stale(row, now):
    """Окно уже сброшено: значение прежнее, а не нынешнее."""
    return resets(row) is not None and now >= resets(row)


def latest(rows):
    """Последняя строка каждого окна, по имени окна."""
    found = {}
    for row in sorted(rows, key=lambda r: r.get("seen") or 0):
        found[row.get("rateLimitType", "")] = row
    return [found[name] for name in sorted(found)]


def newest(rows):
    return max(rows, key=lambda r: r.get("seen") or 0, default=None)


def concern(rows, reserve, now):
    """Что мешает начать запуск → ("rejected" | "reserve" | "warning", строка) или None. Сброшенные окна не в счёт."""
    current = [r for r in latest(rows) if not stale(r, now)]
    for kind, bad in (("rejected", exhausted),
                      ("reserve", lambda r: used(r) is not None and round((1 - used(r)) * 100, 6) < reserve),
                      ("warning", lambda r: used(r) is None and r["status"] == "allowed_warning")):
        for row in current:
            if bad(row):
                return kind, row
    return None


def view(rows, now):
    """Что показывает окно: по строке на окно лимита; `left` — остаток в процентах, None — нет данных."""
    return [{"window": r.get("rateLimitType", ""), "status": r["status"], "seen": r.get("seen"), "resets": resets(r),
             "left": None if used(r) is None else round((1 - used(r)) * 100), "stale": stale(r, now),
             "overage": overage(r)} for r in latest(rows)]


def reserve(side):
    """Резерв подписки в процентах, какой назвал человек."""
    try:
        value = json.loads((Path(side) / RESERVE_FILE).read_text(encoding="ascii"))["reserve"]
    except (OSError, ValueError, KeyError, TypeError):
        return RESERVE
    return value if type(value) is int and 0 <= value <= 100 else RESERVE


def set_reserve(side, value):
    Path(side).mkdir(mode=0o700, parents=True, exist_ok=True)
    (Path(side) / RESERVE_FILE).write_text(json.dumps({"reserve": value}), encoding="ascii")
