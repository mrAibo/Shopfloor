#!/usr/bin/env python3
"""Движение прогона: этапы и таски — те же правила для `ap.py` и для другой программы.

`move_stage` и `move_ticket` — одно действие целиком: блокировка, проверка, запись (docs/autopilot/core-api.md).
`stage_to` и `ticket_to` меняют уже прочитанный state — их зовут команды `ap.py`. Как и в run_core: без печати и
выхода, `base` — папка `.autopilot`, отказ — RunError. В отличие от него, здесь спрашивают git и подписи.
"""

import hashlib
import json
import os
import re
import subprocess

import state_io
from run_core import (
    ORDER, RunError, change, dep_id, log, machine_path_hits, manifest_rows, manifest_update, now, parse_ticket,
    plan_contract_digest, plan_problems, plan_validation_digest, redact_secrets, refresh_g1, run_dir, segment_close,
    segment_open, set_gate, stage, ticket_files)

TICKET_STATUSES = {"start": "in-progress", "review": "review", "repair": "repair",
                   "done": "done", "fail": "failed", "retry": "in-progress", "reset": "pending",
                   "route": "pending"}
ACTIVE_EXECUTOR = ("in-progress", "review", "repair")
SECRET_IN_QUOTE = ("! в словах пользователя был ключ — я его не сохранил. Впиши его сам в `.env`, "
                   "а этот лучше отзови и выпусти новый")


def _head(base):
    try:
        return subprocess.run(["git", "-C", os.path.dirname(base), "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, timeout=10, encoding="utf-8", errors="replace").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def worktree_status(base, i):
    try:
        import worktrees
    except ImportError as exc:
        raise RunError("таск %s: не удалось проверить worktree: %s" % (i, exc)) from exc
    try:
        return worktrees.status(os.path.dirname(base), i)
    except (OSError, ValueError, worktrees.WorktreeError) as exc:
        raise RunError("таск %s: не удалось проверить worktree: %s" % (i, exc)) from exc


def tests_pair(v):
    m = re.match(r"^\s*(\d+)\s*(?:/\s*(\d+))?\s*$", str(v))
    if not m:
        raise RunError("тесты пишутся как ПРОШЛО/УПАЛО, например 34/0")
    return {"passed": int(m.group(1)), "failed": int(m.group(2) or 0)}


def blocker_ledger(state):
    """Fail closed for corrupted blocker records, including old manual edits."""
    entries = state.get("blockingFindings", [])
    if not isinstance(entries, list):
        raise RunError("блокирующие замечания: повреждён журнал")
    ids = set()
    for entry in entries:
        if (not isinstance(entry, dict)
                or (entry.get("status") == "resolved"
                    and (not isinstance(entry.get("resolutionCommit"), str)
                         or not isinstance(entry.get("review"), str)
                         or not entry["review"].strip()
                         or not isinstance(entry.get("resolutionTests"), dict)
                         or not isinstance(entry["resolutionTests"].get("passed"), int)
                         or entry["resolutionTests"]["passed"] < 1
                         or entry["resolutionTests"].get("failed") != 0))
                or not isinstance(entry.get("id"), str)
                or not re.fullmatch(r"B[0-9]{2,6}", entry["id"])
                or entry["id"] in ids
                or not isinstance(entry.get("text"), str)
                or not entry["text"].strip()
                or entry.get("status") not in ("open", "resolved", "downgraded")
                or (entry.get("ticket") is not None
                    and not isinstance(entry.get("ticket"), str))):
            raise RunError("блокирующие замечания: повреждён журнал")
        ids.add(entry["id"])
    return entries


def open_blocker(base, state, text, ticket=None):
    if not isinstance(text, str) or not 3 <= len(text.strip()) <= 2000:
        raise RunError("блокирующее замечание требует --note (3–2000 символов)")
    entries = blocker_ledger(state)
    if len(entries) >= 1000:
        raise RunError("достигнут лимит блокирующих замечаний")
    n = 1 + max([int(e["id"][1:]) for e in entries] or [0])
    item = {"id": "B%02d" % n, "text": text.strip(),
            "ticket": ticket["id"] if ticket else None,
            "openedAt": state["updatedAt"], "status": "open"}
    # Anchor every blocker (including a whole-branch blocker) to the
    # commit at review time. base previously existing commit cannot close it.
    origin = _head(base)
    if not verified_commit(base, origin):
        raise RunError("blocker open: нельзя определить исходный Git-коммит")
    item["openedCommit"] = origin
    entries.append(item)
    log(base, state, "blocker", id=item["id"], act="open", ticket=item["ticket"])
    return item


def verified_commit(base, rev):
    if not isinstance(rev, str) or not re.fullmatch(r"[0-9a-fA-F]{7,40}", rev):
        return False
    try:
        result = subprocess.run(
            ["git", "-C", os.path.dirname(base), "merge-base", "--is-ancestor", rev, "HEAD"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def commit_descends_from(base, child_rev, ancestor_rev):
    if not verified_commit(base, child_rev) or not verified_commit(base, ancestor_rev):
        return False
    try:
        return subprocess.run(
            ["git", "-C", os.path.dirname(base), "merge-base", "--is-ancestor",
             ancestor_rev, child_rev], capture_output=True, timeout=10
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def profile_ok(base, tk):
    """Refuse stale/edited native agent definitions before strict dispatch."""
    route = tk.get("routing") or {}
    if not route.get("verified") or not route.get("agentFile") or not route.get("profileSha"):
        return False
    relative = route["agentFile"]
    if not isinstance(relative, str) or os.path.isabs(relative):
        return False
    expected_prefix = (".claude/agents/" if route.get("provider") == "anthropic"
                       else ".codex/agents/")
    if not relative.replace("\\", "/").startswith(expected_prefix):
        return False
    path = os.path.realpath(os.path.join(os.path.dirname(base), relative))
    root = os.path.realpath(os.path.dirname(base))
    try:
        if os.path.commonpath((path, root)) != root:
            return False
        policy_file = route.get("policyFile")
        if policy_file is not None:
            if (not isinstance(policy_file, str) or
                    not isinstance(route.get("policySha"), str) or
                    os.path.isabs(policy_file)):
                return False
            policy_path = os.path.realpath(os.path.join(os.path.dirname(base), policy_file))
            if os.path.commonpath((policy_path, root)) != root:
                return False
            with open(policy_path, "rb") as policy_stream:
                if hashlib.sha256(policy_stream.read()).hexdigest() != route["policySha"]:
                    return False
        with open(path, "rb") as stream:
            return hashlib.sha256(stream.read()).hexdigest() == route["profileSha"]
    except (OSError, ValueError):
        return False


def _gs():
    """gate_sign is needed only by strict runs; plain harnesses may not ship it."""
    import gate_sign
    return gate_sign


def gate_signed(base, state):
    """True for a run started signed; a forged state (vs the record outside the project) stops, never warns."""
    if state.get("gateMark") is not None and _gs().load_key() is None:
        raise RunError(_gs().MISSING_KEY_MESSAGE)
    status = _gs().run_status(state, os.path.dirname(base))
    if status == "forged":
        raise RunError("маркер подписи прогона отсутствует или неверен (state.js правили без ключа); "
                       "запусти init заново или восстанови ~/.autopilot/gate.key")
    return status == "signed"


def require_key(base, state):
    """A signed run never continues without its key and never recreates it silently."""
    if gate_signed(base, state) and _gs().load_key() is None:
        raise RunError(_gs().MISSING_KEY_MESSAGE)


def sign_routing(base, state, ticket_id, routing):
    if gate_signed(base, state):
        require_key(base, state)
        routing["sig"] = _gs().sign(_gs().routing_payload(ticket_id, routing))


def routing_signature_ok(base, state, tk):
    if not gate_signed(base, state):
        return True
    require_key(base, state)
    route = tk.get("routing") or {}
    return _gs().verify(_gs().routing_payload(tk.get("id"), route), route.get("sig"))


def evidence_signature_ok(base, state, ident, evidence):
    if not gate_signed(base, state):
        return True
    require_key(base, state)
    return isinstance(evidence, dict) and _gs().verify(
        _gs().evidence_payload(ident, evidence), evidence.get("sig"))


def verified_host_required(state):
    """Host-side test evidence even without native named-agent routing."""
    return bool(state.get("isolateTickets") and (
        state.get("strictRouting") or state.get("sequentialHost")))


def check_claude_attestation(base, state, ticket):
    """Strict Claude run: hook evidence (claude_attest.py) must show the routed model/effort.

    Returns (ok, message). Not gated (ok) unless strictRouting and an anthropic route.
    On success stores ticket["attestation"] = {"model", "effort", "lines"}.
    """
    route = ticket.get("routing") or {}
    if state.get("strictRouting") is not True or route.get("provider") != "anthropic":
        return True, ""
    agent, model, effort = route.get("agentType"), route.get("model"), route.get("effort")
    if not all(isinstance(x, str) and x for x in (agent, model, effort)):
        return False, "в маршруте нет agentType/model/effort"
    signed = gate_signed(base, state)
    if signed and _gs().load_key() is None:
        return False, _gs().MISSING_KEY_MESSAGE
    path = os.path.join(base, "attestations.jsonl")
    if os.path.islink(path) or os.path.islink(os.path.dirname(path)):
        return False, "attestations.jsonl не может быть ссылкой"
    try:
        with open(path, encoding="utf-8") as stream:
            raw = stream.read().splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return False, "нет читаемого .autopilot/attestations.jsonl (%s)" % type(exc).__name__
    if agent in repair_agent_types(state):
        # Shared repair executor: count only lines appended since this ticket's start.
        start = ticket.get("attestFrom")
        if type(start) is not int or start < 0 or start > len(raw):
            return False, "нет отметки начала таска в attestations.jsonl (attestFrom)"
        raw = raw[start:]
    lines = []
    for text in raw:
        try:
            item = json.loads(text)
        except ValueError:
            continue  # a malformed line is not evidence
        if signed and not (isinstance(item, dict) and _gs().verify(item, item.get("sig"))):
            continue  # an unsigned or forged line is not evidence
        if isinstance(item, dict) and item.get("agent_type") == agent:
            lines.append(item)
    if not lines:
        return False, "в attestations.jsonl нет строк агента " + agent

    def fits(name):  # alias ("haiku") matches as substring, a full ID exactly
        return isinstance(name, str) and (name == model if "-" in model else model in name)

    seen = []
    for item in lines:
        used = item.get("models_used")
        if used is not None and not isinstance(used, list):
            return False, "повреждённое поле models_used"
        seen += [item.get("resolved_model")] if item.get("resolved_model") is not None else []
        seen += used or []
    resolved = [x["resolved_model"] for x in lines if fits(x.get("resolved_model"))]
    if not resolved:
        return False, "нет resolved_model, совпадающего с моделью маршрута " + model
    wrong = sorted(set(str(m) for m in seen if not fits(m)))
    if wrong:
        return False, "аттестована чужая модель: " + ", ".join(wrong)
    efforts = [x["effort"] for x in lines if x.get("effort") is not None]
    if route.get("effortEnforced") is not False:  # legacy routes without the flag enforced effort
        if effort not in efforts:
            return False, "нет строки с effort=" + effort
        other = sorted(set(str(e) for e in efforts) - {effort})
        if other:
            return False, "аттестован другой effort: " + ", ".join(other)
    ticket["attestation"] = {"model": resolved[-1],
                             "effort": efforts[-1] if efforts else None,
                             "lines": len(lines)}
    return True, ""


def sequential_occupied(state, ticket_id):
    """Block second prepared/running task in sequential fallback."""
    return any(t.get("id") != ticket_id and (
        t.get("status") in ("in-progress", "review", "repair")
        or (t.get("worktree") or {}).get("status") == "prepared")
        for t in state.get("tickets") or [])


def repair_agent_type(state):
    entry = state.get("repairAgent")
    return entry.get("agentType") if isinstance(entry, dict) else None


def repair_agent_types(state):
    """Обычный и Opus-ремонтник — один пул: одновременно работает один fix-таск, общий attestations.jsonl."""
    agents = state.get("opusAgents")
    return {a for a in (repair_agent_type(state), agents.get("repair") if isinstance(agents, dict) else None) if a}


def attest_mark(base):
    """Строк в attestations.jsonl сейчас: общий агент пишет в один файл, доказательства таска — после этой отметки."""
    try:
        with open(os.path.join(base, "attestations.jsonl"), encoding="utf-8") as stream:
            return len(stream.read().splitlines())
    except FileNotFoundError:
        return 0
    except (OSError, UnicodeDecodeError) as exc:
        raise RunError("attestations.jsonl не читается (%s)" % type(exc).__name__)


def escalate_ticket(base, state, tk, i, cause, attempts, t):
    """Единственная эскалация Haiku -> Sonnet: красные тесты, после первого дозапроса, один раз.

    Новый маршрут — зарегистрированный в фазе 4 Sonnet-исполнитель (`repairAgent`): профиль,
    созданный сейчас, Claude Code в этой сессии не увидел бы. Всё, что не подходит, — отказ."""
    route = tk.get("routing") or {}
    if "haiku" not in str(route.get("model") or "").casefold():
        raise RunError("таск %s: --escalate только для таска на Haiku (сейчас: %s)" % (i, route.get("model") or "модель не назначена"))
    import retry_policy
    if not retry_policy.escalation_allowed(route.get("model"), attempts, cause):
        raise RunError("таск %s: эскалация возможна только после первого дозапроса красной проверки "
                       "(--cause tests, повторов ровно 1; сейчас: причина %s, повторов %s)" % (i, cause, attempts))
    repair = state.get("repairAgent")
    import model_router  # без premium_ok: Opus и Fable сюда не проходят
    if (not isinstance(repair, dict) or "sonnet" not in str(repair.get("model") or "").casefold()
            or not model_router.is_allowed_subagent_model(repair.get("model"))):
        raise RunError("таск %s: нет зарегистрированного Sonnet-исполнителя (repairAgent) — нечем эскалировать" % i)
    busy = [x["id"] for x in state.get("tickets") or [] if x.get("id") != i
            and x.get("status") in ACTIVE_EXECUTOR
            and (x.get("routing") or {}).get("agentType") == repair.get("agentType")]
    if busy:
        raise RunError("таск %s: Sonnet-исполнитель занят таском %s" % (i, ", ".join(busy)))
    new = dict({k: repair[k] for k in ("agentType", "agentFile", "model", "effort", "effortEnforced",
                                       "profileSha", "policyFile", "policySha") if k in repair},
               provider="anthropic", verified=True,
               reason="эскалация Haiku -> Sonnet: красные тесты после первого дозапроса")
    probe = dict(tk, routing=new)
    if not profile_ok(base, probe):
        raise RunError("таск %s: профиль Sonnet-исполнителя отсутствует или изменён" % i)
    tk["escalatedFrom"] = {"model": route.get("model"), "effort": route.get("effort"),
                           "agentType": route.get("agentType"), "at": t}
    tk["routing"] = new
    sign_routing(base, state, i, new)
    tk.pop("plannedRouting", None)
    tk["attestFrom"] = attest_mark(base)
    log(base, state, "escalate", id=i, **{"from": route.get("model"), "to": new.get("model")})


def route_fields(tk):
    """Класс, модель и усилие таска для строки журнала: из `routing`, иначе из `plannedRouting`."""
    r = tk.get("routing") or tk.get("plannedRouting") or {}
    m = re.search(r"class=([^;]+)", str(r.get("reason") or ""))
    return {"class": m.group(1).strip() if m else None, "model": r.get("model"), "effort": r.get("effort")}


def failed_ticket_refusal(i):
    return ("таск %s упал — дальше решает пользователь: спроси его и, если он велел "
            "продолжать, повтори `ticket %s reset --by-user \"<его слова>\"`" % (i, i))


def close_requirements(base, state, tk, placeholder, commit):
    """Требование закрыто, когда закрыты все таски, где оно названо. --placeholder R05
    помечает его заглушкой вместо done: там стоит видимая метка вместо данных пользователя."""
    ph = set(re.findall(r"[RGD]\d+[a-z]?", str(placeholder or "")))
    ph |= set(tk.get("placeholders") or [])
    tk["placeholders"] = sorted(ph)
    rows = dict(manifest_rows(run_dir(base, state.get("dir"))) or [])
    tickets = state.get("tickets") or []
    changes = {}
    for r in {x.split(".")[0] for x in tk.get("requirements", [])}:
        if rows.get(r) not in ("in-ticket", "in-spec", "open"):
            continue
        holders = [x for x in tickets if r in {y.split(".")[0] for y in x.get("requirements", [])}]
        if all(x is tk or x.get("status") == "done" for x in holders):
            changes[r] = ("placeholder" if r in ph else "done",
                          (commit[:7] if isinstance(commit, str) else None))
    manifest_update(run_dir(base, state.get("dir")), changes)


def reconcile_requirements(base, state):
    """Требование не может быть done, когда хотя бы один его таск снова открыт."""
    rows = dict(manifest_rows(run_dir(base, state.get("dir"))) or [])
    groups = {}
    for ticket in state.get("tickets") or []:
        for req in ticket.get("requirements", []):
            groups.setdefault(req.split(".")[0], []).append(ticket)
    changes = {}
    for req, holders in groups.items():
        if rows.get(req) in ("done", "placeholder") and any(
                t.get("status") != "done" for t in holders):
            changes[req] = ("in-ticket", "")
    if changes:
        manifest_update(run_dir(base, state.get("dir")), changes)


def check_machine_paths(base, state, files):
    for p in files + [os.path.join(run_dir(base, state.get("dir")), "spec.md")]:
        try:
            with open(p, "rb") as f:
                text = f.read().decode("utf-8", errors="replace")
        except OSError:
            continue
        hits = machine_path_hits(text)
        if hits:
            raise RunError("путь машины в %s, строка %d: %s — замени на <repo> или <scratchpad>"
                           % (os.path.relpath(p, base).replace(os.sep, "/"), hits[0][0], hits[0][1]))


def publish_tickets(base, state):
    """Файлы тасков → `state["tickets"]`; накопленное по таску (статус, попытки, маршрут) остаётся, если текст не менялся."""
    files = sorted(ticket_files(run_dir(base, state.get("dir")), "*.md"))
    if not files:
        return "в %s/tickets/ нет файлов" % state.get("dir")
    check_machine_paths(base, state, files)
    old = {t["id"]: t for t in state.get("tickets") or []}
    out = []
    for p in files:
        t = parse_ticket(p)
        with open(p, "rb") as stream:
            raw = stream.read()
        t["fingerprint"] = state_io.ticket_fingerprint(raw)
        prev = old.get(t["id"], {})
        if prev.get("fingerprint") and not state_io.fingerprint_matches(prev["fingerprint"], raw):
            if prev.get("status") == "done":
                if prev.get("acceptedFingerprint") != t["fingerprint"]:
                    raise RunError("сданный таск %s изменён; если правка осознанная: "
                                   "`ap.py ticket %s accept-edit --note \"что и почему\"`" % (t["id"], t["id"]))
                if prev.get("worktree") and prev["worktree"].get("status") != "released":
                    raise RunError("таск %s изменён при существующем worktree: посадите его "
                                   "(`ap.py worktree %s land`) или снимите (`ap.py worktree %s release`)"
                                   % (t["id"], t["id"], t["id"]))
                prev = {k: v for k, v in prev.items() if k != "acceptedFingerprint"}
            elif prev.get("worktree") and prev["worktree"].get("status") not in ("released",):
                raise RunError("таск %s изменён при существующем worktree; завершите и освободите его вручную" % t["id"])
            else:
                if prev.get("status") not in (None, "pending"):
                    log(base, state, "ticket-reset", id=t["id"], reason="ticket-edited")
                prev = {}
        elif "acceptedFingerprint" in prev:
            prev = {k: v for k, v in prev.items() if k != "acceptedFingerprint"}
        for k in ("status", "startedAt", "finishedAt", "retries", "repairs", "repairFindings",
                  "tests", "commit", "concerns", "placeholders", "routing", "plannedRouting",
                  "worktree", "retryAdvice", "attestation", "attestFrom", "startHead", "redproof", "baseline"):
            if k in prev:
                t[k] = prev[k]
        t.setdefault("status", "pending")
        t.setdefault("retries", 0)
        t.setdefault("repairs", 0)
        out.append(t)
    known = {t["id"] for t in out}
    for t in out:
        t["blockedBy"] = [dep_id(b, known) for b in t["blockedBy"]]
    state["tickets"] = out
    rows = dict(manifest_rows(run_dir(base, state.get("dir"))) or [])
    where = {}
    for t in out:
        for r in {x.split(".")[0] for x in t["requirements"]}:
            where.setdefault(r, []).append("T" + t["id"])
    moved = manifest_update(run_dir(base, state.get("dir")), {r: ("in-ticket", ", ".join(w)) for r, w in where.items()
                                    if rows.get(r) == "in-spec"})
    return "тасков опубликовано: %d%s" % (len(out), (" · в манифесте in-ticket: %d" % len(moved)) if moved else "")


def check_plan(base, state):
    """G3 механически: свежие таски с диска и правила плана (`plan_problems`)."""
    publish_tickets(base, state)
    return plan_problems(state, run_dir(base, state.get("dir")))


def publish_to(base, state):
    """`ap.py tickets`: таски с диска — в state, событие — в ленту. → строка итога."""
    line = publish_tickets(base, state)
    log(base, state, "tickets", n=len(state.get("tickets") or []))
    return line


def check_plan_to(base, state):
    """`ap.py check-plan`: G3 и отпечатки плана. → список проблем, пустой — план сходится."""
    previous = state.get("planContractDigest")
    accepted = state.get("gates", {}).get("G3", {}).get("ok") is True
    problems, run = check_plan(base, state), run_dir(base, state.get("dir"))
    current = plan_contract_digest(run) if not problems else None
    set_gate(base, state, "G3", not problems, problems=len(problems))
    if (previous is not None or accepted) and previous != current:
        # Replacing a verified plan also invalidates earlier spec,
        # coverage and blind acceptance, not only the G3 snapshot.
        # Legacy 2.3-dev runs with G3 true but no contract requalify.
        for gate in ("G1", "G2", "G4"):
            set_gate(base, state, gate, False, reason="plan-changed")
        state["blind"] = None
    if problems:
        state.pop("planContractDigest", None)
        state.pop("planValidationDigest", None)
    else:
        state["planContractDigest"], state["planValidationDigest"] = current, plan_validation_digest(run)
    return problems


def accept_edit(base, state, ids, note):
    """Запомнить текущий отпечаток сданного таска как осознанную правку."""
    if not isinstance(note, str) or not note.strip():
        raise RunError("accept-edit требует --note \"что и почему изменено\"")
    if len(ids) != 1:
        raise RunError("ticket NN accept-edit --note \"…\" — один таск")
    tk = next((x for x in state.get("tickets") or [] if x["id"] == ids[0]), None)
    if tk is None:
        raise RunError("таска %s нет — сначала `ap.py tickets`" % ids[0])
    if tk.get("status") != "done":
        raise RunError("таск %s не сдан: accept-edit только для done" % ids[0])
    files = ticket_files(run_dir(base, state.get("dir")), "%s-*.md" % ids[0])
    if len(files) != 1:
        raise RunError("файл таска %s не найден или не один" % ids[0])
    with open(files[0], "rb") as stream:
        tk["acceptedFingerprint"] = state_io.ticket_fingerprint(stream.read())
    log(base, state, "ticket-edit-accepted", id=ids[0], note=note)


def stage_to(base, state, sid, action="start", note=None):
    """Этап: start | done | skip | fail (последним двум нужна причина). Полную проверку перед ревью гоняет вызывающий."""
    if sid not in ORDER:
        raise RunError("этапы: " + ", ".join(ORDER))
    s = stage(state, sid)
    t = now()
    if action == "start":
        segment_open(s, t)                            # до pop: у старого state.js отрезок берётся из finishedAt
        s["status"] = "active"
        s.setdefault("startedAt", t)
        s.pop("finishedAt", None)
    elif action == "done":
        segment_close(s, t)
        s["status"] = "done"
        s.setdefault("startedAt", t)
        s["finishedAt"] = t
    elif action in ("skip", "fail"):
        if not note:
            raise RunError("%s требует --note с причиной" % action)
        segment_close(s, t)
        s["status"] = "skipped" if action == "skip" else "failed"
        s.setdefault("startedAt", t)
        s["finishedAt"] = t
    else:
        raise RunError("действие этапа: start | done | skip | fail")
    if isinstance(note, str):
        s["note"] = note
    if sid == "spec" and action in ("start", "done"):
        g1 = (state.get("gates") or {}).get("G1")
        if g1:
            g1.pop("reason", None)                    # спецификацию открыли заново — plan-changed снят
        refresh_g1(base, state, create=True)
    log(base, state, "stage", id=sid, act=action,
        note=note if action in ("skip", "fail") and isinstance(note, str) else None)


def ticket_to(base, state, ids, act, tests=None, commit=None, note=None, cause=None, by_user=None,
              placeholder=None, escalate=False):
    """Таски `ids` → start|review|repair|done|fail|retry|reset. → строки-предупреждения.
    Отказ посреди списка оставляет state наполовину изменённым: после RunError его не сохраняют."""
    if act not in TICKET_STATUSES or act == "route" or not ids:
        raise RunError("ticket <id…> start|review|repair|done|fail|retry|reset")
    if escalate and act != "retry":
        raise RunError("--escalate работает только с `ticket NN retry --cause tests`")
    notes = []
    known = {t["id"]: t for t in state.get("tickets") or []}
    t = now()
    for i in ids:
        tk = known.get(i)
        if tk is None:
            raise RunError("таска %s нет — сначала `ap.py tickets`" % i)
        if escalate and tk.get("escalatedFrom"):
            raise RunError("таск %s: уже эскалирован с Haiku на Sonnet — вторая эскалация не допускается; "
                           "`ticket %s fail --note \"что блокирует\"` и вопрос пользователю" % (i, i))
        quote = None
        if act == "reset" and tk.get("status") == "failed":
            if not isinstance(by_user, str) or not by_user.strip():
                raise RunError(failed_ticket_refusal(i))
            quote, hits = redact_secrets(by_user.strip())
            if hits:
                notes.append(SECRET_IN_QUOTE)
        elif tk.get("status") == "failed" and act != "fail":
            raise RunError(failed_ticket_refusal(i))
        if state.get("sequentialHost") and act in ("start", "retry") and sequential_occupied(state, i):
            raise RunError("таск %s: sequential-host допускает только один активный таск" % i)
        if act == "start" and tk.get("status") != "pending":
            raise RunError("таск %s: start разрешён только из pending (уже запущен или завершён)" % i)
        if act == "start" and (state.get("isolateTickets") or tk.get("worktree")):
            wt = tk.get("worktree") or {}
            if wt.get("status") != "prepared":
                raise RunError("таск %s: подготовь worktree командой worktree %s prepare" % (i, i))
            actual = worktree_status(base, i)
            if (actual.get("status") != "present" or actual.get("dirty") or
                    actual.get("commit") != wt.get("baseCommit")):
                raise RunError("таск %s: worktree изменён до старта или отсутствует" % i)
        if act == "reset" and tk.get("worktree"):
            if tk["worktree"].get("status") != "released":
                raise RunError("таск %s: сначала закончи и освободи worktree; сброс не удаляет изменения" % i)
            tk.pop("worktree", None)
        if act == "done" and state.get("isolateTickets") and not tk.get("worktree"):
            raise RunError("таск %s: изолированный режим требует интеграции worktree" % i)
        if act == "done" and tk.get("worktree"):
            wt = tk["worktree"]
            if wt.get("status") != "landed" or not wt.get("landedCommit"):
                raise RunError("таск %s: сначала интегрируй worktree командой worktree %s land" % (i, i))
            candidate = commit or tk.get("commit")
            if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-fA-F]{7,40}", candidate):
                raise RunError("таск %s: укажи интегрированный коммит" % i)
            if not wt["landedCommit"].lower().startswith(candidate.lower()):
                raise RunError("таск %s: коммит не совпадает с интегрированным worktree" % i)
        if act == "start" and state.get("budgetTokens") is not None:
            consumed = sum(x["input"] + x["output"]
                           for x in state.get("usageEvents") or [])
            if consumed >= state["budgetTokens"]:
                raise RunError("таск %s: лимит известных токенов достигнут (%d/%d)" %
                               (i, consumed, state["budgetTokens"]))
        if act in ("start", "done"):
            # `review` means the parent's code is committed and only the review runs beside the build
            ready = ("done", "review") if act == "start" else ("done",)
            pending = [dep for dep in tk.get("blockedBy", [])
                       if known.get(dep, {}).get("status") not in ready]
            if pending:
                raise RunError("таск %s: сначала заверши зависимости %s" % (i, ", ".join(pending)))
        if act in ("start", "done", "retry") and state.get("strictRouting") and not profile_ok(base, tk):
            raise RunError("таск %s: строгая маршрутизация требует подтверждённой модели" % i)
        shared = repair_agent_types(state)
        on_repair = (tk.get("routing") or {}).get("agentType") in shared
        if act in ("start", "retry") and on_repair:
            busy = [x["id"] for x in state.get("tickets") or [] if x.get("id") != i
                    and x.get("status") in ACTIVE_EXECUTOR
                    and (x.get("routing") or {}).get("agentType") in shared]
            if busy:
                raise RunError("таск %s: агент ремонта занят таском %s" % (i, ", ".join(busy)))
        if act == "start" and on_repair:
            # The agent is shared: only evidence appended after this start is this ticket's.
            tk["attestFrom"] = attest_mark(base)
        if act == "done" and (state.get("strictRouting") or state.get("gateMark")) and (
                not gate_signed(base, state)):
            notes.append("предупреждение: прогон без подписи гейтов (начат до подписи); "
                         "маршрут, аттестации и тесты не защищены ключом")
        if act == "done" and (state.get("strictRouting") or state.get("gateMark")) and (
                not routing_signature_ok(base, state, tk)):
            raise RunError("таск %s: подпись маршрута отсутствует или неверна" % i)
        if act == "done" and verified_host_required(state):
            if not evidence_signature_ok(base, state, i, tk.get("testEvidence")):
                raise RunError("таск %s: подпись результатов тестов отсутствует или неверна" % i)
            recorded = tk.get("tests")
            evidence = tk.get("testEvidence")
            if (not isinstance(evidence, dict) or evidence.get("status") != "verified"
                    or recorded != {"passed": evidence.get("passed"), "failed": 0}):
                raise RunError("таск %s: строгий режим требует результатов тестов, проверенных на хосте" % i)
            if tests and tests_pair(tests) != recorded:
                raise RunError("таск %s: переданные тесты не совпадают с проверенными" % i)
        if act == "done":
            pending_blockers = [b["id"] for b in blocker_ledger(state)
                                if b["status"] == "open" and b.get("ticket") == i]
            if pending_blockers:
                raise RunError("таск %s: не закрыты блокирующие замечания %s" %
                               (i, ", ".join(pending_blockers)))
            import kinds
            validation = tests_pair(tests) if tests else tk.get("tests")
            repro_done = kinds.of_state(state) == "bug" and tk.get("repro") and tk.get("redproof")   # красный тест — цель
            if not repro_done and (not validation or validation["passed"] < 1 or validation["failed"] != 0):
                raise RunError("таск %s: нельзя принять без успешных тестов" % i)
            rev = commit or tk.get("commit")
            if not rev:
                raise RunError("таск %s: нет --commit и записанного коммита. Если git отказал в коммите — "
                               "это сбой машины, не ремонт: `ticket %s fail --note \"что отказал git\"` "
                               "и вопрос пользователю" % (i, i))
            if not verified_commit(base, rev):
                raise RunError("таск %s: требуется существующий коммит в HEAD" % i)
            resolved = [b for b in blocker_ledger(state)
                        if b.get("ticket") == i and b["status"] == "resolved"]
            if any(not commit_descends_from(base, rev, b.get("resolutionCommit"))
                   for b in resolved):
                raise RunError("таск %s: коммит сдачи не включает проверенное исправление блокера" % i)
            ok, why = check_claude_attestation(base, state, tk)
            if not ok:
                raise RunError("таск %s: строгий Claude-прогон требует аттестации — %s" % (i, why), "attestation")
        if act == "retry" and state.get("isolateTickets") and not tk.get("worktree"):
            raise RunError("таск %s: сначала подготовь worktree для повтора" % i)
        if act in ("retry", "repair"):
            attempts = tk.get("retries", 0)
            repairs = tk.get("repairs", 0)
            if (act == "retry" and attempts >= 2) or (act == "repair" and repairs >= 2):
                raise RunError("таск %s: предел повторов/ремонтов достигнут (2). Не ходи по кругу: "
                               "`ticket %s fail --note \"что блокирует\"` и вопрос пользователю" % (i, i))
            if act == "retry":
                kind = cause or "unknown"
                if state.get("strictRouting") and not cause:
                    raise RunError("таск %s: --cause обязателен для безопасного повтора" % i)
                try:
                    from retry_policy import decide
                    advice = decide(kind, attempts, repairs)
                except (ValueError, ImportError) as exc:
                    raise RunError("retry: %s" % exc)
                if advice["action"] not in ("repair", "investigate"):
                    raise RunError("таск %s: повтор не разрешён (%s): %s" %
                                   (i, advice["action"], advice["why"]))
                if tk.get("worktree"):
                    actual = worktree_status(base, i)
                    if actual.get("status") != "present" or tk["worktree"].get("status") != "prepared":
                        raise RunError("таск %s: рабочая копия не готова к повтору" % i)
                tk["retryAdvice"] = advice
                if escalate:
                    escalate_ticket(base, state, tk, i, kind, attempts, t)
        tk["status"] = TICKET_STATUSES[act]
        if act == "start":
            tk.setdefault("startedAt", t)
            tk.pop("finishedAt", None)
            try:
                import land_check
                tk["startHead"] = land_check.head(os.path.dirname(base))
            except ImportError:
                pass
        elif act == "retry":
            tk["retries"] = tk.get("retries", 0) + 1
            tk["startedAt"] = tk.get("startedAt") or t
        elif act == "repair":
            if not isinstance(note, str) or not note.strip():
                raise RunError("таск %s: repair требует текст блокирующего условия --note" % i)
            tk["repairs"] = tk.get("repairs", 0) + 1
            tk.setdefault("repairFindings", []).append(note)
            open_blocker(base, state, note, tk)
        elif act in ("done", "fail"):
            tk.setdefault("startedAt", t)
            tk["finishedAt"] = t
            if act == "fail" and isinstance(note, str):
                tk.setdefault("concerns", []).append(note)
        elif act == "reset":
            for k in ("startedAt", "finishedAt"):
                tk.pop(k, None)
            if quote:                                 # упавший таск вернул пользователь
                tk.setdefault("reopenedByUser", []).append(quote)
                tk["repairs"] = tk["retries"] = 0
            log(base, state, "ticket-reset", id=i, reason="by-user" if quote else "manual", quote=quote)
        if act == "done":
            close_requirements(base, state, tk, placeholder, commit)
        if tests:
            tk["tests"] = tests_pair(tests)
            state["tests"] = tk["tests"]
        if isinstance(commit, str):
            tk["commit"] = commit[:12]
    pair = tests_pair(tests) if tests else None
    cause = cause if isinstance(cause, str) and re.fullmatch(
        r"[a-z0-9][a-z0-9-]{0,39}", cause) else ("tests-failed" if pair and pair["failed"] else None)
    routes = {i: route_fields(known[i]) for i in ids} if act == "start" else {}
    log(base, state, "ticket", ids=ids, act=act, tests=pair, journal={"cause": cause, "routes": routes},
        note=note if act in ("repair", "fail") and isinstance(note, str) else None)
    return notes


def move_stage(base, sid, action="start", note=None, timeout=10):
    """`ap.py stage` для другой программы. Полную проверку не гоняет: нужна она перед ревью — RunError `needs-check`."""
    base = os.path.abspath(base)                      # папка проекта — родитель `base`
    with change(base, timeout) as state:
        if sid == "review" and action in ("start", "done") and state.get("targetedLands"):
            raise RunError("перед ревью нужна полная проверка: `ap.py stage review`", "needs-check")
        stage_to(base, state, sid, action, note)


def move_ticket(base, ids, act, timeout=10, **fields):
    """`ap.py ticket` для другой программы: `ids` — список, `fields` — как у `ticket_to`. → строки-предупреждения."""
    base = os.path.abspath(base)
    with change(base, timeout) as state:
        notes = ticket_to(base, state, [ids] if isinstance(ids, str) else list(ids), act, **fields)
        reconcile_requirements(base, state)
    return notes


def publish_plan(base, timeout=10):
    """`ap.py tickets` для другой программы: файлы `tickets/*.md` прогона → таски. → строка итога."""
    base = os.path.abspath(base)
    with change(base, timeout) as state:
        line = publish_to(base, state)
        reconcile_requirements(base, state)
    return line


def verify_plan(base, timeout=10):
    """`ap.py check-plan` для другой программы. → список проблем, пустой — G3 пройден; итог записан в обоих случаях."""
    base = os.path.abspath(base)
    with change(base, timeout) as state:
        problems = check_plan_to(base, state)
        reconcile_requirements(base, state)
    return problems
