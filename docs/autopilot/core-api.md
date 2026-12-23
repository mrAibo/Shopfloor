# Core API: a run for another program

## Reading

An editor or IDE should not parse the text that `ap.py` prints. It has two equal ways to read a run:

```bash
python3 .autopilot/ap.py status
```

```python
import run_core                                   # skills/shopfloor/tools/run_core.py
run_core.status("/path/to/project/.autopilot")    # the same dictionary, or run_core.RunError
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
| `tickets` | list of `id title status wave blockedBy requirements zone tests commit retries repairs startedAt finishedAt` |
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

## Where the line is

`run_core.py` holds the rules (manifest, tickets, stages, plan checks) and the writing of a run (lock, `state.js`, feed, waits, page). It does not print, exit or know its own
folder, so one process can serve several projects (`tests/test_run_core.py` keeps this). `ap.py` holds the commands.

**Not here yet:** starting a run and moving stages and tickets. These go through `ap.py <command>`, whose output
is text for the agent. The rest of `run_core.py` is not a contract: only `status`, `answer` and `RunError` are.
