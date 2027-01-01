<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/shopfloor-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/shopfloor-logo-light.svg">
    <img src="assets/shopfloor-logo-light.svg" alt="Shopfloor" width="440">
  </picture>
</p>

<h1 align="center">Shopfloor 2.8</h1>

<p align="center"><a href="https://github.com/mrAibo/Shopfloor">GitHub: mrAibo/Shopfloor</a></p>

<p align="center"><strong>Describe what you want built — get a finished project.</strong></p>

<p align="center"><b>English</b> · <a href="README.ru.md">Русский</a> · <a href="README.de.md">Deutsch</a></p>

Shopfloor is a development framework packaged as a skill. It takes your idea, asks questions exactly where the idea forks, and then does the rest on its own: writes the spec, thinks through what you didn't, splits the work into tasks and builds the whole project. You don't have to read the spec, size the tasks or understand the code.

It works on its own: nothing else to install.

### Quick start

1. **Install**, then restart your agent (skills load at startup): `npx skills add mrAibo/Shopfloor`. Details and a no-terminal option: [Installation](#installation).
2. **Describe it**: `/shopfloor I want a Telegram bot that takes repair requests`, or `/shopfloor brief.md` for a big idea. The more you tell, the less is guessed.
3. **Build**: in Claude Code, Shopfloor stops after the plan; open a **new chat** in the same folder and type `/shopfloor` (the reason is in [How to use it](#how-to-use-it)). Codex works in one pass.
4. **See it**: the agent opens the dashboard itself and tells you how to open it in a browser; the page refreshes on its own, no internet needed.

**Building cheaper:** run the build on Sonnet (`claude --model sonnet`), start a new chat for each new build, and turn off unused MCP servers in the build session: each one adds to the orchestrator's context on every step.

## Why Shopfloor

**Rails first, then the train.** Shopfloor lays the track before any code is written: your words become a numbered list of requirements, then a spec, then small tasks. Only then does the build start. Nothing you asked for can quietly disappear along the way.

- **Big projects stay manageable.** The work is cut into small tasks. Each one is done by a fresh agent that gets only its own task, the relevant part of the spec and the agreed interfaces, so a long build never drowns in its own context.
- **Less rework.** Because the plan exists before the code, you rarely have to correct things while it is written or after. Reviews and a final blind check against your original words catch what slips through. "Less" is the honest word: the checks themselves sometimes send a fix back.
- **Faster to a working result.** You dictate once and answer only the questions the idea really forks on. Independent tasks run side by side; you don't read specs or code.
- **Tokens go where they matter.** Each task gets a model and effort sized to its difficulty: a cheap model for routine work, a strong one only where it pays. A fresh, short context per task is cheaper than one long session, because every step re-reads everything before it. `ap.py budget` caps the spend and `measure-run.py` shows what it actually was.

What is *not* claimed: there is no measured "X% fewer tokens" figure. The extra review stages cost tokens too. What is measured, and what is not, is in [measuring-cost.md](docs/shopfloor/measuring-cost.md).

### Without and with Shopfloor

| | Without | With Shopfloor |
|---|---|---|
| Your requirements | Shrink quietly along the way | Numbered word for word; only you can drop one |
| Gaps in the brief | You find them after the build | Thought through for you, as deep as you set |
| Context | One long chat re-reads everything | A fresh agent and one commit per task |
| Checking | You read the code | Blind acceptance against your own words |
| Next session | The agent re-learns the project | `AGENTS.md` written before the first line of code |
| A broken chat | Start over | `/shopfloor` resumes from the files |
| Your role | Manager of agents | The client |

### What you get

- [Requirements that don't get lost, and gaps thought through](#two-things-shopfloor-does-differently)
- [Four modes and a depth dial](#four-modes): how much you are asked, and how much is thought through for you
- [A dashboard that opens by itself](#progress-is-always-visible)
- [A project that remembers itself](#the-project-remembers-itself)
- [Continue or audit an existing project](#continue-an-existing-project) and [resume after an interruption](#resume-when-an-agent-or-chat-is-interrupted)
- [Keys are never requested](#keys-passwords-and-access); you only name them
- [Cost control](#spending-less)
- [Shopfloor Studio](#shopfloor-studio-build-in-a-window-of-its-own): the same build in its own window, without a chat (in development)

<p align="center">
  <a href="assets/dashboard-31-desktop.png"><img src="assets/dashboard-31-desktop.png" width="650" alt="Dashboard 3.1, desktop layout using synthetic data"></a>
  <a href="assets/dashboard-31-narrow.png"><img src="assets/dashboard-31-narrow.png" width="230" alt="Dashboard 3.1, narrow layout using synthetic data"></a>
</p>

<p align="center"><sub>Dashboard 3.1 · 2.8 template, Aurora design · synthetic demonstration data</sub></p>
<p align="center"><a href="assets/dashboard-31-models.png"><img src="assets/dashboard-31-models.png" width="830" alt="Shopfloor 2.8: models, token usage and worktrees; synthetic demo"></a></p>

**And you can always see what's going on.** At the start of a build the agent opens the dashboard itself — a single HTML file you never have to find or launch. The header colour tells you the state at a glance: blue — the build is running, orange — it's waiting for your answer, green — done. Below: what is happening right now, how much is left, every task as a coloured bar and every one of your requirements in your own words. Timers tick live, the page refreshes itself, no internet needed.

---

**Already-running projects:** the current Dashboard 3.1 is a copied HTML
file; it does not automatically update inside existing projects.
[Refresh it safely](docs/shopfloor/gui-clients.md) without resetting tasks.

**Projects started under the old name (`.autopilot/`):** finish the current build, update the skill, then run
`python3 "<skill folder>/tools/ap.py" migrate --project .` in the project. It moves the folder with the archive of builds,
fixes the names in the project memory, `.gitignore`, hooks and agent profiles, and copies the signing key to `~/.shopfloor/`.
The old key stays, so projects you have not moved keep working ([details](docs/adr/0037-shopfloor-folder-names.md)).

**What is ready:** the original skill stages, requirement gates,
model-routing policy, Dashboard, Git isolation and trusted tests.
**What remains unverified:** native named-agent execution in the owner's Codex
GUI session and benchmarked savings. (Claude Code is qualified in the desktop
app and the terminal CLI; see the 2.4.0 note above.)
The optional Codex CLI path does **not** currently launch paid models.

See [scope and optional components](docs/shopfloor/scope-and-labs.md), [test details](docs/history/STATUS.md) and
[host-side tools](docs/shopfloor/controller.md).

For measured 2.2 vs 2.3 results, see the [reproducible offline R06 benchmark](docs/shopfloor/r06-offline-benchmark.md). It measures host-only Git/CLI checks with no model calls. **2.2 vs 2.3 AI token savings have not been established**; what the main-session model and ticket routing save is measured in [measuring-cost.md](docs/shopfloor/measuring-cost.md).

## Status and limits

Everything below is release status and known limits; the installation steps follow.

> **Development status and handoff:** [STATUS.md](docs/history/STATUS.md) records the merged main checkpoint, current validation, unresolved blockers and resume instructions.

> **Post-release Cargo test gate:** [Trusted offline Cargo integration tests](docs/shopfloor/trusted-cargo-tests.md) are supported on current development `main` for restricted dependency-free standalone Rust crates, with a baseline-pinned test/manifest/lock, independent host rerun and no arbitrary commands. This does **not** modify the published Python-only `v2.3.0` tag or imply a sandbox.

> **Existing-project Git preflight:** [read-only repository diagnostic](docs/shopfloor/repository-preflight.md) identifies basic Git isolation blockers without changing files or disclosing filenames. This is project-independent Shopfloor functionality.

> **Model-only routing (post-2.3 change):** If a host can genuinely enforce the named agent's model but cannot set effort, `effort_selection:false` allows profiles without an effort field. The displayed effort is only advisory. Model/name/host checks remain mandatory; Codex GUI native agent support is **not** unlocked by this change. See [model routing](docs/shopfloor/model-routing.md).

> **Automatic model choice during planning:** `ap.py plan-models` selects model and reasoning Effort **per ticket** by complexity/risk. `--apply` registers all profiles only with host-supported capabilities. See [adaptive routing](docs/shopfloor/model-routing.md). This does not attest actual GUI execution.

> **Safe sequential fallback:** [One-ticket host-verified mode](docs/shopfloor/sequential-host.md) uses real Git worktrees and independent tests when named GUI subagents are unavailable. This does not verify the current GUI model/Effort or token billing. If Codex stopped on a not-yet-started run because of the subagent check, `py -3 .shopfloor/ap.py execution sequential-host --no-serve` switches it without `init`. It needs a verified Git baseline; the published 2.3.0 accepts Python unittest, and later development added a bounded Cargo test adapter.

> **Release qualification:** [R01–R06 evidence and scoped 2.3.0 support](docs/shopfloor/release-readiness.md) — Codex sequential host mode is released; native GUI named-agent/model enforcement remain unverified; Claude Code strict routing is stable in 2.4.0 (desktop app and terminal CLI).

> **Shopfloor 2.3.0 — Codex limited release.** Supported workflow: explicit [sequential-host](docs/shopfloor/sequential-host.md) with one Git-isolated ticket at a time and independent host Python unittest verification. **Not included:** guaranteed native Codex GUI named subagents, enforced GUI model/Effort, verified subscription billing, or automatic CLI/API inference. See [release scope](docs/shopfloor/release-readiness.md), [STATUS.md](docs/history/STATUS.md), and [brief.md](brief.md).

> **Shopfloor 2.4.0 — Claude Code.** Claude Code on a subscription is supported in strict routing mode and qualified live in the desktop app and in the terminal CLI (headless `claude -p`): see [claude-code.md](docs/shopfloor/claude-code.md) and the [qualification results](docs/shopfloor/claude-qualification.md). Known limits:
> - parallel tickets are live-tested only with `--isolated-tickets` (Shopfloor-owned worktrees); in a shared tree run them one at a time;
> - do not use `/subtask` or `/fork` during strict tickets;
> - a custom `ANTHROPIC_BASE_URL`/`ANTHROPIC_MODEL` router changes what runs and what attestation sees.

## Installation

### If you'd rather not open a terminal

Open your AI agent — Claude Code, Cursor, Codex — and paste this:

```
Install the Shopfloor skill for me. Run in the terminal:

npx skills add mrAibo/Shopfloor --skill shopfloor -g -y -a <put yourself here: claude-code, cursor, codex>

If npx is not found, give me a link to download Node.js and wait.
Don't install anything else.
When you're done, tell me in one line that it's ready and that the session needs a restart.
```

The agent does the rest. Then restart it — skills are loaded at startup.

This command is for the **first** install. Updating later is [a different command](#updating-and-removing).

### From the terminal

Copy this line:

```bash
npx skills add mrAibo/Shopfloor
```

The installer asks which skills to install and for which agents — just confirm.

<details>
<summary>One-line install, no questions</summary>

```bash
npx skills add mrAibo/Shopfloor --skill shopfloor -a claude-code -g -y
```

| Flag | What it does |
|------|--------------|
| `--skill shopfloor` | Installs only Shopfloor |
| `-a claude-code` | Installs for Claude Code |
| `-g` | Globally — the skill is available in every project |
| `-y` | Don't ask questions |

Without `-g` the skill is installed into the current project folder only.

</details>

**Requires:** [Node.js](https://nodejs.org) (for `npx`) and any supported AI agent — Claude Code, Cursor, Codex and [70+ others](https://github.com/vercel-labs/skills#supported-agents). Nothing else.

---

## How to use it

This part is about the skill in the chat. To build in a separate window, see [Shopfloor Studio](#shopfloor-studio-build-in-a-window-of-its-own).

Open your agent in the folder of the future project and type:

```
/shopfloor I want a Telegram bot that takes repair requests for appliances
and puts them into a Google Sheet
```

Shopfloor starts **only on this command**. It never starts by itself, even if you write "just build it": it creates a repository, writes code and commits, and that should only begin when you say so.

### In Claude Code: two passes — plan, then build

A project (new or existing) takes **two chats** in the same folder:

1. **Plan.** Open a chat in the project folder. Pick the model: **Sonnet** for ordinary work, **Opus** only if the idea is big or still fuzzy. Type `/shopfloor` with your idea or a file (`/shopfloor brief.md`). Answer the questions. Shopfloor writes the spec and the task list, registers the build agents and **stops** with: *"The build agents are registered… open a new chat in this folder and type `/shopfloor`"*.
2. **Build.** Open a **new** chat in the same folder, pick **Sonnet**, type just `/shopfloor`. It picks up the plan and builds the project to the end: no questions again, the dashboard shows the progress, a report comes at the end.

Why two chats: Claude Code only sees agents that existed when the chat started, so the build cannot run in the planning chat. And a fresh chat on Sonnet is the cheaper way to build (in our measurement about half the cost of running everything on Opus).

Terminal: `claude --model opus` (or `sonnet`) → `/shopfloor …`; then a new `claude --model sonnet` → `/shopfloor`. If a chat breaks off at any point, open a new one in the folder and type `/shopfloor` — the run continues where it stopped. **Codex** works in one pass, as before.

**If the task is big, put it in a file.** A detailed description doesn't fit in one chat line, and you shouldn't cut it short: the more you tell, the less has to be guessed for you. Create a file next to the project — any name, `brief.md`, `idea.txt`, `task.md` — and describe everything in free form: what the project is, who it's for, what it must do, what you dislike about competitors, any budget and deadline constraints. Then just point to it:

```
/shopfloor brief.md
```

```
/shopfloor deep docs/idea.md but no card payments
```

The agent reads the file and takes its contents as the task; your file stays untouched, and a copy goes into `.shopfloor/` — that copy is what the result is checked against at the end. Words written after the path are added to the same task.

After that, all you do is answer a few questions at the very beginning.

The agent's first reply tells you which mode it's in and what other modes there are, and **it opens the dashboard itself** — no commands to remember, no files to look for:

```
Mode: semi-auto · depth: normal — I'll only ask what the task leaves undecided, then build the rest myself.
Dashboard is open and refreshes itself. To open it in a browser: `python3 .shopfloor/ap.py url` prints the address
Project memory — AGENTS.md (+ CLAUDE.md pointing to it).

You can switch at any time, just say:
• "fully automatic" — I ask nothing at all
• "interview me" — I go through the task with questions to the end, then build it myself
• "approve every step" — the same, plus you approve the spec and the task list
• "strictly as written" / "go deep" — less or more elaboration beyond what you said
```

Questions come in **rounds**: several at once, numbered, each with the answer the agent would pick itself. Agree with all — reply "ok"; disagree with one — "2 — a spreadsheet, the rest ok".

### Typical scenarios

| You want to… | Pass 1 (plan) | Pass 2 (build) |
|---|---|---|
| **Build a new project** | Empty folder, Sonnet (Opus for a big/fuzzy idea): `/shopfloor <idea>` or `/shopfloor brief.md`, answer the questions | New chat, Sonnet: `/shopfloor` |
| **Add a feature to an existing project** | Project root, Sonnet: `/shopfloor add CSV export, keep the API and data` | New chat, Sonnet: `/shopfloor` |
| **Find problems in a project** | Project root, Sonnet: `/shopfloor audit` (or `audit: security`) — read-only, writes `.shopfloor/audits/<date>-audit.md` | — |
| **Fix what the audit found** | Tick `[x]` the findings in the report, then `/shopfloor .shopfloor/audits/<date>-audit.md` | New chat, Sonnet: `/shopfloor` |
| **Continue after a break or a crashed chat** | — | New chat in the same folder: `/shopfloor` — it resumes where it stopped |

In **Codex** every scenario is one pass: there is no second chat. Watch progress on the dashboard the agent opens itself; at the end you get a report in plain words.

---

## Shopfloor Studio: build in a window of its own

Shopfloor works in two ways: the skill in the chat, and Shopfloor Studio, a program of its own. Both share the same rules, requirements and checks. The window and the console now say “Studio”; in the documents and commands the folder and file names stay `ide`.

| | Skill in the chat | Shopfloor Studio |
|---|---|---|
| Where | A Claude Code, Codex or Cursor chat | A program of its own, a page in the browser |
| Started with | `/shopfloor <idea>` | `ide/serve.py` |
| Who runs the build | The agent in the chat | The program: it hands tickets to the model, checks and commits |
| What you decide | You answer in the chat | You press buttons on cards |
| Models | Whatever your agent has | Claude through Claude Code; single tickets can go to DeepSeek (one tried live) |
| State | Stable release | In development, branch `ide`, window in Russian only |

<p align="center"><img src="assets/ru/ide-plan.png" width="830" alt="Studio before a build: ticket table with models, limits and feed; demonstration data"></p>
<p align="center"><sub>The plan before a build · demonstration data</sub></p>

### Why Studio exists

In the chat, one agent both runs the build and watches over the rules. In a long build its context grows, and it can skip an important step. In Studio an ordinary program keeps the order; the model only writes code and answers questions.

- **The model's word is not enough.** “Done” means nothing until Studio has run the check itself. Studio also makes the commit.
- **Stray changes show at once.** After every ticket Studio compares which files changed, and shows you edits outside the ticket's zone.
- **You decide what matters.** A paid launch, the plan and the final acceptance wait for your button.
- **Running the build costs no tokens.** Only the model's own work does; how much this saves has not been measured.
- **An interruption is not a disaster.** Studio remembers where it stopped and shows the spend and what is left of the limit.

**Which one to choose:** the skill in the chat if you need the stable version, Codex or Cursor. Studio if you want the whole build in one window and accept a version in development.

### Studio from the chat

You can also drive Studio from a chat with an agent that has a terminal (Claude Code, Codex, OpenCode). Studio runs the build itself; the agent passes the task, waits and tells you when you are needed. This is protection against a mistake, not against bad intent: a program running with your rights can do more.

**How to turn it on**

- Claude Code: copy the skill into your skills folder: `cp -r ide/claude/shopfloor-studio ~/.claude/skills/` (Studio itself writes nothing to your home folder).
- Codex and OpenCode: tell the agent to read `docs/ide/agent.md`.
- Tell the agent where the Shopfloor folder is: `ide/agent.py` lives there, not in your project, and the agent needs its full path.
- The agent starts Studio with `python ide/agent.py --project PATH start --task "…"`. It never sees the window address with its token: Studio opens the browser itself.

**What to write to the agent**

- “Build this in Studio: …”
- “What is going on in Studio?”
- “Take a second look at the result” — only when you ask; the agent says which model it is, and the feed shows whether it is the same one that wrote the code. A second look decides nothing.

**What stays with you** (the server refuses the agent, the refusal names the button):

1. a paid launch and its limits;
2. approving the specification and the plan;
3. accepting the delivery;
4. choosing Opus, Fable or Astra (there is no such button yet; when it appears it stays yours);
5. paying beyond the subscription;
6. dropping or postponing a requirement;
7. returning a failed ticket to the queue;
8. delivering with reservations.

“Start build” and “Continue” after a stop are also pressed by you. The agent may answer ordinary questions of the planning model only if you switch on “Агент отвечает на вопросы” in the window; it is off at every start, and the feed shows that the agent answered. Details: `docs/ide/agent.md`.

**Checked live:** one small build on Windows, from task to hand-over, with Claude Code as the agent. There were no live runs with Codex or OpenCode, or on Linux and macOS. **Not done:** choosing the model with a button and a second model for checking are not built.

### What Studio needs

- [Python](https://www.python.org/downloads) 3.11 or newer and [Git](https://git-scm.com/downloads) with your name and email set.
- Claude Code, signed in: `claude auth login`. A subscription is enough; Studio has no field for a key.
- The repository itself: `npx skills add` installs only the skill. Get the `ide` branch:

```bash
git clone -b ide https://github.com/mrAibo/Shopfloor.git
```

### Your first build in Studio

The button names are given as they appear in the window, with a translation.

1. **Start it** in an ordinary terminal (PowerShell, cmd, Terminal). The project folder must exist and may be empty:

   ```bash
   python Shopfloor/ide/serve.py --project "PATH TO THE PROJECT"
   ```

   The browser opens by itself. If it does not, stop and start again with `--url`: the full address is printed. It contains the access key of the window, so keep it out of chats and screenshots.
2. **First check.** The window shows what is missing and what to do. A button creates the git repository.
3. **Task.** Describe in your own words what to build, choose the planner and press «Начать планирование» (start planning). The model starts only after you allow the limits: number of launches, minutes, tokens and hours.
4. **Questions and plan.** Answer the cards, then approve the specification and the plan. You can send the plan back with a remark.
5. **Build.** The table shows which model does which ticket; you can change it for a ticket that has not started. Press «Начать сборку» (start the build) and choose: «Авто» (auto) runs the project's code without asking, «Спрашивать» (ask) asks first.
6. **Result.** Studio runs the review and the acceptance itself and asks whether you accept the result. Then it shows a report: what was done for each requirement, what is left and how to start the project.

### Give a ticket to DeepSeek (optional)

Claude always plans and checks, but DeepSeek can write the code of a single ticket through the program DeepSeek Harness (`dsh`). Only one ticket has been tried with the real DeepSeek so far, on Windows, so start with a simple one.

1. **Prepare.** `dsh --version` must work in the terminal; Studio is made for version `0.2.2-rc.1`. Put the DeepSeek key into the environment variable `DEEPSEEK_API_KEY`, or as a line `DEEPSEEK_API_KEY=…` into the project's `.env`. That file must not get into git.
2. **Choose the ticket.** Approve the plan and do not start the build. The window cannot choose DeepSeek yet, so run this in the project folder (`01` is the ticket number; on macOS and Linux use `python3` instead of `py -3`):

   ```bash
   py -3 .shopfloor/ap.py ticket 01 route --provider deepseek --model deepseek-flash --effort high --reason "simple ticket"
   ```

   The model here is only a note: `dsh` takes it from its own settings.
3. **Start.** Wait five minutes and press «Начать сборку» (start the build). Studio asks whether the project's code may go to DeepSeek. Nothing is sent without your yes.

Studio does not count DeepSeek dollars; see them in your DeepSeek account. The number of launches and the time are limited as usual.

### Stopping, limits and failures

- **Stop:** the «Остановить» (stop) button or Ctrl+C in the terminal. Closing the tab does not stop the build. Run the same command again and press «Продолжить» (continue): finished work is kept.
- **Spend:** every model launch costs money or uses your subscription limit. The window shows the spend, a forecast and what is left of the limit, and asks when less than your reserve remains. Limits are soft: one launch can exceed what is left.
- **A ticket failed or acceptance did not pass:** «Вернуть в очередь» (return to the queue) gives the ticket another try, «Сдать с оговорками» (finish with reservations) ends the build as it is. Both need your own words.
- **«state.js только что менял кто-то другой»:** something other than Studio changed the run recently. Wait five minutes.
- **A project it refuses:** the copy of Shopfloor Studio itself runs from.
- **Safety:** the project's code runs on your computer. Files outside the project and the network are not fully closed off.

All questions, the limits of the protection and the way without a browser (in Russian): [docs/ide/engine.md](docs/ide/engine.md). Plans: [docs/ide-brief.md](docs/ide-brief.md). What changed: [CHANGELOG.md](CHANGELOG.md).

---

## Continue an existing project

**Shopfloor is not limited to new repositories.** Open Codex, Claude Code or
another skill-capable agent **in the root of your existing project**, not in
the Shopfloor source repository. Make sure the skill is installed and start a
new task describing what should change:

```text
/shopfloor Extend this existing application with an export to CSV.
Preserve the current API, database, tests and user data.
```

Or write your request in a file in the project and call `/shopfloor brief.md`.
The agent first inspects the repository, its Git history and worktree,
`AGENTS.md` / `CLAUDE.md`, current stack, tests and recorded decisions.
It **reuses the existing code**, writes requirements for the *new change*,
and plans only the missing work. It does not delete, overwrite, stash,
reset or commit your uncommitted changes. It must ask before destructive
actions or changes outside the agreed scope.

If the project already has an `.shopfloor/` folder, the agent checks
`.shopfloor/state.js` **before** deciding whether to start a new run.
A completed run stays in the history; a new feature can start a new run.
To extend the **same completed run** rather than create a separate one,
the skill has a documented `reopen` path. Neither case calls for
rebuilding the project from scratch.

> **Audit an existing project.** `/shopfloor audit` (or `/shopfloor audit: security and performance`) reads the project and writes one report to `.shopfloor/audits/<date>-audit.md`, and changes nothing else: no edits, commits, installs or network access. Cheap parallel explorers each check one area (correctness, security, performance, tests, dead code, docs, dependencies), and one stronger reviewer keeps only findings it can confirm in the code with a concrete failure scenario. Each finding has an id (`A01`…) and a checkbox. Tick what to fix, then run `/shopfloor .shopfloor/audits/<file>.md`: the build takes only the ticked items. Details: [docs/shopfloor/audit.md](docs/shopfloor/audit.md).

## Resume when an agent or chat is interrupted

**Nothing restarts itself in the background.** After a crash, context limit,
closed terminal or lost chat, reopen the **same project directory** in a
new agent session and enter:

```text
/shopfloor
```

The project agent—not the user—then follows
[`phases/0-resume.md`](skills/shopfloor/phases/0-resume.md):

1. Identify the unfinished run from `.shopfloor/state.js`; read the
   project's memory (`AGENTS.md` / `CLAUDE.md`), its manifest, dated
   `*-brief.md` files, interfaces, tickets and current phase. Read
   `.shopfloor/PROGRESS.md` as additional context, not as a substitute
   for the current state. **Do not start `init` again.**
2. Run `git status --short --branch` and `python3 .shopfloor/ap.py commits`. Verify that
   completed tasks still have their actual commits. Inspect interrupted
   tasks and their pending worktrees/diffs before resetting a task's status.
   Do not discard, blindly accept or automatically commit unfinished code.
3. Restore the local Dashboard and display the current phase, next task and
   any open question. Re-run the project's established checks before
   continuing; do **not** repeat accepted tasks or previously answered
   questions. If a decision was never saved, ask only for that decision.
4. Resume from the latest **verified** point. The previous chat's hidden
   thoughts or a model tool call that never produced durable files **cannot
   be recovered**; only committed code and saved state count as evidence.

If another live session already owns the run, the agent must **stop rather
than run two writers** against the same `state.js`. Don't delete
`.shopfloor/`, edit `state.js` by hand, or run `git reset --hard` to
"fix" a resume. An agent that cannot access the project files must say so
instead of pretending to have resumed.

This is **resume of an unfinished run**; for *new work after a finished
run* use the preceding section. Read the detailed
[preflight decision table](skills/shopfloor/phases/0-preflight.md)
and [worktree recovery rules](docs/shopfloor/worktrees.md).

---

## Four modes

After `/shopfloor` you can add how closely you want to be involved. Add nothing — you get **semi-auto**.

| Mode | How to turn it on | What you're asked |
|---|---|---|
| **Fully automatic** | `/shopfloor full ...` or "fully automatic" | Nothing. At the end — a list of decisions made for you |
| **Semi-auto** *(default)* | nothing to add | Only what the task leaves undecided: usually one or two rounds of questions. If everything is clear — none |
| **Interview** | `/shopfloor interview ...`, "interview me", "ask me everything" | Every fork, plus where the idea might not work. Then it builds on its own |
| **Manual** | `/shopfloor manual ...` or "approve every step" | Same as interview, then your "ok" on the spec and on the task list |

```
/shopfloor full a landing page for pizza delivery

/shopfloor A Telegram bot for booking manicure appointments

/shopfloor manual CRM for a car repair shop, I want to approve the spec myself
```

The words `full`, `semi`, `interview`, `manual` are written without dashes. You can change the mode along the way — "switch to manual" — it applies from the next stage.

**What no mode changes:** the agent asks before anything irreversible — publishing, payments, messaging people, deleting data. And no mode turns off the check against your original task.

---

## Depth

A separate dial, independent of the mode. The mode decides **how much you're asked**; depth decides **how much is thought through for you**.

| Depth | How to turn it on | What the agent does |
|---|---|---|
| **Strict** | `/shopfloor strict ...` or "strictly as written" | Only what you wrote. No features of its own — not even good ones. Errors and empty states are still handled: without them a requirement simply doesn't work |
| **Normal** *(default)* | nothing to add | Works through the gaps that would clearly spoil the result. It may add things of its own, but each tied to one of your requirements |
| **Maximum** | `/shopfloor deep ...` or "go deep", "think it through" | Every requirement goes through the full checklist: first run, empty screen, bad input, failure, dropped connection, growth, permissions, consequences |

```
/shopfloor strict a feedback form, exactly as I described

/shopfloor deep an online ceramics store

/shopfloor full deep a marketplace for craftspeople
```

Word order doesn't matter, both settings are optional. Like the mode, depth can be changed along the way: "less improvising" or "think it through more".

**One rule holds at every depth:** anything the agent adds on its own is tied to one of your requirements and listed separately in the final report. A feature not tied to anything gets cut.

---

## Reference — what it should look like

If there are sites, apps or texts the result should resemble, say so when the agent asks during the briefing. They go into `reference.md` and are handed to the agents that build what you will see: the interface is made "like that one" from the start, not adjusted afterwards. The agent never passes off its own taste as yours — a reference only ever comes from you.

---

## Two things Shopfloor does differently

### Your task doesn't get lost along the way

The usual problem with building "from a description": you dictate a big brief, then come questions, a spec, tasks, code — and at the end half of what you asked for just isn't there. Not because anyone refused, but because at some step it stopped being mentioned.

Shopfloor's first move is to split your text into **numbered requirements** and write them down word for word. From then on each requirement has a status, and every stage has a check:

- after the spec — no requirement is left without a section;
- after the split — every requirement has a task, **and every task has a requirement** (this catches work nobody ordered);
- at the end — **blind acceptance**: a separate agent gets only your original text and the finished project, not the spec. It checks the result against your words, not against a retelling. If it and the tracker disagree, you'll see that in the report.

**Only you can drop a requirement.** The agent may suggest deferring one — it may not strike it out. Silence doesn't count as cancelling.

### What you didn't think of is thought through for you

In a brief you describe how things work when everything goes well. You don't describe what to show on an empty screen, what happens when the connection drops, what happens if someone presses "send" twice, or what a person sees on the very first run. That's not an oversight — it's just not the level at which people describe a task.

Thinking this through is a large part of Shopfloor's value, and you set how much of it happens with [depth](#depth). At normal depth the agent closes the gaps that would clearly spoil the result; at maximum depth it runs every requirement through the full checklist. Some things it decides itself (an error message, sensible limits); where the decision really is yours, it turns it into a question.

At maximum depth one requirement from the brief unfolds into several worked-out scenarios — as many as it really has sides. That's the difference between "works in the demo" and "works".

---

## Progress is always visible

`.shopfloor/dashboard.html` **opens by itself** at the very start of the build — nothing to find or launch. If the agent can show a page inside its own window (for example, the side pane in the Claude app), the dashboard opens there and everything stays in one window; otherwise in your browser. In a narrow pane next to the chat it gets denser: the same blocks, without the giant numbers. Works offline. While the build runs, the page pulls fresh numbers every ten seconds — without reloading, so your scroll position and selected text stay put; the ⟳ arrow at the top refreshes at once. Next to it are the theme (light / dark) and language (RU / EN) switches; until you touch the theme, the dashboard follows your system.

**The header — what's happening, in one sentence.** Blue: the build is running — "2 of 6 tickets done, 3 more in progress", which tickets are being written, which are in review, and how long until done including review and acceptance. Orange: **the build is waiting for you** — briefing questions, your "ok" on the spec in manual mode, a decision before an irreversible step; the browser tab says "● Waiting for you", and the build clock is stopped meanwhile. Green: done — what you now have and what you need to do to run it for real. Under the sentence — eight stages from preflight to acceptance: passed, current, skipped.

**Build progress — every state has its own colour.** Green — task done, striped orange — being written, teal — in review, purple — back from review for repair, red — failed, dashed — waiting its turn. Under a repair or review bar it says why. Tasks are grouped into waves: you can see what runs in parallel and what the next wave is waiting for.

**Your words.** Every requirement from the brief — as your quote, with what became of it: done, in progress, needs your data, deferred, dropped by you. Deferred items and placeholders show the reason. This is Shopfloor's main promise — nothing disappears quietly — and here you can check it with your own eyes.


| Block | What it shows |
|---|---|
| **Requirements** | How many of your requirements are closed. Tasks can be 100 % done while the brief is at 70 % |
| **Checks G1–G4** | The brief is fully read · the spec lost nothing · every requirement is in a task · blind acceptance. A check gets its tick when it passes |
| **Feed** | The latest events in words: task done, sent to review, back for repair, the plan adds up. The best answer to "is it alive?" |
| **Needed from you** | Keys for `.env`, placeholders standing in for your data, decisions made for you |
| **Tests and time** | How many tests are green; working time without idle time and without waiting for your answer |
| **In the report** | Blind acceptance and its disagreements, open questions, review notes with their place in the code |

Even when the project is small and built as a single task, the dashboard is filled the same way: stages, requirements, tests, commit and placeholders. If the session drops, type `/shopfloor` with no words — the agent restores the state from files and picks up where it left off.

---

## The project remembers itself

The usual trouble with the second session: the agent opens a finished project and spends half an hour figuring out what was built here — on your money. Shopfloor fixes that with a project description file at the root — `AGENTS.md`.

The file appears **right away**, before the first line of code: the name, the run commands. After that only what was actually learned along the way goes in — the real check command, pitfalls already stepped on, a new environment variable. At the very end a separate agent reads the **finished code** (not the spec — otherwise the description would talk about plans) and writes pointers: how to run it, where things live, where it hurts. For a big project the architecture goes into `docs/architecture.md`, and decisions with their reasons into `docs/adr/`.

| | |
|---|---|
| Which file | `AGENTS.md` — read by Claude Code, Codex, Cursor and other agents. Next to it goes a `CLAUDE.md` with a single line `@AGENTS.md`: without it Claude Code skips `AGENTS.md` if there's another `CLAUDE.md` somewhere up the folder tree |
| You already have your own `CLAUDE.md` or `AGENTS.md` | Shopfloor **doesn't touch it**. At the end it suggests what to add — new commands, variables, pitfalls — and asks whether to apply it. In fully automatic mode the suggestion just stays as a file |
| Size | Proportional to the project, and short: every line of this file is read in every future session |
| Your text | Everything you wrote is untouchable. Shopfloor writes only inside its own markers |

---

## How it works

The main principle: **the order is the product**. Code is written in the second-to-last phase; everything before it is finding out what exactly to build, everything after is proving that's what got built.

| Phase | What happens |
|---|---|
| **Preflight** | Project folder setup, `.gitignore`, instruments — the dashboard opens right away |
| **Requirements** | Your text → numbered requirements, word for word |
| **Briefing** | Questions in rounds, only on real forks; first come the ones the project can't be built without: payments, hosting, access |
| **Spec** | Requirements unfold into worked-out scenarios |
| **Plan** | The spec is cut into tasks — or not, if the job is small — and laid out in waves: what can be built at the same time, and what only in order |
| **Development** | One task = one separate agent with a clean memory, one commit; independent tasks run in parallel |
| **Code review** | At the end, always — the whole build: match with the brief and the spec, code quality, security. Earlier and on its own — only the first task the rest build on, and tasks about sign-in, keys, money and deleting data; that check runs alongside and never holds the build |
| **Acceptance** | A separate agent installs the project from scratch in a clean copy, runs it and checks the result against your original task; the project description for the future; the report |

### On splitting into tasks

Every task is a separate agent that has to get into the project from scratch: read the contracts, study the code, figure out the stack. That's expensive. So Shopfloor splits by the volume of code, not by "the smaller, the safer": one agent writes about 3,000 lines, tests included.

| Volume | How many tasks |
|---|---|
| Up to ~3K lines — a landing page, a form, a script, a list of edits to an existing project | **one.** One agent builds it all in one pass, like a plain dialogue |
| ~3–6K | 2 |
| ~6–18K | 3–6, one per ~3K lines |
| ~18–36K | 7–12 |

More than 12 is not allowed: the work is split into two runs. Fine-grained splitting doesn't buy reliability, it buys spend.

The other end has a limit too. Every step of an agent re-reads its whole context from the cache, so a task gets more expensive per step the longer it runs. About 3,000 lines is roughly 300–400K tokens of context: past that, a fresh agent is cheaper than a long one.

### On development

| What Shopfloor does | Why |
|---|---|
| Each task is done by a separate agent | It doesn't get confused by accumulated context and doesn't break what worked |
| Passes the contracts of earlier tasks to the next agent | Otherwise task six reinvents what task three built |
| Independent tasks run in parallel, several agents at once | Waiting in line for things that don't depend on each other is hours wasted |
| One commit per task | Your rollback points |
| Tasks sharing files run one after another | Otherwise two agents overwrite each other's work |
| A full check after every task — tests, types, linter | A regression costs a minute, not an evening |
| Routine tasks go to a cheaper model, the foundation and risky ones to a strong one | You pay for the strong model where it makes a difference |
| Review at the end; on its own only the foundation and a narrow list of risks — in parallel, without stopping the build, and at most one re-check | Review used to eat up to half the spend, and a check after every task held it for 15–40 minutes; the defects worth catching earlier live in the foundation and in sign-in, keys, money and deletion code |
| Fixes after review are made by the same agent that wrote the code | It remembers why the code is the way it is; someone else fixes the symptom and breaks the cause |
| The main conversation writes no code at all — it only hands out work and checks it | Its context is one for the whole run and never refreshes: every diff read on task two gets in the way on task eight |
| A failed task — a retry, then an attempt another way | If that fails too, the agent stops and explains in plain words |
| A plan that diverged from the code is corrected out loud | If it turns out along the way that the plan doesn't work, the agent fixes the plan and tells you in one line — instead of quietly building something else |

### Spending less

- **Main session model.** For ordinary work, just start `/shopfloor` on Sonnet. Opus is worth it only for a complex or fuzzy idea, and then in three steps: (1) start `/shopfloor` on Opus and let it run through briefing, spec and plan; (2) when the plan is ready, open a **new chat in the same folder** with Sonnet selected (desktop app: model picker; CLI: `claude --model sonnet`, or `/model sonnet` before typing); (3) type `/shopfloor` there — the run resumes at the build from the files in `.shopfloor/`, and the new chat starts with a small context. Leave the old chat idle. Shopfloor offers this at the end of the plan phase. In a strict Claude Code run the new chat is **required**, even on Sonnet: the build agents Shopfloor registers at the end of the plan are visible to Claude Code only in a new session, so the plan chat stops there. The main conversation lives through the whole run and re-reads its growing context at every step, so it is the biggest cost. In one small measured run (3 tickets, Claude desktop app, OpenTelemetry estimate) the main session on Opus was about 1.40 USD and all three subagents together about 0.054 USD, roughly 96 % of the estimate; a second run (2 tickets, terminal CLI, Opus) came to about 1.20 USD. These are `cost.usage` estimates, not subscription charges, from two small runs; larger projects shift the share toward subagents. An A/B of the same 3-ticket run with the main session on **Sonnet** came to about 0.68 USD instead of about 1.45 USD on Opus — about 53 % less. Details: [measuring-cost.md](docs/shopfloor/measuring-cost.md).
- **Budget.** `python3 .shopfloor/ap.py budget --tokens N` stops new tickets from starting once the known input and output tokens reach N.
- **Measure.** `python3 skills/shopfloor/tools/measure-run.py <project dir>` reads the Claude Code logs; the dashboard shows token usage too.
- **Keep tasks big.** Don't ask for a review after every task, and avoid parallel runs in one shared tree: they cost more than they save.
- Model routing applies to subagents only, not to the model you chose for the main session.

Where the route comes from, for Anthropic, a one-file zone and a ticket without a size estimate (size up to 900; `docs` = docs-only zone, `sensitive` = for example `src/auth/`). The planner's class and risk decide; the six weights are only a manual estimate for `route --scores`.

| zone | class | risk | profile | model | effort |
|---|---|---|---|---|---|
| code | mechanical | normal | cheap_code | haiku | high |
| code | mechanical | high | strong | sonnet | high |
| code | ordinary | normal | balanced | sonnet | medium |
| code | ordinary | high | strong | sonnet | high |
| code | complex | normal | strong | sonnet | high |
| code | complex | high | critical | sonnet | xhigh |
| sensitive | mechanical | any | strong | sonnet | high |
| sensitive | ordinary | any | strong | sonnet | high |
| sensitive | complex | any | critical | sonnet | xhigh |
| docs | mechanical | normal | cheap_code | haiku | high |
| docs | mechanical | high | strong | sonnet | high |
| docs | ordinary | normal | cheap_read | haiku | low |
| docs | ordinary | high | strong | sonnet | high |
| docs | complex | normal | strong | sonnet | high |
| docs | complex | high | critical | sonnet | xhigh |

---

---

## When to use it, and when not

**A good fit if:**

- you describe what you need and expect a finished result;
- you're not a programmer and won't read specs and code;
- "just build it", "build it end to end", "don't ask unnecessary questions";
- you want to approve the spec and the task list but not deal with the process — that's manual mode.

**Not a fit if:**

| Situation | What to do instead |
|---|---|
| You want to write code together, line by line | Work with the agent directly |
| The task is an edit in one file | Just ask for it |
| The idea is bigger than one project and the end goal is unclear | Settle on the goal first |

---

## Keys, passwords and access

Shopfloor **never asks for keys, tokens or passwords** — only which service you want to use and whether you have an account there.

- the question will be "do we take payments via Stripe or PayPal?", not "send me the key";
- the code gets a variable name — `STRIPE_SECRET_KEY`, and you put the value into `.env` yourself;
- `.env` goes into `.gitignore` right away;
- the report lists the variables still to fill in, by name, without values.

If you do send a key in the chat, it **won't end up in any file**: before anything is written, all your text goes through a filter that recognises Stripe, GitHub, AWS, Google and Slack keys, Telegram tokens, JWTs and connection strings. The file gets `[REDACTED:STRIPE_SECRET_KEY]` instead of the value, and you get a warning — a key that has been in a chat should be revoked and reissued.

---

## What Shopfloor never does

- writes code before there is a spec;
- strikes out your requirements — only you can;
- makes up facts about you: prices, texts and addresses stay visible placeholders, not plausible lies;
- asks you to check tasks, their size or the code;
- runs two tasks in one agent's memory;
- leaves payments, access and hosting for the finish;
- asks for or stores your keys and passwords;
- installs or downloads anything without your knowledge.

---

## Updating and removing

**Only `update` updates.** Don't reinstall the skill with the command from "Installation" — that one is for the first install; updating has its own command:

```bash
npx skills update shopfloor -g
```

The `-g` flag is for a global install. For a project install, run the command without the flag in that project's folder.

If you'd rather not open a terminal, paste this to your agent:

```
Update the Shopfloor skill to the latest version. Run in the terminal:

npx skills update shopfloor -g

If it says everything is up to date but the version is still old, reinstall:
npx skills remove shopfloor -g -y && npx skills add mrAibo/Shopfloor --skill shopfloor -g -y -a <put yourself here: claude-code, cursor, codex>

When you're done, tell me in one line what was updated and remind me to restart the session.
```

See what's installed, and remove:

```bash
npx skills list
```

```bash
npx skills remove shopfloor -g
```

**If the skill behaves like an old version.** `update` compares the source version, not the files on disk: if the local copy was edited or got corrupted, it says "everything is up to date" and does nothing. The fix is a reinstall:

```bash
npx skills remove shopfloor -g -y && npx skills add mrAibo/Shopfloor --skill shopfloor -g -y -a claude-code
```

For the agent to see the new version, **restart the session** — skills are loaded at startup.

### How to know a new version is out

At the start of every build Shopfloor compares its version with this repository and, if a new one is out, tells you in one line, with the command to update. What changed is in [CHANGELOG.md](CHANGELOG.md). The skill never updates in the middle of a build.

The check is one request to GitHub per build, sending no data at all; without internet it stays silent. To turn it off: the environment variable `SHOPFLOOR_NO_UPDATE_CHECK=1`.

---

## What's in the repository

```
skills/shopfloor/
├── SKILL.md                    ← orchestrator: phase order, gates, rules that are never broken
├── phases/                    ← phase rules, read one at a time, when the phase begins
│   ├── 0-modes.md              modes and depth, the opening message
│   ├── 0-preflight.md          repository setup
│   ├── 0-resume.md             resuming an interrupted build
│   ├── 0-instruments.md        dashboard: launch, and one command per event
│   ├── 0-memory.md             choosing the project memory file
│   ├── 1-manifest.md           brief → requirements, secrets filter
│   ├── 2-briefing.md           questions in rounds, reference
│   ├── 2-adversarial.md        where the idea might fail — in interview mode and at maximum depth
│   ├── 3-spec.md               the spec and how deep to work it out
│   ├── 4-plan.md               splitting into tasks by volume, waves, who gets review and which model
│   ├── 4-plan-strict.md        strict Claude Code run: registering agents, a new chat — only in that mode
│   ├── 4-plan-opus.md          Opus offer — only when `opus propose` lists candidates
│   ├── 5-subagents.md          executor agents and the contracts between them
│   ├── 5-strict.md            strict routing, isolated tasks, host controller — only in those modes
│   ├── 5-sequential-host.md    the `--sequential-host` fallback — only in that mode
│   ├── 5-repair.md             repair and failure — only when a task came back not clean
│   ├── 6-review.md             targeted review and the review of the whole build
│   ├── 8-final.md              blind acceptance and the report
│   ├── 9-memory.md             the project description and decisions
│   ├── rationalizations.md     excuses and red flags — a check, not an instruction
│   └── dashboard-template.html the ready-made dashboard with the logo built in
├── prompts/                   ← material for subagents, not for the orchestrator
│   ├── executor.md             how to write code and tests, what to return
│   └── review.md               what the reviewer judges by: three axes and security
└── tools/
    └── ap.py                   build bookkeeping: state, dashboard, server — one command per event

ide/                             ← Shopfloor Studio: build in a window (`serve.py`) or in the console (`run.py`)
docs/shopfloor/design.md         ← why it's built this way, with measurements
tools/measure-run.py             ← measuring a real run from Claude Code logs
CHANGELOG.md                     ← what's new, by version
```

The agent reads the `phases/` files one at a time, only when the matching phase begins — so its memory always holds exactly what's needed right now. Everything needed only in rare cases — repair, resuming, stress-testing the idea — lives in separate files and isn't opened until that case comes up. The reasons behind the decisions live in `docs/`, not in the instructions: the agent doesn't need them, and paying for them would happen at every step.

It's all plain markdown. You can open it and read it: [skills/shopfloor/SKILL.md](skills/shopfloor/SKILL.md).

The test suite has <!-- tests:count -->2312<!-- /tests:count --> `unittest` tests (`python3 -m unittest discover -s tests`); the number is filled in by `skills/shopfloor/tools/test_count.py --write`.

---

## License

Inspired by the [original Shopfloor project](https://github.com/nick-vels/skills); this fork is developed independently. The original copyright notice is retained in [MIT LICENSE](LICENSE) as required by its terms.
