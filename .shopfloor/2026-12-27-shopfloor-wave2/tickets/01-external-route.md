# 01 — Маршрут внешнего исполнителя в ядре (R09 брифа IDE)

**Требования:** R01, R04, R05, R06, R07, R08, R15, R17
**Зависит от:** —
**Зона:** `skills/shopfloor/tools/run_moves.py` · `skills/shopfloor/tools/run_core.py` · `tests/test_run_core.py` · `docs/shopfloor/core-api.md` · `docs/adr/`
**Волна:** 1
**Ревью:** да — запрет Opus и Fable не должен обходиться чужим провайдером
**Модель:** обычная
**Класс:** обычный
**Риск:** высокий
**Причина класса:** правка `route_to` рядом с проверкой строгого прогона и запретом премиум-моделей; маленький объём, но отказ должен быть закрытым
**Целевая проверка:** `py -3 -m unittest discover -s tests -p test_run_core.py`

## Что должно заработать

Обычный прогон принимает маршрут таска на DeepSeek: модель, усилие и причина записываются без профиля агента, `status` называет провайдера. Строгий прогон на внешнего провайдера отвечает отказом. Маршруты Claude и строгий режим не меняются.

## Из брифа, дословно

> «Сделай из docs/ide-brief.md только требование R09 «Маршрут внешнего исполнителя в ядре».»
> «R09 целиком, вместе с его «Готово, когда»: тест на DeepSeek в обычном прогоне, отказ в строгом, обновлённый docs/shopfloor/core-api.md. Маршруты Claude и строгий режим не меняются.»
> «Платные модели, DSH и Codex в тестах не запускай.»
> «Для тасков задай целевую проверку.»

Из R09 брифа IDE (`docs/ide-brief.md`): «`route_ticket` принимает провайдера из реестра и записывает модель, усилие и причину без профиля агента. Только для обычного прогона; строгий режим и его подписи не меняются. `status` отдаёт провайдера в `route`. Новое поле `api` не поднимает: так записано в договоре.»

## Разделы спецификации

«Решение» 1–5, «Решения по реализации», «Вне рамок»; `interfaces.md` — «Маршрут внешнего исполнителя (T01)».

## Указания

- Реестр — константа `EXTERNAL_PROVIDERS = ("deepseek",)` в `run_moves.py`; блок для внешнего провайдера в `route_to` стоит до блока `planned`, после проверки `sequentialHost`. Один путь: `ap.py ticket NN route --provider deepseek …` и `route_ticket` идут через него же.
- Запись: `{"provider", "model", "effort", "reason"}`, без `agentType`, `sig`, `verified`; `plannedRouting` у таска убирается. Вид `model` и `effort` — как у ветки `planned`; `reason` непустая.
- Имя модели с `opus`, `fable` или `astra` (любой регистр, в любом месте имени) отказывается; для проверки есть `model_router.is_premium_model` — `astra` добавить рядом, не меняя `model_router.py`.
- `status` в `run_core.py`: `route` берёт `model effort agentType provider`. Существующий тест «route is checked and seen in status» обновить под новый ключ (у Claude-маршрута `provider` теперь виден), не ослабляя его.
- `core-api.md`: ключ `provider` в таблице `status`; раздел «Choosing the model» — внешний провайдер, условия записи и отказы, маршрут без профиля. Текст по-английски, как соседний.
- ADR `docs/adr/0053-external-route-registry.md`, по-русски, одна страница: что принято, почему только `deepseek`, почему только вид имени, почему без профиля и подписи. Формат — как у соседних ADR.
- Тесты — в `tests/test_run_core.py`, сначала красные; ничего не запускают (ни `claude`, ни `dsh`, ни `codex`).

## Критерии приёмки

- [ ] `run_moves.route_ticket(base, "01", provider="deepseek", model="flash-test", effort="high", reason="выбрано")` в обычном прогоне пишет `routing == {"provider": "deepseek", "model": "flash-test", "effort": "high", "reason": "выбрано"}` без `agentType` и `sig`; `run_core.status` отдаёт у этого таска `route` с `provider == "deepseek"`
- [ ] У таска без маршрута `route` в `status` остаётся `null`; у маршрута Claude `route["provider"] == "anthropic"`; `API_VERSION` прежний
- [ ] При `strictRouting` и при `gateSigned` тот же вызов отвечает `RunError`, в тексте «строг», и в таске маршрута нет
- [ ] Взятый (`in-progress`), упавший и сданный таск маршрут не принимает: `RunError`, в тексте «не начат»
- [ ] Модели `opus`, `fable`, `astra` под провайдером `deepseek` — `RunError`; неизвестный провайдер (`mistral`) и пустая причина — `RunError`; `capabilities`, `policy` или `scores` вместе с `deepseek` — `RunError`
- [ ] Таск `F1` в обычном прогоне принимает маршрут `deepseek`; прежние тесты маршрутов Claude (`planned`, `F<n>`, строгий) проходят без правки их ожиданий, кроме добавленного ключа `provider`
- [ ] `docs/shopfloor/core-api.md` называет `provider` в `route` и описывает внешний провайдер; ADR 0053 лежит в `docs/adr/`
- [ ] `py -3 -m unittest discover -s tests -p test_run_core.py` зелёный; ни один тест не вызывает настоящие `claude`, `dsh`, `codex`
