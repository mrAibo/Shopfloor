#!/usr/bin/env python3
"""Начало и сдача прогона — те же правила для `ap.py` и для другой программы.

`start_run`, `finish_run`, `reopen_run` — одно действие целиком: блокировка, проверка, запись
(docs/autopilot/core-api.md). `start_to`, `finish_to`, `reopen_to` — то же внутри команд `ap.py`. Без печати и выхода,
`base` — папка `.autopilot`, отказ — RunError.
"""

import datetime as dt
import json
import os
import re
import shutil
import subprocess

import state_io
from run_core import (
    ORDER, RunError, change, drop_answer, locked, log, manifest_rows, now, plan_contract_digest, plan_problems, read,
    redact_secrets, refresh_g1, run_dir, save, segment_close, settle, stage)
from run_moves import (
    SECRET_IN_QUOTE, _gs, blocker_ledger, gate_signed, publish_tickets, reconcile_requirements, verified_commit)

BLIND_ROUNDS = 2        # слепая приёмка: проверка и одна перепроверка после таска F2
_VER = re.compile(r"^\s*version:\s*[\"']?(\d+(?:\.\d+)*)", re.M)
README_TEXT = """# Как читать эту папку

- `dashboard.html` — открывается сам в начале сборки; можно и двойным кликом.
  Этапы, прогресс, время, что осталось. Обновляется сам, пока сборка идёт.
  `index.html` рядом — тот же файл под другим именем, открывать его не нужно.
- `<дата>-<проект>/` — папка одной сборки. Дата — день, когда сборка началась.
  Суффикс `--wip` значит «ещё делается»; когда сборка сдана, он снимается. Внутри:
  - `<дата>-brief.md` — твоя задача слово в слово и «Дополнения» — всё, что ты сказал позже.
  - `manifest.md` — список требований и что с каждым стало.
  - `spec.md` — спецификация. `tickets/` — таски, на которые разбита сборка.
- `PROGRESS.md` — что осталось после последней сборки: не доделано, известные баги,
  о чём договорились. Мелкие правки без автопилота дописываются сюда же.

Если сборка прервалась — скажи агенту «продолжи автопилот», он поднимет состояние отсюда.

## Прогоны

| Начат | Папка | Статус | Итог |
|---|---|---|---|
"""


def _version(text):
    m = _VER.search(text.split("\n---", 1)[0] if text.startswith("---") else "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def register_row(base, state, status, result):
    d, path = state.get("dir") or "", os.path.join(base, "README.md")
    name = re.sub(r"--wip$", "", d)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = README_TEXT
    if "## Прогоны" not in text:
        text = text.rstrip("\n") + "\n\n## Прогоны\n\n| Начат | Папка | Статус | Итог |\n|---|---|---|---|\n"
    row = "| %s | `%s` | %s | %s |" % (d[:10], d, status, result or "—")
    lines = text.splitlines()
    hit = [i for i, l in enumerate(lines) if l.startswith("|") and ("`%s`" % name in l or "`%s--wip`" % name in l)]
    if hit:
        lines[hit[-1]] = row
    else:
        lines.append(row)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def git_mv(base, src, dst):
    if subprocess.run(["git", "-C", base, "mv", src, dst], capture_output=True).returncode == 0:
        return True
    try:
        os.rename(os.path.join(base, src), os.path.join(base, dst))
        return True
    except OSError:
        return False


def ensure_gitignore(base):
    g = os.path.join(os.path.dirname(base), ".gitignore")
    try:
        with open(g, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = ""
    entries = [".autopilot/serve.*", ".autopilot/serve.token", ".autopilot/state.lock",
               ".autopilot/run-log.fail",
               ".autopilot/dispatch-*.lock", ".autopilot/controller.lock",
               ".autopilot/gui-dispatch/",
               ".autopilot/__pycache__/", ".autopilot/run-log*.jsonl",
               ".autopilot/worktrees/", ".autopilot/model-capabilities.json",
               ".autopilot/history-cache.json",
               ".claude/agents/autopilot-*.md", ".codex/agents/autopilot-*.toml"]
    if shutil.which("graphify"):
        entries.append("graphify-out/")               # карта кода — не в коммит и не «грязь» для land
    existing = {line.strip() for line in text.splitlines()}
    missing = [entry for entry in entries if entry not in existing]
    if not missing:
        return
    with open(g, "a", encoding="utf-8") as f:
        f.write(("" if not text or text.endswith("\n") else "\n")
                + "\n".join(missing) + "\n")


def fresh_state(a):
    t = now()
    return {
        "schemaVersion": state_io.SCHEMA_VERSION,
        "version": 2,
        "slug": a["slug"], "dir": "%s-%s--wip" % (t[:10], a["slug"]),
        "title": a.get("title") or a["slug"],
        "mode": a.get("mode") or "semi", "depth": a.get("depth") or "normal",
        "kind": a.get("kind") or "task",
        "tier": None, "strictRouting": bool(a.get("strict-routing")),
        "gateSigned": bool(a.get("strict-routing")),
        "sequentialHost": bool(a.get("sequential-host")),
        "spendLedger": [],
        "isolateTickets": bool(a.get("isolated-tickets") or a.get("sequential-host")),
        "briefFile": a.get("brief-file"),
        "memoryFile": a.get("memory-file") or "AGENTS.md",
        "memoryOwner": a.get("memory-owner") or "autopilot",
        "skillDir": a.get("skill-dir"), "baseCommit": None,
        "startedAt": t, "updatedAt": t, "finishedAt": None,
        "stages": [{"id": "preflight", "status": "active", "startedAt": t}]
                  + [{"id": s, "status": "pending"} for s in ORDER[1:]],
        "requirements": {"total": 0, "done": 0, "inTicket": 0, "inSpec": 0,
                         "placeholder": 0, "deferred": 0, "dropped": 0},
        "tickets": [], "tests": None, "usageEvents": [], "budgetTokens": None,
        "debt": {"placeholders": [], "assumptions": [], "emptyEnv": []},
        "additions": [], "coverage": None, "concerns": [], "blockingFindings": [],
        "blind": None, "beats": [t],
        "rev": 0, "waiting": None, "waits": [], "log": [], "reqList": [], "gates": {}, "result": None,
    }


def archive_old_state(base, old):
    """Старый state.js уходит в папку его прогона, а без неё — в .autopilot/archive/.
    Существующий файл не затирается: к имени добавляется -2, -3. Возвращает путь от .autopilot."""
    if old.get("dir") and os.path.isdir(os.path.join(base, old["dir"])):
        folder, name = old["dir"], "state.js"
    else:
        folder = "archive"
        name = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-state.js"
    os.makedirs(os.path.join(base, folder), exist_ok=True)
    stem, ext = os.path.splitext(name)
    dst, n = os.path.join(folder, name), 1
    while os.path.exists(os.path.join(base, dst)):
        n += 1
        dst = os.path.join(folder, "%s-%d%s" % (stem, n, ext))
    if subprocess.run(["git", "-C", base, "mv", "-f", "state.js", dst], capture_output=True).returncode:
        os.replace(os.path.join(base, "state.js"), os.path.join(base, dst))
    return dst.replace(os.sep, "/")


def run_id(state):
    """Прогон, к которому привязаны подписи Opus: `slug|startedAt` (как gate_sign._run_id, его читает guard)."""
    return "%s|%s" % (state.get("slug"), state.get("startedAt"))


def skill_pin_path(base):
    """Куда init кладёт skillDir подписанного прогона: рядом с признаком подписи, вне проекта."""
    return str(_gs().record_path(os.path.dirname(base))) + ".skill"


def _skill_key(path):
    return os.path.normcase(os.path.realpath(path))


def write_skill_pin(base, state):
    """Подписанный прогон: зафиксировать skillDir при init (правка state.js источник не меняет)."""
    body = {"run": run_id(state), "skillDir": _skill_key(state.get("skillDir") or "")}
    body["sig"] = _gs().sign(body)
    try:
        with open(skill_pin_path(base), "w", encoding="utf-8") as stream:
            json.dump(body, stream)
    except OSError as exc:
        raise RunError("не удалось записать skillDir прогона: %s" % exc)


def write_run_record(base, state):
    """Record outside the project that this run started signed (see gate_sign.record_path)."""
    try:
        _gs().write_run_record(os.path.dirname(base), state)
    except (ValueError, OSError) as exc:
        raise RunError("не удалось записать признак подписанного прогона: %s" % exc)


def drop_run_record(base):
    """A run that is not strict has nothing to protect; a stale record would read as forged."""
    try:
        _gs().remove_run_record(os.path.dirname(base))
    except ImportError:  # plain harness without gate_sign: it never wrote a record
        pass
    except OSError as exc:
        raise RunError("не удалось убрать признак подписанного прогона: %s" % exc)


def sync_run_record(base, state):
    """finish/reopen of a signed run update its record; no record (old or moved run) means nothing to do."""
    if state.get("gateMark") is not None and os.path.exists(_gs().record_path(os.path.dirname(base))):
        write_run_record(base, state)


def check_plan(base, state):
    """G3 механически: свежие таски с диска и правила плана (`plan_problems`)."""
    publish_tickets(base, state)
    return plan_problems(state, run_dir(base, state.get("dir")))


def landing_problems(base, state):
    """-> (refuse, caveat). refuse — отменяемые отказы finish (снимает только --by-user);
    caveat — оговорки, которые сдаче не мешают (G4 красный после BLIND_ROUNDS кругов)."""
    refuse, caveat = [], []
    done = [tk for tk in state.get("tickets") or [] if tk.get("status") == "done"]
    nocommit = [tk.get("id", "?") for tk in done if not tk.get("commit")]
    if nocommit:
        refuse.append("сданные таски без коммита: " + ", ".join(nocommit))
    # The run may have been reset/rebased after its tickets were accepted.
    # Reject stale Git ancestry *at the final gate*, not just at ticket done;
    # 'commits' remains a separate read-only diagnostic for manual recovery.
    stale = [tk.get("id", "?") for tk in done
             if tk.get("commit") and not verified_commit(base, tk["commit"])]
    if stale:
        refuse.append("коммиты сданных тасков отсутствуют в HEAD: " + ", ".join(stale))
    gates = state.get("gates") or {}
    missing = [g for g in ("G1", "G2", "G3", "G4") if not (gates.get(g) or {}).get("ok")]
    g4 = gates.get("G4") or {}
    if ("G4" in missing and (state.get("blindRounds") or 0) >= BLIND_ROUNDS
            and state.get("blind") and not g4.get("reason")):
        missing.remove("G4")
        caveat.append("слепая приёмка: расхождения остались после %d кругов (%d из %d)"
                      % (BLIND_ROUNDS, len((state["blind"] or {}).get("mismatches") or []),
                         (state["blind"] or {}).get("checked") or 0))
    if missing:
        refuse.append("проверки %s не пройдены" % ", ".join(missing))
    incomplete = [tk["id"] for tk in state.get("tickets") or [] if tk.get("status") != "done"]
    if incomplete or not state.get("tickets"):
        refuse.append("незавершённые таски: %s" %
                      (", ".join(incomplete) if incomplete else "нет опубликованных тасков"))
    test = state.get("tests") or {}
    if test.get("passed", 0) < 1 or test.get("failed") != 0:
        refuse.append("нет успешного полного прогона тестов")
    open_rows = [rid for rid, st in manifest_rows(run_dir(base, state.get("dir"))) or []
                 if not rid.startswith("D") and st in ("open", "in-spec", "in-ticket")]
    if open_rows:
        refuse.append("требования не закрыты: " + ", ".join(open_rows))
    return refuse, caveat


def archive_attestations(base, state):
    """`finish`: строки общего `.autopilot/attestations.jsonl` — в `<папка прогона>/attestations.jsonl` (дописью, как есть:
    подписи верны), общий файл начинается заново. Сбой — строка `!`, `finish` не падает."""
    src, dst_dir = os.path.join(base, "attestations.jsonl"), os.path.join(base, state.get("dir") or "")
    try:
        if not state.get("dir") or os.path.islink(src) or not os.path.isfile(src) or not os.path.isdir(dst_dir):
            return None
        with open(src, "rb") as f:
            data = f.read()
        if not data:
            return None
        with open(os.path.join(dst_dir, "attestations.jsonl"), "ab") as f:
            f.write(data)
        with open(src, "wb"):
            pass
        return "аттестации перенесены: %s/attestations.jsonl" % state["dir"]
    except OSError as exc:
        return "! аттестации не перенесены (%s)" % type(exc).__name__


def start_to(base, opt):
    """Новый прогон: прошлый — в архив, папка, state.js, строка реестра. `opt` — опции `ap.py init`. → (state, строки)."""
    if opt.get("sequential-host") and opt.get("strict-routing"):
        raise RunError("init: --sequential-host и --strict-routing несовместимы; "
                       "нет подтверждения нативного субагента")
    if not opt.get("slug"):
        raise RunError("init требует --slug")
    if "kind" in opt:
        import kinds
        try:
            kinds.normalize(opt["kind"])
        except ValueError as exc:
            raise RunError("init: --kind: %s" % exc)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", str(opt["slug"])):
        raise RunError("slug: разрешены только a-z, 0-9 и одиночные дефисы")
    old = read(base)
    notes = []
    if opt.get("strict-routing"):
        try:
            _gs().ensure_key()
        except OSError as exc:
            raise RunError("init: не удалось создать ключ подписи %s (%s)" % (_gs().key_path(), type(exc).__name__))
    if old and not old.get("finishedAt") and not opt.get("force"):
        raise RunError("идёт прогон %s — это продолжение, а не новый прогон (или --force)" % old.get("dir"))
    if old:
        notes.append("прошлый прогон убран в архив: %s" % archive_old_state(base, old))
    drop_answer(base)                                # ответ с кнопки прошлого прогона в новый не переходит
    state = fresh_state(opt)
    if state["gateSigned"]:
        state["gateMark"] = _gs().run_mark(state)
        write_run_record(base, state)
        write_skill_pin(base, state)
    else:
        drop_run_record(base)
    try:  # версия навыка для шапки дашборда; нечитаемый SKILL.md — просто без неё
        with open(os.path.join(state["skillDir"] or "", "SKILL.md"), encoding="utf-8") as f:
            v = _version(f.read())
        if v:
            state["skillVersion"] = ".".join(map(str, v))
    except OSError:
        pass
    log(base, state, "init")
    os.makedirs(os.path.join(run_dir(base, state.get("dir")), "tickets"), exist_ok=True)
    save(base, state)
    ensure_gitignore(base)
    register_row(base, state, "в работе", None)
    notes.append("папка прогона: .autopilot/%s" % state["dir"])
    return state, notes


def check_finish(base, state, by_user=None):
    """Условия сдачи → (оговорки, слова пользователя, был ли в них ключ); нельзя сдать — RunError.
    `by_user` снимает только отменяемые отказы; блокеры, подпись и разошедшийся план — никогда."""
    if state.get("gateMark") is not None:
        gate_signed(base, state)  # never re-sign the record over a forged state
    pending_blockers = [b["id"] for b in blocker_ledger(state)
                        if b["status"] == "open"]
    if pending_blockers:
        raise RunError("finish заблокирован: незакрытые блокирующие замечания: "
                       + ", ".join(pending_blockers))
    # Older 2.3-dev states may have review repair notes without the new
    # structured ledger. Do not silently treat those notes as resolved.
    ledger = blocker_ledger(state)
    for ticket in state.get("tickets") or []:
        found = ticket.get("repairFindings") or []
        if (not isinstance(found, list)
                or any(not isinstance(note, str) for note in found)
                or any(not any(b.get("ticket") == ticket.get("id")
                               and b.get("text") == note for b in ledger)
                       for note in found)):
            raise RunError("finish заблокирован: замечания старого ревью без записи закрытия; "
                           "добавь blocker open --ticket NN и подтверди исправление")
    stale_resolution = [b["id"] for b in ledger if b["status"] == "resolved"
                        and not verified_commit(base, b.get("resolutionCommit"))]
    if stale_resolution:
        raise RunError("finish заблокирован: коммиты закрытия блокирующих замечаний отсутствуют в HEAD: "
                       + ", ".join(stale_resolution))
    refresh_g1(base, state, create=True)
    refuse, caveat = landing_problems(base, state)
    hard = []                                         # неотменяемое: --by-user его не снимает
    saved_contract = state.get("planContractDigest")
    if (not isinstance(saved_contract, str)
            or saved_contract != plan_contract_digest(run_dir(base, state.get("dir")))):
        hard.append("требования изменились после G3 или нет отпечатка старого прогона; "
                    "повтори check-plan и при необходимости G2/G4")
    else:
        hard += ["повторная G3 проверка плана не пройдена: " + p for p in check_plan(base, state)]
    quote, hits = redact_secrets(by_user.strip()) if isinstance(by_user, str) else ("", 0)
    if hard or (refuse and not quote):
        lines = ["finish заблокирован:"] + ["  - " + x for x in hard + refuse]
        if refuse and not hard:
            lines.append("Сдать как есть можно только словами пользователя: "
                         "finish --result \"…\" --by-user \"<его цитата>\"")
        raise RunError("\n".join(lines))
    return refuse + caveat, quote, bool(hits)


def finish_to(base, state, result=None, by_user=None):
    """Сдача прогона. Полную проверку после целевых посадок гоняет вызывающий. → строки."""
    problems, quote, hits = check_finish(base, state, by_user)
    notes = [SECRET_IN_QUOTE] if hits else []
    t = now()
    for s in state.get("stages") or []:
        if s.get("status") in ("active", "pending") and s.get("id") == "final":
            if s.get("status") == "active":
                segment_close(s, t)
            s["status"], s["finishedAt"] = "done", t
            s.setdefault("startedAt", t)
        elif s.get("status") == "active":
            segment_close(s, t)
            s["status"], s["finishedAt"] = "done", t
        elif s.get("status") == "pending":
            s["status"], s["note"], s["finishedAt"] = "skipped", s.get("note") or "не понадобился", t
    d = state.get("dir") or ""
    if d.endswith("--wip"):
        new = d[: -len("--wip")]
        if os.path.exists(os.path.join(base, new)):
            notes.append("! папка %s уже есть — оставляю %s" % (new, d))
        elif git_mv(base, d, new):
            state["dir"] = new
            notes.append("папка прогона: .autopilot/%s" % new)
        else:
            notes.append("! не смог переименовать %s — оставляю как есть" % d)
    state["finishedAt"] = t
    drop_answer(base)
    state["result"] = result if isinstance(result, str) else None
    if problems:
        state["landedWith"] = {"problems": problems, "byUser": quote or None}
        notes.append("! сдано с оговоркой — " + "; ".join(problems))
    else:
        state.pop("landedWith", None)
    register_row(base, state, "сдан с оговорками" if problems else "сдан", state["result"])
    sync_run_record(base, state)
    log(base, state, "finish", result=state["result"], problems=len(problems))
    notes += [n for n in [archive_attestations(base, state)] if n]
    return notes


def reopen_to(base, state):
    """Второй бриф в сданном прогоне: фазы 1–8 идут заново, прежние таски остаются."""
    if state.get("gateMark") is not None:
        gate_signed(base, state)
    if any(t.get("worktree") and t["worktree"].get("status") != "released"
           for t in state.get("tickets") or []):
        raise RunError("reopen заблокирован: незавершённые или неосвобождённые worktrees")
    d = state.get("dir") or ""
    if not d.endswith("--wip") and git_mv(base, d, d + "--wip"):
        state["dir"] = d + "--wip"
    state["finishedAt"] = None
    drop_answer(base)
    state["blind"] = None
    state["blindRounds"] = 0
    state.pop("landedWith", None)
    for s in state.get("stages") or []:
        if s.get("id") != "preflight":
            for k in ("startedAt", "finishedAt", "note", "segments"):
                s.pop(k, None)
            s["status"] = "pending"
    stage(state, "manifest").update(status="active", startedAt=now())
    state["result"] = None
    state["gates"] = {}
    sync_run_record(base, state)
    register_row(base, state, "в работе", None)
    log(base, state, "reopen")


START_FIELDS = ("title", "mode", "depth", "kind", "strict_routing", "sequential_host", "isolated_tickets", "brief_file",
                "memory_file", "memory_owner", "skill_dir", "force")


def start_run(base, slug, timeout=10, **fields):
    """`ap.py init` для другой программы; `fields` — START_FIELDS. Инструменты и страницу до этого ставит `ap.py bootstrap`."""
    base = os.path.abspath(base)
    unknown = sorted(set(fields) - set(START_FIELDS))
    if unknown:
        raise RunError("start_run: неизвестные поля: " + ", ".join(unknown))
    if not os.path.isdir(base):
        raise RunError("нет папки %s — сначала `ap.py bootstrap`" % base, "no-folder")
    try:
        with locked(base, timeout):
            state, notes = start_to(base, dict({k.replace("_", "-"): v for k, v in fields.items()}, slug=slug))
            settle(base, state)
    except OSError as exc:
        raise RunError("не записано: %s" % exc, "busy") from exc
    return notes


def finish_run(base, result=None, by_user=None, timeout=10):
    """`ap.py finish` для другой программы. Полную проверку не гоняет: если она нужна — RunError `needs-check`.
    Расход, профили агентов и уроки остаются командам `ap.py`."""
    base = os.path.abspath(base)
    with change(base, timeout) as state:
        if state.get("targetedLands"):
            raise RunError("перед сдачей нужна полная проверка: `ap.py finish`", "needs-check")
        notes = finish_to(base, state, result, by_user)
        reconcile_requirements(base, state)
    return notes


def reopen_run(base, timeout=10):
    """`ap.py reopen` для другой программы."""
    base = os.path.abspath(base)
    with change(base, timeout) as state:
        reopen_to(base, state)
        reconcile_requirements(base, state)
