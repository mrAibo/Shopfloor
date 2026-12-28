"""Прогноз расхода перед сборкой — по журналам прошлых сборок IDE на этом компьютере (все проекты).

Из журнала берутся только числа, класс таска, модель и роль: названия проектов и тексты сюда не попадают. Прогноз
только показывается: маршрут тасков он не меняет.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))

import brand  # noqa: E402
import journal  # noqa: E402

FEW = 3                                             # меньше тасков в истории — «мало данных», а не числа
MODELS = ("haiku", "sonnet", "opus")
OVERHEAD = ("planner", "review", "acceptance")      # считаются на сборку целиком, отдельной строкой
METRICS = ("tokens", "minutes", "usd")


def _model(name):
    return next((m for m in MODELS if m in str(name or "")), None)


def _total(launches):
    """Расход запусков [(start, end)] вместе; у какого-то запуска чего-то нет — None: неполное не считается."""
    values = [(end.get("tokens"), end.get("seconds"), end.get("usd")) for _, end in launches]
    if not values or any(type(v) not in (int, float) for row in values for v in row):
        return None
    tokens, seconds, usd = (sum(column) for column in zip(*values))
    return {"tokens": tokens, "minutes": seconds / 60, "usd": usd}


def samples(rows):
    """Журнал одного проекта → (таски: [(класс, модель, расход)], прочее: [расход] по каждой сданной сборке)."""
    starts = {r["launch"]: r for r in rows if r["event"] == "start" and r.get("launch")}
    spent = {r["launch"]: (starts[r["launch"]], r)          # повторная запись `end` того же запуска — одна
             for r in rows if r["event"] == "end" and r.get("launch") in starts}
    of = {}
    for start, end in spent.values():
        role = start.get("role")                            # в старых журналах роли нет: не берётся
        if role == "executor":
            of.setdefault((end.get("run"), end.get("ticket")), []).append((start, end))
        elif role in OVERHEAD:
            of.setdefault((end.get("run"), None), []).append((start, end))
    tasks = []
    for key in sorted({(r.get("run"), r.get("ticket")) for r in rows if r["event"] == "built"}, key=repr):
        launches = of.get(key, [])
        used = _total(launches)
        if used:                                            # модель — та, на которой таск доделали
            tasks.append((launches[0][0].get("difficulty"), _model(launches[-1][0].get("model")), used))
    landed = sorted({r.get("run") for r in rows if r["event"] == "landed"}, key=repr)
    return tasks, [used for used in (_total(of.get((run, None), [])) for run in landed) if used]


def history():
    """Всё посаженное и сданное на этом компьютере → (таски, прочее), как в `samples`."""
    # shortcut: журналы читаются заново на каждый вызов; станут большими — кэш по времени изменения файла
    tasks, other = [], []
    for path in sorted((brand.home() / "ide").glob("*/journal.jsonl")):
        try:
            found, around = samples(journal.Journal(path.parent).read())
        except (OSError, KeyError, TypeError):
            continue
        tasks += found
        other += around
    return tasks, other


def _estimate(groups):
    """`groups` — для каждого таска плана список расходов похожих из истории → разброс суммы и сколько их всего."""
    count = sum(len(g) for g in {id(g): g for g in groups}.values())
    state = "none" if not groups or not all(groups) else "few" if min(map(len, groups)) < FEW else "ok"
    found = {"state": state, "count": count}
    for metric in METRICS:
        found[metric] = [sum(pick(x[metric] for x in g) for g in groups) for pick in (min, max)] if state == "ok" else None
    return found


def build(tickets, tasks, other):
    """`tickets` — [(класс, модель по плану)] непосаженных тасков → строки прогноза: `plan` (как в плане), каждая
    модель (если бы всё шло на ней) и `overhead` — планирование, ревью и приёмка."""
    pools = {}
    for difficulty, model, used in tasks:
        if difficulty and model:
            pools.setdefault((difficulty, model), []).append(used)
    rows = [("plan", [pools.get((difficulty, _model(model)), []) for difficulty, model in tickets])]
    rows += [(name, [pools.get((difficulty, name), []) for difficulty, _ in tickets]) for name in MODELS]
    rows.append(("overhead", [other]))
    return [dict(_estimate(groups), model=name) for name, groups in rows]
