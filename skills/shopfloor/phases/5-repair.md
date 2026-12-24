# Phase 5 — Repair, failure and amendments

Read only when a ticket comes back as anything other than a clean `DONE` — a `BLOCKING` finding, a red check, `BLOCKED`, `NEEDS_CONTEXT`, or a build that proved the plan wrong. Most tickets never open this file.

Two counters, both capped at two: `repairs` (дозапросы) and `retries` (fresh restarts). Running out of either means the cut was wrong, and that belongs in the report, not in another attempt. `ap.py` holds both limits: a third `repair` or `retry` is refused by the tool, and the refusal is final for the orchestrator. Only the user lifts it: `ap.py ticket NN reset --by-user "<цитата пользователя>"` (it resets the counters only on a `failed` ticket and records `reopenedByUser`: first `ap.py ticket NN fail`, then `reset --by-user`; on a ticket that is not `failed` the third `repair` is refused again); never your own call, never a paraphrase.

**Repair on Opus** applies to the whole-branch fix ticket `F<n>` (Phase 6) only: a дозапрос on an ordinary ticket goes by message to the same executor and never changes its profile. When the user approved the `repair` role (Phase 4, or later with `ap.py opus approve --roles repair --by-user "<цитата>"` — `plan-models --apply` builds both Opus profiles as soon as any approval exists), `ap.py ticket F<n> route` assigns the Opus repair profile by itself, if the approval signature is valid and `opusAgents.repair` has its profile file; otherwise it assigns the usual `repairAgent`. To call the agent by hand use `ap.py agent-for repair`. In an ordinary run there is no repair executor to register: `ap.py ticket F<n> route --model <name> --effort <level> --reason "…"` only writes the route into `state.js` (no profile), and the fix ticket runs on `shopfloor-executor` with that `model` and `effort` in the call. Ask the user once, when the branch review creates `F<n>`: «Ремонт ветки на Opus? Дороже Sonnet-таска, не измерено.» / "Repair the branch on Opus? Costs more than a Sonnet ticket, not measured." A yes → `opus approve --roles repair --by-user "<цитата>"` (`opus status` shows what is approved and whether the signature holds), then `route`. Without `opusAgents` do not ask: there is no profile to run it on. The extra cost over Sonnet is not measured.

## Repair — two kinds, two addresses

**Not every finding comes here.** Only the reviewer's `BLOCKING` lines and a red check become a дозапрос — and the дозапрос carries those lines **verbatim and nothing else**. `FINDINGS` go to `ap.py add concerns` and wait for the whole-branch review.

| | Недоделка — could have, did not | Отказ — tried, could not |
|---|---|---|
| What | a red check, a blocking finding, a criterion met in letter and dodged in substance | `BLOCKED`, `NEEDS_CONTEXT`, a repair that already failed |
| Goes to | **the same executor**, by message, its context intact — a **дозапрос** | **a fresh context**, with a verified re-route to a permitted stronger model only if the cause is reasoning complexity (below) |
| You send | the condition, nothing else | the ticket again, the error, the failing test named, the path now spelled out |
| Because | it holds why the code is the way it is; a cold reader repairs the symptom and breaks the reason | its context *is* the failure — the same request gets the same answer |

`ap.py ticket NN repair --note "условие одной строкой"` before the message goes out. The command now also opens a durable `B##` blocking finding; save the returned ID from `state.js → blockingFindings`. A successful repair commit, passing tests and an independent re-review verdict are all needed before closing it:

```bash
python3 .shopfloor/ap.py blocker resolve --id B01 --commit <repairSHA> --tests N/0 --note "The independent reviewer rechecked the condition and confirmed the fix"
python3 .shopfloor/ap.py ticket NN done --commit <repairSHA> --tests N/0
```

In strict isolated mode, the `--tests` count must match independently recorded host evidence; otherwise it is only a reported count, not cryptographic proof. Every blocker, including a whole-branch finding, is anchored to the reviewed Git HEAD: never resolve it from an existing ancestor or the original pre-repair commit. Record a *new descendant* fix commit first. Ordinary `concerns` do not become blockers. **An unresolved BLOCKING finding must not be silently demoted to `concerns` or a delivery report:** keep it open and stop final acceptance. To record a blocking whole-branch review finding not yet assigned to a repair ticket, use `ap.py blocker open --note "…"` (optional `--ticket NN`); record an explicit reviewed fix before resolving it. **A point review comes after the commit**, so its repair is a second commit of the same zone — «T03: ремонт по ревью», the same trailers — and the re-review reads exactly that commit. If a ticket now in flight owns any file of that zone, the дозапрос waits until that ticket lands. A дозапрос is short:

```
Тест `parses empty address` красный:
<последние 10 строк вывода>

Назови причину одной строкой, потом чини — так, чтобы тест проходил.
Больше ничего не трогай. Верни контракт заново.
```

- **The cause first, then the fix.** No cause found → `BLOCKED`, not a workaround. **A weakened or deleted assertion is not a repair.**
- **A condition, never «поправь»** — this test green, this field visible, this error handled.
- **The repair returns the contract again** — new `FILES`, new `TESTS`.
- **A reviewed ticket's repair is re-reviewed, scoped to the fix** — mode «ремонт» in `prompts/review.md`: a fresh reviewer gets the diff of the repair commit and the conditions, verdicts each closed or not, and flags new breakage inside the fix only. Never the whole ticket again. A repair of an unreviewed ticket (a red check) needs only the check green again.
- A re-review gets the earlier blocking conditions and the executor report; a new blocking finding is accepted only if serious — `prompts/review-checklist.md`, section «Ремонт».
- **One re-review per ticket, then it is finished.** Nonblocking findings remaining after re-review go to the whole-branch review as a concern (`ap.py add concerns`). A **still-BLOCKING** condition stays open in `blockingFindings` and stops final acceptance: address it through the bounded whole-branch `F1` fix path (in a strict Claude Code run it runs on the pre-registered repair executor in the same session, `phases/5-host-claude.md`; a new chat only if that profile is missing) or stop and report the blocker. Never silently reclassify it as a harmless concern, and never start an unbounded third repair round. A red check stays blocking: it is a дозапрос, closed by the check, not by another review. A sanitizer a reviewer can always find one more bypass for is the typical case.
- **Two дозапроса into one context, then the right-hand column.**
- If the harness cannot continue a subagent, the fallback is a fresh context with the full ticket prompt plus the finding — never your own keyboard.

## An executor stopped by a usage limit

Not a failure and not a retry. `git status` and `git diff` of its zone, then `SendMessage` "продолжи" to the same agent; do not start a new one. Uncommitted edits in the zone are that agent's work: keep them, never reset or stash them. Tell the user when the limit resets, taking the time from Claude Code's own message and never guessing: a plan has a 5-hour window and a weekly one; Ultra has no 5-hour limit.

## BLOCKED for a missing dependency

Not a failure. If the dependency fits a decision the spec already made, add it to «Решения по реализации» and relaunch the ticket with permission to install exactly that (`phases/5-subagents.md`). If it would be a new decision — a paid service, a heavy framework, a different stack — it is the user's question in semi, interview and manual, an `ASSUMPTION` in full.

## When a ticket fails

`ap.py ticket NN retry --cause tests|unknown` only after diagnosing the root cause (optionally run `python .shopfloor/retry_policy.py --kind tests`). In strict runs the cause is mandatory and an approved native model profile is required. Environment/dependency/requirement/security failures and reasoning replan cases **block** naive retries; remedy the actual cause first. Never automatically upgrade for missing tools or access. Retry and repair counts are capped at two per ticket. Isolated worktrees must be reused safely; do not silently discard uncommitted executor changes. See `docs/shopfloor/retry-policy.md`. A second retry only **with a changed approach** — a different design decision, a different library, a path the ticket now names explicitly; the same attempt with more hope is the one forbidden move.

**An environment failure is not a repair.** A timeout, a native module that does not load, a busy port, a service that is down, a path that exists only on this machine: `ap.py ticket NN fail --note "что именно с окружением"` and a plain question to the user — what to fix or allow. No `repair`, no `retry` for it.

After that the flight stops for this ticket: `ap.py ticket NN fail --note "что блокирует"`, the reason in its manifest rows' Основание, and a plain sentence to the user — what is blocking, what you need from them, and which tickets are now waiting on it. Never improvise around a blocker and never narrow the ticket to whatever happened to work: a quietly reduced ticket is a lost requirement. Its wave-mates are independent by construction — let them land.

## When the build contradicts the plan

Sometimes the code is right and the plan is wrong: a data model that does not hold, an interface that cannot exist, two requirements that collide in practice. The executor returns `BLOCKED` or `DONE_WITH_CONCERNS` with what it found. **You decide, never the executor** — and the code that follows is still written below you:

1. **Amend the spec section** in place, keeping the marks, with one line on what the code proved and at which ticket.
2. **Add a `D##` row** to the manifest — the finding as Основание, naming the requirement it serves.
3. **Re-cut only what the change invalidates.** Landed tickets stay; unstarted ones get their references updated; one whose point disappeared is cut and its rows go back to `in-spec`. `ap.py tickets` again.
4. **Tell the user one line, in every mode:** «Схема из плана не держала два адреса на одну заявку — поправил, требование то же».

A `D##` never drops a requirement — one the code proves impossible is a question for the user (in full, an `ASSUMPTION` and a placeholder). And it is never a route for an idea you had while building — that is an `A##`, with a parent, and forbidden at strict.
