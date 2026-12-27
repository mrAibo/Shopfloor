"""Лимит подписки (ADR 0038): что сообщает `rate_limit_event` Claude Code и когда из-за этого спросить человека.

Берутся только поля ниже. Все, кроме статуса, необязательные: нет поля — «нет данных», а не ноль. Незнакомые поля не
берутся и ничему не мешают: в строку идут только их имена (`unknown`). Строка лимита — поля события и `seen`, когда оно
получено (секунды Unix).

Верхние поля относятся к окну из `rateLimitType`; остальные окна — из `unifiedWindows` (поле внутреннее: нет его или
форма другая — берутся только верхние). Строка такого окна помечена `unified`: отклоняются ли запросы и идёт ли
доплата, решают только верхние поля.
"""
import json
import math
from pathlib import Path

WORDS = ("status", "rateLimitType", "overageStatus", "overageDisabledReason", "errorCode")
NUMBERS = ("resetsAt", "utilization", "overageResetsAt")
FLAGS = ("isUsingOverage", "overageEnabled")
EVENT = ("type", "rate_limit_info", "uuid", "session_id")          # сам конверт события
WINDOW = ("utilization", "resetsAt", "status")                     # что берётся у окна из `unifiedWindows`
RESERVE = 10                        # процентов окна, пока человек не назвал своё
RESERVE_FILE = "reserve.json"       # в `.run`: окно пишет его и по ходу запуска, сверка туда не смотрит


def _numbers(data, names):
    return {k: data[k] for k in names if type(data.get(k)) in (int, float) and 0 <= data[k] < math.inf}


def rows(event):
    """Событие → строки лимита: первая — верхние поля, дальше по строке на другие окна; нет статуса — пусто."""
    info = event.get("rate_limit_info") if isinstance(event, dict) else None
    if not isinstance(info, dict) or not isinstance(info.get("status"), str):
        return []
    top = {k: info[k][:40] for k in WORDS if isinstance(info.get(k), str)}
    top.update(_numbers(info, NUMBERS))
    top.update((k, info[k]) for k in FLAGS if type(info.get(k)) is bool)
    unknown = {"event." + k for k in event if k not in EVENT}
    unknown.update(k for k in info if k not in WORDS + NUMBERS + FLAGS + ("unifiedWindows",))
    windows, found = info.get("unifiedWindows"), {}
    if isinstance(windows, dict):
        for name, entry in windows.items():
            entry = entry if isinstance(entry, dict) else {}
            data = _numbers(entry, ("utilization", "resetsAt"))
            if isinstance(entry.get("status"), str):
                data["status"] = entry["status"][:40]
            unknown.update("unifiedWindows." + k for k in entry if k not in WINDOW)
            if data:
                found[name[:40]] = data
            else:
                unknown.add("unifiedWindows." + name)              # окно есть, а читать в нём нечего
    elif windows is not None:
        unknown.add("unifiedWindows")
    top = dict(found.pop(top.get("rateLimitType"), {}), **top)     # своё окно: чего нет наверху — из него
    if unknown:
        top["unknown"] = sorted(name[:60] for name in unknown)[:30]
    return [top] + [dict(data, status=data.get("status", ""), rateLimitType=name, unified=True)
                    for name, data in found.items()]


def overage(row):
    """Идёт ли работа за доплату сверх подписки."""
    return not row.get("unified") and (
        row.get("isUsingOverage") is True
        or row.get("rateLimitType") == "overage" and row["status"] != "rejected"
        or row["status"] == "rejected" and row.get("overageStatus") in ("allowed", "allowed_warning"))


def exhausted(row):
    """Лимит кончился и доплатой не перекрыт."""
    return not row.get("unified") and row["status"] == "rejected" and not overage(row)


def used(row):
    """Занятая доля окна 0..1 или None. Больше 1 — перерасход сверх окна, а не проценты: остатка нет."""
    share = row.get("utilization")
    return None if share is None else min(share, 1.0)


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


def key(kind, row):
    """По чему человек уже сказал «продолжить»: повод, окно и его сброс."""
    return kind, row.get("rateLimitType"), row.get("resetsAt")


def concern(rows, reserve, now, allowed=()):
    """Что мешает начать запуск → ("rejected" | "reserve" | "warning", строка) или None. Сброшенные окна и то, о чём
    человек уже сказал «продолжить» (`allowed` из `key`), не в счёт."""
    current = [r for r in latest(rows) if not stale(r, now)]
    for kind, bad in (("rejected", exhausted),
                      ("reserve", lambda r: r.get("unified") and r["status"] == "rejected"
                                  or used(r) is not None and round((1 - used(r)) * 100, 6) < reserve),
                      ("warning", lambda r: used(r) is None and r["status"] == "allowed_warning")):
        for row in current:
            if bad(row) and key(kind, row) not in allowed:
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
