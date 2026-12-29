# What's new in Shopfloor (formerly Autopilot)

The skill version comes from `metadata.version` in `skills/shopfloor/SKILL.md`. The current stable release is `2.8.0` (cheaper and more informative landing: failed-test names, targeted checks, `ap.py doc-check`; builds on 2.7.0 switchable dashboard views and project logo, 2.6.0 read-only audit mode, 2.5.0 plan on a strong model and build in a fresh cheaper session, and 2.4.x Claude Code support; Codex behavior unchanged from the scoped Codex release `2.3.0`); historical development evidence below may still refer to `2.3.0-dev`. When running from a Git checkout linked by Windows Junction, update the working branch using `git pull --ff-only` only after checking for local edits. The `npx` update command below applies only to installer-managed **released** versions, not this developer-linked checkout:

```bash
npx skills update shopfloor -g
```

## Unreleased

- **IDE, DeepSeek Harness (DSH) executor (R03 of the IDE brief):** a ticket routed to `deepseek` (`ap.py ticket NN route --provider deepseek --model … --effort … --reason …`) now goes to `dsh` (`ide/executors/dsh.py`) instead of stopping the IDE; planning, review and acceptance stay on Claude. The command is the one from the probe: `dsh headless --json --permission-mode workspace-write --approval-policy never -`, the task through stdin, no `--add-dir`, no model or effort (DSH takes the model from its own settings; the route is shown as a hint). Before the first DSH launch the screen says that the code goes to DeepSeek, that DSH asks no permissions and works in its own sandbox, where the key comes from, and asks yes/no. The key `DEEPSEEK_API_KEY` is read from the environment, then from the project's `.env`; its value is never shown or written, and only DSH gets it. Launches and time share the permit with Claude; tokens are checked only between launches; tokens are the sum of `step_end` usage, or «нет данных» when DSH did not report them. DeepSeek dollars are not counted (`priced`): a DSH launch neither holds nor spends the dollar limit. After the launch the same checks as for Claude run (git, hooks, `.claude/`, `.shopfloor/`, the zone). Two small fixes: the build consent is asked again when a new dependency file appears in the project, and the feed says when the IDE waits for a background command. Not guessed: DeepSeek model names (there is no way to learn them without a paid run). Not done: the live DSH ticket — the user runs it; unchecked until then are the reply text format in the events, `--version`, and the sandbox on Windows. See `docs/ide/engine.md`, ADR 0054.
- **IDE, acceptance fixes:** a command may run up to the launch time limit (`BASH_MAX_TIMEOUT_MS`; 10 minutes without an explicit `timeout`). A turn that ends with a live background command waits for it for up to 10 minutes, so a server that never ends does not hang the run. After «Продолжить», the turn Claude Code spends on the notice about an old background task is no longer taken for the end of the session (this closed the input and every command failed with «Stream closed»). The same window does not ask for the build consent again while the plan, the check commands, the project allow rules and the login are unchanged, and does not ask about continuing right after «использовать остаток». A route of another provider stops the IDE with «такого исполнителя ещё нет» instead of silently running Claude; `ticket NN retry --escalate` refuses it too. No more `undefined` in the hidden dollar limit field.
- **External executor route (ADR 0053):** `route_ticket` accepts `deepseek` from the registry of external providers in an ordinary run and writes its model, effort and reason to the ticket without an agent profile or signature; `status` gives the `provider` in `route` (Claude routes now show `anthropic`, nothing else changes). A strict run, a ticket that is not pending and extra options (`capabilities`, `policy`, `scores`) are refused; Opus, Fable and Astra names are refused under any provider. See `docs/shopfloor/core-api.md`.
- **IDE, decision for R08 and R11 in `docs/ide-brief.md`:** the user's decision of 2026-12-27 is recorded, no code yet. Codex in the IDE only by manual choice (only the Luna model with a small limit is available); mechanical tickets DeepSeek Flash with Haiku as fallback, ordinary ones DeepSeek Pro with Sonnet as fallback; the second reading of changes is done by DeepSeek. The old lines stay, marked as replaced.
- **IDE, `git check-ignore`:** it only reads, so it passes like the other reading git commands, with the same path checks. For other git commands the card now says the command «может менять индекс, историю или уходить в сеть».
- **IDE, subscription windows:** every window in `rate_limit_info.unifiedWindows` is its own limit row and is checked against the reserve on its own, so a nearly full weekly window asks before a launch while the five-hour one is calm. A share above 1 means nothing is left (it was read as percent). A `rejected` single window raises the reserve card, not «limit reached»; only the top `status` decides that. Names of unknown event fields go to the journal, without values. The window no longer shows «Остановились: остановлено: …» (or «… стоп: …»).
- **IDE, window after the live run:** one «Ответить на все» button for several planner questions; new limits are one form; the tab has its own icon; ticket rows are coloured by state; the divider between the plan and the feed and the feed height can be dragged or moved with arrow keys and are remembered; «Выделить всё» and «Копировать всё» for the feed. Planner and review calls of `model_router.py` are refused with a hint instead of asking the user.
- **IDE, limits by login (ADR 0038):** with a Claude subscription there is no dollar limit and no `--max-budget-usd`; dollars are shown as an estimate by API prices. With an API key, or when the login is unknown, the dollar limit stays mandatory. `rate_limit_event` is read and shown; a subscription reserve (10% by default), a reached limit and extra charges ask before a paid launch, and a launch refused by the limit resumes the same session and is not counted.
- **IDE, spend forecast:** next to the plan table, tokens, minutes and estimated dollars for the remaining tickets, from the journals of earlier IDE builds on this computer by ticket class and model; planning, review and acceptance on their own row; «мало данных» under three tickets, «нет данных» with none.
- **IDE, fixes after the live run of wave 1b:** the consent card before a build offers «Авто» (default: the project's own code runs without a question, and the card says it can do more than the command shows) or «Спрашивать», and covers installing dependencies and running the acceptance copy, named with their files; Python packages go into an environment inside the copy, and the same Python installs and runs. In «Авто», a full path written in `python -c` code is judged by its place: inside the project or the session's scratch folder it runs, outside or on the network it asks. The consent card shows only the question in bold, the explanations as points, and «Авто» as the main button. A compound command is judged part by part (acceptance too: every part must be in its own list); one with `ap.py` goes back to the agent. Acceptance may run a file of its copy with simple arguments, and the «Принять сдачу?» card says when the main scenario was not run and how to check it by hand. New `__pycache__` files left by a review, acceptance or planner turn are deleted and named. A question dropped by Ctrl+C is not a refusal: the agent is told to ask again. With less than $1 left in a permit a new one is offered first, and the money held by a cut-off launch is shown. The server no longer flakes on a negative or non-numeric `Content-Length`. A stop right after the program read its task no longer skips the interrupt, which held the whole launch limit instead of the real cost.
- **Tests:** `test_the_token_is_printed_only_on_request` no longer fails on Linux when the fake `claude` is slow to exit: the Ctrl+C stand-in replaces `sleep` for `serve.py` only, not for the whole program.
- **IDE on Linux and macOS:** writing the dashboard no longer stops the planner with «.shopfloor, изменён: index.html» (`index.html` there is a link to `dashboard.html`, so only its target is compared). A plan made in the window is not offered for approval without a non-empty brief in the run folder; before, this showed up only before the acceptance, after a paid build.
- **IDE, window fixes after wave 1b:** a plan changed after a remark is not offered for approval until the requirement coverage and the spec mark are redone (before, the approval went through and the finish failed). Answers typed during the build count as the user's words. The secret check before a commit no longer holds back constant names, word lists, `.env.example` placeholders and lock-file hashes; what a card hides is unchanged. File names in the list of the first commit are numbered when joining them would hide a name.
- **IDE, wave 1b — the whole build in a window:** `python ide/serve.py --project PATH` opens a local page that leads a project from the task to the report without the chat: first check, questions as cards, approval of the spec and plan, tickets with a model per ticket, review, blind acceptance and finish. New modules in `ide/`: `serve.py` and `web.py` (window and local server with a one-time token), `page/`, `plan.py` (planner session), `review.py` (review, acceptance, finish), `manifest_guard.py` (an agent cannot drop or rewrite a requirement), `firstrun.py`, `views.py` (plan table; files, changes, tests and commit of a ticket read from git; report by requirement with placeholders, empty variables and how to run) and `words.py`: dropping a requirement, returning a failed ticket and finishing with caveats take only words typed by the user in an empty window. A project file opens in the editor and is never run. `tools/measure-ide.py` measures event delay and server memory. Checked with fake programs and recorded sessions; the full way on a live Claude Code is still to be tried by the user. Protocol and numbers: `docs/ide/protocol.md`, steps: `docs/ide/engine.md` (ADR 0040–0046).
- **IDE, wave 1b — blind acceptance repair:** tickets, «Что сделано» and opening a file stay on the page after the finish. «Подтвердить своими словами» puts the typed words into «Основание» of the manifest row in place of the reason the agent attributed to the user, and into the brief; the approval and the finish survive it. Dropping a requirement from the window no longer stops with «Правка не твоя»: the card of the new plan appears. A plan made in the window takes a remark on every later approval. The feed says in plain words what happened instead of `ap.py` commands, raw JSON of tool calls and step names, and the texts Python shows in the window live in `ide/strings_ru.py`.
- **IDE, wave 1b — branch review repair:** no session may call an `ap.py` command that runs a line from the run files (`stage review`, `finish`, `ticket NN land`, `chore`, `worktree`), so a rewritten check command is never executed without the user. The brief is part of the plan approval and the review cannot change it; words typed to drop a requirement are added to it by the IDE. Blind acceptance does not see the review's own edits of `docs/` and the memo. Notes of a clean point review are committed, so the next ticket starts. Limits typed at the button work with an open review and have a ceiling. No IDE commit takes a file with a secret; the first commit is exactly the list shown. The window names buttons instead of `run.py` keys, and the keyboard focus stays on the model list after a change.
- **IDE, wave 1a — the build runs from a plan made in the chat:** `python ide/run.py --project PATH` takes the tickets of a verified plan one by one, runs Claude Code as the executor under a permit the user grants in the console (launches, minutes, tokens, estimated dollars, expiry), asks consent for the check commands and lands each ticket through the core; review, acceptance and finish stay in the chat (`run.py --return NN` brings a failed ticket back with the user's words, `run.py --restore NN` the edits set aside). Around the model and the check the git settings, hooks, `HEAD`, `.claude/`, `.shopfloor/` and the IDE folder are compared; the executor may not commit, read keys (a project search included) or write run files. The core changes act in the skill too: the checks of `land`, `redproof`, `baseline`, `chore` and the full check run without provider keys and `SHOPFLOOR_HOME` (the line «Переменные проверки» of `interfaces.md` returns named ones), their processes end with them, changed git settings or hooks refuse the landing, the commit is compared with what was checked, and `run_land.py` gives other programs `land_ticket` with their own condition, `finish_landed` and `note_built`. Steps, limits and boundaries: `docs/ide/engine.md` (ADR 0038, 0039).
- **IDE, wave 0:** `ide/probe.py` checks on a throwaway repository what the future IDE assumes about Claude Code, Codex and DeepSeek Harness, and writes the results to `docs/ide/probe.md`. Without its execute flag it only prints the plan of paid runs and measures `run_core.status`; no model is called. The skill does not depend on `ide/`.
- **Blind acceptance (G4) counts only what the checker confirmed:** a requirement the checker could not check by launching the project («не подтверждено») is now a mismatch; the orchestrator's own test run no longer turns it into `matched`. A fresh checker tries once more in round 2 with launch instructions; if that fails too, the build lands with a caveat and the report says what blocked the launch. The limit of two rounds and the code are unchanged.
- **Ordinary Claude Code run no longer stops before a subagent:** when `model_router.py` answers `blocked` only because of `No verified host capabilities`, the orchestrator launches the agent with the model and effort from that answer. Any other reason still stops; strict runs, Codex, the Fable/Astra ban and the user's approval for Opus are unchanged. The router code is the same; the skill texts contradicted each other, and one test build stopped before its branch review.
- **Failed tickets:** a `failed` ticket comes back only by `ticket NN reset --by-user "<quote>"`; `start`, `retry`, `repair`, `review`, `done` and `land` now refuse it. Before, `retry` and `done` revived it without the user's words.
- **`state.lock` during long checks:** `land`, `redproof`, `baseline`, the full check of `stage review` and `finish`, and `worktree NN verify` release the lock while tests run (`unlocked` in `ap.py`), so other commands and dashboard buttons keep working. After the check the state is read again and the conditions are checked again; `land` refuses when the ticket's files changed meanwhile.
- **Test counts:** `land` understands jest, vitest, mocha, `node --test` and `go test -v`; `expected failures=N` of unittest is no longer counted as failures.
- **Dashboard address:** the agent opens the pane with the address from `ap.py url` (without the token the page was empty); the chat names the command, not the address.
- **Core split from the commands:** the rules of manifest, tickets, stages and plan moved from `ap.py` to `run_core.py` (no printing, no exit, no global paths); commands and their output are the same. New `ap.py status` prints the state of a run as one JSON for an editor or IDE. `run_core.answer` closes a wait of the user from another program; the dashboard buttons use the same function. `run_moves.py` moves stages and tickets for `ap.py` and for other programs by the same rules; `run_life.py` starts, finishes and reopens a run the same way, `run_land.py` lands a ticket, and `publish_plan` and `verify_plan` publish and check the plan. `route_ticket`, `move_tree` (worktrees of isolated tickets) and `check_run` (the full check due before review and finish) complete one build through the core; `status` shows the `route` and `worktree` of a ticket (`docs/autopilot/core-api.md`, ADR 0036).
- **Options of `ap.py`:** a value may start with `--` (`--note "--force did not help"` used to lose the note), a flag no longer swallows the next word (`ticket --no-serve 03 start`), and an unknown option is refused with exit code 1 instead of being ignored.
- **`report-run`:** stages have an end and a duration (a stage closed by the next one had neither); the table of models takes the model from the ticket's route when no spend was recorded.
- **`ap.py remove concerns "<text or part>"`:** takes a fixed or dropped note off the list, so it is not shown as open on the dashboard or offered as a lesson.
- **«План: N из M»** no longer counts fix tickets `F<n>`: they appear after the review and have their own re-review.
- **`land`** says «коммитов после плана: N» instead of «цель ушла на N коммит.».
- **Dashboard, no repeats:** the requirements and the tickets sections open with one board; the path of requirements, the full wording and the build timeline are folded below it.
- **Dashboard theme:** Aurora follows the system light or dark theme until a theme button is pressed; before it always opened dark.
- **Removed research harnesses:** `bounded_api_pilot.py`, `offline_supervisor.py`, `offline_fixture_worker.py`, `process_gate.py` and `host_loop.py` with their tests and pages; nothing in the product used them. Copies of `host_loop.py` and `process_gate.py` already in a project's `.autopilot/` are harmless and may be deleted.
- **CI:** the dashboard check expects the new title `shopfloor`; a connection closed by the browser no longer prints a traceback to `serve.log` (it also made `test_control_characters_in_a_request_cannot_forge_a_log_line` flaky).

- **Folders and names are now `shopfloor` too (ADR 0037):** `.autopilot/` → `.shopfloor/`, `~/.autopilot/` → `~/.shopfloor/`, `AUTOPILOT_*` → `SHOPFLOOR_*`, agent profiles `autopilot-*` → `shopfloor-*`, commit trailers `Shopfloor-Run`/`Shopfloor-Ticket`, commit title «Shopfloor: сборка сдана», `docs/autopilot/` → `docs/shopfloor/`. This replaces the promise of the next entry that internal names stay. **An existing project moves with one command:** finish its build, update the skill, then `python3 "<skill folder>/tools/ap.py" migrate --project .`. It moves the folder with the archive, fixes names in the project memory, `.gitignore`, hooks and profiles, copies the signing key (the old one stays) and prints the commit command; an unfinished build, both folders at once or leftover worktrees are refused with nothing changed. A project that is not moved keeps working under the old names. Old commit trailers and profile names are still read, the strict guard closes both folder names, «продолжи автопилот» works next to «продолжи сборку». Rename your own `AUTOPILOT_*` variables by hand.
- **Renamed to Shopfloor:** the skill is now `shopfloor` (command `/shopfloor`, folder `skills/shopfloor`, repository `mrAibo/Shopfloor`, dashboard title and logo). Internal names stay so started and finished runs keep working: `.autopilot/`, `~/.autopilot/gate.key`, `AUTOPILOT_*` variables, `autopilot-*` agent profiles, the `Autopilot-Run`/`Autopilot-Ticket` commit trailers and the «Autopilot: сборка сдана» commit title. An installed copy updates with `npx skills add mrAibo/Shopfloor --skill shopfloor -g`; a run started before the rename keeps its old `skillDir` — start the next build with `/shopfloor`.
- **graphify, optional code map:** `init` checks for [graphify](https://github.com/Graphify-Labs/graphify) and prints one `·` line: not installed — it may be installed to save tokens (`uv tool install graphifyy`, then `graphify extract . --code-only`, local, no keys), and everything works as before without it; installed without a graph — the build command; graph in place — nothing (`graphify_note` in `ap.py`). With graphify on `PATH`, `init` adds `graphify-out/` to `.gitignore`. `prompts/executor.md`: with `graphify-out/graph.json` present, orient with `graphify explain NAME` / `graphify path A B` before reading files, and confirm callers with grep before changing a function (the graph misses calls through a variable or `obj.f()`); never build or refresh the graph. Checked on this repo with graphify 0.9.97: the code-only build takes about 19 s; `def`/`callers`/`outline` from its README are not in that version; `.autopilot/` is excluded from the build command because its tool copies doubled every module. Measured on 82 executors: about a third of their spend goes before the first edit (median 12 Read/Grep/Glob calls). Tests: `tests/test_graphify_hint.py`.

- **Strict guard, Write/Edit by a subagent:** in a strict run a subagent could edit run files through Write/Edit that its Bash may not touch — for example set a `manifest.md` row to `dropped`, which opened G1 (the plan contract ignores statuses by design). `write_decision` now gives a subagent the same fence as its Bash (`_is_protected_word`: anything under `.autopilot/`, `~/.autopilot/`, `.claude/agents/`); the main session keeps the old short list and still edits `manifest.md`. Regression test in `tests/test_claude_agent_guard.py`.

- **Subagent shell hints:** profiles of roles with Bash (executor, reviewer, acceptance; permanent and per-run, Claude and Codex) now say to run Python as `python -X utf8`, to put quoted or multi-line Python in a heredoc or a script file instead of `python -c`, and not to wait with `sleep` or call Monitor. Measured on 315 subagent journals: these were the most frequent repeated tool errors (cp1252 output, quoting and Windows-path escapes, unavailable tools); `agent_profiles.SHELL_HINTS`. Looping on one error was rare (6 agents, about 1% of spend), so no loop detector was added.

## 2.8.0 — Quality and spend of landing (2026-11-21)

Quality and spend of landing (ADR 0035).

- **`land`, failed tests:** a red `land NN` prints the failed test names (`FAIL:`/`ERROR:` lines of unittest, up to 20, `failed_tests` in `ap.py`) and the last 15 lines of the output; exit code 2 and no commit as before.
- **`Целевая проверка`:** a ticket file may carry the line ``Целевая проверка: `<command>` ``; `ticket NN land` runs it instead of the full check and records the id in `state["targetedLands"]`. No such line: the full check as before.
- **Full check once:** `stage review` runs the full check (the `Полная проверка` line of `interfaces.md`) when `targetedLands` is not empty, a red one refuses the transition with the failed names; `finish` does the same for lands after the review. Without that line nothing runs and a warning is printed.
- **Acceptance:** the acceptance report lists what is already known, so the checker does not raise it again (`phases/8-final.md`, `prompts/`); the scout gets narrow questions (`phases/3-spec.md`).
- **`ap.py doc-check`:** compares the `ap.py <command>` and `--flag` names in backticks of this section and of the ADR files changed by the run with `ap.py`; exit 1 on a mismatch. `finish` adds the line `! doc-check: N расхождений` to its notes and does not block. Module `skills/shopfloor/tools/doc_check.py`.
- **Browser check:** `tools/check-dashboard-browser.py --plan` checks the line «план: N из M» in all six designs at 1440 and 400 px (skipped without Chrome).
- **Flaky test search:** five full `tools/run-tests.py` runs were planned; no flaky test is recorded in the run notes, so none was fixed.

Orchestrator tokens (ADR 0034).

- **`ap.py handoff [--tokens N]`:** read-only step after the plan commit (`phases/4-plan.md`): exit 3 when the main chat is over `AUTOPILOT_CONTEXT_HINT` and a resume loses nothing (stop, one line, continue in a new chat); 0 go on; 1 the resume would lose data (no `baseCommit`, uncommitted `.autopilot/`). Strict runs and T0 are unchanged. Tests: `tests/test_handoff.py`.
- **Phase digests:** `skills/shopfloor/phases/short/` holds one-page digests of nine heavy phases; `SKILL.md` reads them by default (strict-run files such as `5-strict.md` are not digested). Full text 90,647 characters → 35,423 (−61 %; bytes 100,759 → 37,964; about 22.7k → 8.9k tokens by the chars/4 estimate). The gain is context size, not a per-phase re-read: the `8-final` digest still sends you to the full file for the verbatim prompts. In `full` mode the stop at the threshold is a hard stop. `tests/test_text_split.py` checks size, the pointer to the full text, prohibition markers and that digest commands exist.

Tails of the last build and R28 (ADR 0030-0033).

- **Buttons:** the button label reads `<name> · Точно?` before the second press; `ask accept` works only in `manual`, after the report.
- **Server:** `/.ap-ping?n=<nonce>` answers hmac over token, port and nonce (no nonce: 403); an old or mismatching server is restarted; `serve.log` stays clean (ADR 0001, 0013).
- **`::name`:** `plan-fact record` matches `path::name` as a whole word.
- **`redproof`:** a line `ImportError:` in the output is a refusal, not a red proof.
- **Git version:** `doctor` prints a `git: version X.Y` line (test key `--git-text`).
- **`chore`:** the generator's dirty-file refusal and commit go through `commit_paths`.
- **Lessons:** the path check also refuses `~/`, `C:/`, UNC `\\server\`, `/var/folders/`; web routes such as `/root/…` and `/private/…` are not paths and are not refused; `add`, `drop` and `profile refresh` run under `state.lock` (test: two parallel `add` keep both lines).
- **Spend:** the fallback search for the session log by prefix takes only a folder whose name is a prefix of this project's path, and only if it is the single one; a repeated `spend-orchestrator` or `spend-subagents` with the same numbers writes no row, new numbers write one.
- **Test `silence`:** `test_silence_without_any_transcript_is_not_all_alive` points `CLAUDE_CONFIG_DIR` at an empty folder and no longer reads the real `~/.claude`.
- **Dead CSS:** `.nowh`, `.ov3`, `.tl2` and `html[data-narrow]` are removed from the dashboard template.
- **`shots.py`:** `skills/shopfloor/tools/shots.py` takes dashboard screenshots with headless Chrome/Edge (exit 2 without a browser), behind `AUTOPILOT_BLIND_SHOTS=1` in `phases/8-final.md` (ADR 0030); ADR 0031-0033 record R28b-d.

Review bugs and dashboard buttons (R01-R03, R33-R35; ADR 0015).

- **R01, `schedule` and the parent's zone in review:** in a run that is not isolated, a pending ticket whose dependency is in `review` is no longer blocked as `overlapping-zone` by that parent's zone (its code is committed, the dependent builds on it); zones of other tickets in progress still block, `in-progress`, `repair`, `failed` and `pending` dependencies still block, and in an isolated run the dependency must be `done`.
- **R02, `commit_paths` and a directory:** with a directory in `paths`, the old path of a staged rename is taken only at 100% similarity (`R100`), so a foreign staged deletion that merely resembles a new file of the directory stays in the index; a literal path works as before. Tests: `dir` does not capture `dir2/...`, and a similar but not identical deletion stays out.
- **R03, `gate_sign` and the claim:** after a successful `ensure_key` over a whole key, an abandoned `gate.key.claim` is removed once more, and if it cannot be, one line on stderr names it and says to delete it. Test: `busy_claim` over a whole key.
- **R33, `POST /.ap-act`:** one route in `make_server` for the dashboard buttons (token, Host, `Origin` and `application/json` required, `Sec-Fetch-Site` not `cross-site`, body up to 8 KB; 400/403/405/409/413/503 as in ADR 0015). It closes the wait with the same `close_wait`, `save` and `write_snapshot` as `ap.py answered`, under `state.lock`, with `source=dashboard` in the journal; the answer (secrets redacted, up to 2000 characters) goes to `.autopilot/serve.answer.json`, never to `state.js`, and `ask` and `answered` delete it. `ALLOWED_ACTIONS` lists the only actions; the test fails when one appears without a record. New `ap.py await [--timeout N]` (not under `state.lock`): code 0 with a JSON line, 3 no answer in time, 4 nothing awaited. `locked_state` no longer fails with `PermissionError` under contention on Windows: the second holder waits until the timeout.
- **R34, the buttons:** the page shows a button only for `briefing` (with a field), `spec`, `plan` and the new wait kind `accept` ("accept the delivery": asked only in `manual`, after the report, before `finish`); `action` and `stop` have none. Commands with the user's words (`ticket NN reset --by-user`, `finish --by-user`, `opus approve --by-user`, marking `dropped`) are only shown with a "copy" button; a button never signs a gate, raises a model or skips the blind acceptance. `phases/0-instruments.md`, `2-briefing.md`, `3-spec.md`, `4-plan.md` and `8-final.md` know `await` and `accept`.
- **R35, six designs:** the block of buttons is drawn by one code for all six designs, which change only its look; without a token (or on `file://`) there are no buttons, only the line "open the address from `ap.py url`".

Three more bugs from PROGRESS.md (ADR 0029).

- **Dependent start during review:** `ap.py ticket MM start` accepts dependencies in `done` or `review` (the code is committed, the review runs beside the build); `ticket MM done` still waits until they are `done`, and `pending`, `in-progress`, `repair` or `failed` dependencies are refused as before. `phases/5-subagents.md` and `phases/6-review.md` say so.
- **`commit_paths` and renames:** after `git mv old new` the commit of `new` takes the old path from the index too, so no `D old` is left staged (`land`, `chore`); the "nothing to commit" check no longer prints a rename header.
- **`gate_sign` race:** an old empty `gate.key` is claimed by a hard link, so a racer with a stale "the file is empty" no longer moves a whole key aside (two different keys, or `PermissionError` read as an unreadable key, in about 5% of parallel inits under load); the DPAPI call runs under a lock because its ctypes prototypes were shared by all threads. The claim file `gate.key.claim` is removed with a retry (on Windows a reader holding it gave a raw `PermissionError` and left the claim behind); if it stays busy, `ensure_key` fails with an `OSError` that names the file, and an abandoned claim is named in the "file stayed empty or busy" error with the way out (delete it).

Three weak spots left by ADR 0029 (ADR 0029, addendum).

- **`schedule` and review:** `ap.py schedule` offers a pending ticket whose dependency is in `review`, as `ticket MM start` does; `in-progress`, `repair`, `failed`, `pending` and an unknown id still block, and in an isolated run the dependency must be `done`.
- **`commit_paths` and directories:** the old path of a staged rename is carried into the commit when `paths` holds a directory (`dir/` or `dir`) covering the new path, including a rename from a directory outside `paths`; a foreign staged rename still stays out.
- **`gate_sign` and a stuck claim:** when `gate.key.claim` stays busy but `gate.key` has meanwhile become whole, `ensure_key` returns the key unchanged instead of failing with `OSError`; over an empty key the error is the same and names the claim.

Closed bugs from the last build's PROGRESS.md (ADR 0027).

- **`plan-fact record`:** verdicts for some items no longer erase the others (new verdicts overlay `planFact.items` by id); "done" needs `path:line` or `path::name` with an existing path; an unknown id is a refusal that changes nothing; repeated records replace the "план: …" concerns instead of piling them up.
- **Pre-landing check:** neighbors and foreign commits are counted by the files the ticket lands and by whole path segments; commits whose subject starts with the ticket id (`T01:`, `F1:`) are not foreign; a project in a repo subfolder is checked (`unsupported` only when git does not answer).
- **`blocker confirm`:** one second-pass verdict per blocker, stored as `secondPass` (`verdict`, `quote`, `at`) and in the journal event; `ticket NN redproof` refuses exit 126/127, syntax errors, "command not found" and zero tests.
- **CI:** the workflow runs `python tools/run-tests.py` in the same OS and Python matrix.

Speed and lessons (R26, R27).

- **One message back:** `ap.py ticket NN bundle` prints the failed check's tail (`lastCheck`, saved by `land` on a red check), open blockers and the ticket's concerns; checks and review run together (`phases/5-parallel.md`); executors run only their own tests.
- **Silence, not age:** `ap.py silence [--limit] [--transcript]` lists agents without output for `AUTOPILOT_SILENCE_SECONDS` (600), exit code 3; `ap.py stage` warns about a stage over 60 minutes. Nothing is stopped by the tool.
- **Worktree dependencies:** `worktree NN prepare` copies `node_modules` when lock files match (Linux/macOS); on Windows the old path stays (`docs/autopilot/worktrees.md`). The before/after cost is recorded as not measured.
- **Lessons and profile:** `ap.py lessons candidates|add|show|drop|check`, `ap.py profile refresh` (also on `finish`), `phases/9-lessons.md`; up to 5 lessons, 2 KB read by executors; no secrets or absolute paths; files stay in `.autopilot/`.

Pre-landing check and kinds of work (R24, R25, G01).

- **Before landing:** `ap.py ticket NN land` and `worktrees.py land` count how far the target moved, files of the zone changed by foreign commits after `startHead`, and in-progress tickets with overlapping zones; a conflict is a refusal with a command. `--include` lands foreign new files; bypass signals (`skip`, removed asserts) are printed, not refused. Nothing is merged or changed by the check; a project in a repo subfolder gets a warning.
- **Kinds:** `kind` = `quick | bug | task | refactor` (`init --kind`, `set kind=`, texts `phases/kind-*.md`, `docs/adr/0020-work-kinds.md`): `bug` needs a red reproduction (`ticket NN redproof`), `refactor` a green `baseline` and no edits to old tests, `quick` one ticket. Router classes and Opus do not depend on it.

Review accuracy (R22, R23, G02).

- **Plan vs fact:** `ap.py plan-fact list|record|show` takes the criteria from ticket files, stores `planFact` and shows «план: N из M» in the report and on the dashboard; partial and undone items go to `concerns`. The blind checker never sees the plan.
- **Review:** a six-point risk checklist (`prompts/review-checklist.md`, `ap.py check-review-report`), a second pass on every blocker (`prompts/confirm.md`, `ap.py blocker confirm`; unconfirmed becomes `downgraded` + a concern), `ap.py check-bypass` for added skips and removed asserts.
- **Fix:** `agent-for reviewer|repair` now works in an ordinary run (`autopilot-reviewer` / `autopilot-executor`); Opus still only on the user's signed approval, never Fable.

Six dashboard designs on one page.

- **One page:** the nine layouts and tabs are gone; the dashboard is a single column with collapsible sections, on live `window.STATE` data.
- **Six designs:** Aurora (default), Report, Pulse, Terminal, Blueprint, Bento, from the `DESIGNS` registry; picked in a searchable header combobox and kept in `localStorage['autopilot-design']`. The light/dark buttons work only for Aurora.
- **Slots:** ticker, ASCII bars, dimension lines, "Done" stamp and ring are drawn from the state and are empty without data; print styles, `prefers-reduced-motion`, 450 KB ceiling.
- Docs: `dashboard-views.md` (registry, "add a seventh design", deviations from the mockups); the mockups README says the production template is the only place with live data.

Upstream port 2.2.2/2.2.3 and Opus on the user's yes.

- **Limits and gates:** `ap.py` holds the repair/retry limits (a third is refused; the user lifts it with `ticket NN reset --by-user "<quote>"`); G1 is recomputed from the manifest; `done` needs a commit; blind acceptance is at most two rounds (`blindRounds`, then the report).
- **Landing with caveats:** `finish --result … --by-user "<quote>"` lands with `landedWith`; the dashboard header reads «Сдано с оговорками» / "Landed with caveats" and lists the problems.
- **`ap.py git-check`:** `phases/0-preflight.md` runs the copy from the skill's `tools/` before `init`, from the project root; the command checks the Git of the current directory, and a refused write stops the run at once.
- **Phases:** no ticket only verifies (`4-plan.md`); an environment failure is `fail` with a question, not a repair (`5-repair.md`); "one round of fixes, then the report" (`8-final.md`); `SKILL.md` re-reads `5-repair.md` after a compaction.
- **Opus on the user's confirmation:** `ap.py opus propose|approve|status`, signed `opusApproval`, Opus profiles for repair and the branch reviewer (diff over 3000 lines), a question in Phase 4 and, when `opusAgents` exists, for `repairs >= 2`; `opus approve --roles …` without `opusAgents` prints a `!` warning; the dashboard shows an «Opus enabled» line and the report names the tickets and the actual cost from `measure-run.py`. Fable stays closed. **The saving from Opus subagents is not measured**; Opus costs more than a Sonnet ticket.
- **Known limitations:** `opus propose` prints candidate tickets only, not roles. (The earlier note that Opus repair does not work is obsolete: see below.)
- Docs: `model-routing.md`, `claude-code.md`, `dashboard-views.md`. READMEs unchanged (they do not say Opus is closed).

Opus and gates without the user's hands (R01–R08).

- **Opus repair works:** `ap.py ticket F<n> route` assigns the Opus repair profile (`opusAgents.repair`) to the branch fix ticket when the user approved the `repair` role and the signature holds; otherwise the usual `repairAgent`. `phases/5-repair.md` no longer calls it unfinished.
- **`ap.py agent-for reviewer|repair [--diff-lines N]`:** prints the agent to call; the Opus reviewer only for an approved `reviewer` role and a branch diff over 3000 lines. `phases/6-review.md` and `phases/5-host-claude.md` call it instead of choosing by hand.
- **Signatures bound to the run:** `opusApproval.sig` signs `{tickets, roles, run}`, new `opusApproval.agentsSig` signs `{opusAgents, run}` (`run = slug|startedAt`); `claude_agent_guard.py` checks both; `ap.py` verifies the approval in any run where the key exists, and `opus status` prints the signature verdict.
- **Tools update themselves:** `ap.py upgrade-tools` (also in `init` and at every `stage <id>` while no ticket is `in-progress`/`review`/`repair`) copies the differing `.py` files from `skillDir/tools/` into `.autopilot/`; the manual `cp` in `phases/0-instruments.md` stays as a fallback before the first `init`. `phases/0-resume.md` points to it.
- **Gates are not reset for nothing:** fix tickets `F<n>-*.md` are outside the plan contract, so `check-plan` after one keeps G1/G2/G4 and `blind`; changing an ordinary ticket or a requirement still resets them. Landing with caveats and the Opus approval remain the user's words (`--by-user`).
- Docs: `phases/0-instruments.md`, `0-resume.md`, `4-plan.md`, `5-host-claude.md`, `5-repair.md`, `6-review.md`, `8-final.md`, `SKILL.md`, `model-routing.md`, `claude-code.md`. **The saving from Opus subagents is still not measured**; the actual cost is in the report via `measure-run.py`.

Wave 1 process fixes.

- **R01 ticket fingerprint by normalized text:** `state_io.ticket_fingerprint` hashes the ticket as LF text without BOM and trailing spaces, so changing line endings no longer resets a `done` ticket; `tickets`, `plan-models` and `codex_dispatch.py` compare through `state_io.fingerprint_matches`.
- **R01a old fingerprints accepted:** a ticket published by older code (raw-byte hash, or CRLF/BOM variants) stays as it was and its fingerprint is silently rewritten to the new one.
- **R01b edited `done` ticket stops publication:** `ap.py tickets` dies with the command `ticket NN accept-edit --note "..."`; the command (done tickets only, `--note` required) accepts the current text.
- **R02 executors and git:** `prompts/executor.md` and the executor profile forbid `git stash`, `git reset`, `git checkout -- <others' paths>` and require `git commit --only <zone files>` after `git diff --cached --stat`.
- **R02a Bash hook:** `claude_agent_guard.py` rejects those git commands in subagent Bash calls of an unfinished strict run; `install_hook` adds a `Bash` matcher (idempotent).
- **R03 no machine paths in plans:** `phases/4-plan.md` says samples go through `<scratchpad>` and `<repo>`; **R03a** `ap.py tickets` refuses a ticket or `spec.md` with a user's absolute path (file and line).
- **R04 advisor rule:** `docs/autopilot/claude-code.md` and `model-routing.md` explain the advisor is a server-side tool whose `advisorModel` subagents inherit and `is_allowed_subagent_model` cannot see; **R04a** `phases/0-preflight.md` warns in strict runs and offers `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1`. R04b (advisor calls in `attestations.jsonl`) is recorded as an open question.
- **R05 resume after a usage limit:** `phases/0-resume.md` and `phases/5-repair.md`: inspect the zone, `SendMessage` the same agent, keep uncommitted zone edits; **R05a** tell the user the reset time (5-hour and weekly windows; Ultra has no 5-hour one).
- **R06 Claude Code version:** `ap.py claude-version [--text S]` (before `init`): below 2.1.295 refuses (exit 2), below 2.1.311 warns with known problems, unreadable version is one line, exit 0; **R06a** thresholds and `parse_claude_version` covered by tests.
- **R00i:** every change above has tests (`tests/test_wave1.py`).

Wave 2: run log and hook gaps.

- **R22 run log:** `.autopilot/run-log.jsonl` records phases, tickets, retries, test runs, resets and executor token usage by default (metadata only, write failures never stop a command); `ap.py report-run [--share]` prints the summary.
- **R22a hook gaps:** the `Bash` guard also rejects `git.exe`, `<path>/git`, `bash -c "git stash"`, `git restore .`, `git checkout .` and `git clean -fd`.
- **R22b Bash hook failure:** `docs/autopilot/claude-code.md` explains that `onFailure: block` on the `Bash` hook blocks all Bash commands of the project on a hook failure and how to lift it; behaviour unchanged.
- **R22d run log hardening:** without `run_log.py` every `ap.py` command prints one stderr line (`run_log.py не найден, журнал не пишется`; an import error names its type) and `report-run` says "журнал недоступен", not "журнал пуст"; a test checks that every `tools/*.py` is in `phases/0-instruments.md` or in the explicit `RUN_FROM_SKILL` list; `report-run` skips hand-broken lines and rows of wrong structure and prints "пропущено испорченных строк: N", takes the run of the last row that has a `run` (none: one line), and shows a "роль" column from the new `role` field of executor rows (`executor`/`reviewer`/`explorer`/`acceptance`/`agent`).
- **R22c `accept-edit` and worktree:** a done ticket whose worktree is not `released` no longer passes `ap.py tickets` after `accept-edit`; the refusal names `worktree NN land` and `worktree NN release`.

Closed the remaining known bugs (ADR 0028).

- **`plan-fact record`:** "done" now checks the evidence: `path:N` needs N within the file line count, `path::name` needs the name in the file; only the "план: …" concerns that earlier records wrote are replaced, manual ones stay.
- **Pre-landing check:** `ticket NN land` adds an `Autopilot-Ticket: NN` trailer and a commit with that trailer counts as the ticket's own even without the subject prefix; merge commits are read against their first parent, so a change that came in through a merge is seen as foreign.
- **`blocker confirm`:** a wrong `confirmed` on a still-open blocker can be corrected with `--verdict not-confirmed --quote "…" --by-user "<user words>"` (blocker becomes `downgraded`, old verdict kept in `secondPass.replaces`, event `corrected`); without `--by-user` it is refused with the command.
- **`ticket NN redproof`:** output with `ImportError`, `ModuleNotFoundError` or `cannot import name` is no longer a real red test (stub the function first, then fail on `AssertionError`).

## 2.7.0 — Dashboard views (2026-11-05)

The dashboard gets eight switchable views and the project logo; refreshing an old project's dashboard no longer fails on some `state.js` files.

- **Dashboard views:** overview, timeline, requirements, resources, summary, classic, compact and quality, chosen in the header and remembered in the browser (`autopilot-view`); registry and how to add one in `docs/autopilot/dashboard-views.md`.
- **Logo:** the project logo mark in the dashboard header.
- **Overview finished, two new views:** the overview now shows pending tickets with their waves and every block once (one stage track, one requirements summary, one ticket list); new views `compact` (narrow panel; first called `focus`, a saved `focus` still opens it) and `quality` (gates, blind acceptance, review notes, requirements, leftovers).
- **Fitted to the design handoff:** the mockup palette (light and dark) for every view except Classic; Overview with a progress ring, forecast, stage route with minutes and a Gantt chart; Compact in one column, chosen by default in a window up to 520 px; Requirements as a matrix of each phrase by seven stages with a "how many reached the stage" row; Summary with a verdict per requirement, the acceptance mismatch (text only, no buttons), review notes, "what to do next" and "needed from you"; Timeline with the detailed Gantt (Overview keeps a short one); Resources with ticket state, model chips and tokens per ticket. Blocks whose data `state.js` lacks (before/after findings, decisions) are not drawn; no new `state.js` fields, no fonts, no network requests.
- **Fixed after a blind acceptance:** Overview no longer lists the same tickets twice (the Gantt carries the wave in each row); Timeline gets a hero with forecast and route, up to five cards, a right column (needed from you, checks, feed) and your words at the bottom; Compact in a narrow panel drops the long "decided for you" list and tightens the header, title and chart (about 2555 px down to about 2125 px at 440 px wide on the demo state); Summary gets a hero with work-time, tests and tokens cards; the header says "updated N s ago" live; Resources lists waiting tickets that have no route (0 tokens, "not created"). No new `state.js` fields.
- **Ticket notes in the Gantt:** Overview, Timeline and Compact show under a ticket's row why a failed ticket failed, the review remark or the last repair finding, and "N repairs · M retries" where they are not zero; nothing is drawn without data, a long note is cut with "Show more", text is escaped. Classic is unchanged; no new `state.js` fields.
- **Overview as in the mockup:** Overview no longer ends with the "Models & resources" and "Isolation & recovery" blocks (they stay in Resources and Classic), and every ticket is named once, in the Gantt (the hero lead says "Writing T02" instead of repeating the title); the rail has no "Models" link in this view. Classic, Compact and the other views are unchanged; no new `state.js` fields.
- **Fix: Gantt bar labels are no longer cut:** on a short bar the label was clipped mid-word ("done · 27 m", "~27 mi"). One rule now serves the Gantt of Overview and Timeline and the mini Gantt of Compact: the dashboard measures the bar after every draw and on window resize and shows the longest variant that fits whole ("done · 27 min" → "27 min" → "27" → the icon); when none fits, "27 min" goes beside the bar, and the forecast tail drops its text (it stays in the tooltip). Classic and the other views are unchanged; no new `state.js` fields.
- **Fix: side rail:** the version under the logo comes from `skillVersion` instead of a hardcoded "2.3 / 2.3.0", and the highlighted rail link is the one of the current view (it was always the first, "Overview"); a view's rail shows only the anchors it has.
- **Fix: `dashboard_upgrade.py` with BOM:** it read `state.js` on its own and refused a file with a BOM or without the `window.STATE` prefix; it now parses through `state_io` like the other tools (regression tests added).

## 2.6.0 — Audit mode (2026-10-30)

New read-only audit of existing projects with a verified findings report and a bridge to a build; READMEs explain the two passes and are now identical in EN/RU/DE.

- **README: typical scenarios** — one table in EN/RU/DE: new project, feature in an existing project, audit, fixing audit findings, resuming after a break; pass 1 / pass 2 commands for each, Codex as one pass.
- **Docs: Git Bash headless `/autopilot`:** `MSYS_NO_PATHCONV=1` needed, otherwise the slash command is rewritten into a path (found in live audit probe T18).
- **Read-only audit mode:** `/autopilot audit[: focus]` (`phases/audit.md`, `prompts/audit.md`, `docs/autopilot/audit.md`) — cheap parallel explorers per lens, one strong verifier, a findings report in `.autopilot/audits/` with ids and checkboxes; nothing else is written, no run is created, and `/autopilot <report>` builds only the ticked items.
- **README.de.md rebuilt as a section-by-section translation of README.md** (same 17 sections, tables, examples and images; old DE-only text dropped), RU gained two missing phrases in the existing-project section, and a test now pins equal `##`/`###` heading counts in all three READMEs.
- **README: how to use it now:** a step-by-step "two passes — plan, then build" block in EN/RU/DE usage sections (was only mentioned under "Spending less").

## 2.5.0 — Plan strong, build cheap (2026-10-30)

Strict Claude Code runs now register every agent before the build and hand over to a fresh session, which can be a cheaper model; fix tickets from review run in that same session. Plus fixes ported from upstream 2.2.1, the dashboard shows the real skill version, and a new logo.

- **Strict Claude Code: fix tickets run in the same build session (T17):** a strict `plan-models --provider anthropic --apply` also registers one repair executor per run (`autopilot-executor-repair-<run>`, strong; `state.js` → `repairAgent`) and marks `plan` done; `ticket F1 route` assigns it instead of writing a mid-session profile, the guard admits it only for the one fix ticket `in-progress`/`repair`, `ticket start` refuses a second one, and the strict `done` gate counts only attestation lines appended since that ticket's `start`.
- **Strict Claude Code: agents and hooks before the build, then a required new chat (T16):** Claude Code only sees agents that exist at session start, so a strict `plan-models --provider anthropic --apply` now also writes the run's reviewer, acceptance and explorer profiles (`state.js` → `roleAgents`), Phase 4 installs both hooks and stops with a required "open a new chat and type `/autopilot`" step, the resume checks the profiles and never falls back on "Agent type not found", and `ticket NN route` drops a stale advisory `plannedRouting`.
- **Dashboard shows the installed skill version:** `ap.py init` records `skillVersion` (from `SKILL.md`) in state and the header badge renders it as text instead of the hardcoded "2.3 DEV"; no badge when absent.
- **`ap.py` fixes, ported from upstream 2.2.1** (nick-vels/skills@f50d1b1): `--help`/`-h`/`help` print the usage and never touch `state.js`; `coverage` and `blind` refuse to record without all their numbers (a missing counter is not zero, `blind` no longer wipes recorded mismatches); `Зависит от` refs match ticket ids as written (`E34` is no longer turned into `34`) and a reference to a missing ticket fails `check-plan`.
- **New logo:** own light/dark SVG logo (`assets/shopfloor-logo-*.svg`) in all three READMEs; stale "2.3 DEV" heading replaced.
- **Plan on a strong model, build in a fresh cheaper chat:** Phase 4 now ends with a one-line offer (an informational line only in semi, interview and full), `phases/0-resume.md` handles "plan approved, build not started" by going straight to Phase 5, and the READMEs and `model-routing.md` describe the three-step scenario.

## 2.4.1 — Token economy (2026-10-29)

Cheaper runs without new features: shorter always-read phase and prompt text, capped agent reports, cost measurement tools and a measured A/B of the main-session model and ticket routing.

- **Measured savings:** A/B of the same run — Sonnet main session ≈53 % cheaper than Opus; ticket routing ≈55 % cheaper on subagents (`docs/autopilot/measuring-cost.md`).
- **Cost measurement tools:** `tools/otel_sink.py` (local OTLP/HTTP-JSON receiver) and `tools/otel_summary.py` (tokens/cost per query_source × model × effort, main-vs-subagent share; the main session's `sdk` events no longer count as subagent); see `docs/autopilot/measuring-cost.md`.
- **Docs:** "Spending less" section in all three READMEs and `model-routing.md` (run the main session on Sonnet, `ap.py budget`, `measure-run.py`; T13 measured the main session at ~96 % of the estimated cost), German "How it works" parity, one-line phase-0 hint.
- **Token trim:** phases 3/4/5/8/9 and the executor/reviewer prompts are 10–12 % shorter with every rule, command, flag and gate kept; executor and point-review reports are capped at 15 lines / 1,200 characters (branch review 40 lines / 4,000), executor reports gain a `COMMIT` field.

## 2.4.0 — Claude Code support (2026-10-29)
Adds Claude Code as a supported host for strict routing on a subscription: fail-closed agent guard, reviewer/acceptance profiles, `critical` tier, attestation hooks with a strict done gate, and fork/worktree-isolation rules.
Status: **stable**; qualified live in the Claude desktop app (T13, T14 parallel isolated tickets) and in the terminal CLI in headless `claude -p` mode (T15). Known limits: shared-tree parallel tickets are not live-tested (use `--isolated-tickets`); `/subtask` and `/fork` are owner actions outside strict coverage; a custom `ANTHROPIC_BASE_URL`/`ANTHROPIC_MODEL` changes what runs and what attestation sees. Codex behavior is unchanged from 2.3.0; the 2.3.0 section below is the tagged Codex release.

- **T15 qualification (terminal CLI, headless):** a two-ticket strict run through `claude -p` (Claude Code 2.1.302, subscription OAuth) passed: background agents, project hooks fired, guard denied `general-purpose`, attestation per agent (haiku/low, sonnet/medium), both `ticket done` calls exit 0, G1-G4 ok. See `docs/autopilot/claude-qualification.md`.

- **G3 rejects unknown manifest statuses:** a typo such as `ticket` for `in-ticket` used to hide the requirement from every gate count; `check-plan` now fails on it (found in the T14 live probe).
- **Docs:** Phase 5 now has its own Claude Code host rules (`phases/5-host-claude.md`: guard and attestation hooks, routed agents only, no `/subtask`/`/fork`); the Codex `spawn_agent` caveat moved to `5-host-codex.md`. The one-off phase-5 split migration test was retired.
- **Claude worktree isolation denied in strict runs (T12, option B):** the guard refuses Agent calls with `isolation` and `autopilot-*` profiles that declare it; Autopilot keeps owning ticket worktrees. No `WorktreeCreate` hook (see `docs/autopilot/claude-worktree-hook.md`).
- **Attestation evidence kept:** a done ticket's `attestation` summary is no longer dropped when tickets are re-published from their files (found in the T13 live qualification run).
- **Router:** new `critical` tier (Anthropic `sonnet`/`xhigh`; OpenAI mirrors `strong`) selected when `risk >= 10` and `algorithm >= 20`; blocked unless the host advertises `xhigh`. Other thresholds unchanged.
- **CI fix:** the T11 phase-5 migration test no longer needs Git history (CI uses a shallow checkout); the routing check runs everywhere, the line-by-line check only in full clones.
- Claude reviewer and acceptance profiles now get `Bash` (no `Edit`/`Write`/`Agent` via `disallowedTools`); acceptance also sets `omitClaudeMd: true`. Executor profile unchanged.
- Claude agent profiles now set `maxTurns` (executor by ticket volume: ≤900 lines 60, ≤2000 120, else 200, no volume line 120; reviewer/acceptance/explorer 80) and role `color` (executor blue, reviewer purple, explorer cyan, acceptance green). Codex TOML unchanged.

- **Claude forks in strict runs (F1):** the guard installer now also adds `Agent(fork)` to `permissions.deny`; owner-typed `/subtask`/`/fork` are documented as outside strict-run coverage.
- **Claude guard fail-open fix:** `claude_agent_guard.py` resolves the project from `CLAUDE_PROJECT_DIR` (then payload `cwd`, then process cwd), so a hook started in a subdirectory or worktree no longer misses `.autopilot/state.js` and allows unapproved agents. `--install-hook` now writes an exec-form hook (absolute interpreter + `${CLAUDE_PROJECT_DIR}/.autopilot/claude_agent_guard.py`) with `onFailure: "block"` (Claude Code v2.1.295+) and replaces the legacy `python .autopilot/claude_agent_guard.py` entry. Re-run `--install-hook` to upgrade.

- **Claude attestation hook (new, opt-in):** `claude_attest.py` appends metadata-only evidence lines (`effort`, `resolved_model`, `models_used`, `status`) to `.autopilot/attestations.jsonl` from `PreToolUse` (inside Autopilot subagents), `PostToolUse` on `Agent` and `SubagentStop`. It never blocks (always exit 0, no `onFailure`) and never stores prompts, messages or tool inputs; `--install-hook --root .` adds the three exec-form hooks. Recording only, nothing gates on it yet.
- **Attestation transcript path:** `SubagentStop` lines now carry `transcript_path` from `agent_transcript_path` (the subagent transcript, the only per-message model evidence); PreToolUse/PostToolUse lines carry `null`. The main session's path is never recorded.

- **Claude attestation gate:** in strict runs with an `anthropic` route, `ap.py ticket NN done` now requires `.autopilot/attestations.jsonl` evidence for the routed agent: a `resolved_model` matching the route (alias as substring, full ID exactly), no other model in `resolved_model`/`models_used`, and, when effort is enforced, only the route effort. Missing, unreadable, symlinked or mismatching evidence exits 2 and leaves the ticket unchanged; success stores `attestation: {model, effort, lines}`. Non-strict runs and OpenAI routes are unchanged. Install the attestation hook before running strict Claude tickets.

- Claude Code: `SKILL.md` frontmatter now pre-approves only `Bash(... .autopilot/ap.py *)` bookkeeping commands via `allowed-tools` (no wildcard Bash; Codex ignores the key).

- **Docs hygiene:** machine-specific paths, host name and device ID removed from tracked files and replaced by placeholders; new test `tests/test_no_machine_data.py` and `*.local.md` in `.gitignore`.
- **Phase 5 split (T11):** `phases/5-subagents.md` keeps the host-neutral rules; Codex-specific paragraphs moved verbatim to `phases/5-host-codex.md`, new `phases/5-host-claude.md` for Claude Code. No text removed; a guard test checks every original line survives.

## 2.3.0 — Codex limited release (2026-10-26)

- **Release scope:** supported Codex sequential host workflow only (one isolated ticket, independently re-run trusted Python unittest). Native GUI named children and exact runtime model/Effort or billing are not guaranteed; GUI→CLI/API execution remains disabled by spend guard. Claude Code profile/hook support is offline-tested only until the genuine CLI runtime and separate Claude subscription are verified. No provider model/API calls in release qualification.

- Phase 4 now supports **batch automatic model+reasoning-Effort selection per ticket** via `ap.py plan-models --provider openai|anthropic`, with deterministic risk-sensitive scoring and advisory blocked states if host capabilities are unavailable. `--capabilities ... --apply` prevalidates every proposed model/Effort and native agent file, refuses an unsupported or conflicting member without applying the partial batch, then pins all per-ticket profiles/routes for Phase 5. No models are invoked and no provider usage/cost or actual GUI model choice is asserted. Added negative real-Git tests and EN/RU/DE documentation. Sequential host mode deliberately rejects named-agent batch routing.

- Added explicit R03 `init --sequential-host` fallback (cannot combine with strict routing): exactly one prepared/active ticket, isolated worktree, **mandatory real baseline-tracked host unittest** at finalize/land/done/recover/blocker resolution. Denies fabricated `N/0`, changed code after verification, parallel schedules and synthetic named-agent route. Dashboard displays an explicit warning that **GUI model/Effort and cost are not attested**; no model is invoked by this mode. Disposable real-Git lifecycle regressions and EN/RU/DE user guidance added. This verifies file/Git/test safety, NOT native child execution or subscription billing; native GUI model/Effort guarantees remain out of scope for this limited release.

- Published [R01–R06 evidence-based release gate](docs/shopfloor/release-readiness.md), cross-linked in English/Russian/German READMEs. Distinguishes real temporary-Git tests, synthetic headless browser checks, subscription login/catalog, negative native Codex GUI child-agent test, missing Claude Code CLI, and absent provider-level model/token savings proof. Native GUI named-agent and Claude Code live E2E remain NO-GO outside the limited Codex release. Corrected obsolete GUI→CLI instructions: the real `--execute` path is denied by `spend_guard`, and no positive token threshold or user approval overrides this guard; only read-only preview/doctor are currently supported. No models/API invoked.

- R01 review blocking findings: `ticket NN repair --note` now opens a durable B-numbered finding; ordinary ticket `done` and final `finish` fail closed on open blockers. Explicit whole-branch `blocker open` and reviewed `blocker resolve` record source ticket, approved commit, tests and reviewer verdict. All blockers (including whole-branch findings) require a new descendant fix commit rather than a preexisting/reviewed one; ticket acceptance must include resolved repair commits and rewritten Git history invalidates resolution. Old `repairFindings` without a matching ledger block final acceptance until reconciled. Ordinary report-only `concerns` remain nonblocking; CLI reviewer testimony/test totals are not signed third-party attestations. Disposable Git regression tests reproduce false success before fix. No AI calls.

- R01 final acceptance revalidates G3 and a saved SHA-256 snapshot of requirement wording, rationale and planned ticket file contents. Negative real-Git fixtures previously accepted newly-added already-`done` requirements, altered quoted user requirements, edited accepted tickets and missing redundant tickets; those releases now stop. Duplicate requirement IDs and orphaned `done` rows are also refused at `check-plan`. A fresh G3 over a changed plan revokes earlier G1/G2/G4 and blind acceptance; an unchanged re-check preserves them. Legacy in-progress 2.3-dev runs without a saved contract need to re-run `check-plan` and renew dependent gates. No model/API calls or new dependencies.

- R06 strict isolated test input integrity: reject ignored Python source, bytecode and importable archive/extension files anywhere in the worktree, including nested ignored directories and uppercase extensions, before fingerprinting. Strip inherited `PYTHON*` settings (especially `PYTHONPATH`/`PYTHONHOME`) before invoking the trusted host test runner; keep its fixed no-bytecode/no-user-site settings. Negative synthetic tests confirmed ignored `.py` and external `PYTHONPATH` were previously accepted, then passed after hardening. Ordinary ignored data remains outside this proof; no models or external paid calls.

- R06 strict-isolated host test evidence is no longer accepted merely from caller-controlled `state.js` fields and a reproducible Git fingerprint: on each `check`, rerun the baseline-tracked unittest module, compare real exit/pass totals and unchanged fingerprint/HEAD against the saved record. Preserve legacy 90-second timeout receipts, persist new approved timeouts and document additional verification run cost. Offline negative tests first demonstrated forged `999/0` accepted for an actually failing suite; the same attempts now fail closed. No model/API calls.

- R03 Claude Code hook fail-closed state integrity: an existing corrupted, unreadable, redirected or non-ledger Autopilot `state.js` no longer downgrades strict `Agent|Task` routing to permissive normal mode; malformed `strictRouting` also denies. Non-agent tools, projects without Autopilot state, and valid non-strict runs retain ordinary behavior. Offline unit and real Python hook subprocess tests added. Read-only Windows runtime qualification found Codex CLI `0.165.0-alpha.1` with `multi_agent` enabled and `multi_agent_v2` disabled, but no Claude Code CLI; no native GUI/Claude agent execution or paid calls were attempted. Host discovery is not child-runtime attestation.

- R04 keyboard and screen-reader navigation: add an EN/RU focus-revealed skip link to the main content landmark; preserve the focused language/filter/button, navigation link or focusable section target through Dashboard innerHTML rerenders caused by polling, live state changes and user actions, without stealing focus from outside the app. Respect reduced-motion preference for smooth scrolling. The real-browser four-layout matrix now asserts focused language click, subsequent rerender, skip link, desktop navigation link and main landmark. This is targeted browser DOM focus testing, not a complete keyboard/screen-reader accessibility certification. No model or API calls.

- Documentation localization and project recovery: rename the original repository requirements file from Cyrillic `бриф.md` to ASCII `brief.md` without changing content; repair EN/RU links and scope references. Add a comprehensive German `README.de.md` with language navigation, installation, normal use, **existing project modification** and **agent-led resume after interruption**. Clarify same three workflows in EN/RU README and bind the actual `SKILL.md` / `phases/0-resume.md` instructions to persisted state, Git/worktree checking, no duplicate writer, no auto-reinitialization or unsaved-work claims. Five CI-safe documentation consistency and link tests added; no app code or paid calls.

- Windows test reliability found during R04 qualification: concurrent read of a durable synthetic offline-worker receipt could cause atomic `os.replace` to fail with WinError 5/32. Receipt replacement now retries these exact temporary Windows sharing conditions briefly, preserves the old receipt on exhaustion, and fails closed for all other errors; three portable fault-injection tests added. The Node VM Dashboard test also has a bounded but less fragile 5-second limit for slower CI runners. No AI or API calls.

- R04 actual responsive browser qualification: fix falsely labeled narrow screenshots caused by Chrome's 500px minimum headless window. The browser smoke now uses 460/390 CSS-pixel frames, validates actual viewport width, horizontal overflow, controls/sections, RU/EN, light/dark and ≥4.5:1 contrast of secondary small labels against inset surfaces. Adjusted only muted/quiet foreground colors to improve small-text readability; no UI framework or service introduced.

- R06 offline benchmark: fixed deterministic 2.2.0 `25b5fbad` vs 2.3-dev measured host CLI/Git fixtures, paired five times per scenario with alternating order and 20 raw samples. The baseline wrongly accepted all five empty runs while current rejected all five; both accepted 5/5 two-ticket synthetic valid runs. Median host-only valid scenario 2475.37ms (2.2) vs 2011.82ms (2.3). This does **not** demonstrate real AI token savings, billing, autonomous coding correctness or general performance. Optional `lean` adds 414 prompt UTF-8 bytes; tokens unknown. No API calls.

- R04 Dashboard: escaped malformed/untrusted state values in test totals, task-wave headings/blockers, gate messages and live timer attributes; the boot error path now escapes its own message. Added a dependency-free Node VM rendered-state regression, automatically invoked by the existing Dashboard check on Linux and Windows. Preserves bilingual, responsive, no-CDN HTML.

- R03 routing: custom JSON policy now safely deep-merges partial model/Effort selections without deleting unrelated default tiers/providers or baseline restricted models; rejects malformed/unknown settings. Normal `ap.py ticket NN route --policy FILE` uses the same policy for selection and agent profile, records its SHA256 and refuses stale-policy strict task transitions. No model/API calls and no additional dependency.

- Scope correction toward the original R01–R06 brief: stop presenting optional paid-API experiments and process harnesses as a normal `/autopilot` prerequisite. Add `docs/autopilot/scope-and-labs.md` and refocus both README front pages.
- R01 final-acceptance regression: `ap.py finish` revalidates all accepted ticket commit ancestry against current HEAD. A real temporary Git `reset --soft` negative test demonstrates stale commits block a false final release while preserving run state.

- Add a separate **fixed synthetic-only** bounded Responses API pilot (no arbitrary code execution, no tool calls, max 4096 request bytes, server `max_output_tokens=192`, one durable no-replay receipt). Uses `gpt-6-luna`, requires temporary Git fixture, exact zone and approval, records reported token usage before applying only an approved toy change. Full host Git acceptance tested with fake provider JSON response. No OPENAI_API_KEY was present and no real paid call made. This is NOT a provider hard dollar cap; Codex CLI spend_guard remains unchanged.

- P0 host-verified worker outcome: the read-only zone-scoped worktree inspector recognizes completed but **uncommitted** worker edits (Windows sandbox can deny shared Git index.lock); `ready-for-host-verification` does not mean tests passed or work accepted. Existing trusted host tests/finalize/land/accept still own the code gate. A synthetic OS-worker no-commit full lifecycle and out-of-zone failure are tested. Real paid CLI remains blocked behind spend_guard.

- P0 hard-cap admission gate: real Codex paid calls are blocked from both GUI bridge and direct dispatcher pending independently verified provider-enforced per-call limits. Ledger token thresholds and timeout are explicitly soft. New `spend_guard.py` read-only audit reports input/cache/output tokens, prior attempts and budget overage without fabricating monetary billing. Strict offline mock tests cover fail-closed paths; no new paid calls.

- Windows process containment qualification: gated launch after successful Job Object assignment, kernel kill-on-job-close for parent crashes, claim-bound cancellation marker and acknowledged terminal receipts, plus read-only reconciliation. Windows parent-death test verified with a held native process handle. POSIX parent-death containment and production use remain unverified.
- One explicitly authorized real Codex CLI smoke (gpt-6-luna/low) completed a model turn but **did not produce a worker commit**: `incomplete`, not accepted, no replay. Account-reported 53,187 input (46,464 cached) and 341 output tokens exceeded the recorded 2,000-token threshold; it is not a hard per-call cap. Added sanitized CLI exit/diagnostic fields to future GUI dispatch receipts. No further paid probes until spending limits and failure diagnosis are addressed.

- Added a **test-only** offline subprocess supervisor with strict temporary Git fixture gating, an exclusive fsynced single-use receipt, explicit per-ticket offline consent, live-child cancellation marker, timeout and no replay on failure/crash. Its only child is a bundled deterministic Python fixture; no Codex/Claude, paid provider or invented usage events. This is a qualification harness, **not** production AI auto-dispatch.

- Added bounded `host_loop.py` on top of controller: side-effect-free preview;
  explicit `--advance` drives up to 32 trusted host/Git/test transitions with
  per-ticket baseline unittest suites, fail-closed pauses for separately approved
  AI workers, stop on failures/concurrent state changes, and distinct
  `tickets-settled` (not final acceptance) status. Real offline two-ticket
  worktrees with failed unittest and successful repair tested without model calls.

- Added read-only Codex CLI runtime doctor: current model/Effort catalog, version and required flags, verified on native Windows CLI without paid calls.

- Added two actual OS-process offline GUI bridge end-to-end tests: pinned route, real worktree commit, usage, host tests, Git landing/acceptance, anti-replay and failure. An incomplete/failed CLI process now reports unknown provider invocation status.

- Added a separately approved GUI-to-CLI bridge for strict isolated OpenAI tickets. Read-only preflight, one-shot explicit per-ticket consent, durable non-replayable attempt receipt, host-controller serialization, native sandboxed Codex dispatcher and independent test acceptance. Not a GUI-native subagent and no production live-billing E2E yet.

- Added a strict isolated host controller with read-only plan and one-step audited prepare/start/verify/finalize/land/accept/release, fail-closed concurrency, and no implicit model calls. Real two-ticket synthetic Git lifecycle verified, including test failure and recovery. Strengthened cross-platform scheduler zone checking.

- Guarded native Codex custom-agent routing against model-V2 spawn metadata omission and unverified child execution; do not interpret GUI skill discovery or agent prose as model pinning.

**Dashboard 3.1 command center and copied-dashboard upgrade (2026-10-25)**
- Rebuilt the Dashboard as a desktop mission-control experience with a dark navigation rail, a two-panel next-action view, color-coded KPIs, task execution, model/token/worktree and quality sections. Narrow and Codex split-screen layouts retain the information without a sidebar.
- Regenerated six real Chrome screenshots in EN and RU, with cache-busting Dashboard 3.1 filenames, and retired previous Dashboard 3.0 captures; regression tests assert the actual live layout.
- Added a standalone dashboard_upgrade.py tool for existing project Dashboard copies: back up the old HTML, check project slug, embed current state.js data and atomically swap the copied page without restarting a run or changing code.
- Validated safe upgrade against the existing WEG_HomeManager project (ledger rev 41 and two tickets); Chrome rendered the new page with preserved state.


- Added a project brief (`бриф.md`) and a dedicated development branch.
- Hard-stop acceptance gates in `ap.py`: incomplete tickets, unverified commits, failing tests, missing gates block `finish`. Reopen/review paths reconcile requirement statuses. Empty manifest/plan fail G3.
- Introduced OS-level locking for `state.js` writes, validated run identifiers, and protected the dashboard server against stale delayed-stop requests.
- Added a provider-neutral model router with OpenAI Luna/Sol and Anthropic Haiku/Sonnet defaults. Restricted high-cost subagents do not launch. Selection requires actual host capabilities.
- Dashboard 3.0 visual refresh, next-action and quality overview, per-task model decisions and explicit unknown-cost state. Separate attributed input/output/cache token counters and recorded-token threshold.
- Project-scoped native Claude Code `.md` and Codex `.toml` subagent profiles; strict start validates their hash, optional Claude Code `PreToolUse` hook denies unapproved spawns.
- Conservative Git worktree helper for per-task isolation and safe, clean single-commit cherry-pick landing. Opt-in `--isolated-tickets` now integrates prepare, start, land, done and release with validated Git SHA and negative tests.
- Crash-safe Git integration via source-annotated `cherry-pick -x`, independent patch checks and explicit `worktree recover` for interrupted ledger writes.
- Real Codex CLI account-visible catalog importer (`codex_capabilities.py`) validates model/Effort pairs via `codex debug models`; no bundled catalog fallback.
- Strict isolated `worktree NN verify --suite test_file.py` runs baseline-tracked Python unittest in the actual worktree and records source fingerprint, test count and result; `finalize/land/done/recover` reject unverified or conflicting N/0. Legacy non-strict mode remains compatible.
- Host-side `worktree finalize --tests N/0` safely stages only declared-zone changes and commits after independently reported passing tests; permits Windows Codex sandboxed editing without shared Git index access.
- Corrected Codex success semantics: a model turn alone is not task completion; missing clean worker commit is `incomplete`. Explicit Windows sandbox backend preserves workspace-write/read-only boundaries.
- Opt-in `--optimization lean` rules are Ponytail-inspired but are **not** a bundled upstream plugin; requires real A/B acceptance and token benchmarks before claims.
- Opt-in Codex CLI external worker adapter with strict ticket/route/sha/worktree/budget preflight, named model and effort flags, isolated `codex exec --json`, and token usage recording; dry-run by default.
- Deterministic JSON `ap.py schedule` planner: dependency, zone, capacity, prepared checkout and budget gating. This is a planner, **not** an external agent launcher.
- Deterministic retry triage (`retry_policy.py`), explicit causes, hard attempt limits, no escalation for environment/dependency failures.
- Replaced all outdated 2.2 dashboard captures in English/Russian READMEs with genuine Chrome screenshots of Dashboard 3.0 using labeled synthetic fixture data; retired 14 old screenshot assets.
- Removed inherited upstream installer lock from the repository, replaced promotional author text with a short `Inspired by` credit and preserved the MIT copyright notice in `LICENSE`. Local development uses one shared skill checkout via Windows Junctions.
- Added regression tests and Linux/Windows CI, expanded setup and safety documentation.
- Pending: verified in-harness dispatch adapters, worktree isolation, actual billing telemetry, visual/browser regression, real-run benchmark.

## 2.2.0 — 2026-10-21

**Size by volume, review without waiting**
- A build is now sized by the volume of code, not by the kind of product: one agent per ~3,000 changed lines, tests included. Up to ~3K lines is one task — one agent builds the whole spec in one fresh context, like a plain dialogue; a list of edits to an existing project usually lands here. ~3–6K is two tasks, ~6–18K three to six, ~18–36K seven to twelve; more is two runs. This replaces "fill each agent to 200–250K", which real runs on a large codebase never hit: their agents ended at 300–420K.
- Code review of a single task only for the first task the rest build on and for tasks whose own code is sign-in, keys, money or deleting data. "Touches access rights" no longer counts: in one product it marked 12 tasks of 15.
- That review runs after the task's commit, alongside the next tasks, and never holds the build; a fix is a second commit. At most one re-check of a fix, then what is still open goes to the final review.
- The review of the whole build at the end stays, always.
- The orchestrator handles one event in one message — the `ap.py` mark, the commit, the next launch together — instead of a call that only marks followed by one that only launches: about 10 calls fewer per T2 run, each re-reading a context near 200K.

**Memory between builds**
- `.autopilot/PROGRESS.md` — what a finished build left: what you settled ("no SMS"), what is not done, known bugs. Rewritten at every landing.
- Small fixes without a new build: `AGENTS.md` now tells a plain session what to read first (the progress file and the commits since the last build) and what to write back after the fix.
- `AGENTS.md` also gets a "git history" section: which slice of the log answers which question (since the last build, by requirement, by file, by code fragment, by line), never the whole log, and how to word a commit so the next build can trace it.
- The next build reads the progress file and the history since the last landing before anything else. It offers the leftovers in the first briefing round, never takes them on its own, and passes what you settled to every executor as project rules.
- Commits carry `Autopilot-Run` and `Requirements` trailers, so `git log --grep="R02"` finds everything a requirement ever caused.
- `ap.py commits` — on resume, flags finished tickets whose commit is no longer in the history (a reset or a rebase), so they are rebuilt instead of trusted.

**Measuring runs**
- `tools/measure-run.py` counted every model call two or three times — Claude Code logs one call as several lines (thinking, text, tool call) with the same usage — so every measured total was about 1.8–1.9× too high. A step is now one call. Comparisons between old runs still hold; absolute numbers in `docs/` are marked.
- It now recognises tasks named `T03 …` as executors and judges them against the new size: under 150K — should have been merged, over 450K — should have been split.

**Docs**
- README, this changelog and `docs/` are now in English; the Russian README lives on as [README.ru.md](README.ru.md). At the time of 2.2, screenshots documented its English-language dashboard. Those captures were retired from the 2.3 README and replaced by current Dashboard 3.0 synthetic demo captures.
- Dashboard: in English, ticket titles in the header are quoted “like this” instead of «like this».

## 2.1.0 — 2026-10-10

**New dashboard**
- The header color tells you what is going on: blue means the build is running, orange means it is waiting for you, green means done, red means a stage failed. Below it are one plain sentence ("2 of 6 tickets done, 3 more in progress") and the eight stages as a strip.
- **"Waiting for you".** When the agent asks you something — the briefing, an "ok" on the spec or the plan in manual mode, a decision before an irreversible step — the header turns orange, the browser tab reads "● Waiting for you", and the build clock stops: the time you take to answer no longer counts as work.
- Tasks are back as bright bars, with a color for each state: done, writing, in review, in repair, failed, waiting. Under a repair bar you see exactly what the review sent back; under a review bar, why the task is being reviewed on its own.
- **"Your words".** Every requirement from the brief, quoted in your words, with what became of it; deferred ones and placeholders show the reason. Filter by status.
- **Checks G1–G4** in plain sight: the brief is fully read, the spec lost nothing, the plan covers every requirement, blind acceptance.
- **Feed** — what happened, in words: task done, sent to review, back for repair.
- The "left" estimate now includes code review and acceptance. On real runs that is almost half the time, yet the estimate used to end along with development.
- A finished build is a report: what came out, what you need to provide before running it (keys, placeholders), blind acceptance disagreements, open questions and review notes. Review notes and report items used to be collected but never reached the screen.
- In a narrow panel next to the chat, the dashboard is denser: the same blocks without the huge numbers.
- The real logo as a single image — the page is ~25 KB lighter.
- Removed from the main screen: the duplicate task table, four different percentages, the ring, "tier" and "critical path".

**Under the hood**
- `ap.py ask <briefing|spec|plan|action|stop> --note "…"` and `ap.py answered` — the build is waiting for the user. A forgotten `answered` is closed by the next stage transition or task event.
- `ap.py` now keeps the event feed itself (`log`), marks gates (`gates`) from the events that decide them, and puts the list of quoted requirements (`reqList`) and the build outcome (`result`) into the state.
- The page re-renders on the `rev` counter, so a sync without an event still reaches the screen.

## 2.0.1 — 2026-10-02

**Dashboard**
- Working time is no longer lost when the computer sleeps or the dashboard server crashes: every build event is now written to the state, not only to wherever an open page happened to see it.
- A crashed server comes back on the same address, and an open tab comes back to life by itself — no reload needed. It used to be able to move to another port, leaving the tab dead.
- If the connection drops, the dashboard says so at the top and suggests what to tell the agent.
- The circular arrow at the top now refreshes the dashboard right away. It used to be an auto-refresh toggle: clicking it silently stopped updates.

## 2.0.0 — 2026-10-01

The first numbered version. Everything before it counts as 1.x. For its first hour after release it was called 1.1.0 — that is the same version.

**Launch**
- Autopilot starts only with the `/autopilot` command. It used to be able to start on its own on phrases like "build it turnkey" — and immediately create a repository and commit. To resume an interrupted build, run `/autopilot` with no arguments.

**Cheaper and faster — the main point of this version**
- Review no longer runs after every task. Before commit, only the foundation (scaffold, schema, shared modules) and risky tasks are reviewed — login and permissions, money, data deletion, secrets, messages to third parties. At the end there is one review of the whole build, security included; everything worth fixing is done by a single executor. On real runs, reviews and repairs ate 13–47% of the spend.
- Only what the reviewer marked as blocking goes to repair — verbatim.
- Routine tasks are built by a lighter model; the foundation and risky tasks by a strong one.
- Briefing questions come in rounds: several at once, each with a recommended answer, and "ok" accepts them all.
- `ap.py` keeps the build's books: one command per event instead of hand-editing `state.js`. The script sets the times, and it also handles requirement statuses in the manifest and gate G3.
- The instructions the agent keeps in mind before development starts shrank from 188 to 75 KB: the rationale moved to `docs/autopilot/design.md`, rare branches to separate files.

**Quality**
- Acceptance installs the project from scratch in a clean copy of the repository, which catches unrecorded dependencies and uncommitted files.
- The executor proves the new test failed before the code was written (the `REDPROOF` line), and verification is a single command: tests, types, linter.
- Every acceptance criterion is false at the start of the task.
- In an existing codebase, one agent first writes notes on the project — the exact names of entities for every executor.
- Subagents do not call other skills or launch their own agents.
- Your references (example sites) go to the executors of UI tasks right away.
- Even the smallest project is built by a separate executor — the orchestrator never writes code.
- Autopilot commits only its own files: code by the task's zone, everything else by an explicit list. Your uncommitted work in the tree does not slip into its commits.
- The executor and acceptance never do anything external: no `git push`, no deploys, no real emails or payments.
- Names in code are in English, no transliteration: `order`, not `zakaz`. In someone else's code, that code's convention applies.
- A wide change in existing code — renaming a field, changing the money type, replacing a library — is split into three steps: the new alongside the old, migration zone by zone, removal of the old. Such a task used to be unable to go green.

**Removed**
- `polish` mode (refining to match a reference) — in eight real runs it was never turned on.
- Handing a task over between contexts based on a call counter — in ~60 tasks it fired once.

**Project memory**
- A new project gets `AGENTS.md` and a one-line `CLAUDE.md` that points to it, so Claude Code, Codex and Cursor all read the file.
- If the project already has its own `CLAUDE.md` or `AGENTS.md`, Autopilot leaves it alone and at the end suggests what to add and asks you.
- Memory holds pointers and pitfalls, not a retelling of the code; the architecture of large projects goes in `docs/architecture.md`.
- In large projects, a `CONTEXT.md` glossary appears at the end of the build: the project's own words ("request", "shift", "booking"), what each one means and which synonyms not to use for it. The next build in the same repository reads it first and writes the spec in the same words. Terms used to land in a separate decision record (ADR), and the exact names from the code notes were lost along with the build. The format follows Matt Pocock's `domain-modeling`, only without questions to the user: the glossary is written by the same agent that writes the ADR, at no extra cost.
- Autopilot keeps its own glossary up to date rather than only appending to it: if a build changed the meaning of a word, the definition is rewritten; if it removed a concept, the term is deleted. Words the build did not touch are left alone. Autopilot recognizes its own glossary by a marker in the first line.
- Your own glossary (`CONTEXT.md` or `GLOSSARY.md` without the marker) Autopilot only appends to: it does not change existing definitions and raises conflicts as questions in the report. In a repository with several areas (`CONTEXT-MAP.md`), no glossary is written.
- When the glossary has more than forty terms, the report suggests splitting it into areas. Autopilot does not split it itself.

**Update notifications**
- At the start of a build, a line if a new version is out. Without internet the check stays silent; turn it off with the `AUTOPILOT_NO_UPDATE_CHECK=1` variable.

**Windows and the dashboard**
- The dashboard no longer spawns multiple servers on Windows and shuts its server down at the end on every OS.
- A stage whose file is already on disk is marked as passed automatically.
- Requirements in the task table are color-coded: done / partial.
