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
