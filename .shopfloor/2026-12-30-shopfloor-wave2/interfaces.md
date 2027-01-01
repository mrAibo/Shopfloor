# Интерфейсы и правила проекта

Полная проверка: `py -3 tools/run-tests.py`

Один файл тестов: `py -3 -m unittest discover -s tests -p test_ide_agent.py`. Python 3.11+, только стандартная библиотека. Полная проверка идёт около 10 минут.

## Команды-генераторы

| Имя | Команда | Файлы |
|---|---|---|
| tests-count | `py -3 skills/shopfloor/tools/test_count.py --write` | `AGENTS.md`, `README.md`, `README.ru.md`, `README.de.md` |

## Правила проекта (из «Договорились» и памятки)

- IDE строится волнами по `docs/ide-brief.md`; код — в `ide/`, навык (`skills/`) от `ide/` не зависит. Таблицу состояния волн раздела 6 `docs/ide-brief.md` и сам раздел R32 в брифе не править.
- Исполнитель не коммитит. **Ни исполнитель, ни его тесты не запускают настоящие `claude`, `codex`, `dsh` и `ide/probe.py --execute`:** платный запуск делает только пользователь. В тестах — поддельные программы на Python (`tests/ide_fakes.py`), `HOME`, `USERPROFILE`, `GIT_CONFIG_GLOBAL`, `SHOPFLOOR_HOME` подменены, ключи выдуманные. Настоящий браузер в тестах не открывается (`browser` подменён или `--no-browser`).
- Тексты, которые Python показывает человеку, — в `ide/strings_ru.py`; подписи страницы — `ide/page/strings.ru.js`. Новое поле, событие, путь или кнопку вносят и в `docs/ide/protocol.md` (сверяет `tests/test_ide_web.py`). Страницу `ide/page/` проверяй в браузере, а не только тестом. Слово «IDE» в новых текстах окна и консоли не писать — «Studio» или «Shopfloor Studio».
- Только стандартная библиотека Python; в отслеживаемых файлах нет путей машины (`tests/test_no_machine_data.py`).
- Цикл IDE: код модели идёт только под снимком `armed.json`; в папку IDE (`home.folder`) во время хода не писать, служебное — в `home.side` (`.run`); команды ядра — через `Engine._core`.
- Секрет не пишется нигде: ни в экран, ни в ленту, ни в журнал, ни в вывод `agent.py`. Токен страницы не пишется на диск и агенту не печатается.
- Тест на новый код сначала красный. Windows и Linux: CI гоняет обе, 3.11 и 3.13.
- Комментарии и тексты — по-русски, коротко, имена — по-английски; стиль соседнего кода. Лишних слоёв и «на будущее» не добавлять.
- Тексты `docs/shopfloor/*.md` и `CHANGELOG.md` — по-английски; `docs/ide-brief.md`, `docs/ide/*.md`, `docs/architecture.md` и ADR — по-русски, как соседние.
- Порядок тасков: 01 → 02 → 03 → 04.

## Границы, решённые в спецификации

### Слова: Studio вместо IDE (T01)

- Тексты, которые видит человек, не содержат слова «IDE» (кроме путей `ide/…` и имён команд): `ide/strings_ru.py`, `ide/page/strings.ru.js` и строки, напечатанные `serve.py`, `run.py`, `probe.py`, `engine.py`, `plan.py`, `review.py`, `rights.py`, `watch.py`, `aside.py`, `words.py`, `views.py`. Задания моделям, комментарии и docstring остаются.
- Склонение: «окно Studio», «другое окно Studio», «Shopfloor Studio» при первом упоминании. Регулярка прежних текстов (`ui` — `RETURNED`-замена и подобные) правится вместе с текстом.
- `tests/test_studio_words.py`: в значениях `strings_ru.py` и в `strings.ru.js` нет `\bIDE\b`, кроме явного списка исключений из путей.

### Карточки и ответы агента (T02)

- `web.Hub.survey(questions, taken=None, ordinary=False)` и `Hub.choose(question, ordinary=False)`: у карточки поле `ordinary` (bool); у остальных вызовов (`ask`, `text`, `approve`, `form`) всегда `False`. Событие `card` несёт `ordinary`.
- `plan.Planning._agent_surveys` и `_talk` с `kind == "briefing"` (роли `planner` и `review`) зовут с `ordinary=True`; остальные места не меняются.
- `Hub.answer(card, value)` — как прежде (ответ человека); событие `answered` получает `by: "human"`. `Hub.answer_by_agent(card, value) -> "ok" | "closed" | "human-only"`: `human-only`, если карточка не `ordinary`; пустой ответ — `closed`; при успехе `by: "agent"`, значение — `web.AgentWords` (подкласс `str` с атрибутом `by_agent = True`). `Hub.open_cards() -> [dict]` — открытые карточки: `card`, `type`, `question`, `header`, `options`, `multi`, `ordinary`.
- `manifest_guard.heard(project, words, question=None)` ничего не запоминает, если `getattr(words, "by_agent", False)`. Сессии модели ответ уходит как «Ответ агента пользователя: …».
- `serve.App.agent_answers: bool` (по умолчанию `False`, в память); страница включает и выключает кнопкой `agent-answers` (`POST /api/action`, `{"name": "agent-answers", "on": true|false}`, в `serve.ACTIONS`); `App.state()["agent"] = {"answers": bool}`.

### Агентский вход (T02)

- `web.make_server(hub, app, token, port=0, agent_token=None)`; при `agent_token` включены пути `/api/agent/*` (ключи в `web.ROUTES`): `GET /api/agent/state`, `GET /api/agent/wait`, `GET /api/agent/ticket`, `POST /api/agent/do`. Токен страницы на них — 403, токен агента на остальных — 403; Host, Origin и остальные проверки те же.
- Модуль `ide/agent_door.py`: `ALLOWED = ("plan", "stop", "answer", "window", "close", "second-look")`; `HUMAN_ONLY = {имя: ключ текста}` — `build`, `reserve`, `route`, `return`, `restore`, `repo`, `check`, `open`, `agent-answers`, `drop`, `reset`, `finish`, `approve`, `accept`, `grant`, `overage`, `model`; `view(app, hub, full=False) -> dict`, `wait(app, hub, timeout, since=None) -> dict`, `do(app, hub, name, data) -> (status, dict)`, `refusal(name_or_card) -> dict` вида `{"ok": False, "error": "human-only", "todo": "Нажми в окне «…»."}`.
- Любое имя вне `ALLOWED` — 403 `human-only` (имена из `HUMAN_ONLY` — со своим `todo`, незнакомые — с общим); `answer` на не-`ordinary` карточку — 403 `human-only` и `todo` из подписей кнопок карточки; при выключенном переключателе — 403 `agent-answers-off`; нет карточки или уже отвечена — 409 `closed`; `plan` не при `phase == "task"` или с моделью не `sonnet` (`Opus`, `Fable`, `Astra`) — 403 `human-only`.
- `view` отдаёт: `phase`, `running`, `stopping`, `last`, `title`, `tickets` (`id`, `title`, `status`, `why`), `waiting`, `cards` (`Hub.open_cards()` + `may_answer`), `agent_answers`, `feed` (последние строки `say`/`feed`/`answered` с номерами), `left`, `spend`, `checks`, `cursor`; с `full` ещё `report`, `landed`, `requirements`. Без токена страницы и без адреса с `?t=`.
- `wait` возвращает `{"event": "card"|"finished"|"stopped"|"timeout"|"idle", "cursor": N, ...}`; курсор сервера — `App.agent_cursor`.
- `do("second-look", {"asked", "model", "note"})`: `asked` обязателен (минимум два слова); нет посаженных тасков — 409; отдаёт `report`, `tickets` (с коммитами и файлами), `start`, `writers` (модели посаженных тасков), `same_model` (`"same"|"other"|"unknown"`); пишет в ленту строки `ui.AGENT_SECOND_LOOK*`; состояние прогона и карточки не меняет.
- `do("close")`: `App.quit` (Event); `serve.main` по нему выходит через ту же остановку, что и Ctrl+C.
- Файл `agent.json` в `home.side(project)`: `{"port", "token", "pid", "boot", "project"}`, создаётся при запуске `serve.main`, правами только владельца (`0o600`), удаляется при выходе; токен агента — `secrets.token_urlsafe(32)`, новый на каждый запуск.

### Команда агента (T03)

- `ide/agent.py --project ПУТЬ КОМАНДА` (`argparse`; код выхода: 0 — сделано, 1 — отказ или ошибка, 2 — человек-запрет, 3 — Studio не запущена или остановилась): `start [--task ТЕКСТ | --task-file ФАЙЛ] [--no-open]`, `state [--full] [--json]`, `wait [--timeout СЕК] [--since N]`, `answer НОМЕР ТЕКСТ`, `stop [--close]`, `ticket НН`, `window`, `second-look --asked "…" [--model ИМЯ] [--note "…"]`, а также имена запретов (`build`, `approve`, …) — они лишь отправляют запрос и печатают отказ сервера.
- `start`: если Studio уже отвечает по `agent.json` — не запускает вторую; иначе `subprocess.Popen` с `serve.py` отдельным процессом (stdout и stderr — в файл в `home.side`, не в консоль агента), ждёт `agent.json` до 30 с, затем `plan` с задачей (если задана); `--no-open` — `serve.py --no-browser`.
- `serve.py`: опции `--no-browser` (не открывать); текст запуска печатает адрес без токена; `--url` по-прежнему печатает токен (только для человека).
- Вывод `agent.py` — короткий русский текст (или `--json`); токена страницы и адреса с `?t=` в нём нет никогда.
- `ide/claude/shopfloor-studio/SKILL.md`: `name: shopfloor-studio`, `description`, тело — порядок вызовов (`start` → `wait` в цикле → `state` → сказать человеку, что нажать), что остаётся человеку, «второй взгляд» только по просьбе.

### Документы (T04)

- `docs/ide/agent.md` (подробно: команды, права, `wait`, второй взгляд, `agent.json`, ограничения); раздел «Studio из чата» и замена строки «Planned, not working yet» в `README.md`, `README.ru.md`, `README.de.md`; строка в `CHANGELOG.md`; `docs/architecture.md`; `AGENTS.md`; `docs/adr/0055-studio-from-chat.md`.

<!-- built:01 -->
### Построено: таск 01

Файлы: ide/aside.py, ide/executors/__init__.py, ide/executors/claude.py, ide/executors/dsh.py, ide/page/strings.ru.js, ide/probe.py, ide/run.py, ide/serve.py, ide/strings_ru.py, ide/watch.py, tests/test_ide_engine.py, tests/test_ide_watch.py, tests/test_studio_words.py
<!-- /built:01 -->

<!-- built:02 -->
### Построено: таск 02

- `agent_door.AgentWords(str)`, у него `by_agent = True`; `web.AgentWords` — тот же класс.
- `manifest_guard.handed_by_agent(project)`.
- `manifest_guard.violations(before, after, words, approved, drops=(), by_agent=False)`.
- `plan.TASK_BY_AGENT`.
- `ui.ROW_DEFERRED_BY_AGENT`.
Файлы: ide/web.py, ide/agent_door.py, ide/plan.py, ide/manifest_guard.py, ide/review.py, ide/strings_ru.py, docs/ide/protocol.md, tests/test_ide_agent.py
<!-- /built:02 -->

<!-- built:03 -->
### Построено: таск 03

- `agent.main(argv=None) -> int`, коды 0, 1, 2, 3.
- `agent.TRAPS`: 18 имён запретов. Тест сверяет их с `agent_door.HUMAN_ONLY`.
- `agent.parser()`, `agent.read_door(project)`, `agent.request(info, method, path, query, body, timeout)`.
- Константы `agent.DOOR` и `agent.LOG` (`studio.log` в `home.side`).
- `Down` — исключение «Studio не отвечает».
- `serve.py --no-browser`: браузер не открывается, в журнал идёт адрес без токена. `--url` вместе с ним игнорируется.
- Тексты `ui.CLI_*` в `strings_ru.py`.
Файлы: ide/agent.py, ide/serve.py, ide/strings_ru.py, ide/claude/shopfloor-studio/SKILL.md, tests/test_ide_agent_cli.py
<!-- /built:03 -->

<!-- built:04 -->
### Построено: таск 04

Файлы: README.md, README.ru.md, README.de.md, CHANGELOG.md, docs/ide/agent.md, docs/architecture.md, AGENTS.md, docs/adr/0055-studio-from-chat.md
<!-- /built:04 -->
