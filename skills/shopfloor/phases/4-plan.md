# Phase 4 — Plan

`ap.py stage plan`. Cut the spec into tickets, each built by its own subagent in a fresh context.

**Every ticket boundary is a cold start** — 60–80K tokens of context in a new repo, well over 100K in a large existing one, before a line is written, plus your own turns to launch and land it. **Fewer, denser tickets beat more, thinner ones** — but only down to what one context can hold. Measurements: `docs/shopfloor/design.md`.

## Size — read from the volume of code, never from the length of the spec

**One executor builds about 3,000 changed lines, tests included** — past that its context gets heavy and every step costs more than the last.

**Estimate the volume first**, from the spec and, in existing code, from `notes.md`: screens, endpoints, tables, flows, and how much existing code each changes. One line to yourself — «~8K строк: чат ~3K, приглашения ~2K, лимиты ~1,5K, остальное ~1,5K» — then:

| Volume | Tickets | Tier |
|---|---|---|
| **up to ~3K lines** | **one** — one executor gets the whole spec and builds it in one fresh context. No waves, no point review | **T0** |
| ~3–6K | 2 | **T1** |
| ~6–18K | 3–6, one per ~3K | **T2** |
| ~18–36K | 7–12, one per ~3K | **T3** |
| more | **not allowed** — split into two runs | |

**T0 is the default for a list of edits in existing code** — eighteen fixes across a codebase are usually under 3K lines, however many files they touch; the whole-branch review checks the result. A `deep` spec for a landing page is still T0. State volume, tier and count in one line to the user; `ap.py set tier=T2`.

## How to cut

- **Each ticket is a narrow but complete path through every layer it touches** — data, logic, interface, tests. When it lands, something works end to end that did not before.
- **The shell, the schema, the shared primitives are ticket 01, alone.** Nothing parallelises with it.
- Groundwork that makes later tickets easy goes early. Tickets closing `R` go before tickets closing only `A`.
- Number from `01` in dependency order; each ticket names what it depends on.
- **The size test.** Merge neighbours that together stay under ~3K lines, even ones that would fly side by side — a little clock time for a whole cold start. Split only a ticket past ~3K lines, or one with a long debugging loop ahead (an unfamiliar integration).
- **The payback test:** its executor would spend more flying in than building → merge it into its neighbour. **The neighbour test:** under three acceptance criteria and the same files as an adjacent ticket → a checklist item there.
- **The merge pass**, mandatory, before any file is written: merge adjacent tickets on the same files, thin tickets with a natural parent, and chains where A alone demos nothing. 12 tickets for ~18K lines is T2 cut too thin. A wide change below is the one chain the merge pass leaves alone.

## A wide change — new beside old

In existing code a requirement can change **one shared thing that many zones use** — rename a field, change the money type, split a name, swap a library. A vertical slice never turns green on it (every untouched zone breaks), and one ticket for all of it overflows its executor. Cut it in three steps, each green on its own:

1. **Expand** — the new thing appears **next to** the old one, which keeps working: both fields, data copied and kept in sync; the new function, the old one delegating to it. `Ревью: да — фундамент`, `сильная`.
2. **Migrate** — one ticket per zone moves its callers to the new thing; unmoved zones stay green, and tickets on different zones fly in one wave. Criterion: «в `<зона>` не осталось обращений к `<старое>`».
3. **Contract** — once nothing calls the old thing, it is removed. Dropping a column with user data is `Ревью: да — удаление данных`.

Every ticket of the chain carries the same requirement. Use it only when the change crosses more zones than one ticket owns; a shared thing used in one zone is an ordinary ticket, and a new project never needs it.

## Waves and zones

**`wave = 1 + max(wave of what it depends on)`**, no dependencies → wave 1. Then **split each wave by zones**: two tickets writing the same files cannot fly together — the later one moves to the next wave. Every ticket names its **zone** — the directories and modules it owns, tests included. Waves are *discovered* in the dependency graph, never manufactured by splitting a ticket; a wave of one is normal. A written wave number is never renumbered — a real re-cut is told to the user in a line.

## Review and model — decided per ticket, here

**Review** — whether the ticket gets a point review after its commit (`phases/6-review.md`). It never holds up the build. **Every ticket is reviewed once at the end anyway** with the whole branch; a point review is only for what is worth catching earlier.

- `да — фундамент` — ticket 01 when later tickets build on it, and the expand step of a wide change. Nothing else.
- `да — <риск>` — a ticket whose **own code** is: sign-in, passwords, sessions, 2FA; keys and secrets; money; deleting or migrating user data. Only checking permissions inside an ordinary feature is not a risk ticket — marking all of those is how a run reviews 12 tickets of 15.
- `нет` — most tickets. **At T0 the one ticket is `нет` too**: the whole-branch review is its review.

**Model AND reasoning effort are automatically calculated for EVERY ticket in Phase 4 (planning), not guessed by the executor at launch.** The legacy header `**Модель:** сильная/обычная` is a description and never overrides the calculation. The route is chosen by **your assessment, not by words in the ticket text**: the router does not search the body for «токен», «ключ» or «algorithm». You write three header lines: `**Класс:** механический|обычный|сложный`, `**Риск:** обычный|высокий` and `**Причина класса:** <одна фраза, до 200 знаков>`. Ask yourself, per ticket: (1) is it a pattern edit with known commands (механический), ordinary new logic (обычный), or a design problem — races, a protocol, a tricky algorithm, an unclear criterion (сложный)? (2) is its **own code** sign-in, keys, money, signatures, deploy, deletion or migration of user data (`**Риск:** высокий`; a ticket that merely *mentions* a token is not)? (3) what is the one phrase that justifies the class — it is printed in `routing.reason` and on the dashboard? The router reads the headers and the zone: `высокий` gives risk 10, `сложный` lifts the algorithm score, `механический` keeps the cheap band; `обычный` and a ticket without a class in a code zone (not docs-only) score at least `balanced` (Sonnet), never Haiku; a sensitive zone, matched by whole path segments and exact file names, not by substring (`gate_sign`, `claude_agent_guard`, `model_router`, `state_io`, `gate.key`, `auth`, `payments`, `migrations`, `secrets`, `.env`; `author` and `secretary` are not), is a floor the class cannot lower, and a docs-only zone is risk 0. `ap.py check-plan` refuses a ticket without `**Класс:**` or `**Причина класса:**` (or a reason over 200 characters); `**Риск:**` defaults to `обычный`. Fix tickets `F<n>` are exempt: they are built strong. `ap.py route --scores` still replaces the assessment. Spend history of earlier runs (`report-run`) is advice for these questions, not an input of the router. The provider (`openai` for Codex, `anthropic` for Claude Code) comes from the actual host, not from the orchestrator's model.

After `ap.py tickets` and `ap.py check-plan`, compute the whole ticket matrix **with one command**:

```bash
# Advisory plan, no model calls, no native profiles or host entitlement claims:
python3 .shopfloor/ap.py plan-models --provider openai

# Only after host capability discovery genuinely supports model + Effort selection:
python3 .shopfloor/ap.py plan-models --provider openai \
  --capabilities .shopfloor/model-capabilities.json --apply
```

- The deterministic `model_router.py` scores algorithm (25), coupling (20), uncertainty (15), context (15), tests (15), risk (10), picks `cheap`/`balanced`/`strong` and the **exact model + reasoning Effort** from the provider policy; critical risk can force `strong`. See [adaptive routing](../../../docs/shopfloor/model-routing.md).
- `plan-models` saves `plannedRouting` on each ticket and returns JSON: ticket, category, score, model, Effort, reason, `ready/blocked`. Without capabilities it is **advisory only**: no agent launched, no false host verification. With `--apply`, **all** tickets must be supported **and the latest G3 `check-plan` snapshot must match the current requirement contract, ticket bytes and manifest statuses**; a missing, failed or stale G3 blocks application before any profile is created. Re-run `tickets` / `check-plan` and inspect changes — never bypass the guard.
- Applied route, unsupported GUI and `--sequential-host`: read `4-plan-strict.md`.
- **No machine paths in tickets or `spec.md`:** sample paths go through `<scratchpad>` and `<repo>`, never an absolute path of the user's machine. `ap.py tickets` refuses a ticket or `spec.md` with such a path and names the file and line. A published `done` ticket whose meaning changed stops `tickets` with the command `ticket NN accept-edit --note "…"`; line endings, BOM and trailing spaces do not count as a change.
- No automatic Astra/Fable/Opus, no inheriting the expensive parent model, no model call or paid API tokens during the plan. Changed tasks require republishing tickets, rechecking G3 and recalculating routes; retries with changed risk/complexity require reapproval.
- Rebalance independent ticket sizes against cold-start cost; one ticket does not imply several reviewers.
- **«Haiku-таски».** Mechanical work is cut out into its own small tickets: clear instructions do not appear by themselves, the planner has to cut them. A ticket is a Haiku ticket (`**Класс:** механический`; the router gives it the `cheap_code` profile, Haiku at high effort) only when **all four** hold: one zone; up to ~150 changed lines; every acceptance criterion is a command with a known result; the interfaces it touches are already written down in `interfaces.md`. A rename across one module is the model example; anything that needs a design decision, touches sign-in, keys, money or deletion code, or has a vague criterion is not. **Cold-start threshold:** a Haiku ticket is still a cold start (see the top of this file) — never cut one off merely to make it small; if its executor would spend more flying in than building, merge it into its neighbour like any other ticket. A Haiku ticket that comes back red is retried once, then escalated once to Sonnet: `ap.py ticket NN retry --cause tests --escalate` (`docs/shopfloor/retry-policy.md`).
- **No ticket only verifies.** A ticket whose whole job is «подтвердить готовность», «прогнать полную проверку», «убедиться, что всё работает» is forbidden: the per-ticket checks, the whole-branch review and the blind acceptance already do it. Every ticket changes or creates something that did not exist; a verification step is a criterion inside the ticket that built the thing.
- **Opus is the user's call, never the router's.** After `plan-models` run `python3 .shopfloor/ap.py opus propose` (it only prints). Empty list → nothing more; otherwise read `4-plan-opus.md`.

## The ticket file

`.shopfloor/<dir>/tickets/NN-<slug>.md`. `ap.py` reads the header lines — keep their names:

```markdown
# 03 — Приём заявки от клиента

**Требования:** R01, R01.1, A01
**Зависит от:** 01, 02
**Зона:** `src/bot/` · `tests/bot/`
**Волна:** 2
**Ревью:** нет
**Модель:** обычная
**Класс:** обычный
**Риск:** обычный
**Причина класса:** новая логика диалога, не правка по образцу

## Что должно заработать

Клиент пишет боту, отвечает на три вопроса — что сломалось, адрес, телефон —
и получает подтверждение с номером заявки.

## Из брифа, дословно

> «принимает заявки на ремонт техники»

## Разделы спецификации

Истории 1–5, Решения §2 и §4.

## Критерии приёмки

- [ ] Диалог из трёх шагов доходит до подтверждения
- [ ] Номер заявки уникален и виден клиенту
- [ ] Незаполненный телефон даёт понятную ошибку, а не падение
```

- **The verbatim brief quotes are load-bearing** — they guard a fresh context against reinterpretation, and the point reviewer judges the Manifest axis from them.
- **Every criterion is checkable and false at the commit the executor starts from** — the executor proves each one red before building it (`prompts/executor.md`).
- No file paths or code snippets except a structure prose states worse — a schema, a state machine.
- `Зависит от` lists ticket numbers only — `01, 02`, or `—`.

## Before the first ticket flies

**`interfaces.md` carries more than Phase 3's boundaries.** Add the project rules an executor cannot derive: stack and versions; how to install, run, and **one check command** — tests, types and lint together — plus how to run a single test file (ticket 01 creates the check command if the project has none); what must not be touched. Two things `ap.py` reads, so keep their shape: a line **`Полная проверка: `<command>``** (the same check, one line; a ticket may carry its own **`Целевая проверка: `<command>``** — then `land` runs that, and the full check runs on `stage review` and in `finish` if targeted landings happened; `ap.py ticket NN land` runs it and counts the tests in its output: unittest, pytest, cargo, jest, vitest, mocha, `node --test`, `go test -v` — for Go the `-v` is required), and, when the project has files a command rewrites (a test counter, a formatter, code generation), a section **«Команды-генераторы»** — a table `Имя | Команда | Файлы`, one row per command, the files it rewrites; `ap.py chore <name>` runs it and commits only those files (a row you add is a row nobody has to put into a ticket). The check runs without `*_API_KEY`, `*_TOKEN`, `*_SECRET`: one it needs goes in a line **`Переменные проверки: `NAME``**. **Ticket 01 installs every dependency «Решения по реализации» names**; any other comes back as `BLOCKED` (`phases/5-repair.md`).

## Gate G3, publishing, and the plan commit

`python3 .shopfloor/ap.py tickets` publishes every ticket to the dashboard and moves their manifest rows to `in-ticket`; `python3 .shopfloor/ap.py check-plan` is the gate. It checks both directions — every live requirement in some ticket, every ticket tracing to a requirement — and that every ticket has a zone and a wave, waves respect dependencies, and no two tickets in one wave write the same zone. Each `!` line is a plan defect: fix the ticket files and run both again. A passing G3 binds the exact wording/rationale of manifest requirements and every planned ticket file; if they change afterwards, a fresh `check-plan` invalidates earlier G1/G2/G4 approvals: inspect the changed specification, redo coverage and blind acceptance — a renewed G3 alone is **not** permission to finish. Fix tickets of the whole-branch review (`tickets/F<n>-*.md`, Phase 6) are not part of this contract: `check-plan` after creating one does not reset G1/G2/G4 and does not erase `blind`; changing an ordinary ticket or a requirement still does.

**Then the plan commit** — the run's first, the base every later diff is measured from. Run the redaction gate over `.shopfloor/` (`phases/1-manifest.md`), then commit exactly the files this skill wrote so far — never anything else in the tree:

```bash
git add -A -- .shopfloor .gitignore AGENTS.md CLAUDE.md .env.example && git commit -qm "Shopfloor: план сборки" --trailer "Shopfloor-Run: <папка>" -- .shopfloor .gitignore AGENTS.md CLAUDE.md .env.example \
  && python3 .shopfloor/ap.py set baseCommit="$(git rev-parse --short HEAD)"
```

Omit from both lists any missing file, and the memory file if it is the user's own. `<папка>` is `dir` without `--wip`, the same in every commit of the run.

A ticket that exists only in the dialogue is not a ticket — the user sees a summary of files already on disk.

## Showing the plan

**Parallelism gets one line, and only if true**: «6 тасков в 4 волны, часть пойдёт параллельно».

- **semi, interview** — one screen, one plain line per ticket saying what the user can do when it lands, then «Показываю план и начинаю. Скажи "стоп", если что-то не так» — and start. Never promise a countdown you cannot hold.
- **Forecast** — if `ap.py plan-models` printed `forecast`, add it as one line on the screen, as the estimate it is; no key, no line.
- **full** — the same screen as a notification.
- **manual** — a gate: `ap.py ask plan`, then technical detail, granularity and order discussed, an explicit «ок» (the chat, or the dashboard button — `ap.py await`) before Phase 5.

**Strict Claude Code run** (`strictRouting` on Claude Code): read `4-plan-strict.md` — Phase 4 ends there with a required new chat.

**Handoff after the plan commit (every mode, not strict, not T0).** Right after the plan screen and before `stage build`, run `python3 .shopfloor/ap.py handoff`. Code **3**: the chat's context is over the threshold (`SHOPFLOOR_CONTEXT_HINT`, 150000) and the plan is committed — say the one line it prints, run nothing else, and **end the loop**: the next `/shopfloor` in a new chat resumes at the build (`phases/0-resume.md`, «Plan approved, build not started»), and this chat stays idle (one writer per run). In the new chat the preflight may report «the run is going on in another window» (fresh `updatedAt`, live server): answer «продолжает новое окно» — this chat writes nothing more. Code **0**: go on. Code **1**: the resume would lose something (no `baseCommit`, plan not committed) — fix that first, never stop on it. In **manual** the «ок» on the plan comes first.

**Cost hint — plan here, build in a fresh chat (only on a strong model, never at T0, never in a strict Claude Code run).** At T0 — one ticket — there is no hint at all, not even a mention of a new chat; a strict Claude Code run gets the required step above instead. One line after the plan screen, in the user's language. **manual** (offer, answered by the «ок»): «План готов. Дешевле собрать в новом чате на Sonnet в этой же папке — выбери модель, напиши `/shopfloor`, сборка продолжится с этого места. Или продолжим здесь.» / "Plan ready. Cheaper: open a new chat in this folder on Sonnet and type `/shopfloor` — it resumes at the build. Or continue here." **semi, interview, full** (information only, never a new stop or wait): «Дешевле собрать на Sonnet: скажи «стоп», открой новый чат в этой папке на Sonnet и напиши `/shopfloor`.» If the user takes it, this chat stays idle — one writer per run (`phases/0-resume.md`).
