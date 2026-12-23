# Core API: the state of a run for another program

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

## Where the line is

`run_core.py` holds the rules: manifest, tickets, stages, plan checks. It does not print, exit or know its own
folder, so one process can serve several projects (`tests/test_run_core.py` keeps this). `ap.py` holds the commands.

**Not here yet:** writing. Changes still go through `ap.py <command>`, whose output is text for the agent.
