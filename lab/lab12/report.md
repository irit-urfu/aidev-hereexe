# Отчёт по ДЗ 12. Фича по методике 0.6 и обратная связь

## 1. Общие сведения и постановка фичи

- **Проект:** Let's Go (`irit-urfu/aidev-hereexe`, ветка `lab12` от `main` после слияния PR #34, базовый коммит `cfb070c`).
- **Версия методики:** `0.6.0`, зафиксированный коммит [`b1e8e85c71e4cdc05b8097aa3882c33e4cc1fc72`](https://github.com/Den-box/agent-development-method/tree/b1e8e85c71e4cdc05b8097aa3882c33e4cc1fc72) (не подменялась более новой версией).
- **Режим размещения и маршрут:** открытый режим (`mode: "open"`), рабочая папка методики в репозитории — [`lab/lab12/method-workspace/`](method-workspace/). Маршрут по 8 вопросам масштаба (`1: no`, `2–6: yes`, `7–8: no` в [`impact.json`](method-workspace/impact.json)) — `pipelines/change.md` с усиленным контуром новой пользовательской возможности (синхронизация документов до кода, изолированные приёмочные тесты, красный/зелёный коммиты, независимое ревью).
- **Ссылки на PR и CI:**
  - PR с фичей (`lab12` → `main`): https://github.com/irit-urfu/aidev-hereexe/pull/36
  - PR с обратной связью в `Den-box/agent-development-method`: https://github.com/Den-box/agent-development-method/pull/17
  - GitHub Actions CI на PR #36 (PostgreSQL 17, `pass`): [checks (3.13)](https://github.com/irit-urfu/aidev-hereexe/actions/runs/51157129163/job/157992498270), [checks (3.14)](https://github.com/irit-urfu/aidev-hereexe/actions/runs/51157129163/job/157992497531)

### Постановка одной небольшой фичи (ФТ-34)

- **Пользователь:** Р-2 Пользователь (владелец поездки).
- **Потребность:** после ручной перестановки мест маршрута кнопками «Выше» / «Ниже» (ФТ-27, БП-3) одним действием вернуть хронологический порядок посещений.
- **Сценарий:** С-3 «Уточнить маршрут и устранить конфликт» (новая альтернатива С-3г) на экране Э-06 «Поездка: маршрут и бюджет».
- **Ожидаемый результат:**
  - `GET /api/v1/trips/{tripId}?viewerTz=...` (`TripDetail`) возвращает булево поле `manualOrder`.
  - `POST /api/v1/trips/{tripId}/places/reset-order` (сессия, CSRF, `Idempotency-Key`, пустое тело или `{}`) в одной транзакции с блокировкой поездки и мест устанавливает `Trip.manual_order = False` и `Place.position = None`, возвращая `200 {"id": "<tripId>"}`.
  - На экране Э-06 при `manualOrder === true` в заголовке блока «Маршрут» отображается кнопка «По времени» (`#reset-order-btn`), скрытая при хронологическом порядке и после сброса; при ошибке или неизвестном результате сохраняется видимый список и доступен повтор с тем же `Idempotency-Key`.
- **ФТ и применимые НФТ:** `ФТ-34` (пост-MVP), сквозные `ФТ-4`, `ФТ-8`; применимые НФТ — `НФТ-3`, `НФТ-4`, `НФТ-5`, `НФТ-6`, `НФТ-11`, `НФТ-14`.
- **Границы:** схема БД и миграции не меняются (`Trip.manual_order` и `Place.position` уже существуют); модальное подтверждение и undo не вводятся; остальные экраны, бюджет, расходы и авторизация не затрагиваются.

## 2. Масштаб и ворота методики 0.6.0

Восемь вопросов масштаба с доказательствами зафиксированы в [`lab/lab12/method-workspace/impact.json`](method-workspace/impact.json) (`1: no`, `2–6: yes`, `7–8: no`). Фактические прогоны инструментов зафиксированной версии `b1e8e85`:

| Проверка / команда | Код выхода | Наблюдаемый результат |
|---|---:|---|
| `python checks/scan_secrets.py d:\FIIT\Ai-coding\aidev-hereexe --history` | `1` | Сотни ложных срабатываний внутри `.venv\Lib\site-packages` (Django/asgiref) и на синтетические тестовые данные (`example.com`, тестовые пароли). Реальных секретов и production-данных нет (карточка `К-1` в `conflicts.md`). |
| `python checks/run.py start lab/lab12/method-workspace` | `0` | Создана рабочая папка `lab/lab12/method-workspace/`. |
| `python checks/run.py holes lab/lab12/method-workspace` | `0` | Выведены открытые карточки `К-1`, `К-2` по владельцу `hereexe`. |
| `python checks/run.py check lab/lab12/method-workspace --stage after-a --repo . --base cfb070c8345df02d0616b21637b3004c78fd35a5` (до подтверждения человека) | `1` | Все технические проверки прошли, ворота остановили работу по `Т-1`–`Т-4`: «восстановленный критерий не подтверждён человеком до тестов». |
| `python checks/run.py next lab/lab12/method-workspace --stage after-a --repo . --base cfb070c8345df02d0616b21637b3004c78fd35a5` (после подтверждения человека) | `0` | `Проверки пройдены`; записаны `runs/after-a.json`, `runs/after-a.xml`, обновлён `orchestration.json`. |
| `python scripts/check_test_tree.py snapshot lab/lab12/method-workspace/tests lab/lab12/method-workspace/test-manifest.json` | `0` | `Манифест создан: 1 файлов`. |
| `python checks/run.py next lab/lab12/method-workspace --stage after-e --repo . --base cfb070c8345df02d0616b21637b3004c78fd35a5` | `1` | `tests` и `steps` пройдены; `sensitive` сработал на синтетические `example.com` и `HTTP_X_CSRFTOKEN=self.csrf` в `test_reset_order.py`; `invisible` сработал на собственный список `agent_terms` внутри `mode.json` в открытом режиме; `impact` отметил служебные файлы `runs/after-a.json` и `storage.json`. |
| `python scripts/check_test_tree.py check lab/lab12/method-workspace/tests lab/lab12/method-workspace/test-manifest.json` (после реализации и ревью) | `0` | `Дерево приёмочных тестов не изменилось`. |

## 3. Синхронизация документов до кода

| Изменение | Документ | Правка или причина, почему не нужна |
|---|---|---|
| Уточнение БП-3 (возврат к хронологическому порядку) | [`docs/vision.md`](../../docs/vision.md) | Обновлено правило БП-3 |
| Альтернатива С-3г и критерий И-6 | [`docs/product.md`](../../docs/product.md) | Добавлена `С-3г` и дополнена история `И-6` |
| Новое требование ФТ-34 и жизненный цикл ручного порядка | [`docs/spec.md`](../../docs/spec.md) | Добавлено `ФТ-34` в §4.5 и уточнение в §5 |
| Новый endpoint и поле `manualOrder` в `TripDetail` | [`docs/api.md`](../../docs/api.md) | Добавлен `POST /trips/{tripId}/places/reset-order` и `manualOrder` |
| Кнопка «По времени» на Э-06 | [`docs/design.md`](../../docs/design.md) | Дополнен раздел `Э-06` точным текстом и условием видимости |
| Операция модуля маршрута | [`docs/architecture.md`](../../docs/architecture.md) | Добавлена `reset_places_order(actor_id, trip_id) -> UUID` в `app/itinerary/` |
| Транзакционный сброс без миграций | [`docs/data-model.md`](../../docs/data-model.md) | Зафиксирован сброс `manual_order=False` и `position=NULL` под блокировкой поездки |
| Приёмочные случаи ФТ-34 | [`docs/testing.md`](../../docs/testing.md) | Добавлен раздел `Контрольные случаи ФТ-34` (`П-01`–`П-06`) |
| Трассировка ФТ | [`docs/completeness-matrix.md`](../../docs/completeness-matrix.md) | Добавлена строка `ФТ-34` |
| Дорожная карта MVP | [`docs/tasks.md`](../../docs/tasks.md) | Правка не нужна: защищённая дорожная карта MVP S-00–S-07 не меняется пост-MVP фичей ДЗ 12 |
| Чек-лист НФТ | [`docs/nfr-checklist.md`](../../docs/nfr-checklist.md) | Правка не нужна: пороги НФТ-1–НФТ-14 не изменились |
| Правила агента | [`AGENTS.md`](../../AGENTS.md) | Правка не нужна: защищён `agents-baseline.json` методики 0.6.0 |

## 4. Красный, зелёный и ревью-коммиты, проверки

- **Красный коммит (`8382336`):** синхронизация 9 документов + приёмочные тесты [`app/itinerary/tests/test_reset_order.py`](../../app/itinerary/tests/test_reset_order.py) (`П-01`–`П-06`), подготовленные отдельной изолированной сессией тестировщика без реализации.
  - Красный прогон на старом поведении (`python app/manage.py test itinerary.tests.test_reset_order -v 2 --noinput`, код выхода `1`): **6/6 FAIL** с осмысленными `AssertionError` (`None is not True` для `manualOrder`, `405 != 200`, `405 != 401`, отсутствие `#reset-order-btn`), без ошибок импорта и сборки.
  - Приёмочные тесты после красного коммита **не изменялись** (`check_test_tree.py check` → код выхода `0`).
- **Зелёный коммит (`05159c7`):** реализация `reset_places_order` (`app/itinerary/services.py`), `places_reset_order_api` (`app/itinerary/views.py`), маршрута `places/reset-order` выше `places/<place_id>` (`app/itinerary/urls.py`), поля `manualOrder` (`app/viewer/services.py`), кнопки `#reset-order-btn` (`app/viewer/templates/viewer/trip_detail.html`, `app/viewer/static/viewer/trip_detail.js`).
  - `python -m unittest discover -s tests -v`: **11/11 OK** (код `0`).
  - `python app/manage.py check` и `makemigrations --check --dry-run`: без замечаний и новых миграций (код `0`).
  - `python app/manage.py test itinerary.tests.test_reset_order -v 2 --noinput`: **6/6 OK** (код `0`).
  - Полный прогон `python app/manage.py test config users saving trips itinerary finance viewer -v 2 --noinput`: **89/90 OK** локально (единственное падение — `test_session_round_trips_on_postgresql_17`: `18 != 17` из-за локальной PostgreSQL 18); в GitHub Actions CI на PostgreSQL 17 ([Python 3.13](https://github.com/irit-urfu/aidev-hereexe/actions/runs/51157129163/job/157992498270), [Python 3.14](https://github.com/irit-urfu/aidev-hereexe/actions/runs/51157129163/job/157992497531)) все **90/90** Django-тестов и **11/11** модульных тестов прошли (`pass`).
- **Независимое ревью (отдельная read-only сессия, [`review.md`](method-workspace/review.md)) и коммит исправлений (`288603f`):**
  - **Major (принято и исправлено):** обновлена версия кеш-бастинга `trip_detail.js?v=6` → `?v=7` в `trip_detail.html`.
  - **Minor #3 (принято и исправлено):** кнопка «Повторить» в `#detail-status` теперь также блокирует `#reset-order-btn` на время повторного запроса (`triggerResetOrder(key)`).
  - **Minor #1–#2 (не менялись в этой итерации):** предложения усилить тест повтора `Idempotency-Key` и явно проверить `Cache-Control: no-store` в `test_reset_order.py` зафиксированы, но сами красные тесты не редактировались ради сохранения целостности `test-manifest.json`.
  - Повторный прогон после `288603f`: `11/11` модульных OK, `26/26` целевых Django-тестов (`itinerary`, `viewer`, `test_final_review_fixes`) OK, `manage.py check` OK, `check_test_tree.py check` OK.

## 5. Обратная связь по методике 0.6.0

В ходе реального применения зафиксированной версии `b1e8e85` выявлен воспроизводимый дефект в `checks/checks_core.py` (`check_sensitive` / `checks/scan_secrets.py`):
1. При запуске по инструкции из `METHOD.md` (`python3 checks/scan_secrets.py <репозиторий> --history`) сканер обходит `.venv/`, `node_modules/`, `__pycache__/` и выдаёт сотни ложных срабатываний на сторонние пакеты.
2. Флаг `--history` в `check_sensitive` срабатывал только при одновременной передаче `--repo` и `--base`, поэтому в задокументированном виде (`scan_secrets.py <репозиторий> --history`) история Git вообще не сканировалась.
3. Вызовы `git diff` / `git log` в `check_sensitive` не задавали `encoding="utf-8", errors="replace"`, что ломает работу на кириллических репозиториях под Windows (`cp1251`).

Подготовлен патч в ветке `fix/scan-secrets-venv-and-history` (исправление + 2 модульных теста в `checks/test_checks_core.py`, `15/15` тестов `test_checks_core.py` и `14/14` тестов `scripts/` пройдены) и открыт PR: https://github.com/Den-box/agent-development-method/pull/17.

## 6. Процесс, решения человека, ошибки, непроверенное и расход

### Ключевые промпты и роли сессий
1. **Основная сессия (координатор/реализатор):** постановка ДЗ 12 (Issue #35) с навыком `/idiomatic`, согласование фичи, ветки и требований с владельцем, синхронизация документов, реализация и сборка доказательств.
2. **Изолированная сессия тестировщика (`Acceptance Test Author`):** получила только `requirements.json`, `docs/api.md`, `docs/testing.md` и образец `test_places_manage.py` без реализации; создала `test_reset_order.py` (`П-01`–`П-06`).
3. **Изолированная сессия независимого ревью (`Independent Code Reviewer`, read-only):** получила только коммиты `8382336`, `05159c7` относительно `cfb070c` и документы требований без рассуждений автора; выявила Major по `?v=6` → `?v=7` и 3 Minor.

### Решения человека
1. Выбор фичи: «Сброс ручного порядка маршрута к хронологическому» (`ФТ-34`) вместо фильтрации списка поездок и дублирования поездки.
2. Разрешение на слияние PR #34, обновление `main` и создание ветки `lab12`.
3. Подтверждение восстановленных требований `Т-1`–`Т-4` и согласование таблицы правок 9 защищённых документов до написания тестов и кода (ворота `after-a`).
4. Финальная приёмка фичи ФТ-34 и разрешение на публикацию обоих PR подтверждены владельцем `hereexe` 22.12.2026.

### Ошибки агента и затруднения среды
- Docker Desktop на локальной Windows-машине не запустился (`dockerDesktopLinuxEngine` недоступен); для реальных тестов PostgreSQL поднят изолированный временный кластер локальной PostgreSQL 18 на порту `55439` (что дало ожидаемое расхождение `18 != 17` только в `test_session_round_trips_on_postgresql_17`).
- При первом запуске временной PostgreSQL команда `createdb.exe` повисла без `PGPASSWORD`, а позже `pg_ctl` остановился при выходе сессии оболочки — исправлено запуском/остановкой кластера в одной команде.
- В `lab/lab12/method-workspace/steps.json` агент вручную перезаписал список шагов до `["0", "A"]`, из-за чего `checks/run.py record-step ... J` вернул `Неизвестный шаг: J`.
- В зелёном коммите `05159c7` агент забыл обновить `?v=6` на `?v=7` у `trip_detail.js` — поймано независимым ревью и исправлено в `288603f`.

### Что помогло и что мешало в методике 0.6.0
- **Помогло:**
  - Машинные ворота `after-a` действительно заблокировали переход к тестам до явного подтверждения человеком восстановленных критериев `Т-1`–`Т-4`.
  - Манифест дерева тестов (`check_test_tree.py`) дисциплинирует не подгонять приёмочные тесты под реализацию.
  - Восемь вопросов масштаба в `impact.json` быстро отсекли лишние работы (миграции, НФТ-пороги) и подсветили обязательные границы (API, владение, идемпотентность).
  - Независимое ревью отдельной сессией реально поймало баг кэширования `trip_detail.js?v=6`.
- **Мешало:**
  - `scan_secrets.py` не исключает `.venv`/`node_modules` и игнорирует `--history` при вызове по инструкции из `METHOD.md`.
  - `check_invisible` в открытом режиме проверяет diff на `agent_terms`, срабатывая на сам файл `mode.json` рабочей папки.
  - `check_sensitive` даёт ложные срабатывания на RFC 2606 `@example.com` и имена заголовков вроде `HTTP_X_CSRFTOKEN=...` в тестах.
  - Тесты самой методики (`test_orchestrator.py`, `test_test_runner.py`) жёстко вызывают `python3`, который отсутствует на Windows.

### Непроверенное
- Ручной клик по кнопке «По времени» в живом браузере (проверены HTML, JS и интеграционные тесты API).
- Нагрузочные замеры `НФТ-1`, `НФТ-2`, `НФТ-8` и внешний HTTPS/HSTS (вне локального стенда).
- *(PostgreSQL 17, не доступная локально из-за Docker Desktop, проверена в GitHub Actions CI на PR #36: `checks (3.13)` и `checks (3.14)` — `pass`.)*

### Время и расход
- **Настенное время работы агента (без времени ожидания ответов человека):** ~25 минут (исследование, масштаб, синхронизация документов, изолированные тесты, реализация, прогоны на PostgreSQL, независимое ревью, исправления, патч для PR в методику и отчёт).
- **Время человека:** ответы на 3 развилки (выбор фичи, подтверждение `Т-1`–`Т-4`, финальная приёмка).
- **Расход токенов / нейрокредитов:** точные счётчики токенов и нейрокредитов текущей IDE-сессией в инструменты не экспортируются; недоступные измерения не выдумывались.
