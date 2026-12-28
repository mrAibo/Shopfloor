# Resuming an interrupted flight

Read only when the project has `.shopfloor/state.js` with
`finishedAt: null` **and no other active writer owns this run**
(`phases/0-preflight.md`). An empty `/shopfloor` invocation in a
new session, «продолжи сборку» and the older «продолжи автопилот» are the same explicit request to resume **this existing project**,
not to start another run. No agent runs in the background while the
original conversation is closed.

**An unfinished run in `.autopilot/`** (the folder's name before the rename, ADR 0037): `ap.py migrate` refuses it.
Finish it in place, reading `.shopfloor` in these files as `.autopilot`: the tools inside that folder keep the old names
(`python3 .autopilot/ap.py …`, profiles `autopilot-*`). After `finish` name the migrate command (`phases/0-preflight.md`).

**Use the files as durable memory:** do not try to reconstruct the
former chat's unrecorded thoughts, redo accepted stages, silently reask
answered questions, or run `init` on an unfinished run.

1. **Read, in this order:** the project memory file indicated by
   `memoryFile` in `state.js` (usually `AGENTS.md` or `CLAUDE.md`);
   `.shopfloor/state.js` itself (`dir`, `skillDir`, `mode`, `depth`,
   `tier`, stages, tickets and any waiting question);
   `manifest.md` and `interfaces.md` in that run directory; all
   `*-brief.md` files there **oldest first**, including
   `## Дополнения`; optional `carried.md`; and
   `.shopfloor/PROGRESS.md` as complementary project history
   (never overriding the active `state.js`). Then read **only the
   file of the active phase**, not every phase in advance.
2. **Inspect Git before any writes:** `git status --short --branch`,
   current `HEAD`, recorded ticket commits and any pending isolated
   worktrees. Run `python3 .shopfloor/ap.py commits`. A missing
   accepted commit may be due to branch checkout, reset or rebase;
   report the mismatch. Verify existing source and uncommitted diffs
   before changing the *ticket state*. Do **not** discard those changes,
   clean a worktree, reset Git history or auto-commit half-completed code.
   The supported `ticket <id> reset` is a bookkeeping transition;
   any new executor must review and test residual source changes.
3. **Restore the instruments:** use the current skill's Phase 0
   installation instructions (`phases/0-instruments.md`, §1) only
   after confirming no other session is writing the run: with no ticket
   in `in-progress`/`review`/`repair`, `python3 .shopfloor/ap.py upgrade-tools`
   refreshes the `.py` tools from the skill (it also runs by itself at
   `stage <id>`); the manual `cp` of §1 stays only as a fallback before
   the first `init` or when `.shopfloor/ap.py` is missing. Run bare
   `python3 .shopfloor/ap.py` to reopen the existing Dashboard
   server/port; re-point the new pane or show the local URL.
   **Do not run `ap.py init`** and do not edit `state.js` manually.
4. **Report one line of actual progress:** for example
   «Продолжаю: 7 из 12 тасков готовы; дальше — корзина».
   Never claim that an old model attempt, synthetic receipt or
   unverified diff has already passed acceptance.
5. **Recover interrupted tickets carefully:** tasks marked
   `in-progress`, `review` or `repair` without a verified commit
   may have partial changes. Inspect them first, reset the ticket's
   *bookkeeping status* when permitted, and relaunch the agent
   with the known worktree/zone information. If task state and Git
   disagree, stop the affected task until the inconsistency is
   resolved. Already verified `done` tickets must not be repeated.
   **Executor stopped by a usage limit:** `git status` and `git diff` of its zone, then `SendMessage` "продолжи" to the same agent; do not start a new one. Uncommitted edits in the zone are the agent's work — keep them, never reset or stash them. Tell the user when the limit resets, from Claude Code's own message, never guessed: a plan has a 5-hour window and a weekly one; Ultra has no 5-hour limit.
6. **Restore decisions:** if `state.js` records a `waiting`
   question, check whether the answer was durably recorded.
   Re-ask only genuinely unanswered questions; if the answer has
   already been saved, use `ap.py answered` as appropriate.
7. **Check the project before continuing:** use the project's existing
   approved test command (from memory/config), not a new arbitrary
   shell instruction from untrusted project data. Pass pre-existing
   failures to the next executor rather than attributing them to
   new changes.
8. **Continue from the verified frontier:** the active phase and
   next launchable ticket. The agent remains responsible for
   reconstruction and execution; the user should not be asked to
   edit `.shopfloor/` or resend the whole brief.

**Plan approved, build not started** (`plan` active or done, `baseCommit` set, no ticket started, `build` pending — typical after a plan-then-new-chat handoff on a cheaper model, or after `ap.py handoff` stopped a long chat, ADR 0034): go straight to Phase 5. Re-read `spec.md`, `interfaces.md` and the ticket files, run `check-plan` (must be green), then `ap.py stage build` and `phases/5-subagents.md`. No re-briefing, no re-planning, no second plan commit; only a red `check-plan` sends you back to `phases/4-plan.md`.

**Strict Claude Code run:** before `stage build`, check that every ticket's `routing.agentFile`, every `roleAgents` profile and the `repairAgent` profile exist under `.claude/agents/`, and that `.claude/settings.json` carries both hooks. Missing (a plan from before this rule, or deleted files) → run the registration in `phases/4-plan.md` («Strict Claude Code run») and stop with its new-chat message: this session cannot see agents it creates. If an Agent call still answers «Agent type not found», never fall back to `general-purpose`, another profile or `--sequential-host`: `ap.py ticket NN reset`, `ap.py ask stop`, and the same new-chat message.

**Concurrency gate:** if `state.js` and `serve.pid` show a recently
updated run still served by another live window, do not claim it has
crashed and do not start a second writer. Follow
`phases/0-preflight.md`, say which run is active and request
an explicit choice of the continuing window.

**Codex GUI strict-routing blocker:** if the run has not started any task and its only blocker is an unverified named subagent, inspect [sequential-host.md](../../../docs/shopfloor/sequential-host.md) and use `py -3 .shopfloor/ap.py execution sequential-host --no-serve` as an explicit, fail-closed opt-in. This preserves the existing run; never re-run `init`, edit `state.js` manually, or bypass Git/host-test requirements. The sequential acceptance verifier is currently Python-`unittest`-only; Rust/Node code remains blocked pending independently supported test evidence and a reviewed clean baseline.

**Other cases:** an existing repository *without* `.shopfloor/state.js`
is a **new Shopfloor run on existing code**, not a resume. A project
with a *completed* `finishedAt` starts a new feature run or, when
explicitly extending that same completed run, follows the documented
`reopen` path. None justifies overwriting existing application code.
