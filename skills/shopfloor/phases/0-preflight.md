# Phase 0 — Preflight

Configure the repo, pick the project memory, raise the instruments. Decide which case you are in **before** doing anything else — first match wins:

| On disk | Case | What happens |
|---|---|---|
| `.autopilot/` (the old name), no `.shopfloor/` | **not migrated** | start nothing beside it: name `python3 "<skill-dir>/tools/ap.py" migrate --project .` and stop; unfinished run → `phases/0-resume.md` |
| `state.js` with `finishedAt: null`, `updatedAt` under five minutes old **and** the server in `.shopfloor/serve.pid` answering | **the run is going on in another window** | nothing — say so in one line and ask which window carries on |
| `state.js` with `finishedAt: null` | **resume** | read `phases/0-resume.md` and follow it instead of this file |
| `state.js` with `finishedAt` set | **new feature in a configured repo** | everything below; `init` archives the finished run's state into its own directory |
| no `.shopfloor/state.js` | **new run** | everything below, in order |

The first case needs both marks: two sessions writing one `state.js` overwrite each other, and the first to finish freezes the other's dashboard. One mark alone is an ordinary interruption — a resume. After `ap.py handoff` stopped a long chat the new chat meets both marks: the user answers «продолжает новое окно», and that window resumes (`phases/0-resume.md`).

**«Доделай ещё вот это» for a flight that already landed**, continuing it rather than starting a new one: the new brief is a new dated file in the same run directory (`phases/1-manifest.md`), and `python3 .shopfloor/ap.py reopen` puts the `--wip` back and reopens the stages from Требования. Phases 1–8 then run for the new brief: its requirements are appended to the manifest with the next free numbers, the spec is amended, new tickets are numbered after the last one — landed tickets stay landed. §5 below runs for it too: small fixes may have landed between the two briefs. `finish` removes the run's agent profiles; after `reopen` `plan-models --apply` and a new chat bring them back.

**Nothing here is a question for the user.** Where files live is a process decision.

## 1. Look before writing

- `git rev-parse --git-dir` — is this a repo?
- `CLAUDE.md`, `AGENTS.md` — for `phases/0-memory.md`.
- `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml` — an existing stack to respect.
- **Existing code at all** — an existing codebase is explored before the spec (`phases/3-spec.md`).
- `CONTEXT.md`, `GLOSSARY.md`, `docs/adr/` — the project's vocabulary and settled decisions. The spec and tickets speak that vocabulary and flag, not silently override, anything that contradicts a recorded decision.
- `.shopfloor/PROGRESS.md` — what the last run left open and what the user settled; §5.

## 2. Git

For an existing repository, use the **independent read-only** `repo_doctor.py --root <project-root>` from the installed Shopfloor skill before deciding whether isolated worktrees can be prepared. See [repository preflight](../../../docs/shopfloor/repository-preflight.md). This performs aggregate Git diagnostics only; it never stages/commits user source or runs tests. Unsupported test frameworks remain blocked for strict host acceptance.

No repo → `git init` now. Write `.gitignore` before anything else is created, with at least `.env`, `.env.*`, `!.env.example`, `node_modules/`, `__pycache__/`, `.DS_Store`. `.shopfloor/` is **committed**, not ignored — it is the user's record of what was promised and delivered; only its `serve.*` files are ignored, and `init` adds that line. The first commit happens at the end of Phase 4 (`phases/4-plan.md`).

**Before the briefing and before `init`**, one call from the project root, the copy in the skill's `tools/` (the instruments are not copied yet): `python3 "<skill-dir>/tools/ap.py" doctor`. One line each for `git-check` (can Git write here — it takes `.git/index.lock` itself and releases it, no side effects on the tree), `claude-version` (§3a), `advisorModel` (§3a) and the `repo_doctor.py` summary; it creates no `state.lock` in the skill folder. Exit 2 comes only from a Git refusal (locked index, read-only `.git`, no rights) or a Claude Code below the minimum: stop the run at once with the reason in one plain sentence to the user; do not go on to the briefing and do not wait for the first ticket to fail. The other lines — an unreadable version, `advisorModel` found, `repo_doctor` blockers — are for you to weigh, not a stop. `ap.py git-check` and `ap.py claude-version` still work on their own. No repository yet → `git init` first, then the check.

A dirty working tree → say so in one line and continue; never stash, reset or clean the user's work, and never commit it: every commit this skill makes names its paths.

## 3. Project memory

**Read `phases/0-memory.md`**: it picks the file — `AGENTS.md` with a `CLAUDE.md` pointer, or the user's own file, which the run does not write into — and holds the skeleton. Do **not** read `phases/9-memory.md` here.

## 3a. Claude Code version and advisor

In Claude Code, before `init`, `doctor` (§2) has already looked: its version line is `python3 .shopfloor/ap.py claude-version` (before the instruments exist, the copy from the skill's `tools/`). Below 2.1.295 it refuses (exit 2); below 2.1.311 it warns with known problems (exit 0); an unreadable version is one line, not a refusal.

**Strict run:** if `advisorModel` is set in the user, project or local Claude settings (`doctor` prints it), warn the user and offer `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` for the duration of the build: the advisor is a server-side tool that subagents inherit, and the model guard does not see it (`docs/shopfloor/claude-code.md`).

## 4. Instruments

**Read `phases/0-instruments.md`**: install the tools with `bootstrap`, run `init` with the memory choice from §3, open the dashboard. The command table there is the whole of the instruments for the rest of the run.

The **slug** is short, kebab-case, latin (`telegram-repair-bot`) and never changes mid-flight. `init` names the run directory `<YYYY-MM-DD>-<slug>--wip` — the date the flight started, the suffix until it lands — and records it as `dir` in `state.js`. **Every path is built from `dir`**, never rebuilt from the slug.

## 5. What the last run left

Only when a run has landed here before — `PROGRESS.md` exists, or a commit «Shopfloor: сборка сдана» does. A first run skips this section.

**Read the progress file whole, then the history since the landing**, the code only, not Shopfloor's own files:

```bash
L=$(git log -1 --format=%h --grep='^Autopilot: сборка сдана' --grep='^Shopfloor: сборка сдана')
git log --oneline --no-merges "$L"..HEAD -- . ':(exclude).shopfloor' ':(exclude).autopilot'
```

Never the whole log — the run needs only what changed after it was last sure of the code. A commit named in «Правки без Shopfloor» is accounted for; one that is not has a message and `git show --stat <sha>`, nothing more. **Past about thirty commits**, one subagent on the cheaper model (ordinary Claude Code run: `shopfloor-explorer`) reads them and returns ten lines — what changed, where, and anything that reads like a decision — and that list is what you keep.

**Write `.shopfloor/<dir>/carried.md`** — the progress file's four sections as they stand, plus «Изменено после сборки»: one line per change from the log. It is this run's copy of what came before: the progress file is rewritten at landing, and your context will not survive the run.

Then it is used, each part once:

| Part | Where it goes |
|---|---|
| Договорились | binds the spec like an ADR — Phase 3 copies it into `interfaces.md` as project rules; a new brief that contradicts it is flagged to the user, not silently obeyed or ignored |
| Не доделано · Известные баги | **offered, never taken by you** — Phase 2 asks in its first round; in full nothing is taken, and the progress file carries them on |
| Изменено после сборки | to the exploring subagent of Phase 3, so `notes.md` describes the code as it is now |

A part with nothing in it is not mentioned.

## 6. Announce and go

The opening block from `phases/0-modes.md` — mode, depth, dashboard address, memory file, and the `↑` lines if `init` printed any (there can be two: a newer Shopfloor, and a chat that has grown past the context threshold). A new build in a chat where another one already ran **starts with the context line**: «`/shopfloor` в новом чате продолжит с этого места». After a landed run, one more line from `carried.md`: «С прошлой сборки: 2 пункта не доделано, 1 баг, 3 правки без Shopfloor — спрошу на брифинге»; in full, «… — в эту сборку не беру, остаются в списке». It is a hint, not a question: say it, then `python3 .shopfloor/ap.py stage manifest` and go straight into Phase 1.
