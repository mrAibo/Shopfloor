# Интерфейсы и правила проекта

Полная проверка: `python tools/run-tests.py`

Один файл тестов: `python -m unittest discover -s tests -p test_ide_rights.py`. Python 3.11+, только стандартная библиотека. На этой машине интерпретатор — `py -3`.

## Команды-генераторы

| Имя | Команда | Файлы |
|---|---|---|
| tests-count | `python skills/shopfloor/tools/test_count.py --write` | `AGENTS.md`, `README.md`, `README.ru.md`, `README.de.md` |

## Правила проекта (из «Договорились»)

- Гейты, слепую приёмку, подписи, guard, строгий режим, `spend_guard.py`, `codex_dispatch.py`, `gui_bridge.py`, правила Opus и Fable не менять. `dropped` ставит только пользователь. `main` в `origin` — только по его слову.
- Исполнитель не коммитит. **Ни исполнитель, ни его тесты не запускают `claude`, `codex`, `dsh` и `ide/probe.py --execute` с настоящими программами:** платный запуск делает только пользователь. Разрешены `--help` и `--version`.
- Навык (`skills/`) от `ide/` не зависит: ни импорта, ни упоминания как условия.
- В отслеживаемых файлах нет путей машины (`tests/test_no_machine_data.py`). Тесты работают во временных папках; настоящие `~/.claude`, `~/.gitconfig`, `~/.shopfloor` не читают и не пишут: `HOME`, `USERPROFILE`, `GIT_CONFIG_GLOBAL`, `SHOPFLOOR_HOME` подменяются.
- Имена папок и переменных — из `brand.py`. Пути и зоны сравниваются по целым сегментам. Файлы тасков — через `run_core.ticket_files`. `state.js` — только через `state_io`.
- Тесты, копирующие `ap.py` в свою папку, копируют и новые модули, которые он подключает.
- Тест на новый код сначала красный. Windows и Linux: CI гоняет обе, 3.11 и 3.13.
- Комментарии и тексты — по-русски, коротко, имена — по-английски; стиль соседнего кода. Лишних слоёв, настроек и «на будущее» не добавлять.
- Страница: HTML, CSS, JavaScript без библиотек и CDN; текст модели и проекта на страницу только через `textContent`, не `innerHTML`. Все подписи — в `ide/page/strings.ru.js`. Страницу проверять в браузере, а не только тестом шаблона.
- Порядок тасков: 01 → 02 → 03 → 07 → 04 → 05 → 06.
- **После посадки 01 остановиться** (слова пользователя): `ap.py ask action --note "запусти py -3 ide/probe.py --execute --only и и пришли вывод"`, сказать это в чате и не начинать 02, пока вывода нет. Пробу запускает только пользователь.

## Границы, решённые в спецификации

### Защита субагентов (T01)

- `claude_stream.command(...)` добавляет `--forward-subagent-text`.
- `claude_stream.ModelGuard(opus_main=False, opus_sub=False)`: `check(event) -> str | None` — причина остановки словами. Смотрит `init.model`, `message.model` (по `parent_tool_use_id` — субагент), `tool_use_result.resolvedModel` / `modelsUsed` / `status == "remote_launched"`, ключи `result.modelUsage`; отработавший субагент, чью модель ничего не назвало, — тоже причина. Отклонённый или не запустившийся вызов (ошибочный `tool_result`, ни сообщения с его `parent_tool_use_id`, ни события задачи, ни `agentId`) причиной не является.
- `rights.decide`: `isolation: remote` — deny (рядом с `fork`).

### Сервер и страница (T02)

- `ide/serve.py`: `main(argv, browser=webbrowser.open) -> int`; `python ide/serve.py --project ПУТЬ [--port N] [--url]`. Адрес с токеном в консоль — только с `--url`. Ctrl+C убивает процессы всех открытых сессий модели. Модуль называется `serve`, не `server`.
- `ide/web.py`: `Hub` — тот же договор, что `console.Console` (`say`, `ask`, `text`), плюс `choose(question: dict) -> str | None`; `emit(kind, data) -> int`, `since(seq) -> [event]`, `answer(card: int, value: str) -> bool`, `close()`. `make_server(hub, app, token, port=0)`; `app` — объект с `state() -> dict` и `action(name, data) -> dict`.
- Запросы: `GET /`, статика из `ide/page/`, `GET /api/state`, `GET /api/events` (SSE, `Last-Event-ID`), `POST /api/answer`, `POST /api/action`. Всё, кроме статики, — только с `?t=<токен>`; `POST` — ещё `Origin` и `application/json`. Образец — `make_server` в `ap.py`.
- `Engine(project, human, find=None, clock=time.time, stop=None)` — подпись не меняется.

### Ограды сессии (T03)

- `ide/plan.py`: `digest(project) -> str` (исходные таски, `spec.md`, строки проверки), `approve(project)`, `approved(project) -> bool` — запись в папке IDE.
- `ide/manifest_guard.py`: `rows(base) -> list`, `violations(before, after, words, approved) -> [str]`, `restore(base, before, ids)`; `words` — только набранное пользователем.
- Ожидание хук читает из `state.js` на каждый запрос; `rights.Scene` несёт ответы пользователя парами (вид ожидания, `since`).
- `rights.Scene` получает `readable: tuple = ()` и `scratch: str = ""`; роли `planner` и `review` пишут только `.shopfloor/`, `docs/`, `AGENTS.md`, `CLAUDE.md`, `CONTEXT.md`, `.gitignore`, `.env.example` и `scratch`.
- `executors.Task` получает `add_dir`, `readable`, `scratch`; `Claude.run(..., choose=None)`.
- `watch`: сверка сессии планировщика и ревью — те же снимки, изменения в разрешённых им путях не считаются.

### Первая проверка и окно планирования (T07)

- `ide/firstrun.py`: `check(project, find=None) -> [(name, ok, todo)]`, в том числе `user.name` и `user.email` у git.
- `ide/plan.py`: `skill_copy(folder) -> (add_dir, skill_dir)`; `Planning(project, human, …)` — задача, ходы, карточки ожиданий. Один ход сессии — один запуск из разрешения `plan`, следующий — `--resume`.
- Запись о сессии в папке IDE: роль, id сессии, неотвеченная карточка, набранные ответы; пишется до показа карточки. Ревью (T05) пользуется ею же.

### Таблица плана (T04)

- `ide/views.py`: `plan_rows(project) -> [dict(id, title, difficulty, model, effort, advised_model, advised_effort, reviewer, reason, status)]`.
- `run_moves.route_ticket(base, ids, model=, effort=, reason=, planned=True)` — обычный прогон, только `pending`, пишет маршрут без профиля; иначе `RunError`. `ap.py` не меняется.
- Запись из окна идёт через движок (`Engine`), под снимком — после сверки: запись мимо него движок считает чужой.

### Ревью и сдача (T05)

- `ide/review.py`: `point(engine, ident)`, `land_run(engine)` — сессии роли `review`, запуски из разрешения `build`; F-таски ведёт цикл движка. В `manual` ожидание `accept` закрывает только IDE по кнопке (`run_core.answer`); `answered` по нему и `finish` без него от сессии — deny.

### Результат и слова (T06)

- `views.ticket_detail(project, ident) -> dict(files, diff, tests, commit)`, `views.report(project) -> dict`, `views.open_file(project, path)`.
- `ide/words.py`: `apply(app, kind, ident, text)`, `kind` — `drop | reset | finish`; пустой текст — отказ.

## Построено

### T01 — защита субагентов

- `claude_stream.ModelGuard(opus_main=False, opus_sub=False).check(event) -> str | None`; `claude_stream.blocks(event) -> list[dict]`.
- `executors.claude.session_files(task, folder) -> (Scene, Path)` (прежняя `_settings`).
- Стоп по модели: `Outcome.ended="crash"`, `reply=None`, причина словами в `text`.
- `rights.decide`: `Agent` с Opus — deny и при `scene.opus`; незнакомое семейство модели у `ModelGuard` — тоже стоп.
- `probe.py`: пункт «и», папка `i`, предел $0.50.

### T02 — сервер и страница

- `serve.main(argv=None, browser=webbrowser.open) -> int`; `serve.App(project, hub, find=None, clock=time.time)`: `state()`, `action(name, data) -> {"ok", "error"?}`, `shutdown(wait=20)`; `serve.ACTIONS = ("build", "stop", "return", "restore")`.
- `web.Hub()`: `say`, `feed`, `ask(question, options) -> str`, `text(question) -> str`, `choose(question) -> str`, `emit`, `since`, `wait`, `answer`, `open`, `close`, `stop: threading.Event`, `last`. После `close()` ждущие `ask`/`text`/`choose` бросают KeyboardInterrupt до `open()`.
- `web.make_server(hub, app, token, port=0)`; `web.ROUTES`, `STATIC`, `KINDS = ("say","feed","card","answered","run")`, `BODY_MAX`, `clean(value)`.
- Поля событий, запросов и `state()` — `docs/ide/protocol.md`: новое поле, событие или кнопку вносить и туда (тест сверяет).
- `Engine(..., stop=None)`: `stop` (threading.Event) прерывает вопросы, запуск, проверку и переход к следующему таску, код 130; `Engine.left`, `engine.WAITS`, `human.feed` — ход агента. Вопрос агента человеку идёт через `Engine._agent_asks`; `choose` к сессии ещё не подключён (T03/T07), ему нужна такая же обёртка.
- Подписи страницы — `window.STRINGS` в `ide/page/strings.ru.js`; кириллица в `app.js`, `index.html`, `style.css` вне комментариев роняет тест.

### T03 — ограды сессии

- `plan.digest(project)`, `plan.approve(project)`, `plan.approved(project) -> bool`, `PlanError`. Запись — `<папка IDE>/approval.json`; `approve` отказывает, пока есть `armed.json`.
- `manifest_guard`: `rows(base)`, `violations(before, after, words, approved)` (`Violation` — str с `ident`), `restore(base, before, ids)`; ход: `begin(project)` до запуска, `check(project)` после хода и первым после перезапуска; `heard(project, text, question=None)`, `put_back(project, shown)`, `confirm(project, shown, text)`, `GuardError`. Хранилище — `<папка IDE>.run/manifest.json`. Новая строка сразу `dropped` требует слов в «Основании».
- `rights.Scene(root, cwd, role, checks=(), words=(), opus=False, answers=(), readable=(), scratch="")` — поля `waiting` нет; `rights.waiting(root) -> (вид, since) | None`; `IDE_WAITS`, `ROLE_PATHS`. Пока ожидание открыто без ответа, из ap.py проходят только `AP_READ`.
- `executors.Task(..., answers=(), add_dir=None, readable=(), scratch="")`; `scratch` не в `~/.shopfloor`. `Claude.run(task, launch, ask=None, feed=None, stop=None, choose=None)`. Ответ на `AskUserQuestion` при `briefing` сам разрешает `answered`; для `action` и `stop` пару передаёт IDE через `Task.answers`.
- `watch.take(project, home, role="executor")`; `compare`/`restore` прежние. Правки кода проекта ролью planner/review — `Changes.ask`, код в `.shopfloor/` — `Changes.fatal`.
- Для T07: разницу длиннее 400 строк или со скрытым секретом кнопкой «принять» не принимать.
- После ремонта: `rights.decide` отказывает в `ap.py ask <вид>` при открытом и отвеченном ожидании того же вида (сначала `answered`); снимок planner/review хранит `prefix`, `skipped` — пути от проекта.

### T07 — первая проверка и окно планирования

- `plan.Planning(engine.Engine).run(plan={"task","model"} | repo=True | return_ticket | restore)`; `plan.record(project)`, `plan.current(project, run)`, `plan.skill_copy(folder)`.
- `firstrun.check(project, find) -> [(name, ok, todo)]`, `firstrun.repo(project)`.
- `Hub.survey(questions, taken)`, `Hub.approve(question, option|None, docs)`, `Hub.ask(question, options, docs)`.
- `Permits.grant(..., opus=False)` — opus только для plan; `Launch.opus`. `Executor.run(..., choose, survey, opened)`.
- Кнопки `check`, `repo`, `plan`; в `/api/state` — `phase`, `checks`, `repo`, `planners`; `tokens` и `usd` бывают null.
- Оговорки: консольный `ide/run.py` собирает без утверждения плана; план из чата с замечанием возвращают в чате.

### T04 — таблица плана и запуск

- `views.plan_rows(project) -> [dict(id,title,difficulty,model,effort,advised_model,advised_effort,reviewer,reason,status)]`; `views.COLUMNS`.
- `run_moves.route_ticket(base, ids, model=, effort=, reason=, planned=True)`; `route_to(..., planned=False)`.
- `engine.route(state, tk, text) -> (model, effort, opus)`; `engine.advice(text) -> (model, effort)`; `engine.defaults(state) -> limits`; `engine.Routes(): lock, pending {(run_id, ticket): (model, effort)}`; `Engine.routes`, `Engine.limits`, `Engine.write_routes()`.
- `POST /api/action {"name":"route","ticket","model","effort"}` -> ok | bad-request | started | текст отказа движка; `{"name":"build","limits"?:{runs,minutes,tokens,usd,hours}}`.
- `/api/state`: у тасков `difficulty, model, effort, advised_model, advised_effort, reviewer, reason, pending{model,effort}|null`; `choices{models,efforts}|null`; `limits{...}|null`.
- Отложенная правка строки живёт в памяти окна.

### T05 — ревью, приёмка, сдача

- `review.point(e)`; `review.land_run(e) -> bool` (True — появились F-таски); `review.settle(e)`, `review.due(e, state)`, `review.opened(project, run)`, `review.cut(project, state)`, `review.defaults(state)`, `review.landed(project, run) -> {result, report} | None`.
- `engine.is_fix(ident)`; `engine.defaults(state, more=0)`; `plan.record/current(project, run, role="planner")`; `plan.drop_room(path)`.
- Права: роль `acceptance`; в `manual` `finish` из сессии закрыт без ответа `accept`. Записи `<IDE>.run/review.json`, `acceptance.json`.
- `/api/state`: `landed`, `waiting.here`; новая карточка `approve` «Принять сдачу» (только `manual`); новых действий в `/api/action` нет.
- После ремонта T05: `Scene.round`, `Task.round: int = 0`; ревью не делает `finish`, `tests`, `ticket … done|review|repair`; `blind` — пока `blindRounds < round`; у `acceptance` всё, что было бы «спросить», — «нельзя», кроме одной простой команды запуска внутри копии; `review.json`: `was`, `landing`, `kept`; `/api/state` `landed` = `{result, report, caveats}`.

### T06 — результат и слова пользователя

- `GET /api/ticket?ticket=NN` → `{files, diff, tests, commit}`; `POST /api/words {kind: drop|reset|finish, ident, text}`; действие `open {path}`.
- `/api/state.report` = `{requirements:[{id,quote,status,why}], empty, start, by_user} | null`.
- `views.ticket_detail(project, ident)`, `views.report(project)`, `views.open_file(project, path)`, `views.ViewError`; `words.apply(app, kind, ident, text)`, `words.Said(plan.Planning)`; `review.drop(e, ident, prompt)`, `review.land_as_is(e, words)`; `report.md` обязан иметь раздел «**Запустить:**».
- После ремонта T06: `manifest_guard.dropping(project, ident, words)`, `left(project)`, `forget(project, back=False)`, `violations(before, after, words, approved, drops=())`; `review.drop(e, ident="", words="", prompt="")`, `review.replan(e)`; на Linux без VS Code — `views.EDITORS`, не `xdg-open`.
- После второго ремонта T06: отмена снятия только пока ход не начинался; `manifest_guard.forget(project)` без `back`; `review.replan` удалена.
