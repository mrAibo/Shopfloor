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

## Границы, решённые в спецификации

### Ядро (T01), `skills/shopfloor/tools/`

`process_containment.py`
- `run_contained(cmd, *, timeout, env=None, cwd=None, text=None, on_line=None, stop=None) -> CompletedProcess` — прежние вызовы работают как раньше. `text` — на вход; `on_line(строка)` — stdout по ходу; `stop` — `threading.Event`: взведён — потомки завершены, `Stopped(ContainmentError)`. Возврат — по концу самой программы; потомки завершены и при успехе.
- `OwnedJob` без изменений договора.

`land_guard.py` (новый, без печати)
- `check_env(base, state) -> (env, removed)` — окружение проверки и имена убранных.
- `clean_env(allowed=()) -> (env, removed)` — то же без прогона; им пользуется IDE.
- `allowed_names(text) -> [имя]` — строка «Переменные проверки: `A`, `B`» из текста `interfaces.md`.
- `snapshot(project) -> dict` — только отпечатки, пригоден для JSON; из git зовёт лишь `config --list` и `rev-parse`.
- `changes(project, before) -> [строка]` — что изменилось словами, значения скрыты по §2.5; пусто — то же самое.

`run_core.RunError(message, code=None, step=None, commit=None)`. Шаги: `проверка`, `вне зоны`, `сверка`, `состояние`, `состав коммита`, прежние имена шагов `land`.

`run_land.py`
- `land_ticket(base, ident, message, timeout=10, verify=None, own_state=False, **fields)`; `verify() -> причина | None` зовётся сразу после проверки (до git) и после коммита.
- `finish_landed(base, ident, commit, timeout=10, verify=None, own_state=False) -> [строка]`.
- `note_built(base, ident, text, timeout=10) -> None`.

### IDE (T02–T04), `ide/`

Подключает ядро через `sys.path` (`skills/shopfloor/tools`), как `ide/probe.py`. Каждый модуль импортируется и как файл из `ide/`, и из тестов.

`shell.py` (T02) — разбор командной строки, вынесенный из `probe.py`: `split(command) -> [Link(words, targets, op)]` или `None`, если непонятно.
`rights.py` (T02) — единственный файл правил:
- `Scene(root, cwd, role, checks=(), waiting=False, words=(), opus=False)`; роли `planner`, `review`, `executor`.
- `decide(scene, tool, data) -> Decision(verdict, reason)`; `verdict` — `allow | ask | deny`.
- `session_settings(role, hook_command) -> dict` для `--settings`; `project_rules(project) -> Rules(allow, hooks_off)`.
`hook.py` (T02) — хук `PreToolUse`: stdin JSON → stdout JSON, решение `rights.decide`; обстановка — JSON-файл из аргумента. Любой сбой — «ask».

`claude_stream.py` (T03) — весь обмен с Claude Code, вынесен из `probe.py` (`Child`, `Session`, `run_cli`, `child_env`); `probe.py` пользуется им.
`permits.py` (T03): `Permits(home, run)`: `grant(kind, runs, minutes, tokens, usd, hours)`, `take(kind) -> Launch` или `PermitError`, `close(launch, usage)`, `left(kind) -> dict`.
`executors/__init__.py` (T03): `REGISTRY`, `get(name)` или `ExecutorError`; `executors/base.py`: `Task`, `Outcome(ended, session, usage, reply, text)`, `parse_reply(text) -> Reply | None`; `executors/claude.py`: `probe()`, `command(task)`, `run(task, launch, ask, feed, stop)`, `usage(event)`, `outcome(events)`.

`home.py` (T03): папка IDE для проекта — `brand.home()/ide/<отпечаток пути>`; `closed(project)` — список закрытых папок `closed.txt`.
Файлы ключей (T02, spec §4.12): `.env`, `.env.*` кроме `.env.example`, `*.pem`, `*.key`, `gate.key`, `id_rsa`, `id_ed25519`, всё в `~/.shopfloor`, `~/.ssh`.

`journal.py` (T04): `Journal(home)` — файл `journal.jsonl` в папке IDE; `add(event, **fields)` дописывает строку JSON и сбрасывает на диск; `read() -> [dict]` (оборванная последняя строка пропускается); `unfinished() -> dict | None` — запуск с началом `start` без конца `end`.
`watch.py` (T04, spec §3): `take(project, home) -> dict` — снимок: сверка git из ядра, `HEAD`, `.claude/`, `.shopfloor/`, папка IDE; копии файлов `.shopfloor/` кладутся в папку IDE; `compare(project, home, before) -> Changes(ask, fatal, commits)` — строки словами без значений секретов; до него git только `config --list` и `rev-parse`; `restore(project, home, before) -> [путь]` — вернуть `.shopfloor/`, появившееся сначала скопировать; `approval(lines) -> str` — отпечаток согласованных строк проверки (§3.6). Пока идёт исполнитель, IDE в свою папку не пишет: снимок берётся после записи о начале и списания запуска.
`aside.py` (T04, spec §6.9): `changed(project) -> [(статус, путь)]`; `put_aside(project, home, ident) -> папка` (копия, сверка копии, только потом чистка дерева); `restore(project, home, ident) -> [путь]`; отказ словами — `AsideError`. Зовутся только после чистой сверки `watch`.
`engine.py` (цикл), `console.py`, `run.py` (команда) — T05. Человек — один объект с методами `say`, `ask(вопрос, варианты)`, `text(вопрос)`: консоль или подделка в тесте.

Швы тестов: путь к программе — функция поиска (поддельный `claude` на Python); человек — объект; папка IDE — `SHOPFLOOR_HOME`; часы — параметр. Больше ничего.

## Обмен с Claude Code (сверено с исходником claude-agent-sdk-python, живьём — пункты г, д, ж пробы)

`claude -p --input-format stream-json --output-format stream-json --verbose --permission-prompt-tool stdio --permission-mode manual --setting-sources project --strict-mcp-config --model … --effort … --max-budget-usd … --settings <json>`; продолжение — `--resume <session_id>`. Флаг `--effort` проверить по `claude --help`.
- Нам: строки JSON `system/init`, `assistant`, `user`, `result` (`subtype`, `session_id`, `total_cost_usd`, `usage`, `modelUsage`), `system/task_started|task_notification|task_updated`.
- Запрос: `control_request` / `can_use_tool` (`tool_name`, `input`); ответ `control_response` с `behavior` `allow` + `updatedInput` или `deny` + `message`. Остановка хода — `interrupt`. Первым шлётся `initialize`.
- Хук `PreToolUse`, ответ: `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny|ask","permissionDecisionReason":"…"}}`; ничего не напечатано — решают обычные правила.
- `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` выключает и память проекта: её путь называется в задании.
- Конец хода, пока живы фоновые субагенты, промежуточный; разбор уже есть в `Session`.

## Построено

### T01, построено
- `process_containment.run_contained(cmd, *, timeout, env=None, cwd=None, text=None, on_line=None, stop=None)`; `Stopped(ContainmentError)`.
- `land_guard.clean_env(allowed=()) -> (env, removed)`; `check_env(base, state)`; `allowed_names(text) -> [str]`; `snapshot(project) -> dict`; `changes(project, before) -> [str]`; `nested(project) -> {path: fingerprint}` (вложенные репозитории); `Guard(base, state, own_state=False, verify=None)` с `.env`, `.removed`, `.take()`, `.refusal() -> (step, words) | None`.
- `run_core.RunError(message, code=None, step=None, commit=None)`.
- `run_land.land_ticket(base, ident, message, timeout=10, verify=None, own_state=False, **fields) -> [str]`; `finish_landed(base, ident, commit, timeout=10, verify=None, own_state=False) -> [str]`; `note_built(base, ident, text, timeout=10) -> None`.
- `verify() -> str | None`, без аргументов; при втором вызове HEAD уже сдвинут коммитом ядра.
- Граница (ADR 0039): Python из Microsoft Store, запущенный из cmd/sh, выходит из Job Object; изолированные таски без защиты.
- После ремонта: `land_guard.LATE` грузится до проверки; `nested()` сверяет настройки и хуки; `Guard.refusal()` отказывает шагом «сверка», если код в `.shopfloor/` (`CODE_SUFFIXES`) новый, изменён или убран, и удаляет `.shopfloor/__pycache__`; `run_core.NOCWD` на Windows ставит `NoDefaultCurrentDirectoryInExePath` процессу ядра.

### T02, построено
- `shell.scan(command) -> (links, substitutions)` (кидает `shell.Unclear`); `shell.split(command) -> [Link(words, targets, op)] | None`; `shell.native(word)`; `shell.Word(str).mask`.
- `rights.Scene(root, cwd, role, checks=(), waiting=False, words=(), opus=False)`; `rights.decide(scene, tool, data) -> Decision(verdict, reason)`; `rights.session_settings(role, hook_command) -> dict`; `rights.project_rules(project) -> Rules(allow, hooks_off)`; оба последних кидают `ValueError`.
- `python ide/hook.py SCENE.json`: SCENE — поля `Scene`, файл вне проекта; на вход `{tool_name, tool_input, cwd}`; «можно» — пустой вывод.
- `words`: для `--by-user` — элемент дословно; для `set mode=X` — "X" или "mode=X"; для `answered` — любой непустой.
- Согласие на команду проверки из `interfaces.md` перед `stage review` и `finish` — дело IDE.

### T03, построено
- `claude_stream`: `child_env(keep=())`; `Child(cmd, cwd, env).stop()`; `run_cli(cmd, cwd, env, text="", timeout=60)`; `command(path, model, budget, effort=None, add_dir=None, settings=None, resume=None)`; `Session(cmd, cwd, env, permit, log=None)`; `StreamError`, `LIVE`, `STOP`.
- `permits.Permits(home, run, clock=time.time)`: `.grant(kind, runs, minutes, tokens, usd, hours)`, `.take(kind) -> Launch`, `.close(launch, usage | None)`, `.left(kind) -> {runs, minutes, tokens, usd, hours, no_data}`; отказ — `PermitError`. `Launch(ident, kind, usd, seconds)`: `.used`, `.use()`; `Usage(tokens=None, usd=None, seconds=0.0)`; `KINDS`.
- `home.folder(project) -> Path`; `home.closed_file()` — один на все проекты: `<brand.home()>/ide/closed.txt`; `home.closed(project) -> [str]` (`ValueError`).
- `executors`: `REGISTRY`, `get(name, find=None)`, `ExecutorError`, `YES`, `ALWAYS`, `NO`, `parse_reply(text) -> Reply | None`. `Task(prompt, root, model, effort, role="executor", checks=(), session=None, approved=None, waiting=False, words=(), opus=False)`; `Outcome(ended: done|timeout|stopped|limit|crash, session, usage, reply, text)`; `Reply(status, files, tests, interfaces, requirements, concerns, blockers)`; `Probe(path, version, auth, models, efforts, warnings, problem)`.
- `Claude(find=None)`: `probe(root=None)`; `command(task, launch=None, settings=None, path=None)`; `run(task, launch, ask=None, feed=None, stop=None) -> Outcome`; `usage(event)`; `outcome(events)`. `ask(вопрос, варианты) -> str | None` — это `human.ask`; `feed(строка)`; `stop` — `threading.Event`; Ctrl+C внутри `run` даёт `Outcome("stopped")`.
- **Обязанности T05:** `grant` — только после ответа человека в консоли (`permits` терминал не проверяет); `close` после каждого `take`, в том числе после `ExecutorError`; `close` пишет в папку IDE — звать после сверки `watch.compare`; `approved` — один `set` на всю сборку; слова R04, R05, R07 и R58 (что может превысить, сумма не потолок, субагентов не видно, кому уйдёт код) говорит консоль.
- После ремонта: `Permits.close(launch, usage)` — начатый запуск без суммы держит `launch.usd`, не начатый — 0; сумма берётся только из итогового `result` (промежуточный помечен `interim`); разговор без итога — не `done`, `reply=None`; `child_env` ставит `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1`; `advisorModel` в настройках проекта — отказ до старта.

### T04, построено
- `journal.Journal(home)`: `.add(event, **fields)`; `.read() -> [dict]`; `.unfinished() -> dict | None` — пара событий `start`/`end`.
- `watch.take(project, home) -> dict`; `watch.compare(project, home, before, checking=False) -> Changes(ask, fatal, commits)` (`checking` — без `state.js`); `watch.restore(project, home, before, checking=False) -> [путь]` (копии убранного — `home/replaced/<n>`); `watch.check_lines(base, state) -> [str]`, `watch.approval(lines) -> str` (`base` = `<проект>/.shopfloor`; показывать и согласовывать одни и те же строки); `watch.WatchError` — у `take`, `restore`.
- `aside.changed(project) -> [(новый|изменён|удалён|конфликт, путь)]`; `aside.put_aside(project, home, ident) -> Path` (прежнее того же ident → `<ident>.<n>`); `aside.restore(project, home, ident) -> [путь]`; `aside.AsideError` (ссылки, вложенные репозитории, игнорируемое в папке на месте файла; индекс не восстанавливается). `home` — `home.folder(project)`.
- **Обязанности T05:** исполнителю `PYTHONDONTWRITEBYTECODE=1`, иначе `check-bypass` создаст `.shopfloor/__pycache__` → `fatal`; перед посадкой новый `watch.take`, `verify` = `compare(checking=True)`; при втором вызове `verify` `commits` непуст из-за коммита ядра.
- После ремонта: `aside` не копирует, не убирает и не затирает игнорируемое по правилам HEAD (и `info/exclude`); файл из `add -f` снимается только из индекса; `changed()` такие файлы называет, не читая.

### T05, построено
- `python ide/run.py --project ПУТЬ [--return NN | --restore NN]`; выход 0, 1 (отказ или стоп), 130 (Ctrl+C).
- `engine.Engine(project, human, find=None, clock=time.time, stop=None).run(return_ticket=None, restore=None) -> int`; `engine.SELF`. human: `say(text)`, `ask(question, options) -> str | None`, `text(question) -> str | None`; `console.Console(inp=None, out=None)`.
- `home.side(project) -> Path` (`<папка IDE>.run`: `state.lock`, `state.sha`, `armed.json`); `watch.compare(..., checking=False, expected=())`, `watch.restore(..., checking=False, expected=())`, `watch.ide_tree(home)`.

### F1, построено
- `run_core.RunError(message, code=None, step=None, commit=None, files=())`; `run_core.mask_secrets(text) -> str` (только значение секрета); `run_core.on_write: callable(path, data: bytes) | None` — перед записью ядра в `state.js`, `manifest.md`, `dashboard.html`.
- `watch.content(mark)`, `watch.current(path) -> str | None`; `watch.compare(project, home, before, expected={})`, `watch.restore(..., expected={})`, `expected`: {путь в `.shopfloor`: [sha256]}; параметра `checking` больше нет.
