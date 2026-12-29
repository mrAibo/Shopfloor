# Интерфейсы и правила проекта

Полная проверка: `py -3 tools/run-tests.py`

Один файл тестов: `py -3 -m unittest discover -s tests -p test_ide_dsh.py`. Python 3.11+, только стандартная библиотека. Полная проверка идёт около 10 минут.

## Команды-генераторы

| Имя | Команда | Файлы |
|---|---|---|
| tests-count | `py -3 skills/shopfloor/tools/test_count.py --write` | `AGENTS.md`, `README.md`, `README.ru.md`, `README.de.md` |

## Правила проекта (из «Договорились» и памятки)

- IDE строится волнами по `docs/ide-brief.md`; код — в `ide/`, навык (`skills/`) от `ide/` не зависит. Таблицу состояния волн раздела 6 `docs/ide-brief.md` и сам раздел R03 в брифе не править.
- Исполнитель не коммитит. **Ни исполнитель, ни его тесты не запускают настоящие `claude`, `codex`, `dsh` и `ide/probe.py --execute`:** платный запуск делает только пользователь. В тестах — поддельные программы на Python (`tests/ide_fakes.py`), `HOME`, `USERPROFILE`, `GIT_CONFIG_GLOBAL`, `SHOPFLOOR_HOME` подменены, ключи выдуманные.
- Тексты, которые Python показывает человеку, — в `ide/strings_ru.py`; подписи страницы — `ide/page/strings.ru.js`. Новое поле, событие, путь или кнопку вносят и в `docs/ide/protocol.md` (сверяет `tests/test_ide_web.py`). Страница в этом прогоне не меняется.
- Только стандартная библиотека Python; в отслеживаемых файлах нет путей машины (`tests/test_no_machine_data.py`).
- Цикл IDE: код модели идёт только под снимком `armed.json`; команды ядра — через `Engine._core`; поддельный `claude` выбирает сценарий по «Таск NN.» в начале задания (`tests/test_ide_engine.py`).
- Секрет не пишется нигде: ни в экран, ни в ленту, ни в журнал, ни в текст итога. Ключ DeepSeek идёт только в окружение `dsh` по имени `DEEPSEEK_API_KEY`.
- Тест на новый код сначала красный. Windows и Linux: CI гоняет обе, 3.11 и 3.13.
- Комментарии и тексты — по-русски, коротко, имена — по-английски; стиль соседнего кода. Лишних слоёв и «на будущее» не добавлять.
- Тексты `docs/shopfloor/*.md` и `CHANGELOG.md` — по-английски; `docs/ide-brief.md`, `docs/ide/*.md`, `docs/architecture.md` и ADR — по-русски, как соседние.
- Порядок тасков: 01 → 02 → 03 → 04.

## Границы, решённые в спецификации

### Исполнитель DSH (T01)

- `executors.dsh.Dsh(Executor)`: `name = "dsh"`, `priced = False`. Методы по договору R02: `probe(root=None) -> Probe`, `command(task, launch=None, path=None) -> list`, `run(task, launch, ask=None, feed=None, stop=None, choose=None, survey=None, opened=None, on_rate=None) -> Outcome`, `usage(event) -> Usage | None`, `outcome(events, code=0) -> Outcome`. Ненужные Claude-обмену аргументы `run` принимаются и игнорируются (движок зовёт обоих одинаково).
- `executors.base.Executor.priced = True` по умолчанию (у `Claude` не меняется); `Dsh.priced = False`.
- `executors.for_provider(provider, find=None) -> Executor`: `None` и `"anthropic"` → `claude`, `"deepseek"` → `dsh`; иное — `ExecutorError` с известными провайдерами. `REGISTRY = {"claude": Claude, "dsh": Dsh}`.
- `Dsh.VERIFIED = "0.2.2-rc.1"`; `Dsh.probe` → `Probe(path, version, auth, models=(), efforts=(), warnings, problem, billing="key")`. `auth` — «ключ DEEPSEEK_API_KEY из окружения» или «ключ DEEPSEEK_API_KEY из файла .env проекта»; значения ключа нет нигде.
- `dsh.key_source(root, environ=None) -> "env" | "dotenv" | None` — только источник; значение наружу не отдаётся.
- Команда: `[путь, "headless", "--json", "--permission-mode", "workspace-write", "--approval-policy", "never", "-"]`; ни `--add-dir`, ни `--model`, ни `--effort`.
- Окружение: `claude_stream.child_env(("DEEPSEEK_API_KEY",))` + `PYTHONDONTWRITEBYTECODE=1`, `CI=1`.
- `Outcome.ended` у DSH: `done | crash | timeout | stopped`; `Outcome.session = None`; `Outcome.usage = Usage(tokens|None, None, seconds)`.
- Тестовая подделка: `ide_fakes.FakeDsh(folder)` (как `FakeClaude`: `scenario(**plan)`, `calls()`, `find(name)`); запись в `ide_fakes.FAKES["dsh"]`.

### Разрешения (T01)

- `permits.Permits.take(kind, priced=True)`; `priced=False` — `Launch.usd = None`, запись запуска с `usd = 0`, проверки суммы пропущены.
- `permits.Permits.close(launch, usage, free=False, priced=True)`; `priced=False` — `usd = 0` в записи, возврат `None`.

### Движок (T02)

- `Engine._executor_of(tk)` → исполнитель по `routing.provider`; `Engine.executor` — по-прежнему Claude.
- `Engine._route(state, tk)` пропускает `deepseek`; другие внешние провайдеры — `Stop(ui.NO_EXECUTOR % …)`.
- `Engine._dsh_gate(state)` — экран и вопрос «да/нет» перед первым запуском DSH; результат в `Engine.agreed` по ключу `("dsh", run_id, источник ключа)`.
- `Engine._take(priced=True)`, `Engine._session(..., executor=None)`; `reply.json` и запись `end` получают `priced`.
- Новые тексты — константы `ui.DSH_*` в `strings_ru.py`.

### Две мелкие правки (T03)

- `Engine._agreement(lines)` включает кортеж файлов зависимостей корня проекта; `Engine._reconsent()` сверяет набор с согласованным и при новом файле зовёт `_agree` заново; `ui.DEPS_NEW`.
- `Claude._converse` пишет в ленту `ui.SHELL_WAITING % минуты` один раз на ожидание.

<!-- built:01 -->
### Построено: таск 01

executors.for_provider(provider, find=None) -> Executor      # None|"anthropic"→Claude, "deepseek"→Dsh, иное ExecutorError
executors.PROVIDERS = {"anthropic": "claude", "deepseek": "dsh"}; REGISTRY = {"claude": Claude, "dsh": Dsh}
Executor.priced = True; Dsh.priced = False; Dsh.VERIFIED = "0.2.2-rc.1"
Dsh.probe(root=None) -> Probe; Dsh.command(task, launch=None, path=None) -> list
Dsh.run(task, launch, ask=None, feed=None, stop=None, choose=None, survey=None, opened=None, on_rate=None) -> Outcome
Dsh.usage(event) -> Usage | None; Dsh.outcome(events, code=0, words="") -> Outcome
executors.dsh.key_source(root, environ=None) -> "env" | "dotenv" | None
executors.base.visible(text); brief(text); planted(path, root)   # вынесены из claude.py, там импортируются
Permits.take(kind, priced=True); Permits.close(launch, usage, free=False, priced=True)
ide_fakes.FakeDsh(folder): scenario(**plan), calls(key=None), sessions(), find(name); FAKES["dsh"]
Файлы: ide/executors/dsh.py, ide/executors/__init__.py, ide/executors/base.py, ide/executors/claude.py, ide/permits.py, tests/ide_fakes.py, tests/test_ide_executors_dsh.py, tests/test_ide_executors.py, tests/test_ide_permits.py
<!-- /built:01 -->

<!-- built:02 -->
### Построено: таск 02

Engine.find; engine._dsh_ids(state) -> [id]
Engine._executor_of(tk) -> Executor; Engine._dsh_probe() -> Probe; Engine._dsh_gate(state, probe=None)
Engine._take(priced=True); Engine._end(ident, launch, outcome, verdict, priced=True)
Engine._session(ident, task, launch, difficulty=None, executor=None, **hooks)
Engine.agreed[("dsh", run_id, "env"|"dotenv")] = frozenset(ticket ids)
reply.json: поле `priced` (bool)
ui.DSH_KEYS, DSH_SENDS, DSH_NO_ASK, DSH_SANDBOX, DSH_KEY, DSH_MODEL, DSH_USAGE, DSH_ASK, DSH_NO_CONSENT, CODE_GOES_DSH, PLAN_ROW_DSH
Файлы: ide/engine.py, ide/strings_ru.py, tests/test_ide_engine.py
<!-- /built:02 -->

<!-- built:03 -->
### Построено: таск 03

`Engine._deps() -> tuple[str]`; `Engine.deps: frozenset`; `ui.DEPS_NEW = "Появился файл зависимостей: %s. …"`; `ui.SHELL_WAITING = "Ход кончен, жду фоновую команду (не дольше %d мин)"`; `Engine._agreement(lines)` теперь включает `_deps()`.
Файлы: ide/engine.py, ide/strings_ru.py, ide/executors/claude.py, tests/test_ide_engine.py, tests/test_ide_executors.py
<!-- /built:03 -->

<!-- built:04 -->
### Построено: таск 04

Файлы: CHANGELOG.md, docs/ide/engine.md, AGENTS.md, docs/architecture.md, docs/adr/0054-dsh-executor.md
<!-- /built:04 -->

<!-- built:F1 -->
### Построено: таск F1

Файлы: tests/test_ide_engine.py
<!-- /built:F1 -->
