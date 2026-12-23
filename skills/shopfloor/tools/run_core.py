#!/usr/bin/env python3
"""Ядро прогона: манифест, таски, этапы и правила плана — без печати, без выхода и без привязки к папке.

`ap.py` — команды поверх этих функций. Другая программа (редактор, IDE) берёт отсюда же:
`run_core.status("<проект>/.autopilot")` — то, что печатает `ap.py status` (docs/autopilot/core-api.md).
Папка прогона `run` приходит аргументом, отказ — исключение RunError.
"""

import glob
import hashlib
import json
import os
import re

import state_io

API_VERSION = 1


class RunError(Exception):
    pass


def run_dir(base, name):
    """Папка прогона внутри `.autopilot`; имя не по образцу — RunError (путь наружу не строится)."""
    if not isinstance(name, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*(?:--wip)?", name):
        raise RunError("недопустимое имя папки прогона: %r" % (name or ""))
    return os.path.join(base, name)


ORDER = ["preflight", "manifest", "briefing", "spec", "plan", "build", "review", "final"]
# Этап, чей результат лежит на диске, пройден — даже если его забыли отметить.
ARTIFACT = {"manifest": "manifest.md", "spec": "spec.md", "plan": "tickets/*.md"}
QUOTE_MAX = 240
ROW_ID = re.compile(r"^[RGD]\d+[a-z]?$")
PIPE = re.compile(r"(?<!\\)\|")          # «\|» внутри цитаты — не граница колонки
STATUS_KEY = {"done": "done", "in-ticket": "inTicket", "in-spec": "inSpec",
              "placeholder": "placeholder", "deferred": "deferred", "dropped": "dropped"}
FIX_TICKET_FILE = re.compile(r"F\d+-.*\.md$")
FIELD = re.compile(r"^\*\*([^*:]+):?\*\*:?\s*(.*)$")
# Те же шаблоны, что в tests/test_no_machine_data.py (не расширять сверх них).
MACHINE_PATH_PATTERNS = [
    re.compile(r"[A-Za-z]:\\Users\\(?!<|demo\\|user\\|example\\)[A-Za-z0-9_.-]+\\"),
    re.compile(r"/(?:home|Users)/(?!<|demo/|user/|example/)[a-z0-9_.-]+/", re.I),
]


def ticket_files(run, pattern):
    """Файлы тасков прогона по шаблону имени — единственный glob по `tickets/`.
    Путь экранирован: `[`, `]` и `*` в папке проекта не читаются как шаблон."""
    return glob.glob(os.path.join(glob.escape(run), "tickets", pattern))


def artifact_present(run, art):
    """Файл-след этапа (`manifest.md`, `tickets/*.md`) лежит в папке прогона?"""
    if art.startswith("tickets/"):
        return bool(ticket_files(run, art[len("tickets/"):]))
    return os.path.exists(os.path.join(run, art))


def cells_of(line):
    return PIPE.split(line.strip().strip("|"))


def plain(cell):
    """Ячейка манифеста как текст для страницы: без разметки, «\\|» — обратно в «|»."""
    t = re.sub(r"\*+|`", "", cell.replace("\\|", "|")).strip()
    return t if len(t) <= QUOTE_MAX else t[:QUOTE_MAX - 1].rstrip() + "…"


def manifest_table(run):
    """Строки manifest.md: ID в первой колонке, цитата во второй, статус в третьей,
    основание в четвёртой."""
    try:
        with open(os.path.join(run, "manifest.md"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    rows = []
    for line in text.splitlines():
        raw = cells_of(line)
        cells = [c.strip().strip("`*") for c in raw]
        if len(cells) >= 3 and ROW_ID.match(cells[0]):
            rows.append({"id": cells[0], "text": plain(raw[1]) if len(raw) > 1 else "",
                         "status": cells[2].split()[0].lower() if cells[2] else "open",
                         "why": plain(raw[3]) if len(raw) > 3 else ""})
    return rows


def manifest_rows(run):
    """[(id, status)] из таблицы manifest.md."""
    rows = manifest_table(run)
    return None if rows is None else [(r["id"], r["status"]) for r in rows]


def plan_contract_digest(run):
    """Bind G3 to requirement wording and the exact planned ticket files.

    Ticket acceptance legitimately changes manifest progress columns, but
    must not change requirement ID/text/rationale or silently remove/replace
    a planned ticket. Include D constraints and ticket file names and bytes.
    """
    rows = manifest_table(run)
    if not rows:
        return None
    contract = [[r["id"], r["text"], r["why"]] for r in rows]
    tickets = []
    for path in sorted(ticket_files(run, "*.md")):
        if FIX_TICKET_FILE.match(os.path.basename(path)):
            continue                      # fix-таски (F<n>-*.md) создаёт ревью ветки: контракт плана их не включает
        try:
            with open(path, "rb") as source:
                digest = hashlib.sha256(source.read()).hexdigest()
        except OSError:
            return None
        tickets.append([os.path.basename(path), digest])
    payload = json.dumps([contract, tickets], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def plan_validation_digest(run):
    """G3 input snapshot: include manifest statuses, unlike the finish contract.

    Status changes can affect whether an unassigned requirement needs a ticket.
    Accepting completed tickets may change statuses later, so this checksum is
    only a pre-dispatch check for the pending-ticket batch apply operation.
    """
    contract = plan_contract_digest(run)
    rows = manifest_rows(run)
    if contract is None or rows is None:
        return None
    payload = json.dumps([contract, rows], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def recount(state, run):
    table = manifest_table(run)
    if table is None:
        return
    # Список для страницы — слова пользователя и что с ними стало. Основание нужно
    # только там, где требование не сделано как написано.
    state["reqList"] = [dict({"id": r["id"], "text": r["text"], "status": r["status"]},
                             **({"why": r["why"]} if r["status"] in ("placeholder", "deferred", "dropped")
                                and r["why"] not in ("", "—", "-") else {}))
                        for r in table if not r["id"].startswith("D")]
    rows = [(r["id"], r["status"]) for r in table]
    rows = [(i, st) for i, st in rows if not i.startswith("D")]   # D## — ограничение, не требование
    r = {"total": len(rows), "done": 0, "inTicket": 0, "inSpec": 0,
         "placeholder": 0, "deferred": 0, "dropped": 0}
    for _, st in rows:
        if st in STATUS_KEY:
            r[STATUS_KEY[st]] += 1
    state["requirements"] = r


def manifest_update(run, changes):
    """Переписывает статус (третья колонка) и «Где» (пятая) у строк манифеста.
    changes: {id: (статус, добавка к «Где»)}. Возвращает список изменённых id."""
    path = os.path.join(run, "manifest.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError:
        return []
    touched = []
    for n, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            continue
        cells = cells_of(line)
        rid = cells[0].strip().strip("`*") if cells else ""
        if rid not in changes or len(cells) < 3:
            continue
        status, where = changes[rid]
        cells[2] = " %s " % status
        if where and len(cells) >= 5:
            cur = cells[4].strip()
            cells[4] = " %s " % (where if cur in ("", "—", "-") else
                                 cur if where in cur else "%s → %s" % (cur, where))
        lines[n] = "|" + "|".join(cells) + "|"
        touched.append(rid)
    if touched:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    return touched


def parse_ticket(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    base = os.path.basename(path)
    tid = re.match(r"(\w+?)[-_.]", base)
    tid = tid.group(1) if tid else base[:2]
    title = ""
    f = {}
    for line in text.splitlines():
        s = line.strip()
        if not title and s.startswith("# "):
            title = re.sub(r"^#\s*\w+\s*[—–-]\s*", "", s).strip() or s[2:]
        m = FIELD.match(s)
        if m:
            f[m.group(1).strip().lower()] = m.group(2).strip()

    def ids(v):
        return [x for x in re.findall(r"[A-Za-z]*\d+[a-z]?(?:\.\d+)?", v or "")]

    def get(*names):
        for n in names:
            if n in f:
                return f[n]
        return ""
    wave = re.search(r"\d+", get("волна", "wave"))
    return {
        "id": tid, "title": title,
        "requirements": ids(get("требования", "requirements")),
        "blockedBy": re.findall(r"[A-Za-z]*\d+[a-z]?", get("зависит от", "blocked by")),
        "wave": int(wave.group()) if wave else None,
        "zone": re.findall(r"`([^`]+)`", get("зона", "zone")),
        "review": get("ревью", "review") or None,
        "model": get("модель", "model") or None,
        "repro": get("вид", "kind").strip().lower() == "воспроизведение",
        "testsEdit": get("правка тестов", "tests edit") or None,
    }


def dep_id(ref, ids):
    """Ссылка из «Зависит от» → id таска. `2`, `02`, `T2` — это таск 02; ссылка, которая
    сама есть id таска (`F1`, `E34`), остаётся как есть; любая другая — тоже как есть,
    и check-plan назовёт её несуществующей. Цифры из чужой ссылки не вынимаются никогда."""
    if ref in ids:
        return ref
    m = re.match(r"^[Tt]?(\d+)$", ref)
    return m.group(1).zfill(2) if m else ref


def machine_path_hits(text):
    """Пути машины в тексте → [(номер строки, совпадение)]."""
    return [(n, m.group(0)) for n, line in enumerate(text.splitlines(), 1)
            for p in MACHINE_PATH_PATTERNS for m in p.finditer(line)]


def plan_problems(state, run):
    """G3 механически: каждое живое требование — в таске, каждый таск — от требования,
    у каждого таска зона и волна, в одной волне зоны не пересекаются."""
    problems = []
    rows = manifest_rows(run)
    if not rows:
        problems.append("манифест отсутствует или пуст")
    tickets = state.get("tickets") or []
    if not tickets:
        problems.append("план пуст: нет ни одного таска")
    rows = rows or []
    if len({t["id"] for t in tickets}) != len(tickets):
        problems.append("повторяются номера тасков")
    if len({rid for rid, _ in rows}) != len(rows):
        problems.append("повторяются ID требований в манифесте")
    named = {r for t in tickets for r in t["requirements"]}
    base = {r.split(".")[0] for r in named}
    for rid, st in rows:
        if st not in STATUS_KEY and st != "open":  # a typo would hide the row from every gate count
            problems.append("неизвестный статус «%s» у %s" % (st, rid))
        if st in ("in-spec", "in-ticket", "placeholder", "done") and not rid.startswith("D") and rid not in base:
            problems.append("требование %s (%s) не попало ни в один таск" % (rid, st))
    known = {rid for rid, _ in rows}
    ids = {t["id"] for t in tickets}
    for t in tickets:
        own = [r for r in t["requirements"] if r.split(".")[0][:1] in "RGD"]
        if not t["requirements"]:
            problems.append("таск %s ни к чему не привязан — работа, которую никто не заказывал" % t["id"])
        for r in own:
            if r.split(".")[0] not in known:
                problems.append("таск %s ссылается на %s, которого нет в манифесте" % (t["id"], r))
        if not t["zone"]:
            problems.append("у таска %s нет зоны" % t["id"])
        if t["wave"] is None or t["wave"] < 1:
            problems.append("у таска %s нет допустимой волны" % t["id"])
        for b in t["blockedBy"]:
            if b not in ids:
                problems.append("таск %s зависит от несуществующего %s" % (t["id"], b))
    try:
        import model_router as router
    except ImportError:
        router = None
    for t in tickets if router else []:
        if t["id"].startswith("F"):               # fix-таск ветки идёт сильным по фазе 6, оценки планировщика у него нет
            continue
        files = ticket_files(run, "%s-*.md" % t["id"])
        if len(files) != 1:
            continue
        with open(files[0], encoding="utf-8") as stream:
            for why in router.plan_problems(stream.read()):
                problems.append("таск %s: %s" % (t["id"], why))
    try:
        import kinds
    except ImportError:
        kinds = None
    if kinds:
        problems += kinds.plan_problems(kinds.of_state(state), [t for t in tickets if not t["id"].startswith("F")],
                                        len(rows))
    wave_of = {t["id"]: t["wave"] for t in tickets}
    for t in tickets:
        need = 1 + max([wave_of.get(b) or 0 for b in t["blockedBy"]] or [0])
        if t["wave"] is not None and t["wave"] < need:
            problems.append("таск %s в волне %s, но его зависимости позволяют не раньше %d"
                            % (t["id"], t["wave"], need))
    for i, a in enumerate(tickets):
        for b in tickets[i + 1:]:
            if a["wave"] is None or a["wave"] != b["wave"]:
                continue
            for za in a["zone"]:
                for zb in b["zone"]:
                    x, y = za.rstrip("/") + "/", zb.rstrip("/") + "/"
                    if x.startswith(y) or y.startswith(x):
                        problems.append("таски %s и %s в одной волне пишут в %s"
                                        % (a["id"], b["id"], za if len(za) >= len(zb) else zb))
    return problems


def stage(state, sid):
    for s in state.get("stages") or []:
        if s.get("id") == sid:
            return s
    s = {"id": sid, "status": "pending"}
    state.setdefault("stages", []).append(s)
    return s


def stage_segments(s):
    """Отрезки работы этапа. Старый state.js без них: один отрезок из startedAt/finishedAt."""
    if "segments" not in s:
        s["segments"] = ([{"startedAt": s["startedAt"], "finishedAt": s.get("finishedAt")}]
                         if s.get("startedAt") else [])
    return s["segments"]


def segment_open(s, t):
    """Этап открыт (или возвращён): новый отрезок, если прежний уже закрыт."""
    segs = stage_segments(s)
    if not segs or segs[-1].get("finishedAt"):
        segs.append({"startedAt": t, "finishedAt": None})


def segment_close(s, t):
    segs = stage_segments(s)
    if not segs:
        segs.append({"startedAt": t, "finishedAt": t})     # этап закрыт, не открывшись
    elif not segs[-1].get("finishedAt"):
        segs[-1]["finishedAt"] = t


def close_passed(state, run):
    """Инвариант: раньше открытого этапа не бывает другого открытого. Прошлый
    закрывается временем открытия ближайшего следующего. Этап, который прогон
    проскочил, не отметив, закрывается, если его файл лежит на диске.
    skipped и failed — осознанные состояния, их не трогаем."""
    rank = {v: i for i, v in enumerate(ORDER)}
    stages = [s for s in state.get("stages") or [] if s.get("id") in rank]
    live = [s for s in stages if s.get("status") == "active"]
    closed = []
    for s in live:
        later = sorted(o["startedAt"] for o in live
                       if rank[o["id"]] > rank[s["id"]] and o.get("startedAt"))
        if later:
            segment_close(s, later[0])
            s["status"], s["finishedAt"] = "done", later[0]
            closed.append("%s закрыт (%s)" % (s["id"], later[0][11:19]))
    reached = [rank[s["id"]] for s in stages if s.get("status") in ("active", "done")]
    if not reached:
        return closed
    edge = max(reached)
    for s in stages:
        art = ARTIFACT.get(s["id"])
        if s.get("status") != "pending" or rank[s["id"]] >= edge or not art or not run:
            continue
        if artifact_present(run, art):
            nxt = [o["startedAt"] for o in stages if rank[o["id"]] > rank[s["id"]] and o.get("startedAt")]
            when = min(nxt) if nxt else state.get("updatedAt")
            s["status"], s["startedAt"], s["finishedAt"] = "done", s.get("startedAt") or when, when
            closed.append("%s отмечен пройденным по файлу %s" % (s["id"], art))
    return closed


def audit(state):
    out = []
    rank = {v: i for i, v in enumerate(ORDER)}
    stages = state.get("stages") or []
    live = [rank[s["id"]] for s in stages if s.get("status") == "active" and s.get("id") in rank]
    if live:
        for s in stages:
            if s.get("status") == "pending" and rank.get(s.get("id"), 99) < max(live):
                out.append("этап %s пропущен в учёте: был — `stage %s done`, не было — `stage %s skip "
                           "--note причина`. Это бухгалтерия, не расследуй" % ((s["id"],) * 3))
    return out


def _pick(row, keys):
    return {k: row.get(k) for k in keys.split()}


def status(base):
    """Состояние прогона как словарь для другой программы: только чтение, поля — docs/autopilot/core-api.md.
    Нет прогона, порча, схема новее — RunError."""
    try:
        state = state_io.read_state_file(os.path.join(base, "state.js"))
        state_io.ensure_schema_version(state)
    except state_io.StateError as exc:
        raise RunError(str(exc)) from exc
    recount(state, run_dir(base, state.get("dir")))        # счётчики — с диска, а не с последней команды
    return {
        "api": API_VERSION,
        "run": _pick(state, "slug dir title mode kind rev startedAt updatedAt finishedAt result"),
        "stages": [_pick(s, "id status startedAt finishedAt") for s in state.get("stages") or []],
        "requirements": {"counts": state.get("requirements") or {}, "items": state.get("reqList") or []},
        "tickets": [_pick(t, "id title status wave blockedBy requirements zone tests commit retries repairs "
                             "startedAt finishedAt") for t in state.get("tickets") or []],
        "gates": state.get("gates") or {},
        "tests": state.get("tests"),
        "waiting": state.get("waiting"),
        "blockers": [b for b in state.get("blockingFindings") or [] if b.get("status") == "open"],
    }
