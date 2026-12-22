# Итоговый пакет задачи — ДЗ 12 (ФТ-34 «Сброс ручного порядка маршрута»)

- Версия методики: `0.6.0`, зафиксированный коммит `b1e8e85c71e4cdc05b8097aa3882c33e4cc1fc72`.
- Базовый коммит ветки `lab12`: `cfb070c8345df02d0616b21637b3004c78fd35a5`.
- Красный коммит: `8382336`.
- Зелёный коммит: `05159c7`.
- Коммит исправлений по независимому ревью: `288603f`.

## Итоги требований

- **Т-1:** Выполнено. `reset_places_order` (`app/itinerary/services.py`) и `POST /api/v1/trips/{tripId}/places/reset-order` (`app/itinerary/views.py`, `urls.py`) в одной транзакции под блокировкой поездки и мест сбрасывают `Trip.manual_order=False` и `Place.position=None`, возвращая `200 {"id": "<tripId>"}`. Проверено `test_p01`, `test_p03`.
- **Т-2:** Выполнено. `GET /api/v1/trips/{tripId}?viewerTz=...` возвращает `manualOrder: true|false`; на Э-06 (`trip_detail.html`, `trip_detail.js?v=7`) добавлена кнопка `#reset-order-btn` («По времени», скрытая при `manualOrder=false`), вызывающая `POST .../places/reset-order` с `Idempotency-Key` и повтором при ошибке. Проверено `test_p01`, `test_p06`.
- **Т-3:** Выполнено. Защита `@protected_endpoint(["POST"])`, `_trip_owner_error`, валидация пустого тела/`{}` и `execute_idempotent_write` обеспечивают `401`, `403`, единый `404 trip_not_found`, `400 bad_request`, `405` и `409 key_reused`. Проверено `test_p04`, `test_p05`.
- **Т-4:** Выполнено. После сброса `GET /api/v1/trips/{tripId}` возвращает `manualOrder=false` и хронологический порядок (`start_at_utc ASC`, русский алфавит, UUID); новые места добавляются с `position=None` в хронологической позиции. Проверено `test_p01`, `test_p02`.

## Не проверено

- Живой ручной прогон кнопки «По времени» в браузере (проверены HTML-шаблон, JS-код и интеграционные тесты API).
- Прогон `test_session_round_trips_on_postgresql_17` на PostgreSQL 17 локально (Docker Desktop не ответил, локально запускалась изолированная PostgreSQL 18; PostgreSQL 17 проверяется в GitHub Actions CI после пуша `lab12`).
- Нагрузочные замеры НФТ-1, НФТ-2, НФТ-8 и внешний HTTPS/HSTS (как и в ДЗ 10, вне локального стенда).
