# Профиль проекта

## Команды
- полная проверка: `python tools/run-tests.py`
| Команда | Что делает |
| `—` | Установка не нужна: только стандартная библиотека Python |
| `python3 skills/shopfloor/tools/ap.py` | Поднять дашборд, адрес без токена (в проектах — `.shopfloor/ap.py`); адрес с токеном — `ap.py url` |
| `python3 skills/shopfloor/tools/ap.py bootstrap --project .` | Из папки навыка поставить инструменты в `.shopfloor/` проекта (до `init`, без `state.lock`) |
| `python3 skills/shopfloor/tools/ap.py migrate --project .` | Из папки навыка перенести старый проект: `.autopilot/` → `.shopfloor/`, архив, ключ, память, хуки (`docs/adr/0037`) |
| `python3 .shopfloor/ap.py doctor` | Предполётная проверка проекта: строка на проверку, код 2 — отказ `git-check`, версия ниже минимума или проект не перенесён |
| `python3 -m unittest discover -s tests` | Все тесты последовательно |
| `python tools/run-tests.py` | Все тесты параллельно, итог в формате unittest; CI запускает его на Python 3.11 и 3.13, Ubuntu и Windows |
| `python3 -m compileall -q skills/shopfloor/tools tests tools ide` | Проверка синтаксиса |
| `python ide/probe.py [--execute] [--only г,е]` | Проба допущений IDE: без `--execute` только план запусков и замер; `--execute` вызывает платные модели, его запускает только пользователь; итоги — `docs/ide/probe.md` |
| `python ide/serve.py --project ПУТЬ [--port N] [--url]` | Окно IDE в браузере: задача → план → сборка → ревью и приёмка → сдача; адрес в консоли без токена (`--url` — с токеном, в чат не вставлять), Ctrl+C останавливает всё; с настоящим Claude модели платные — запускает только пользователь |
| `python tools/measure-ide.py [--events N]` | Замер задержки события и памяти сервера окна; модели не вызываются |
| `python ide/run.py --project ПУТЬ [--return NN \| --restore NN]` | Та же сборка из консоли, только таски готового плана из чата (по шагам — `docs/ide/engine.md`); вызывает платные модели, запускает только пользователь |
| `python tools/readme-screenshots.py [en] [ru]` | Переснять скриншоты дашборда для README на демо-данных (нужны Chrome или Edge и Pillow) |

## Стек
не определён

## Подводные камни
- Полный прогон тестов идёт около 10 минут (<!-- tests:count -->2043<!-- /tests:count --> тестов, 5 пропущены; число подставляет `skills/shopfloor/tools/test_count.py --write`); один файл: `python -m unittest discover -s tests -p test_x.py`.
- `ticket MM start` пускает таск, чья зависимость в `review` (код закоммичен); `done` и `land` ждут `done` зависимости. `ap.py schedule` тоже пускает такой таск (не в изолированном прогоне); `commit_paths` подхватывает старый путь переименования из индекса, и при каталоге в `paths` тоже; `ensure_key` над целым ключом не падает из-за занятой заявки; ключ `gate.key` при пустом файле занимается жёсткой ссылкой `gate.key.claim` (брошенную заявку удалить руками, `docs/adr/0029`).
- Параллельный прогон: `python tools/run-tests.py [-j N] [--list]` (итог в формате unittest; классы с `serial = True` или из `SERIAL` в запускателе идут после параллельных); CI запускает именно его. Замер 2026-11-17, Windows, 32 процесса: последовательно 632 с, параллельно 77–90 с (1047 тестов, 5 пропущено, числа те же).
- Имена папок, переменных и профилей — только из `brand.py` (`FOLDER`, `PREFIX`, `env()`, `home()`): инструменты, лежащие в `.autopilot/`, работают по старым именам, иначе прежний `ap.py`, подтянув новые `.py` из навыка, остался бы без защиты. Защита закрывает `FOLDERS` — оба имени; журналы и пометки `Autopilot-*` читаются. Перенос — `migrate.py`: отказы до первой правки, архивы не переписываются (`docs/adr/0037`).
- `state.js` читается и пишется только через `skills/shopfloor/tools/state_io.py` (BOM, префикс, повтор `os.replace` на Windows).
- Сервер дашборда (`ap.py`) отдаёт данные только с `?t=<токен>` из `.shopfloor/serve.token` (страница без токена приходит с `window.STATE=null`); адрес с токеном печатает только `ap.py url` (голый `ap.py` и остальные команды печатают адрес без `?t=`); адрес с токеном не вставлять в чат и скриншоты; 403 на чужой Host/Origin и `Sec-Fetch-Site: cross-site`; `file://` токена не требует (`docs/adr/0001`).
- Ответ `/.ap-ping?n=<nonce>` (hmac от `serve.token`, порта и nonce клиента; без nonce — 403) подтверждает свой сервер без PowerShell; не сошёлся, 404 или нет ответа — сервер перезапускается, в том числе старый без `POST /.ap-act` (`docs/adr/0013`).
- `.shopfloor/history-cache.json` — кэш сводки по архивам прогонов, ключ `(папка, mtime_ns, size)`; `tokens` в него не входит, битый файл молча пересчитывается (`docs/adr/0014`).
- `finish` переносит `.shopfloor/attestations.jsonl` в папку прогона и удаляет профили прогона `shopfloor-<роль>-<slug>`; то же и для старых — `ap.py agents prune [--apply]` (без `--apply` только список; четыре постоянных и чужие незавершённые прогоны не трогаются).
- В JSON `plan-models` есть ключи `forecast` и `advice` — только когда в журнале есть история; маршрут они не меняют (`docs/adr/0014`).
- Правила манифеста, тасков, этапов и плана — в `run_core.py`: без печати, `sys.exit` и глобальных путей (папка прогона — аргументом, отказ — `RunError`); `ap.py` — команды поверх. Запись (блокировка, `save`, лента, ожидания, снимок) тоже там, в `ap.py` — тонкие обёртки; ответ пользователя — `run_core.answer`, его же зовёт кнопка дашборда. Переходы этапов и тасков, git-проверки, подписи маршрута и блокеры — `run_moves.py` (`stage_to`, `ticket_to`; целиком с записью — `move_stage`, `move_ticket`); начало, сдача и второй бриф — `run_life.py` (`start_to`, `finish_to`, `reopen_to`; целиком — `start_run`, `finish_run`, `reopen_run`); план — `publish_plan`, `verify_plan`, маршрут таска — `route_to` (целиком — `route_ticket`) в `run_moves.py`; посадка таска и единственный коммит — `run_land.py` (`land_to`, `commit_paths`; целиком — `land_ticket`), там же worktrees (`worktree_to`, `move_tree`) и полная проверка перед ревью и сдачей (`full_check_to`, `check_run`); `RunError` в команде превращает в `die` блокировка (`refusals`). `ap.py status` — JSON для IDE, поля только по `docs/shopfloor/core-api.md` (`docs/adr/0036`).
- Файлы тасков искать только через `ticket_files(run, pattern)` в `run_core.py` (там `glob.escape`): прямой glob по пути проекта ломается на `[`.
- Этап хранит `segments: [{startedAt, finishedAt|null}]`; минуты — сумма отрезков, нет `segments` — старый расчёт (`docs/adr/0006`).
- Маршрут таска задаёт оценка планировщика в файле таска: `**Класс:** механический|обычный|сложный`, `**Риск:** обычный|высокий`, `**Причина класса:**` (до 200 знаков; `check-plan` требует класс и причину); слов по тексту роутер не ищет (`docs/adr/0007`), зона остаётся нижней границей риска; профиль `cheap` разделён на `cheap_read` (haiku/low) и `cheap_code` (haiku/high); как старое имя `cheap` ведёт себя в сохранённых маршрутах, не проверено (`docs/adr/0002`, `0003`).
- Тесты, копирующие `ap.py` в харнесс, копируют и `run_core.py`, `run_moves.py`, `run_life.py`, `run_land.py`, `land_guard.py`, `state_io.py`, `brand.py`, `process_containment.py`.
