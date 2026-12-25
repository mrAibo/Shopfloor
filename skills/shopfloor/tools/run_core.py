#!/usr/bin/env python3
"""Ядро прогона: правила манифеста, тасков, этапов и плана, запись state.js — без печати, без выхода и без привязки к папке.

`ap.py` — команды поверх этих функций. Другая программа (редактор, IDE) берёт отсюда же:
`run_core.status("<проект>/.shopfloor")` — то, что печатает `ap.py status` (docs/shopfloor/core-api.md).
`run_core.answer(...)` закрывает ожидание пользователя. Папка приходит аргументом (`base` — `.shopfloor`,
`run` — папка прогона в ней), отказ — исключение RunError.
"""

import contextlib
import datetime as dt
import glob
import hashlib
import json
import os
import re
import time

import state_io
try:
    import run_log
except Exception:                                     # журнал не обязателен для работы
    run_log = None

API_VERSION = 1
WIN = os.name == "nt"
# Windows ищет программу сначала в текущей папке, а это проект с кодом таска: git.exe оттуда процесс ядра не берёт
NOCWD = "NoDefaultCurrentDirectoryInExePath"
NOCWD_ADDED = WIN and NOCWD not in os.environ
if NOCWD_ADDED:
    os.environ[NOCWD] = "1"
BEGIN, END = "/*STATE-BEGIN*/", "/*STATE-END*/"
BEATS_KEPT = 2000
LOG_KEPT = 300
# Что закрывает кнопка дашборда (POST /.ap-act) и `answer`; список дублирует ACT_KINDS шаблона. Новое действие — запись здесь,
# в шаблоне, в tests/test_dashboard_actions.py и в ADR 0015. У `action` и `stop` кнопок нет никогда.
ALLOWED_ACTIONS = ("briefing", "spec", "plan", "accept")
ANSWER_FILE = "serve.answer.json"   # ответ с кнопки; под `serve.*` в .gitignore, в state.js не попадает
ANSWER_MAX = 2000              # знаков ответа в serve.answer.json


class RunError(Exception):
    """Отказ словами; `code` — короткое имя причины для программы (есть у `answer`, блокировки и посадки),
    `step` — шаг посадки или проверки, на котором стоп, `commit` — коммит таска, если он уже есть,
    `files` — пути, из-за которых отказ (посадка: изменения вне зоны)."""

    def __init__(self, message, code=None, step=None, commit=None, files=()):
        super().__init__(message)
        self.code, self.step, self.commit, self.files = code, step, commit, tuple(files)


def run_dir(base, name):
    """Папка прогона внутри `.shopfloor`; имя не по образцу — RunError (путь наружу не строится)."""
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
        new = "\n".join(lines)
        _announce(path, new)
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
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


# ── запись: блокировка, state.js, журнал, ожидания ──────────────────────────

def now():
    return dt.datetime.now().astimezone().replace(microsecond=0).isoformat()


# Формы секретов — те же, что в редакторе брифа (phases/1-manifest.md §1); сначала узкие, общая — последней.
_B64 = r"[A-Za-z0-9_-]"
SECRET_SHAPES = [(name, re.compile(rx)) for name, rx in (
    ("PRIVATE_KEY", r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----|[\s\S]*$)"),
    ("DATABASE_URL", r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@]+:[^\s@]+@\S+"),
    ("API_KEY", r"\b(?:sk|rk|pk)[-_]" + _B64 + r"{8,}"),
    ("GITHUB_TOKEN", r"\b(?:gh[pous]_" + _B64 + r"{20,}|github_pat_" + _B64 + r"{20,})"),
    ("AWS_ACCESS_KEY_ID", r"\b(?:AKIA|ASIA)[A-Z0-9]{12,}"),
    ("GOOGLE_API_KEY", r"\b(?:AIza" + _B64 + r"{20,}|ya29\." + _B64 + r"{20,})"),
    ("SLACK_TOKEN", r"\bxox[bpa]-[A-Za-z0-9-]{10,}"),
    ("TELEGRAM_BOT_TOKEN", r"\b\d{8,10}:" + _B64 + r"{35}\b"),
    ("JWT", r"\beyJ" + _B64 + r"{5,}\." + _B64 + r"{5,}(?:\." + _B64 + r"*)?"),
    ("SECRET", r"(?i)(?:key|token|secret|password|ключ\w*|токен\w*|пароль|доступ\w*)\W{1,12}[A-Za-z0-9+/=_-]{32,}"),
)]


def redact_secrets(text):
    """Текст без значений, похожих на секреты, и число вырезанных. Значение нигде не повторяется."""
    hits = 0
    for name, rx in SECRET_SHAPES:
        text, n = rx.subn("[REDACTED:%s]" % name, text)
        hits += n
    return text, hits


# значение внутри найденной формы; формы без записи здесь — сами значение целиком
SECRET_VALUES = {name: re.compile(rx) for name, rx in (
    ("PRIVATE_KEY", r"[A-Za-z0-9+/=]{16,}|[A-Za-z0-9+/=]+(?=(?:\s|\\[rn])*-----END)"),     # заголовок без ключа цел
    ("DATABASE_URL", r"(?<=[^/]:)(?!//)\S+(?=@)"),                                        # только пароль
    ("SECRET", r"(?<=\W)[A-Za-z0-9+/=_-]{32,}$"),
)}


_PATH_CHARS = re.compile(r"[\w./\\-]+")


def _readable(part):
    """Обычное слово имени файла, а не кусок случайного значения: `test`, `RotationFlow`, `oauth2`, `v2`, `0001`."""
    return bool(re.fullmatch(r"[A-Za-z]?[0-9]{0,8}", part)) or all(
        len(w) <= 3 if w.isdigit() else len(w) > 1
        for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|[0-9]+|.", part))


def _file_path(m, start):
    """Находка общей формы — имя файла, а не значение: от ключевого слова идёт один путь с расширением, и всё с
    `start` в нём сложено из обычных слов."""
    path = _PATH_CHARS.match(m.string, m.start())
    return bool(path and path.end() >= m.end() and re.search(r"\.[A-Za-z]{1,5}$", path[0])
                and all(map(_readable, re.split(r"[/\\._-]+", path[0][start:]))))


def mask_secrets(text):
    """Текст для вопроса человеку: спрятано только значение секрета, хвост команды и причина видны; путь к файлу —
    не секрет. Вернулось не то, что пришло, — человек видит не всё, и «да» на это принимать нельзя."""
    for name, rx in SECRET_SHAPES:
        mark, value = "[REDACTED:%s]" % name, SECRET_VALUES.get(name)

        def hide(m):
            if name == "SECRET" and _file_path(m, value.search(m[0]).start()):
                return m[0]
            return value.sub(mark, m[0]) if value else mark
        text = rx.sub(hide, text)
    return text


on_write = None         # IDE: (путь, байты) перед каждой записью ядра — только это её сверка не считает чужим


def _announce(path, text):
    if on_write:
        on_write(path, text.replace("\n", os.linesep).encode("utf-8"))      # так же запишет текстовый режим


class Lock:
    """Открытый state.lock: `release` и `acquire` — для долгой работы посреди `locked`."""

    def __init__(self, f):
        self.f, self.held = f, False

    def acquire(self, timeout):
        self.f.seek(0)
        deadline = time.monotonic() + timeout
        while True:
            try:
                if WIN:
                    import msvcrt
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except (OSError, BlockingIOError):
                if time.monotonic() >= deadline:
                    raise RunError("state.lock занят другой сессией; повтори команду позднее", "busy") from None
                time.sleep(.08)
        self.held = True

    def release(self):
        self.held = False
        if WIN:
            import msvcrt
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def locked(base, timeout=10):
    """Cross-platform exclusive process lock. Never delete the lock file."""
    with open(os.path.join(base, "state.lock"), "a+b") as f:
        with contextlib.suppress(OSError):               # Windows: чужая блокировка байта 0 не даёт его и прочесть — байт уже есть
            f.seek(0)
            if not f.read(1):
                f.seek(0)
                f.write(b"1")
                f.flush()
        lock = Lock(f)
        lock.acquire(timeout)
        try:
            yield lock
        finally:
            if lock.held:                             # после release могли не вернуть
                lock.release()


def read(base):
    """state.js как словарь; файла нет — None, порча или схема новее — RunError."""
    path = os.path.join(base, "state.js")
    if not os.path.exists(path):
        return None
    try:
        state = state_io.read_state_file(path)
        state_io.ensure_schema_version(state)
        return state
    except state_io.StateError as exc:
        raise RunError(str(exc)) from exc


def save(base, state):
    """Запись state.js; звать под `locked`."""
    refresh_g1(base, state)                            # G1 идёт за манифестом при каждой записи
    state["rev"] = (state.get("rev") or 0) + 1        # дашборд перерисовывается по нему
    try:
        state_io.ensure_schema_version(state)
        if on_write:                                   # ровно то, что запишет write_state_file
            _announce(os.path.join(base, "state.js"),
                      "window.STATE =\n" + json.dumps(state, ensure_ascii=False, indent=2) + "\n")
        state_io.write_state_file(os.path.join(base, "state.js"), state, prefix="window.STATE =\n")
    except state_io.StateError as exc:
        raise RunError(str(exc)) from exc


def beat(state):
    """Журнал пульса: каждое событие оставляет метку. updatedAt перезаписывается,
    и без журнала дашборд знал о прошлых событиях, только если сам их видел, —
    уснул экран или упал сервер, и рабочее время между редкими метками
    обрезалось как простой."""
    beats = state.setdefault("beats", [])
    if state["updatedAt"] not in beats:
        beats.append(state["updatedAt"])
    del beats[:-BEATS_KEPT]


def log(base, state, event, **kw):
    """Лента событий для дашборда: что случилось, словами страницы, а не агента.
    Пишет скрипт сам, по команде, — от агента ничего сверх обычного вызова не нужно."""
    journal = kw.pop("journal", None) or {}           # поля только для run-log.jsonl
    entry = {"t": state["updatedAt"], "k": event}
    entry.update({k: v for k, v in kw.items() if v not in (None, "", [])})
    state.setdefault("log", []).append(entry)
    del state["log"][:-LOG_KEPT]
    try:
        mirror_run_log(base, state, event, kw, journal)
    except Exception:                                 # журнал только пишет и не блокирует
        pass


def mirror_run_log(base, state, event, kw, extra):
    """Событие ленты → строки run-log.jsonl (схема в run_log.KINDS)."""
    if run_log is None:
        return
    put = lambda row, **f: run_log.append(base, row, run=state.get("dir"), **f)
    if event == "stage":
        put("phase", id=kw.get("id"), act=kw.get("act"))
    elif event == "finish":
        put("phase", id="final", act="done")
    elif event == "ticket":
        if kw.get("act") in ("start", "done", "retry", "fail", "repair", "review"):
            for i in kw.get("ids") or []:
                put("ticket", id=i, act=kw["act"], cause=extra.get("cause"), **(extra.get("routes") or {}).get(i, {}))
        if isinstance(kw.get("tests"), dict):
            put("tests", source="ticket", **kw["tests"])
    elif event == "gate":
        put("gate", g=kw.get("g"), ok=kw.get("ok"), reason=kw.get("reason"))
        if kw.get("reason"):
            put("reset", what="gate", id=kw.get("g"), reason=kw["reason"])
    elif event == "tests":
        put("tests", passed=kw.get("passed"), failed=kw.get("failed"),
            seconds=extra.get("seconds"), source="manual")
    elif event == "worktree" and kw.get("act") == "verify":
        put("tests", passed=kw.get("tests"), failed=0, seconds=extra.get("seconds"), source="host")
    elif event == "escalate":
        put("ticket", id=kw.get("id"), act="escalate", cause="tests", model=kw.get("to"))
    elif event == "ticket-reset":
        put("reset", what="ticket", id=kw.get("id"), reason=kw.get("reason"))
    elif event == "ask":
        put("wait", kind=kw.get("kind"), act="start")
    elif event == "answered":
        put("wait", kind=kw.get("kind"), act="end")


def set_gate(base, state, g, ok, **kw):
    """Гейт решается событием, которое его проверяет: G1 — открытием спецификации,
    G2 — coverage, G3 — check-plan, G4 — blind. Повторная проверка перезаписывает."""
    rec = {"ok": bool(ok), "at": state["updatedAt"]}
    rec.update({k: v for k, v in kw.items() if v is not None})
    state.setdefault("gates", {})[g] = rec
    log(base, state, "gate", g=g, ok=bool(ok), **kw)


def refresh_g1(base, state, create=False):
    """G1 равен манифесту: открытых строк (кроме D) нет. Гейта нет и create=False — выход.
    Гейт, сброшенный сменой плана (plan-changed), снимает только повторный `stage spec`."""
    cur = (state.get("gates") or {}).get("G1")
    if (cur is None and not create) or (cur or {}).get("reason") == "plan-changed":
        return
    rows = [r for r in manifest_table(run_dir(base, state.get("dir"))) or [] if not r["id"].startswith("D")]
    if not rows:
        return
    n = sum(1 for r in rows if r["status"] == "open")
    if cur and (cur.get("ok"), cur.get("open"), cur.get("total")) == (n == 0, n, len(rows)):
        return
    set_gate(base, state, "G1", n == 0, open=n, total=len(rows))


def drop_answer(base):
    """Ответ с кнопки дашборда прошлого ожидания не доживает до следующего."""
    with contextlib.suppress(OSError):
        os.unlink(os.path.join(base, ANSWER_FILE))


def close_wait(base, state, source=None):
    """Ожидание пользователя кончилось: интервал уходит в waits — часы дашборда
    его не считают, это не работа сборки. `source` пишется только для кнопки дашборда (`dashboard`)."""
    w = state.get("waiting")
    if not w:
        return
    drop_answer(base)
    state.setdefault("waits", []).append({"kind": w.get("kind"), "from": w.get("since"),
                                          "to": state["updatedAt"]})
    state["waiting"] = None
    log(base, state, "answered", kind=w.get("kind"), source=source)


def write_snapshot(base, state):
    """Снимок state внутри dashboard.html → строка об итоге."""
    path = os.path.join(base, "dashboard.html")
    try:
        with open(path, encoding="utf-8") as f:
            page = f.read()
    except FileNotFoundError:
        return "страницы нет — перекопируй dashboard.html из навыка"
    i, j = page.find(BEGIN), page.rfind(END)      # END один в шаблоне; rfind лечит старые снимки с сырым END внутри
    if i < 0 or j < 0:
        return "страница без маркеров снимка — перекопируй dashboard.html из навыка"
    # `*\/` в JSON — тот же `*/`, но маркер снимка не закрывает
    payload = ("window.STATE=" + json.dumps(state, ensure_ascii=False).replace("</", "<\\/").replace("*/", "*\\/")
               + ";")
    new = page[: i + len(BEGIN)] + payload + page[j:]
    if new != page:
        _announce(path, new)
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(new)
            state_io.replace_with_retry(tmp, path)
        except OSError as e:                          # страницу держит читатель: команда не падает
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            return "дашборд не обновлён (%s) — повтори команду" % e
    return "дашборд обновлён"


def put_answer(base, kind, since, answer, at):
    """Ответ с кнопки — в serve.answer.json атомарно (state.js его не получает: `.shopfloor/` коммитится)."""
    path = os.path.join(base, ANSWER_FILE)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"kind": kind, "since": since, "answer": answer, "source": "dashboard", "at": at},
                      f, ensure_ascii=False)
        state_io.replace_with_retry(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def settle(base, state):
    """Конец любого изменения: счётчики с диска, пройденные этапы, запись, снимок страницы."""
    run = run_dir(base, state.get("dir"))
    recount(state, run)
    close_passed(state, run)
    save(base, state)
    with contextlib.suppress(OSError):                # запись уже есть: сбой снимка — не отказ
        write_snapshot(base, state)


@contextlib.contextmanager
def opened(base, timeout=10):
    """Одно изменение прогона: блокировка, свежий (state, lock) в теле `with`, запись. Исключение в теле — ничего не записано."""
    if not os.path.exists(os.path.join(base, "state.js")):
        raise RunError("прогона нет", "no-run")       # до блокировки: в чужой папке файла не оставляем
    try:
        with locked(base, timeout) as lock:
            state = read(base)
            state["updatedAt"] = now()
            beat(state)
            close_wait(base, state)                   # работа пошла дальше — ожидание кончилось
            yield state, lock
            settle(base, state)
    except OSError as exc:
        raise RunError("не записано: %s" % exc, "busy") from exc


@contextlib.contextmanager
def change(base, timeout=10):
    """`opened` без долгой работы посреди: в теле `with` только state."""
    with opened(base, timeout) as (state, _):
        yield state


def unlocked(base, state, lock, work):
    """Долгая проверка без state.lock: сохранить state, отпустить, `work()`, взять снова, перечитать state на месте.
    Прежние ссылки на таски устарели, условия могли измениться: вызывающий ищет таск и проверяет всё заново."""
    save(base, state)
    lock.release()
    try:
        result = work()
    finally:
        lock.acquire(120)
    fresh = read(base)
    if not fresh or fresh.get("dir") != state.get("dir"):
        raise RunError("прогон сменился, пока шла проверка — повтори команду")
    state.clear()
    state.update(fresh)
    state["updatedAt"] = now()
    beat(state)
    return result


def answer(base, kind, since, text=None, timeout=10):
    """Ответ пользователя с кнопки (дашборд, IDE) закрывает ожидание; `kind` и `since` — из `status()["waiting"]`.
    Отказ — RunError с `code`: bad-request | forbidden | too-large | no-wait | other-kind | stale | busy.
    Делает то же, что `ap.py answered`; ответ ложится в файл до `save`, чтобы `await`, увидев закрытое ожидание, уже нашёл его."""
    if isinstance(kind, str) and kind not in ALLOWED_ACTIONS:
        raise RunError("ответ: ожидание «%s» кнопкой не закрывается" % kind, "forbidden")
    if not isinstance(kind, str) or not isinstance(since, str):
        raise RunError("ответ: нужны kind и since ожидания", "bad-request")
    if kind != "briefing":
        text = ""                                     # слова нужны только брифингу
    elif not isinstance(text, str) or not text.strip():
        raise RunError("ответ на брифинг пуст", "bad-request")
    else:
        text = redact_secrets(text.strip())[0]
        if len(text) > ANSWER_MAX:                    # не режем молча: пользователь сократит
            raise RunError("ответ длиннее %d знаков" % ANSWER_MAX, "too-large")
    if not os.path.exists(os.path.join(base, "state.js")):
        raise RunError("прогона нет", "no-wait")      # до блокировки: в чужой папке файла не оставляем
    try:
        with locked(base, timeout):
            state = read(base) or {}
            w = state.get("waiting")
            if not w:
                raise RunError("сборка ничего не ждёт", "no-wait")
            if w.get("kind") != kind:
                raise RunError("сборка ждёт другого: %s" % w.get("kind"), "other-kind")
            if w.get("since") != since:
                raise RunError("это ожидание уже закрыто, открыто новое", "stale")
            state["updatedAt"] = now()
            beat(state)
            try:
                close_wait(base, state, source="dashboard")
                put_answer(base, kind, since, text, state["updatedAt"])
                save(base, state)
            except BaseException:
                drop_answer(base)
                raise
            with contextlib.suppress(OSError):        # ответ уже записан: сбой снимка — не отказ
                write_snapshot(base, state)
    except OSError as exc:
        raise RunError("ответ не записан: %s" % exc, "busy") from exc


def _pick(row, keys):
    return {k: row.get(k) for k in keys.split()}


def status(base):
    """Состояние прогона как словарь для другой программы: только чтение, поля — docs/shopfloor/core-api.md.
    Нет прогона, порча, схема новее — RunError."""
    state = read(base)
    if state is None:
        raise RunError("прогона нет: %s не найден" % os.path.join(base, "state.js"))
    recount(state, run_dir(base, state.get("dir")))        # счётчики — с диска, а не с последней команды
    return {
        "api": API_VERSION,
        "run": _pick(state, "slug dir title mode kind rev startedAt updatedAt finishedAt result"),
        "stages": [_pick(s, "id status startedAt finishedAt") for s in state.get("stages") or []],
        "requirements": {"counts": state.get("requirements") or {}, "items": state.get("reqList") or []},
        "tickets": [dict(_pick(t, "id title status wave blockedBy requirements zone tests commit retries repairs "
                                  "startedAt finishedAt"),
                         route=_pick(t["routing"], "model effort agentType") if t.get("routing") else None,
                         worktree=_pick(t["worktree"], "status cwd") if t.get("worktree") else None)
                    for t in state.get("tickets") or []],
        "gates": state.get("gates") or {},
        "tests": state.get("tests"),
        "waiting": state.get("waiting"),
        "blockers": [b for b in state.get("blockingFindings") or [] if b.get("status") == "open"],
    }
