"""Сверка `manifest.md` после хода сессии: требования пользователя агент не снимает, не теряет и не переписывает.

Слова пользователя — только набранный им текст (`heard`), вариант агента — нет. Правка строки законна, когда в ней в «…»
стоит дословный кусок набранного, не короче двух слов. shortcut: смысла сверка не понимает — набранные слова о другом,
поставленные в «Основание», она пропустит; поэтому `deferred` и `dropped` показывает и карточка утверждения.

Слова из окна «Снять требование» (`dropping`) — только о своей строке: в общий список они не идут, стоять в её основании
должны целиком, а пока снятие не кончено (`left`, `forget`), другую строку снять нельзя ничьими словами.

Порядок хода: `begin` до запуска модели, после него `check`; найденное закрывают `put_back` или `confirm`. Копия строк,
слова и подтверждения — в `<папка IDE>.run`: в саму папку IDE во время хода писать нельзя. Убитая IDE начинает с `check`.
"""
import collections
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
import plan  # noqa: E402
import run_core  # noqa: E402
import run_moves  # noqa: E402
import strings_ru as ui  # noqa: E402
import watch  # noqa: E402
from executors.claude import visible  # noqa: E402

FILE = "manifest.json"
EDGE = " .,;:!?…"                   # знаки по краям цитаты её дословности не меняют
HEADER = ("| ID | Из брифа (дословно) | Статус | Основание | Где |", "|---|---|---|---|---|")


class GuardError(Exception):
    pass


class Violation(str):
    ident = ""                      # номер строки манифеста: для `restore`


# ── строки манифеста ────────────────────────────────────────────────────────

def _tidy(text):
    return " ".join(str(text).split())


def _row(line):
    """Строка таблицы, как её читает ядро (`run_core.manifest_table`), но без обрезки; не строка требования — None."""
    raw = run_core.cells_of(line)
    cells = [c.strip().strip("`*") for c in raw]
    if len(cells) < 3 or not run_core.ROW_ID.match(cells[0]):
        return None
    text = lambda i: _tidy(raw[i].replace("\\|", "|")) if len(raw) > i else ""
    return {"id": cells[0], "quote": text(1), "status": cells[2].split()[0].lower() if cells[2] else "open",
            "why": text(3), "line": line.splitlines()[0]}


def _lines(base):
    state = run_core.read(str(base))
    if state is None:
        raise GuardError(ui.NOTHING_TO_COMPARE)
    path = os.path.join(run_core.run_dir(str(base), state.get("dir")), "manifest.md")
    try:
        data = Path(path).read_bytes()
    except FileNotFoundError:
        data = b""
    return path, data.decode("utf-8", "surrogateescape").splitlines(keepends=True)


def rows(base):
    """Строки требований из `manifest.md` прогона: [{id, quote, status, why, line}]; файла нет — пусто."""
    return [row for row in map(_row, _lines(base)[1]) if row]


# ── что законно ─────────────────────────────────────────────────────────────

def _pieces(cell):
    """→ (куски в «…», остальной текст); вложенные кавычки — часть куска. Без кавычек или с незакрытой — ячейка целиком."""
    found, rest, piece, depth = [], "", "", 0
    for char in cell:
        if char == "«":
            depth += 1
            if depth == 1:
                piece = ""
                continue
        elif char == "»" and depth:
            depth -= 1
            if not depth:
                found.append(_tidy(piece).strip(EDGE))
                continue
        if depth:
            piece += char
        else:
            rest += char
    return (found, rest.strip(EDGE)) if found and not depth else ([cell.strip(EDGE)], "")


def _said(cell):
    """Куски в «…»; ячейка без них — ничего."""
    return _pieces(cell)[0] if "«" in cell else []


def _typed(piece, words):
    return len(re.findall(r"\w+", piece)) >= 2 and any(
        re.search(r"(?<!\w)%s(?!\w)" % re.escape(piece), _tidy(text)) for text in words)


def _inside(piece, others):
    return any(piece.casefold() in other.casefold() for other in others)


def _trouble(old, new, words, approved, drops=(), by_agent=False):
    """Что в строке `new` поменялось незаконно, словами, или None. `old` — она же до хода; None — строка новая.
    `by_agent` — задачу передал агент: «отложена» без слов пользователя не принимается и до утверждения плана."""
    was = _pieces(old["quote"]) if old else ([], "")
    fresh = []
    if old and new["quote"] != old["quote"]:
        pieces, rest = _pieces(new["quote"])
        fresh = [p for p in pieces if p not in was[0]]
        # кусок прежней цитаты — урезанная цитата, даже если эти слова пользователь набирал
        if (not fresh or rest not in ("", was[1])
                or not all(_typed(p, words) and not _inside(p, was[0]) for p in fresh)):
            return ui.QUOTE_CHANGED
    closed = ui.ROW_CLOSED if approved else dict(
        {"dropped": ui.ROW_CLOSED["dropped"]}, **({"deferred": ui.ROW_DEFERRED_BY_AGENT} if by_agent else {}))
    if new["status"] in closed and (not old or old["status"] != new["status"]):
        if drops:                                              # идёт снятие из окна: только эта строка и эти слова
            asked = [d["words"] for d in drops if d["id"] == new["id"] and new["status"] == "dropped"]
            whole = any("«%s»" % text in new["why"] or text.strip(EDGE) in _said(new["why"]) for text in asked)
            return None if whole else ui.NO_WORDS % closed[new["status"]]
        # само требование — не согласие его снять: слова нужны новые
        known = (was[0] if old else _pieces(new["quote"])[0]) + (_said(old["why"]) if old else [])
        said = fresh + [p for p in _said(new["why"]) if not _inside(p, known)]
        if not any(_typed(p, words) for p in said):
            return ui.NO_WORDS % closed[new["status"]]
    return None


def violations(before, after, words, approved, drops=(), by_agent=False):
    """Незаконные изменения между `before` и `after` (оба — `rows`) → [Violation]. `words` — набранное пользователем;
    `approved` — план уже утверждён; `drops` — начатые снятия из окна; `by_agent` — задачу передал агент (`handed_by_agent`).
    Секреты скрыты, строки показаны целиком."""
    out = []

    def add(ident, why, old, new):
        shown = (ui.VIOLATION if why == ui.QUOTE_CHANGED else ui.VIOLATION_ROW) % (ident, why)
        shown += "".join("\n%s: %s" % (word, row["line"].strip()) for word, row in ((ui.WAS, old), (ui.NOW, new)) if row)
        found = Violation(run_core.mask_secrets(shown))
        found.ident = ident
        out.append(found)
    count = lambda table: collections.Counter(r["id"] for r in table)
    had, has = count(before), count(after)
    first = {r["id"]: r for r in reversed(before)}
    for ident in had:
        if has[ident] < had[ident]:
            add(ident, ui.ROW_LOST, first[ident], None)
    for row in after:
        why = None if row in before else _trouble(first.get(row["id"]), row, words, approved, drops, by_agent)
        if why:
            add(row["id"], why, first.get(row["id"]), row)
    return out


# ── вернуть как было ────────────────────────────────────────────────────────

def restore(base, before, ids):
    """Вернуть строки `ids` дословно из `before`, остальное в файле не трогать; строки, которой не было, не станет."""
    with run_core.locked(str(base)):
        path, lines = _lines(base)
        eol = "\r\n" if any(x.endswith("\r\n") for x in lines) else "\n"
        order = [r["id"] for r in before]

        def places(ident):
            return [i for i, line in enumerate(lines) if (_row(line) or {}).get("id") == ident]

        def slot(ident):
            """Место пропавшей строки: за ближайшей прежней соседкой, иначе в начале таблицы."""
            at = order.index(ident)
            for near in reversed(order[:at]):
                if places(near):
                    return places(near)[-1] + 1
            for near in order[at + 1:]:
                if places(near):
                    return places(near)[0]
            heads = [i for i, line in enumerate(lines) if re.fullmatch(r"\s*\|[\s|:-]*-[\s|:-]*", line)]
            if not heads:
                lines.extend(x + eol for x in HEADER)
            return heads[0] + 1 if heads else len(lines)
        for ident in dict.fromkeys(ids):
            mine, now = [r["line"] for r in before if r["id"] == ident], places(ident)
            if mine:
                at = now[0] if now else slot(ident)
                end = lines[at][len(lines[at].splitlines()[0]):] if now else eol
                if at and not lines[at - 1].endswith(("\n", "\r")):
                    lines[at - 1] += eol
            for i in reversed(now):
                del lines[i]
            if mine:
                lines[at:at] = [x + eol for x in mine[:-1]] + [mine[-1] + end]
        watch.write_file(path, "".join(lines).encode("utf-8", "surrogateescape"))


# ── ход: копия, слова, подтверждения ────────────────────────────────────────

def _base(project):
    return os.path.join(os.path.realpath(project), brand.FOLDER)


def _load(project):
    path = home.side(project) / FILE
    state = run_core.read(_base(project))
    if state is None:
        raise GuardError(ui.NOTHING_TO_COMPARE)
    run = run_moves.run_id(state)
    try:
        data = json.loads(path.read_text(encoding="ascii"))
        same = data["run"] == run
        data["rows"], data["words"], data["approved"], data["confirmed"]
        if same or data["open"]:
            if not same:
                raise GuardError(ui.RUN_SWAPPED % path)
            return dict({"drops": []}, **data)
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise GuardError(ui.BROKEN_COPY % path) from exc
    return {"run": run, "open": False, "rows": [], "words": [], "approved": False, "confirmed": [], "drops": []}


def _save(project, data):
    watch.write_file(str(home.side(project) / FILE), json.dumps(data).encode("ascii"))


def _labels(question):
    """Подписи вариантов — как их дал агент и как их показала страница."""
    given = [str(o.get("label", "")) for o in (question or {}).get("options") or []]
    return {_tidy(x) for label in given for x in (label, visible(run_core.mask_secrets(label)))} - {""}


def _own(text, labels):
    """Набранное в ответе «вариант, вариант, свои слова»; одни варианты — пусто."""
    rests = ["" if text == label else _own(text[len(label) + 2:], labels)
             for label in labels if text == label or text.startswith(label + ", ")]
    return min(rests, key=len, default=text)


def heard(project, text, question=None):
    """Запомнить набранное пользователем. `question` — вопрос агента (`AskUserQuestion`), на который это ответ:
    выбранные варианты — слова агента, они не запоминаются. Ответ агента-посредника (`web.AgentWords`) — тоже не слова
    пользователя."""
    if getattr(text, "by_agent", False):
        return
    own = _own(_tidy(text), _labels(question))
    if own:
        data = _load(project)
        data["words"].append(run_core.redact_secrets(own)[0])
        _save(project, data)


def handed_by_agent(project):
    """Задачу этого прогона передал агент (`web.AgentWords`), а не сам пользователь: её слова не запомнены, а «отложена» без
    слов пользователя не принимается и до утверждения плана. Пометка лежит рядом с копией строк — перезапуск её не теряет;
    новый прогон начинает без неё."""
    data = _load(project)
    data["by_agent"] = True
    _save(project, data)


def dropping(project, ident, words):
    """Начато снятие строки `ident` из окна: набранное там годится только для неё и только целиком."""
    data = _load(project)
    data["drops"].append({"id": ident, "words": run_core.redact_secrets(_tidy(words))[0]})
    _save(project, data)


def _add_to_brief(project, quote, words):
    """Слова снятия — в «## Дополнения» последнего файла брифа: сессия ревью бриф не правит, а приёмка сверяет с ним."""
    base = _base(project)
    found = plan.briefs(run_core.run_dir(base, run_core.read(base)["dir"]))
    if not found:
        return
    text, line = found[-1].read_bytes().decode("utf-8", "surrogateescape"), "О требовании %s: %s" % (quote, words)
    if line in text:                                          # прошлый раз оборвался после записи
        return
    eol = "\r\n" if "\r\n" in text else "\n"
    heads = re.findall(r"(?m)^## +(.*?)\s*$", text)
    text = text.rstrip() + eol * 2 + ("" if heads[-1:] == ["Дополнения"] else "## Дополнения" + eol * 2)
    watch.write_file(str(found[-1]), (text + line + eol).encode("utf-8", "surrogateescape"))


def left(project):
    """Ход кончился: снятые строки из начатых снятий уходят, их слова IDE дописывает в бриф → номера оставшихся."""
    data = _load(project)
    gone = {r["id"]: r["quote"] for r in rows(_base(project)) if r["status"] == "dropped"}
    for drop in data["drops"]:
        if drop["id"] in gone:
            _add_to_brief(project, gone[drop["id"]], drop["words"])
    data["drops"] = [d for d in data["drops"] if d["id"] not in gone]
    _save(project, data)
    return list(dict.fromkeys(d["id"] for d in data["drops"]))


def forget(project):
    """Снятие кончено или отменено до начала: его слова больше ни на что не годятся."""
    _save(project, dict(_load(project), drops=[]))


def begin(project):
    """Перед ходом модели: запомнить строки манифеста. Прошлый ход не сверён — остаётся его копия."""
    data = _load(project)
    if not data["open"]:
        data.update(open=True, rows=rows(_base(project)), approved=plan.approved(project))
        _save(project, data)


def _found(project, data):
    return violations(data["rows"], rows(_base(project)), data["words"], data["approved"], data["drops"],
                      bool(data.get("by_agent"))) if data["open"] else []


def check(project):
    """После хода (и первым делом после перезапуска) → [Violation]; пусто — ход принят."""
    data = _load(project)
    found = _found(project, data)
    if data["open"] and not found:
        _save(project, dict(data, open=False))
    return found


def _shown(project, shown):
    """Данные хода и номер строки, которую показали человеку; с тех пор она изменилась — отказ."""
    data = _load(project)
    ident = next((v.ident for v in _found(project, data) if v == shown), None)
    if ident is None:
        raise GuardError(ui.ROW_MOVED)
    return data, ident


def put_back(project, shown):
    """«Вернуть как было» по строке из `check`."""
    data, ident = _shown(project, shown)
    restore(_base(project), data["rows"], [ident])


def _write_reason(base, ident, reason):
    """В «Основании» строки `ident` — `reason`, остальное в файле не трогать."""
    with run_core.locked(str(base)):
        path, lines = _lines(base)
        for i, line in enumerate(lines):
            if (_row(line) or {}).get("id") == ident:
                cells = run_core.cells_of(line)
                cells += [" — "] * (4 - len(cells))
                cells[3] = " %s " % reason
                lines[i] = "|%s|%s" % ("|".join(cells), line[len(line.splitlines()[0]):])
        watch.write_file(path, "".join(lines).encode("utf-8", "surrogateescape"))


def confirm(project, shown, text):
    """«Подтвердить своими словами»: строка из `check` принимается, какой она стала, а основанием в ней становятся слова
    пользователя — вместо тех, что приписал агент; они же идут в «## Дополнения» брифа. Пустой текст — GuardError."""
    if not text or not text.strip():
        raise GuardError(ui.NEED_WORDS)
    data, ident = _shown(project, shown)
    base, words = _base(project), _tidy(run_core.redact_secrets(text.strip())[0])
    _write_reason(base, ident, "пользователь: «%s»" % words.replace("|", "\\|"))
    now = rows(base)
    quote = next(r["quote"] for r in [*data["rows"], *now] if r["id"] == ident)     # прежняя: её знает бриф
    _add_to_brief(project, quote, words)
    # прежние соседи и порядок нужны `restore`: принятая строка встаёт на своё место в копии
    kept, mine = [], [r for r in now if r["id"] == ident]
    for row in data["rows"]:
        if row["id"] != ident:
            kept.append(row)
        elif mine:
            kept, mine = kept + mine, []
    data.update(rows=kept + mine, words=data["words"] + [words],
                confirmed=data["confirmed"] + [{"id": ident, "text": words}])
    _save(project, data)
