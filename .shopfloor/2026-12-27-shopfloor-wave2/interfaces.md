# Интерфейсы и правила проекта

Полная проверка: `py -3 tools/run-tests.py`

Один файл тестов: `py -3 -m unittest discover -s tests -p test_run_core.py`. Python 3.11+, только стандартная библиотека. Полная проверка идёт около 8 минут.

## Команды-генераторы

| Имя | Команда | Файлы |
|---|---|---|
| tests-count | `py -3 skills/shopfloor/tools/test_count.py --write` | `AGENTS.md`, `README.md`, `README.ru.md`, `README.de.md` |

## Правила проекта (из «Договорились» и памятки)

- Гейты, слепую приёмку, подписи, guard, строгий режим, `spend_guard.py`, `codex_dispatch.py`, `gui_bridge.py`, правила Opus и Fable не менять. Маршруты Claude (`planned`, `F<n>`, строгие профили) работают как раньше. `dropped` ставит только пользователь. `main` в `origin` — только по его слову.
- Исполнитель не коммитит. **Ни исполнитель, ни его тесты не запускают `claude`, `codex`, `dsh` и `ide/probe.py --execute` с настоящими программами:** платный запуск делает только пользователь. Разрешены `--help` и `--version`.
- Навык (`skills/`) от `ide/` не зависит: ни импорта, ни упоминания как условия.
- Таблицу состояния волн раздела 6 `docs/ide-brief.md` не править.
- В отслеживаемых файлах нет путей машины (`tests/test_no_machine_data.py`). Тесты работают во временных папках; настоящие `~/.claude`, `~/.gitconfig`, `~/.shopfloor` не читают и не пишут.
- Имена папок и переменных — из `brand.py`. Файлы тасков — через `run_core.ticket_files`. `state.js` — только через `state_io`.
- Тест на новый код сначала красный. Windows и Linux: CI гоняет обе, 3.11 и 3.13.
- Комментарии и тексты — по-русски, коротко, имена — по-английски; стиль соседнего кода. Лишних слоёв и «на будущее» не добавлять.
- Новая опция `ap.py` — в `FLAGS` или `VALUED`; в этом прогоне новых опций нет.
- Тексты `docs/shopfloor/*.md` — по-английски, как соседние; `CHANGELOG.md` — по-английски; `docs/ide-brief.md` и ADR — по-русски.
- Порядок тасков: 01 → 02.

## Границы, решённые в спецификации

### Маршрут внешнего исполнителя (T01)

- `run_moves.EXTERNAL_PROVIDERS = ("deepseek",)` — реестр; других модулей и файлов у него нет.
- `run_moves.route_to(base, state, ids, provider=None, model=None, effort=None, reason=None, capabilities=None, policy=None, scores=None, planned=False)` и `route_ticket(base, ids, **fields)` — подписи не меняются. При `provider in EXTERNAL_PROVIDERS` пишется `tk["routing"] = {"provider", "model", "effort", "reason"}` и больше ничего (ни `agentType`, ни `sig`); `plannedRouting` убирается.
- Отказы — `RunError` с текстом, начинающимся с `route:`: строгий прогон (текст содержит «строг»), таск не `pending` (содержит «не начат»), модель или effort не того вида, пустая причина, имя семейства opus/fable/astra, `capabilities`/`policy`/`scores`.
- `run_core.status`: у `route` ключи `model effort agentType provider`; нет маршрута — `null`; `API_VERSION` не меняется.
- Ничего нового не копируется в харнессы: правка только в `run_moves.py` и `run_core.py`.

<!-- built:01 -->
### Построено: таск 01

`run_moves.EXTERNAL_PROVIDERS = ("deepseek",)`; `run_moves.is_external_premium(model)`; подписи `route_to` и `route_ticket` прежние; пишется `routing = {"provider", "model", "effort", "reason"}`; `status.tickets[].route` = `model effort agentType provider` или `null`; `API_VERSION` = 1.
Файлы: skills/shopfloor/tools/run_moves.py, skills/shopfloor/tools/run_core.py, tests/test_run_core.py, docs/shopfloor/core-api.md, docs/adr/0053-external-route-registry.md
<!-- /built:01 -->

<!-- built:02 -->
### Построено: таск 02

Файлы: docs/ide-brief.md, CHANGELOG.md
<!-- /built:02 -->
