# Phase 8 — Acceptance

`ap.py stage final`. Three isolated subagents, one question each. The blind checker and the ADR agent go out **in one message**; the memory agent after the blind checker returns — it needs the commands the checker proved.

**Model authorization applies to all three.** For each, write a small role-specific Markdown routing brief outside `tickets/` and call `model_router.py` with verified host capabilities (and explicit six-factor scores if needed). Never spawn without a ready verdict or let the host inherit Astra/Fable from the main session. **Ordinary Claude Code run only:** router answer `blocked` with exactly `No verified host capabilities` → launch the agent, passing that answer's `model` and `effort` in the call. Any other `blocked` reason = no spawn; strict runs, Codex, the Fable/Astra ban and Opus approval are unchanged. Memory/ADR normally need a cheap model; blind acceptance may need balanced or strong by risk. Strict Claude Code: no new brief — use `roleAgents` from Phase 4 (`5-host-claude.md`). Ordinary Claude Code run: the blind checker is `shopfloor-acceptance`, the memory and ADR agents are `shopfloor-executor` (they write files), each with `model` and `effort` passed in the call.

| Agent | Question | Receives | Never receives |
|---|---|---|---|
| blind checker | что из брифа сделано | the brief files, the repository | `spec.md`, `manifest.md`, tickets, plan items (`planFact`) |
| ADR *(T2+)* | почему сделано именно так и как здесь называются вещи | `spec.md`, `manifest.md`, `interfaces.md`, `notes.md` | the repo |
| memory | как этим пользоваться завтра | the repo, the memory file, `interfaces.md`, the tier, the commands the checker ran | `spec.md`, tickets |

## 1. Blind acceptance — gate G4

Every earlier check measured the build against the spec — your paraphrase of the brief. **So this check does not get the spec.**

It receives every `*-brief.md` in `dir`, oldest first, **whole, `## Дополнения` included**, and the repository. `.shopfloor/` is committed and sits right there, so **the prohibition goes in the prompt**:

> Прочитай приложенные файлы брифа — это задача, которую поставил заказчик,
> по порядку дат. Разделы «Дополнения» — сказанное по ходу работы, часть задачи
> наравне с основным текстом; при расхождении верно более позднее. Не открывай
> `.shopfloor/` — ни спецификацию, ни манифест, ни таски. Не вызывай скиллы
> и не запускай своих агентов. Ничего не отправляй наружу: ни писем, ни
> сообщений реальным людям, ни оплат, ни публикаций — если сценарий до этого
> доходит, остановись на шаге перед отправкой и запиши, что дальше не проверял.
>
> **Склонируй репозиторий во временную папку** (`git clone <репозиторий> <tmp>`)
> и работай там: поставь зависимости с нуля по тому, что лежит в репозитории.
> Если для запуска нужен `.env`, скопируй его в клон, не открывая. Всё, что
> в клоне не поднимается, а в рабочей папке поднималось бы, — находка:
> незаписанная зависимость, незакоммиченный файл, шаг, который знает только эта машина.
>
> **Запусти проект** и пройди основной сценарий так, как прошёл бы заказчик.
> Не поднимается или сценарий обрывается — главная находка, первым пунктом.
> Запустить нельзя вообще (нужен аккаунт, ключ, внешний сервис) — скажи прямо,
> что помешало, и не выдавай чтение кода за проверку.
>
> По каждому требованию из брифа: реализовано / частично / нет — и одна строка,
> где это видно. Выполнено формально, а по сути не работает (данные
> сохраняются, но пользователю не показываются) — «частично». Не смог проверить
> запуском — «не подтверждено» и что помешало.
>
> Отдельно верни **команды, которыми ты поднимал проект, и их результат** — дословно:
> их ждёт агент, который пишет память проекта.
>
> Не оценивай качество кода, не предлагай улучшений, не ищи оправданий — только факт.

**Then compare its verdict with the manifest:**

| Manifest | Blind | Meaning |
|---|---|---|
| `done` | реализовано | agreed |
| `done` | **частично / нет** | 🔴 **drift** — the manifest is wrong. A ticket, or a line in the report; never an edit of your own |
| `done` | **не подтверждено** | 🔴 — the rule below |
| `placeholder` | частично | expected — confirm the stub is visible, not an invented fact |
| `dropped` / `deferred` | нет | expected — in the report as not built |
| `deferred` / `placeholder` row, or a spec line under «Вне рамок» | частично / нет | **known**, not 🔴: into the report as known, no round 2 for it |
| — | реализовано, но не из брифа | scope that grew without a parent — reported |

**Not confirmed by the checker = not `matched`.** A `done` requirement the checker answered «не подтверждено» (it could not launch the project) is a 🔴 `--mismatch`, whatever your own run or test shows. If only the launch was blocked, there is no `F2`: round 2 goes to a fresh checker, told how to launch. Still not confirmed → it stays in `--mismatch`, and «Что нужно от тебя» gets a line: what is unconfirmed and what blocked the launch.

**At most two rounds, and no third look.** Round 1 is this acceptance. A 🔴 goes to one round of fixes (the G2-style fix tickets, `F2`), then **one** re-check by a fresh blind checker, then the report. `ap.py` counts the rounds (`blindRounds`, cap `BLIND_ROUNDS = 2`) and refuses a third `blind`. In the brief's words: «один круг исправлений, потом отчёт, третьего взгляда нет». What is still 🔴 after round 2 goes to the report as it is, in «Открытые вопросы». Judge by the brief, not by the spec.

**Round 2 asks only about the mismatches.** A fresh checker again — never the one of round 1 — that still does not see `spec.md`, `manifest.md` or the tickets. It gets the brief files **whole** and the repository as in round 1, plus **the list of the requirements round 1 answered «частично» or «нет» or «не подтверждено», in the brief's own words** (not manifest ids). Its prompt is the round-1 prompt up to the cloning paragraph, and in place of the per-requirement paragraphs it says:

> Это повторная проверка. Склонируй репозиторий заново во временную папку — новый
> клон, не тот, что был в прошлый раз, — поставь зависимости с нуля и **пройди
> основной сценарий один раз**. Не поднимается — это расхождение, даже если его
> нет в списке ниже: назови его первым пунктом.
>
> Затем проверь **только** эти требования из брифа, в его словах: <список>.
> По каждому — реализовано / частично / нет и одна строка, где это видно;
> не смог проверить запуском — «не подтверждено» и что помешало.
> Остальное не перепроверяй и не оценивай. Не открывай `.shopfloor/`, не вызывай
> скиллы, ничего не отправляй наружу — как и раньше.

**Screenshots for the blind checker (prototype, off by default).** Only when `SHOPFLOOR_BLIND_SHOTS=1` is set: before the checker goes out, take pictures of the built page with `python3 .shopfloor/shots.py --url URL --out DIR [--width N --height N]` (headless Chrome/Edge; exit 0 prints one file path per line, exit 2 means no browser — go on without pictures) and hand the files over: the checker clones the repository afresh, so keep the folder **outside the clone** and give its path in the checker's prompt (or commit the files explicitly). `--url` is the built app page (a served address or a built `.html`), never `.shopfloor/dashboard.html`, the spec or the manifest. The checker still never receives `spec.md`, `manifest.md` or the tickets. Without the flag nothing changes (`docs/adr/0030`).

Round 1's verdict on every other requirement stands. Record round 2 the same way — `ap.py blind checked=K matched=J --mismatch "…"` with `K` = the listed requirements + 1 for the main scenario, one `--mismatch` per one still 🔴 (or the scenario that did not come up) — and `ap.py` merges the two rounds: `checked` stays as in round 1, the mismatches are the ones left after round 2, `rounds` keeps both. It refuses `K` above round 1's mismatches plus one, without writing; `reopen` clears both rounds.

Record it in one call — `ap.py blind checked=N matched=M --mismatch "…" --mismatch "…"`, one `--mismatch` per 🔴. Hiding a drift is the failure. **A build nobody has launched is a build nobody has seen work** — if it cannot run here at all, that goes to «Что нужно от тебя», not into the accepted column.

## 2. Memory and ADRs

**Read `phases/9-memory.md` before spawning them** — Moments 3 and 4 there are their whole brief, glossary included. When the memory file is the user's own, the memory agent writes `memory-proposal.md` instead of touching it.

## 3. The final report

Run the check once more first, truncated, and record it — `ap.py tests N/M`. Then write in the user's language, plain, no jargon.

**Build it from the files, re-read now, never from memory** — your context is now the most polluted of the run: a `deferred` requirement turns «done», a placeholder vanishes, an unordered `A##` looks asked for.

| Section | Read from |
|---|---|
| Решения, принятые за тебя *(full: first in the report)* | `manifest.md` — every `ASSUMPTION` |
| Готово | **the blind checker's verdict**, not the manifest's `done` rows |
| Что нужно от тебя | `placeholder` rows + `state.js` → `debt` + what the blind checker could not launch |
| Что не вошло | `deferred` and `dropped` rows, with their quotes |
| Что я добавил сверх заказанного | `state.js` → `additions`, checked against the spec's `A##` |
| Что пошло не по плану | every `D##` row, every failed ticket |
| Что осталось после ревью | `state.js` → `report`; the line «план: N из M» — `phases/8-plan-fact.md` |
| Открытые вопросы | `state.js` → `blind`, and `coverage` → `items` that ended up not built; if `landedWith` is set, its `problems` |
| Opus *(only with `opusApproval`)* | which tickets and roles ran on Opus (`ap.py opus status`) and what it cost: `measure-run.py` for the run, as the actual figure — the extra cost over Sonnet is not measured, say so |
| Расход и время | `state.js` → `spend` (orchestrator and subagent tokens) and the stage minutes; run any `ap.py` command first so `spend` is fresh; no money — the log has no prices |
| Память проекта *(only when the file is the user's)* | `memory-proposal.md` — one question: «Предлагаю дополнить твой `CLAUDE.md`: N пунктов — применить?»; in full, only a line naming the file |
| Запустить / Где что лежит | `memoryFile`, `briefFile`, the commands the memory agent verified |

```markdown
## Готово

<Что теперь работает — 3–6 строк обычным языком, от лица пользователя.>

**Запустить:**
    npm install && npm run dev
Открыть http://localhost:3000

## Что нужно от тебя

1. Впиши в `.env` — `TELEGRAM_BOT_TOKEN`, `GOOGLE_SHEETS_ID`. Образец — `.env.example` рядом.
2. Замени заглушки: цены и тексты писем. Сейчас там видимые метки `[ВПИШИ]`, не выдуманные значения.

## Что не вошло

| Что | Почему |
|---|---|
| Уведомления на SMS | ты сказал «SMS не надо, только телега» |

## Что я добавил сверх заказанного  ← таблица «Что добавил | Ради чего»
## Что пошло не по плану  ← таблица «Что не сработало | Как сделано»

## Открытые вопросы

<Расхождения слепой приёмки — прямо, без смягчения.>

## Где что лежит

- Описание проекта для следующего раза — `AGENTS.md` в корне
- Что осталось и о чём договорились — `.shopfloor/PROGRESS.md`: мелкие правки можно делать в обычной сессии, она прочитает его сама
- Почему сделано именно так — `docs/adr/`, словарь проекта — `CONTEXT.md` (если проект крупный)
- Прогресс и цифры — `.shopfloor/dashboard.html`
- Твоя задача, требования, спецификация — `.shopfloor/<папка сборки>/`
```

- **Заглушки и пустые переменные — обязательный раздел**, даже пустой: «всё заполнено».
- **«Что не вошло» пишется всегда**, даже когда вошло всё — одной строкой.
- **Секреты — только именами.**
- **Не приукрашивать.** Упавшее, недоделанное, найденное расхождение — прямо, с тем, что нужно для починки.
- Без диффов, имён файлов кода и названий тестов. Any other empty section is omitted.

## 4. The progress file

`.shopfloor/PROGRESS.md` — where the work stands at landing: the next run reads it first (`phases/0-preflight.md` §5), a plain session because the memory file says to (`phases/0-memory.md`). **You write it, from files re-read now**, never from memory of the dialogue. Rewritten whole at every landing; preflight already read the previous one into `carried.md`. If the run used Opus (`opusApproval`), the «Договорились» line about Opus is updated: «Opus — по подтверждению пользователя: таски …, роли …» (the quote from `opus status`); without approval the line says Opus is off.

```markdown
<!-- shopfloor:progress -->
# <Название проекта> — что осталось

Последняя сборка: `.shopfloor/<папка>/` — <итог одной строкой>.

## Договорились — не пересматривать

- «SMS не надо, только телега» — R03, отказ пользователя

## Не доделано

- Корзина — отложена: «корзину потом» (R08)

## Известные баги

- Даты в уведомлениях в двух форматах — `src/notify.ts`

## Правки без Shopfloor

<!-- дата — что — почему; пишет обычная сессия, следующая сборка разбирает -->
```

| Section | From |
|---|---|
| Договорились | `dropped` rows with their quotes; lasting preferences from the briefs' `## Дополнения`; assumptions the user confirmed; `carried.md` → «Договорились» still true. **Not** what an ADR already holds — a pointer at most |
| Не доделано | `deferred` rows with their quotes, failed tickets, `coverage` items not built; from `carried.md`, everything this run did not take |
| Известные баги | 🔴 blind mismatches, `state.js` → `concerns` and `report` left unfixed; from `carried.md`, those this run did not fix |
| Правки без Shopfloor | empty: each entry from `carried.md` moved to «Договорились» or «Не доделано», or is gone (a fix git holds needs no line) |

Placeholders and empty variables are not repeated here (they are in «Что нужно от тебя» and `.env.example`). An empty section reads «—». One thought per line, with the requirement number where there is one; the whole file under about sixty lines — past that it is a tracker backlog, and the report says so in one line.

## 5. Landing

**Before landing:** `finish` refuses any open `blockingFindings` (including those from `ticket NN repair --note`), legacy `repairFindings` without blocker reconciliation, and resolved fixes whose commits left Git history. Resolve with `ap.py blocker resolve --id BNN --commit SHA --tests N/0 --note "independent re-review verdict"` — only when the fix commit, passing tests and independent review really exist. Nonblocking `concerns` and `report` entries stay reportable, not blocking. `finish` also checks requirements and tickets against the verified G3 plan and all gates, and independently revalidates the plan. If it reports a stale or missing G3 contract (including an unfinished 2.3-dev run resumed from before this check existed), run `ap.py check-plan`, investigate unowned/duplicate requirements or changed tickets, and redo G1/G2/G4 if the plan changed. The fix tickets `F<n>` of the branch review are outside this contract: they alone neither make it stale nor reset the gates, so after them `check-plan` is not a reason to land with caveats — that stays the user's call (`finish --by-user`). Never just rewrite `state.js` or mark a new requirement `done` to bypass this gate.

**manual only — accepting the delivery**, between steps 1 and 2 below (the files are written, `finish` is not run yet): show the user the report of section 3, `ap.py ask accept --note "принять сдачу"`, then `ap.py await`. The «ок» in the chat or the «Принять сдачу» button on the dashboard (code 0) lands the run; code 3 — ask once in the chat. Not in semi, interview or full: their course does not change. The button is not the user's words for a landing with caveats (`finish --by-user`).

In this order, so the report names paths that exist:

1. The memory file (or its proposal), the ADRs, the glossary and the progress file are written.
2. **Landing with caveats.** `finish` refuses on a problem it cannot let through (a forged gate, a blocker). On the ones the user may waive it prints them: a gate G1–G4 not passed, a ticket that is not `done`, a `done` ticket without a commit or with a commit outside HEAD, no successful full test run, open manifest rows (a G4 mismatch after two blind rounds is not asked about: it lands as a caveat by itself; `concerns` are not checked by `finish`). Show the user those lines and ask. Only their words allow it: `python3 .shopfloor/ap.py finish --result "…" --by-user "<цитата пользователя>"` — this writes `landedWith`, and the dashboard header reads «Сдано с оговорками» with the list. Never pass `--by-user` on your own. The quote does not touch the manifest: open rows stay in their status and go into the report as caveats, and only the user can set `dropped`. Otherwise:
   `python3 .shopfloor/ap.py finish --result "<одна строка: что теперь есть>"` — closes every stage, sets `finishedAt`, renames `<dir>--wip` to `<dir>` with `git mv`, closes the run's row in `.shopfloor/README.md`, and stops the server twelve seconds later, after the page fetched the final picture. A `!` line about the rename (name taken, index dirty): leave it — the suffix is cosmetic.
3. **The final commit** — exactly what this skill wrote since the plan commit, never the rest of the tree, where the user may have work of their own:

   ```bash
   git add -A -- .shopfloor AGENTS.md CLAUDE.md docs/architecture.md docs/adr CONTEXT.md GLOSSARY.md .env.example .gitignore \
     && git commit -qm "Shopfloor: сборка сдана" --trailer "Shopfloor-Run: <папка>" -- .shopfloor AGENTS.md CLAUDE.md docs/architecture.md docs/adr CONTEXT.md GLOSSARY.md .env.example .gitignore
   ```

   Omit from both lists any missing path, and the memory file if it is the user's own. **The subject stays exactly «Shopfloor: сборка сдана»** — the next run and every plain session find the landing by it. `git status` afterwards: a changed file outside everything any ticket owned is not committed by you — it goes in the report as «осталось незакоммиченным».
4. The report.

The dashboard freezes the final numbers inside the page and reopens by double-click. Say nothing about any of this.
