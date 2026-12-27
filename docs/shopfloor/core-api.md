# Core API: a run for another program

## Reading

An editor or IDE should not parse the text that `ap.py` prints. It has two equal ways to read a run:

```bash
python3 .shopfloor/ap.py status
```

```python
import run_core                                   # skills/shopfloor/tools/run_core.py
run_core.status("/path/to/project/.shopfloor")    # the same dictionary, or run_core.RunError
```

Both only read: no `state.lock`, no change of `state.js`. Requirement counts come from `manifest.md` on disk.
A failure is `{"api": 1, "error": "..."}` with exit code 1. On Windows a read may fail for a moment
while `state.js` is being replaced: try again.

| Key | Content |
|---|---|
| `api` | version of this contract, now `1` |
| `run` | `slug dir title mode kind rev startedAt updatedAt finishedAt result`; `rev` grows with every write |
| `stages` | list of `id status startedAt finishedAt` |
| `requirements` | `counts` and `items` (`id text status`, `why` for placeholder, deferred and dropped) |
| `tickets` | list of `id title status wave blockedBy requirements zone tests commit retries repairs startedAt finishedAt`, `route` (`model effort agentType provider`) and `worktree` (`status cwd`) or `null` |
| `gates` | `G1`–`G4` as in `state.js` |
| `tests` | last full run: `passed`, `failed`, or `null` |
| `waiting` | what the run waits for from the user, or `null` |
| `blockers` | open review blockers |

A missing value is `null`. New keys may appear without a new `api`; removing a key or changing its meaning raises it.

## Writing: the answer of the user

When `waiting` is not `null`, the user can answer from your program:

```python
w = run_core.status(base)["waiting"]
run_core.answer(base, w["kind"], w["since"], "use postgres")
```

It closes the wait like a button of the dashboard does: under `state.lock`, with the feed, the run log and the
dashboard page updated. The agent gets the answer from `ap.py await`. The text is needed only for `briefing`
(up to 2000 characters, secrets are cut out). The feed shows `source=dashboard`: it means "a button, not the chat".

A program not in Python sends the same through the running dashboard server: `POST /.ap-act?t=<token>` with
`{"kind", "since", "answer"}` (`docs/adr/0015`).

A refusal is `RunError` with `code`:

| `code` | Meaning |
|---|---|
| `no-wait` | the run waits for nothing, or there is no run |
| `other-kind`, `stale` | the wait has changed: read `status` again |
| `forbidden` | this wait has no button (`action`, `stop`): the user answers in the chat |
| `bad-request`, `too-large` | no `kind`, `since` or text; the text is too long |
| `busy` | the lock is taken or the disk refused: try again |

## Moving stages and tickets

`run_moves.py` lies next to `run_core.py`. One call is one whole action: lock, checks, write.

```python
import run_moves
run_moves.move_stage(base, "build")                          # start | done | skip | fail, note="why" for the last two
run_moves.move_ticket(base, ["03"], "start")                 # start | review | repair | done | fail | retry | reset
run_moves.move_ticket(base, ["03"], "done", tests="34/0", commit="<sha>")
```

`move_ticket` also takes `note`, `cause`, `by_user`, `placeholder` and `escalate`, as the options of `ap.py ticket`.
It returns a list of warnings. The rules are the same functions that `ap.py ticket` and `ap.py stage` call: dependencies,
a real commit in `HEAD`, green tests, blockers, signatures of a strict run. A failed ticket comes back only with
`by_user`: put there the words the user really said, not a text of your program.

A refusal is `RunError` with a message for a person, and nothing is written. `code` is set when the program can act:

| `code` | Meaning |
|---|---|
| `no-run` | there is no `state.js` in this folder |
| `busy` | the lock is taken or the disk refused: try again |
| `needs-check` | before review a full test run is due: call `run_land.check_run(base)`, then repeat the move |
| `attestation` | a strict run has no proof of the model that did the ticket |

## The plan and landing

```python
run_moves.publish_plan(base)                                 # tickets/*.md of the run -> tickets, returns one line
problems = run_moves.verify_plan(base)                       # [] means the plan holds; the result is written in both cases

import run_land
notes = run_land.land_ticket(base, "03", "T03: takes orders")     # the first line is the result, then warnings
```

`land_ticket` runs the check command of the run (from `interfaces.md` or the ticket file) in the project, commits only the
files of the ticket and marks it `done`. It can take up to 30 minutes, so call it outside the UI thread; `state.lock` is free
while the tests run. `zone`, `requirements`, `allow`, `include`, `by_user` and `placeholder` are the options of
`ap.py ticket NN land`; lists are strings with commas. A run with isolated tickets is refused: it lands with `move_tree`.

The check and the hooks of the commit run the code of the ticket, so landing is guarded (`docs/adr/0039`):

- Their environment has no `ANTHROPIC_*`, `OPENAI_*`, `DEEPSEEK_*`, `*_API_KEY`, `*_TOKEN`, `*_SECRET` and no
  `SHOPFLOOR_HOME`. A line of `interfaces.md`, «Переменные проверки: `NAME`, `NAME2`», gives named variables back.
- The processes they leave behind are ended, also after a success.
- The effective git settings and the hooks folder, also those of nested repositories, are compared right after the check
  and again after the commit.
- Code in `.shopfloor/` is compared too: a new or changed file is refused before anything is started from that folder.
  `.shopfloor/__pycache__` is removed after the check. A difference before the commit means no commit; after it the ticket stays open.
- The commit must hold what was checked. A project hook that changes only the files of the ticket gets one more check.

The core process itself takes nothing from the project: before the check it loads the modules it will need and removes the
folders of the project from `sys.path`; importing `run_core` sets `NoDefaultCurrentDirectoryInExePath` on Windows, so a
`git.exe` in the project is not started (the check does not get this variable).

`verify=` is a condition of the caller, `verify() -> reason or None`, asked at both moments. `own_state=True` says that only
the core writes `state.js` during the check: a change is put back and refused.

A refusal is `RunError` with `code`, `step` and `commit` (the short SHA, only when the commit exists):

| `code` | Meaning |
|---|---|
| `refused` | a step stopped it, there is no commit; the message names the step and the failed tests |
| `committed` | the commit exists but the ticket did not close: do not land again |

`step` is one of «режим», «таск», «зона», «вне зоны», «пересечения», «вид «…»», «проверка», «коммит», «сверка»,
«состояние», «состав коммита». For «сверка» show the message to the user and run no git in the project until they decide.
Unlike other refusals, `land_ticket` may already have written the time of the check and its red tail for the executor.

After a `committed` refusal, or when the user accepts the difference, close the ticket by its commit:

```python
run_land.finish_landed(base, "03", commit)          # checks the mark of the ticket, runs the check, no new commit
run_land.note_built(base, "03", text)               # a section of interfaces.md about a done ticket; a repeat replaces it
```

`finish_landed` takes `verify`, `own_state` and `timeout` like `land_ticket`. `note_built` drops from the text the lines the
core reads (check commands, variables, headings, tables, section marks), cuts out secrets and keeps at most 6000 characters.

The parts of the guard are in `land_guard.py`, for a program that runs the code of a ticket itself:

```python
env, removed = land_guard.check_env(base, state)            # clean_env(allowed) and allowed_names(text) are its halves
guard = land_guard.Guard(base, state, own_state=False, verify=None)
guard.take()                                                # before; OSError if git does not answer
refusal = guard.refusal()                                   # after: (step, words) or None
land_guard.snapshot(project), land_guard.changes(project, before)    # settings and hooks only, fingerprints, lines in words
```

`process_containment.run_contained(cmd, timeout=…, env=…, cwd=…, text=…, on_line=…, stop=…)` runs a program and ends its
descendants; `stop` is a `threading.Event`, `on_line` gets the output as it comes, `Stopped` means that `stop` was set.

## The full check

A ticket with its own check command lands without the full one; the full one is then due before review and before finish.

```python
notes = run_land.check_run(base)                             # [] when nothing is due
```

It runs the check command from `interfaces.md` without `state.lock`, up to 30 minutes, with the guard of landing. Red, no
tests, a time-out, a difference in git («сверка») or no command in `interfaces.md` is `RunError` `refused`, and the check
stays due.

## Choosing the model and isolated tickets

```python
run_moves.route_ticket(base, "F1", model="sonnet", effort="high", reason="repair after review")
run_moves.route_ticket(base, "03", model="sonnet", effort="high", reason="chosen", planned=True)
run_land.move_tree(base, "03", "prepare")                    # a worktree for the ticket; its path is worktree.cwd in status
run_land.move_tree(base, "03", "verify", suite="test_calc.py", seconds=90)
run_land.move_tree(base, "03", "land")                       # finalize and land need tests="34/0" outside strict and sequential runs
```

`route_ticket` takes the options of `ap.py ticket NN route`: `provider`, `capabilities`, `policy` and `scores` are for the
planned tickets of a strict run and write an agent profile into the project. Opus needs the approval of the user, Fable is
always refused. The program starts the agent itself, with `route` from `status`.

`planned=True` changes the model of a `pending` ticket in an ordinary run: the route is written without an agent profile. A
ticket in any other status and a strict run are `RunError`. `ap.py ticket NN route` does not pass it.

An external provider, now only `deepseek` (the constant `run_moves.EXTERNAL_PROVIDERS`), is routed the same way, with or
without `planned`; `ap.py ticket NN route --provider deepseek ...` goes through the same rule:

```python
run_moves.route_ticket(base, "03", provider="deepseek", model="flash-test", effort="high", reason="chosen")
```

The route is written as `{provider, model, effort, reason}` — no agent profile, no signature, no `agentType`; a
`plannedRouting` advisory of the ticket is dropped. Only the shape of `model` and `effort` is checked
(`[A-Za-z0-9][A-Za-z0-9._:-]{0,99}`), and `reason` must not be empty; the core knows no exact model names of the provider.
It is `RunError` for a strict run (`strictRouting`, `gateSigned`, `gateMark`), for a ticket that is not `pending`, for
a model name with `opus`, `fable` or `astra` anywhere in it (any case), for an unknown provider, and for `capabilities`,
`policy` or `scores` given with it. `status` shows `provider` in `route`; the program starts the executor itself, as with
any other route. `API_VERSION` does not change.

`move_tree` takes the steps of `ap.py worktree`: `prepare`, `status`, `verify`, `finalize`, `land`, `release`, `recover`. The order
is prepare, `move_ticket` start, the agent works in `cwd`, verify, finalize, land, `move_ticket` done with the commit, release.
It returns the result and then warnings; `status` only reads. `release` deletes the working copy of a landed ticket.

## Starting and finishing a run

`run_life.py` lies next to the other two. The project first needs `ap.py bootstrap` (tools and page in `.shopfloor/`).

```python
import run_life
run_life.start_run(base, "repair-bot", title="Repair bot", mode="semi", skill_dir="/path/to/skill")
run_life.finish_run(base, "The bot takes orders")            # by_user="..." lands with open points, only the user's real words
run_life.reopen_run(base)                                    # a second brief in a finished run
```

`start_run` also takes `depth`, `kind`, `strict_routing`, `sequential_host`, `isolated_tickets`, `brief_file`, `memory_file`,
`memory_owner` and `force`, as the options of `ap.py init`. An unfinished run is not replaced without `force`; the old
`state.js` goes to the archive. All three return a list of notes (`reopen_run` returns nothing).

`finish_run` has the same conditions as `ap.py finish`. `by_user` never lifts an open blocker, a broken signature or a plan
that no longer matches the requirements. More codes: `no-folder` (there is no `.shopfloor`), `needs-check` (a full test run is
due: call `run_land.check_run(base)`). Agent profiles, spend and lessons are left to `ap.py` (`agents prune`, `spend-orchestrator`, `lessons`).

The spend and history numbers of the dashboard are not recounted here; the next `ap.py` command does it.

## Where the line is

`run_core.py` holds the rules (manifest, tickets, stages, plan checks) and the writing of a run (lock, `state.js`, feed, waits, page).
`run_moves.py` holds the moves of stages and tickets; unlike the core it asks git and checks signatures.
`run_life.py` starts, finishes and reopens a run. `run_land.py` lands a ticket, also from a worktree: runs the check and commits. None of them prints, exits or knows its own folder,
so one process can serve several projects (`tests/test_run_core.py` keeps this). `ap.py` holds the commands.

**Not here yet:** `plan-models` (routes for the whole plan), the approval of Opus, `chore`, review blockers. These go through
`ap.py <command>`, whose output is text for the agent. The contract is `status`, `answer`, `RunError`, `move_stage`, `move_ticket`,
`route_ticket`, `publish_plan`, `verify_plan`, `land_ticket`, `finish_landed`, `note_built`, `check_run`, `move_tree`, `start_run`,
`finish_run`, `reopen_run`, `run_contained` and the `land_guard` calls above; the rest of the modules may change.
Isolated tickets (`move_tree`) are not guarded yet.
