# Интерфейсы и правила проекта

Полная проверка: `python tools/run-tests.py`

Один файл тестов: `python -m unittest discover -s tests -p test_ide_probe.py`. Python 3.11+, только стандартная библиотека.

## Команды-генераторы

| Имя | Команда | Файлы |
|---|---|---|
| tests-count | `python skills/shopfloor/tools/test_count.py --write` | `AGENTS.md`, `README.md`, `README.ru.md`, `README.de.md` |

## Правила проекта (из «Договорились»)

- Гейты, слепую приёмку, подписи, guard, правила Opus и Fable не менять. `dropped` ставит только пользователь. `main` в `origin` — только по его слову.
- Исполнитель не коммитит. **Ни исполнитель, ни его тесты не запускают `claude`, `codex`, `dsh` и `ide/probe.py --execute` с настоящими программами:** платный запуск делает только пользователь. Разрешены `--help` и `--version`.
- Навык (`skills/`) от `ide/` не зависит и в этой волне не меняется.
- В отслеживаемых файлах нет путей машины (`tests/test_no_machine_data.py`). Тесты работают во временных папках, настоящий `~/.claude` не читают.

## Границы, решённые в спецификации

`ide/probe.py` — команда и всё её содержимое. Ядро подключает через `sys.path` (`skills/shopfloor/tools`): `run_core` (`status`, `answer`), `run_life.start_run`, `run_moves` (`publish_plan`, `verify_plan`, `move_stage`, `move_ticket`), `run_land.land_ticket`, `process_containment.OwnedJob` (`assign`, `terminate`, `close`). Договор ядра — `docs/shopfloor/core-api.md`.

Наружу:
- `main(argv=None) -> int`; флаги `--execute`, `--only а,г`.
- `CHECKS` — реестр пунктов в порядке а…ж: буква, заголовок, программа, число запусков, предел, функция; из него строятся и печатный план, и файл итогов.
- Функция пункта возвращает `(итог, подробности)`; итог — одна из констант `OK="проверено"`, `FAIL="не вышло"`, `SKIP="не запускалось"`.
- `render(rows, status_line) -> str` и `parse(text) -> rows`: файл итогов читается обратно своей же таблицей.

Швы тестов: путь к программам — функция поиска (подменяется поддельными `claude`/`codex`/`dsh` на Python); путь к `docs/ide/probe.md` — параметр; больше ничего.

## Обмен с программами (сверено с исходником claude-agent-sdk-python и с установленным dsh 0.2.2-rc.1)

**Claude Code.** `claude -p --input-format stream-json --output-format stream-json --verbose --permission-prompt-tool stdio --permission-mode manual --setting-sources project --model … --max-budget-usd …`, при копии навыка `--add-dir <копия>`, где навык лежит в `<копия>/.claude/skills/<имя>/`; правила — `--settings <json>`; продолжение — `--resume <session_id>`.
- Нам: строки JSON. `{"type":"system","subtype":"init","session_id",…,"skills":[…],"slash_commands":[…]}` (имя навыка искать в обоих списках), `assistant`, `user` (итоги инструментов), `{"type":"result","subtype":"success"|"error_…","session_id","total_cost_usd","usage","modelUsage":{модель:{"costUSD",…}}}`, `{"type":"system","subtype":"task_started"|"task_notification","task_id",…,"status"}`.
- Запрос к нам: `{"type":"control_request","request_id":ID,"request":{"subtype":"can_use_tool","tool_name","input",…}}`. Ответ: `{"type":"control_response","response":{"subtype":"success","request_id":ID,"response":{"behavior":"allow","updatedInput":{…}}}}` или `{"behavior":"deny","message":"…"}`. Незнакомый `subtype` запроса — ответ с `"subtype":"error","error":"…"`.
- Вопрос — это `can_use_tool` с `tool_name == "AskUserQuestion"`; ответ: `allow`, `updatedInput` = `{"questions": <как пришли>, "answers": {<текст вопроса>: <label варианта>}}`.
- Сообщение: `{"type":"user","message":{"role":"user","content":"…"},"parent_tool_use_id":null,"session_id":""}`. Остановка хода: `{"type":"control_request","request_id":"…","request":{"subtype":"interrupt"}}`; потом приходит `control_response` и `result`. SDK первым шлёт `{"subtype":"initialize","hooks":null}` и ждёт ответа: делать так же.
- Процесс завершается по закрытию stdin.

**DSH.** `dsh headless --json --permission-mode workspace-write --approval-policy never -`, задание в stdin. События: `session`, `status` (`phase: "step_end"`, `usage: {inputTokens, outputTokens, …}`; поля может не быть), `text`, `tool_call`, `tool_result`, `final` (`reason: {kind}`). `--add-dir` не передавать.

**Codex.** `codex exec --json --sandbox workspace-write -`, задание в stdin. Расход — `{"type":"turn.completed","usage":{…}}`.

**Окружение дочерних программ.** Убрать `ANTHROPIC_*`, `OPENAI_*`, `DEEPSEEK_*`, имена на `_API_KEY`, `_TOKEN`, `_SECRET`, `CLAUDECODE`, `CLAUDE_CODE_*`, кроме `CLAUDE_CODE_OAUTH_TOKEN` (только для claude) и `CLAUDE_CODE_GIT_BASH_PATH`. Вернуть: dsh — `DEEPSEEK_API_KEY`; codex — `OPENAI_API_KEY`, `CODEX_API_KEY`. Добавить: `SHOPFLOOR_HOME` внутри временной папки, `SHOPFLOOR_CONTEXT_HINT=0`, `CI=1` (навык тогда не открывает окно браузера).
**Вход без запуска модели:** `claude auth status` (JSON, `loggedIn`), `codex login status` (код 0).
**Windows:** `codex` и `dsh` — обёртки `.cmd`; запускать путь из `shutil.which`, задание только через stdin; вывод читать как UTF-8.

## Построено

- **T01** `ide/probe.py`: `main(argv=None, find=None, report=None) -> int`; `--execute`, `--only а,г`; `CHECKS`; `render(rows, status_line) -> str`; `parse(text) -> {буква: (итог, подробности)}`; `OK/FAIL/SKIP`.
