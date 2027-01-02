# Карта кода

> Откуда начинать, если пришёл в код, а не в предмет. Таблицы «файл — что делает»
> **генерируются** (`make map`, `tools/gen_map.py`): первая фраза докстринга файла
> под маркерами `<!-- map:begin … -->`. Руками здесь правятся только текст вокруг
> них, глоссарий и таблица «по задаче → куда идти». Маршруты, инструменты MCP,
> переменные окружения, миграции и цели Makefile — в [`inventory.md`](inventory.md).
> Тест `tests/test_docs_map.py` краснеет, если файл кода не назван в карте, карта
> называет несуществующий файл или таблицы отстали от кода.

## Что это

Dodo Audit Service (в коде и документах — Decimus) — сервис выездных проверок
пиццерий: аудитор фиксирует нарушения в Telegram-боте или мини-аппе, движок считает
оценку, управляющая компания и партнёры читают результат в веб-админке, а Claude и
Swarm — через MCP и API чтения. Какие поверхности есть и чем поднимаются — таблица
в [`README.md`](../README.md#что-уже-работает); кто и через какую дверь входит —
[`18-access-map.md`](18-access-map.md). Здесь — где что лежит в коде.

Порядок такой: сначала предмет (`02-domain.md`, `03-recording-rules.md`), потом эта
карта, потом документ нужного блока (`docs/furca/blocks/*.md` — контракты блоков).

## Глоссарий

Термины, на которых держится код и документы. Слово в коде и слово на экране не
всегда совпадают — тогда указаны оба.

| Термин | Что значит | Где живёт |
|---|---|---|
| Пространство (в коде — `tenant`, «тенант») | Замкнутый круг данных одной организации: её пиццерии, люди, проверки. Одно пространство — управляющая компания (код `HQ`), остальные — партнёры. Изоляция держится ключами схемы и политиками базы по пространству, которое ставит дверь (`src/db/space.py`, миграция `0062`), а не только фильтром в запросе. На экране и в разговоре говорят «пространство» | `src/db/spaces.py`, `src/domain/tenants.py`, `src/db/reach.py`, `src/db/space.py`; `docs/furca/blocks/spaces.md` |
| УК | Управляющая компания: владелец методики, видит всю сеть, принимает проверки партнёров. Её пространство — `HQ` | `src/domain/tenants.py` (`HQ_TENANT`), `docs/18-access-map.md` |
| Партнёр | Организация, чьи пиццерии проверяют; видит и правит только своё пространство и свои страны | `docs/18-access-map.md`, `src/db/reach.py` |
| Роль | Одна из шести: в пространстве УК — главный админ (`superadmin`), админ (`admin`), контроль (`control`), аудитор (`auditor`); у партнёра — админ и аудитор | `src/domain/tenants.py`, `src/web/access_policy.py`, `src/mcp/policy.py` |
| Контроль, контролинг | Роль УК и люди, которые ведут рейтинги: загружают и правят рейтинги, ведут своих людей; проверок не касаются никак — ни «Главной», ни «Проверок» даже на чтение (D420), после входа попадают в «Рейтинги» | `docs/26-web-access.md` (роль «контроль»), `src/domain/permissions.py` (матрица), `src/mcp/policy.py` |
| Методика | Что и как проверяется: чек-лист, зоны, критерии классов, ставки вычетов, порядок обхода. Данные управляющей компании, вне git; версионируется изданиями | `docs/02-domain.md`, `src/domain/checklist.py`, `src/domain/version.py`, `src/domain/edition.py` |
| Чек-лист | Перечень пунктов методики с кодами, зонами и допустимыми классами. Правится одной дверью — через хранилище версий | `engine/manage.py`, `src/mcp/checklist.py`, `src/web/methodology.py` |
| Зона | Участок точки, на который делится оценка (десять зон, у каждой своя доля). Код зоны — сущность, название — перевод | `docs/02-domain.md`, `src/domain/checklist.py`, `src/bot/zones.py` (зона из слов аудитора) |
| Класс D1 / D2 / D3 | Критичность нарушения по критериям УК: D1 — отклонение (вычет 0,5 п.п.), D2 — существенное (2 п.п.), D3 — критическое (сжигает долю зоны). Ещё `R` — рекомендация без вычета | `docs/02-domain.md`, ставки — в данных методики (`scoring.json`), не в коде |
| Находка (в коде — запись, `finding`) | Одно зафиксированное нарушение: пункт, класс, зона, формулировка, кадры. В отчёт попадает только после подтверждения аудитора | `src/domain/findings.py`, `src/db/models.py`, `docs/03-recording-rules.md` |
| Обход (`walk`) | Проход аудитора по точке: порядок зон и пунктов, что ещё не осмотрено | `src/domain/route.py`, `docs/13-walk-mini-app.md` |
| Мини-апп | Рабочий экран обхода внутри Telegram: что не осмотрено, что было в прошлый раз, запись прямо там. Отдельный сервис со своим адресом `/tg/walk*` | `src/web/walk*.py`, `docs/13-walk-mini-app.md` |
| Оценка | Процент, буква и разбивка по зонам. Считает только движок; ни бот, ни веб, ни модель не пересчитывают | `engine/audit.py score`, `src/domain/scoring.py`, `src/report/rescore.py` |
| Повтор | Нарушение, которое было в прошлой проверке точки и не устранено; вычитает вдвое. Действует в момент расчёта и задним числом ничего не меняет | `docs/02-domain.md`, `src/bot/repeats.py` |
| Кадр | Фотография к записи; хранится в S3-совместимом хранилище, в вебе показывается сжатой копией | `src/db/photos.py`, `src/db/previews.py`, `src/db/storage.py` |
| Словарь синонимов (`photo-cues`; в коде и старых записях — «карта кадров», «карта слов») | Данные методики: какими словами аудитор называет нарушение или объект → какой пункт и какая зона за ними стоят. Нужна быстрому пути разбора, без неё каждый комментарий уходит в модель | `src/recognize/cues.py`, `src/recognize/fastpath.py`, `docs/furca/blocks/recognize.md` |
| Сдача, приёмка | Аудитор сдаёт проверку (`handover`); она лежит в базе `draft` на приёмке — её вычитывают, правят с пересчётом оценки (правит и УК, и партнёр; каждая правка пишется в журнал правок `inspection_edits` в той же транзакции: кто, когда, было → стало) и подтверждают, после чего она `finalized` и заморожена политиками базы | `src/domain/handover.py`, `src/db/accept.py`, `src/db/revise.py`, `src/db/inspection_edits.py`, `src/web/review.py` |
| Снятие | Отзыв сданной проверки из истории: помечается, не удаляется, причина обязательна. Делает только роль «администратор истории» | `src/db/retract.py`, `src/mcp/retraction.py`, `docs/furca/blocks/db.md` |
| Перенос | Смена даты и пиццерии у проверки; история каждой правки пишется самой базой | `src/db/move.py` |
| Legacy-проверка | Историческая проверка, загруженная из старого отчёта (`origin = 'legacy'`): оценка переносится как есть и нигде не пересчитывается | `src/db/imports_legacy.py`, `src/mcp/imports.py`, `docs/14-history-import.md` |
| План действий (экшн-план) | Ответ партнёра на запрос УК по проверке с D2/D3: файл с версиями, приём и возврат | `src/db/action_plans.py`, `src/web/action_plans.py`, `docs/29-action-plans.md` |
| Предписание | Письмо УК партнёру с требованием: черновик, отправка через почту сотрудника, ответ партнёра, закрытие | `src/db/prescriptions.py`, `src/web/prescriptions.py` |
| РС, РКО | Рейтинг стандартов и рейтинг клиентского опыта: средние оценки по пиццериям из выгрузок Dodo IS; раздел «Рейтинги» | `docs/15-ratings.md`, `src/ratings/` |
| Агрегатор | Площадка доставки с оценками пиццерий (Wolt, Glovo, Bolt Food, Yemeksepeti и др.); оценки собираются раз в сутки | `docs/17-aggregators.md`, `src/ratings/aggregators/` |
| Качество, здоровье сети | Раздел «Качество»: рабочая страница здоровья — РКО, РС, КР, карты, агрегаторы, доли заказов, выручка, наша проверка по странам и пиццериям за месяц, с движением к прошлому месяцу (D677); главная — кластеры и разбор кластера (D817) | `docs/21-quality.md`, `src/domain/quality.py`, `src/web/quality_page.py`, `src/web/quality_clusters.py` |
| Обучение | Раздел «Обучение»: обученность пиццерий по данным iSpring LMS (завершено / назначено), снимок раз в сутки; только счётчики, данных о сотрудниках нет (D575) | `docs/20-training.md`, `src/learning/`, `src/domain/training_metrics.py` |
| Pointer | Внешний API оценок и отзывов с карт | `docs/09-pointer-api.md`, `src/ratings/pointer.py` |
| Свод пиццерий | Таблица сведений о пиццериях, из которой наполняется справочник профилей | `docs/16-unit-profiles.md`, `src/ratings/svod.py` |
| Swarm | Внутренняя платформа команды, главная которой показывает наши данные. Читает их по API чтения, своих копий не держит | `src/web/swarm_api.py`, `docs/31-swarm-api.md` (раздел «API чтения для Swarm») |
| MCP | Протокол, которым Claude у человека читает историю проверок и правит методику и рейтинги. Свой сервер, только петля, наружу — туннелем | `src/mcp/`, `docs/furca/blocks/mcp.md`, [`inventory.md`](inventory.md) |
| Личный токен | Ключ Claude Desktop, который человек с учёткой выпускает себе сам — в своих настройках на сайте (в боте и мини-аппе подключения Claude нет, D626); никто никому его не выдаёт (D448). В базе — отпечаток, учётка, роль, срок. Права — по роли учётки и допускам пространства; срок 30 дней (`MCP_TOKEN_TTL_DAYS`); отключение учётки и смена роли гасят его сразу. Не путать со служебным токеном `MCP_TOKENS` из `.env` | `src/db/mcp_access.py`, `src/mcp/policy.py`, `docs/furca/blocks/mcp.md` |
| Сервисный токен | Ключ внешнего сервиса к API чтения (`/api/v1/*`): только чтение, право на каждый метод, страны и срок у ключа | `src/db/api_access.py`, `tools/api_token.py`, `docs/18-access-map.md` |
| Ключи сервисов | Ключи внешних сервисов (модель, Pointer, iSpring, приложение маркетплейса Dodo IS — реестр `src/domain/service_keys.py`): вставляются главным админом на «Ключах и API» (пара Dodo IS — на вкладке «Dodo IS»), лежат в базе зашифрованными (`SECRETS_KEY` — вне базы), иначе берутся из окружения (`OPENAI_API_KEY`, `POINTER_API_KEY`, …); сохранение — после второго шага входа, свежего подтверждения и проверки у провайдера | `src/domain/service_keys.py`, `src/db/service_keys.py`, `src/db/secret_crypto.py`, `src/web/service_keys_screen.py`, `docs/27-web-administration.md` |
| FURCA | Процесс разработки проекта: анкета, спека, блоки с контрактами, граф задач, журнал решений. Артефакты — в `docs/furca/` | `docs/furca/`, `progress.md`, `tasks.md` |
| D###, T###, #N | Номер решения владельца (`docs/furca/decisions.md`), номер задачи стройки (`tasks.md`), номер issue на GitHub. Ссылки на них стоят в докстрингах — это «почему так» | `docs/furca/decisions.md`, `tasks.md` |
| Тестовая база | Тесты блока `db` и всего, что ходит в Postgres, идут на отдельной базе; без неё пропускаются, а пропуск — не зелёный | `Makefile` (`make test`), `tests/db_harness.py`, `tests/conftest.py` |

## Как устроен репозиторий

| Каталог | Роль |
|---|---|
| `src/` | Продукт: бот, веб, MCP, база, разбор моделью, сборка отчёта, предметная область, рейтинги |
| `engine/` | Движок: оценка, PDF, правка чек-листа. Вызывается **подпроцессом**, не импортом |
| `tools/`, `scripts/` | Операционка: сиды, замеры, учётки, проверки доступа; раскатка и смоук |
| `tests/` | Тесты; `tests/methodology/` — синтетическая методика, по которой они идут |
| `docs/` | Документы: предмет `01`–`36`, контракты блоков `docs/furca/`, эта карта и инвентарь; `docs/history/` — исторические, не инструкции |
| `front/` | Cloudflare Worker'ы: постоянные адреса админки и MCP |
| `deploy/`, `docker-compose*.yml`, `Dockerfile` | Сборка и состав сервисов |
| `demo/`, `checklist-blank/` | Синтетический демо-набор; пустой бланк чек-листа |

Слои кода, сверху вниз (обратный импорт запрещён, `make bounds`): `tools`; `bot`,
`mcp`, `web` — три равные поверхности, друг друга по договорённости не импортируют;
`ratings`; `recognize`, `report`, `db`; `domain`. Подробности — `[tool.importlinter]`
в `pyproject.toml`.

## src/web — веб-админка и мини-апп

Flask-приложение управляющей компании и партнёров. Вход обязателен на каждом адресе,
кроме перечня `OPEN_ENDPOINTS` в `src/web/auth.py`; заслоны ролей и пространств
стоят в `src/web/app.py` (`_install_*_gate`). Разделы навигации и признак «построен»
— `src/web/sections.py`. Тексты — каталогом по ключам, язык — параметр. Список
маршрутов с файлами — [`inventory.md`](inventory.md).

### Сборка приложения и общее

`app.py` собирает приложение и ещё держит часть экранов; остальные экраны
подключаются своими `install(app, conf)`.

<!-- map:begin files src/web/{space_merge_screen,methodology_config,actor_labels,space_limits_view,onboarding_tour,onboarding_screen,onboarding_facts,onboarding,feedback_telegram,feedback,unit_links,trip_dates,technical_condition,technical_settings,technical_photos,__main__,app,assets,config,dates,db_refusal,errors,icons,sections,server_limits,view,webauthn_rp,aggregators_admin,aggregators_actions,mailing_documents,mailings_content,prescription_notice,navigation,ratings_clients,unit_profile_edit}.py -->
| Файл | Что делает |
|---|---|
| `src/web/__main__.py` | Точка входа веб-админки: `python -m src.web` |
| `src/web/actor_labels.py` | Human-readable actor names for inspection cards; stored audit actors stay unchanged |
| `src/web/aggregators_actions.py` | Ручные решения по охвату агрегаторов (D700): «нет на площадке» и закреплённая привязка |
| `src/web/aggregators_admin.py` | Административный охват агрегаторов: существующие ячейки и недельная свежесть (#1391) |
| `src/web/app.py` | Веб-админка управляющей компании: маршруты и сборка приложения |
| `src/web/assets.py` | Статика админки: отпечаток в адресе и долгий кеш |
| `src/web/config.py` | Окружение веб-админки: адрес, порт, тенант, язык интерфейса, ключ подписи |
| `src/web/dates.py` | Дата для человека: «6 сен 2026», а не `2026-09-06` и не `06.09.2026` (#963) |
| `src/web/db_refusal.py` | Отказ базы словами для вошедшего — без устройства стенда (#515, F-012 аудита 12.10) |
| `src/web/errors.py` | Отказы блока `web` |
| `src/web/feedback.py` | Кнопка «Обратная связь» (D761 п.6) и одноимённая вкладка «Администрирования» |
| `src/web/feedback_telegram.py` | Отправка отзыва из кнопки «Обратная связь» в чат Telegram команды (D761 п.6) |
| `src/web/icons.py` | Иконки админки — набор линейки из дизайн-системы (`static/icons.json`) |
| `src/web/mailing_documents.py` | Actual plan letter and prescription document consumers; no sending |
| `src/web/mailings_content.py` | Message template editor/preview; no outbound communication |
| `src/web/methodology_config.py` | Form adapters for the versioned constructor; no scoring is performed here |
| `src/web/navigation.py` | Постоянное подменю оболочки: доступные разделы рейтингов без запроса данных |
| `src/web/onboarding.py` | «Начало работы» партнёра (D756, D759 п.6): какие шаги у роли и что из них сделано |
| `src/web/onboarding_facts.py` | Факты для «Начала работы»: что есть у человека и в его пространстве (D756) |
| `src/web/onboarding_screen.py` | «Начало работы» и тур по интерфейсу: карточка, пометки человека, данные для оболочки (D756) |
| `src/web/onboarding_tour.py` | Тур по интерфейсу (D756, D759 п.6): какие шаги увидит человек и что в них написано |
| `src/web/prescription_notice.py` | Сборка предписания из проверки в вебе: отбор нарушений, форма, документ PDF (шаг 3, D602, D606) |
| `src/web/ratings_clients.py` | Клиентские оценки из существующих месячных агрегатов Dodo IS |
| `src/web/sections.py` | Разделы веб-админки и признак «построен / не построен» (D138) |
| `src/web/server_limits.py` | Явные пределы сервера `waitress` и предел одновременных медленных запросов |
| `src/web/space_limits_view.py` | Лимиты пространства для экрана «Пространства» (D759 п.5, #1670) |
| `src/web/space_merge_screen.py` | One superadmin workflow; no automatic action on opening a page |
| `src/web/technical_condition.py` | Отдельный просмотр холодильников и технической истории пиццерии в её охвате |
| `src/web/technical_photos.py` | Technical photo editor: existing inspection permissions, bounded uploads and history |
| `src/web/technical_settings.py` | HQ operational switch, independent of the edition's important-check configuration |
| `src/web/trip_dates.py` | Даты новой поездки: посещения определяют период, отдельный диапазон необязателен |
| `src/web/unit_links.py` | Ссылки на экран пиццерии и страны из «Качества» и «Рейтингов» (#1603) |
| `src/web/unit_profile_edit.py` | Edit existing pizzeria fields from the country card: contacts, name and synonyms (#2065) |
| `src/web/view.py` | Подготовка того, что уже посчитано, к показу |
| `src/web/webauthn_rp.py` | Ключи доступа (WebAuthn): тонкая обёртка над `webauthn` (duo-labs/py_webauthn, D463) |
<!-- map:end -->

### Экраны

Страница = модуль с маршрутами (`install` или `_register_*` в `app.py`) + шаблон в
`src/web/templates/<раздел>/` + тексты в `texts_<раздел>.py`.

<!-- map:begin files src/web/{space_limits_view,onboarding_tour,onboarding_screen,onboarding_facts,onboarding,feedback_telegram,feedback,unit_links,trip_dates,technical_condition,plan_archive,action_plans,plan_roundtrip,plan_rows,plan_sheet,actions_columns,actions_screen,osb,calendar_screen,calendar_view,country,country_filter,country_page,country_settings,country_contacts_actions,countries_screen,mailings_screen,mailings_template,mailing_copy,country_summary,country_units,edition,geo_names,google_mail,grade_explain,connect_reminder,home_board,item_labels,home_page,home_settings,home_ratings,home_ratings_block,inspection_titles,inspections,letter_draft,batch_letter,methodology,methodology_view,overview,plan_template,prescriptions,proofread,ratings,ratings_scope,ratings_matrix,ratings_overview,ratings_trends,ratings_calendar,ratings_freshness,ratings_line,ratings_risk,ratings_sheet,ratings_nav,ratings_platforms,ratings_words,inspection_timeline,inspection_followup,inspection_notes,inspection_remediation,registry_period,registry_view,registry_chart,safe_link,review,revision,to_inspect,unit_add,unit_card,training_page,training_roles_view,quality_page,quality_detail,quality_clusters,quality_history,quality_visuals,quality_evidence,quality_inputs,quality_cells}.py -->
| Файл | Что делает |
|---|---|
| `src/web/action_plans.py` | Экшн-планы в вебе: вкладка «Экшн-планы» раздела «Действия» (волна 2, D263–D274, D526) |
| `src/web/actions_columns.py` | «Столбец стран слева, блоки по состоянию справа» — «ОСБ» и «Действия» (D611) |
| `src/web/actions_screen.py` | Раздел «Действия»: экшн-планы и предписания — один экран у УК и партнёра (D526, D527) |
| `src/web/batch_letter.py` | Общее письмо по нескольким проверкам страны: окно на экране страны (D739, #1579) |
| `src/web/calendar_screen.py` | Раздел «Календарь» (D497): сетка месяца с проверками и поездками (D505, D506) |
| `src/web/calendar_view.py` | Сетка месяца на экране «Календарь» (D497): проверки по дням |
| `src/web/connect_reminder.py` | Напоминание на «Главной»: привяжите бота и подключите Claude (27.10.2026) |
| `src/web/countries_screen.py` | Вкладка «Страны» раздела «Администрирование» (D640, D690) |
| `src/web/country.py` | Экран «Страны» (прежде «Пиццерии»): снимок страны и история пиццерии (D260, D262, D512) |
| `src/web/country_contacts_actions.py` | Validated country-contact writes; HQ administration only, without outbound mail |
| `src/web/country_filter.py` | Постоянный отбор стран экрана «Страны» (D536): «мне нужен только Кавказ» |
| `src/web/country_page.py` | Экран «Страны»: фильтры над статистикой страны и историей пиццерии |
| `src/web/country_settings.py` | Карточка страны для чтения и административные формы (D539, D640, D690) |
| `src/web/country_summary.py` | Сводка экрана «Страны» (D467): цифры периода и девелоперы стран |
| `src/web/country_units.py` | Строки пиццерий экрана «Страны» (D467): одна строка на пиццерию |
| `src/web/edition.py` | День публикации издания методики — для шапки проверки на приёмке |
| `src/web/feedback.py` | Кнопка «Обратная связь» (D761 п.6) и одноимённая вкладка «Администрирования» |
| `src/web/feedback_telegram.py` | Отправка отзыва из кнопки «Обратная связь» в чат Telegram команды (D761 п.6) |
| `src/web/geo_names.py` | Названия стран и городов для людей — по коду из справочника точек |
| `src/web/google_mail.py` | Черновик письма партнёру в почте вошедшего (D174, D176, #332) |
| `src/web/grade_explain.py` | «Почему такая буква» и «расшифровка» для карточки проверки (D490) |
| `src/web/home_board.py` | Задания карточки «Требует внимания» на «Главной» (D378, D398): стикеры по живым счётчикам |
| `src/web/home_page.py` | Экран «Главная» (D378): по образцу новой главной Swarm Brain |
| `src/web/home_ratings.py` | Блоки «Стандарты · РС» и «Клиентский опыт · РКО» на «Главной» (D378) |
| `src/web/home_ratings_block.py` | Блок «Рейтинги» на «Главной» (D418): РС, РКО, карты и агрегаторы (D557) — по кластерам (D502) |
| `src/web/home_settings.py` | Вкладка «Главная» раздела «Администрирование» (D728): настройки сети для главной |
| `src/web/inspection_followup.py` | Работа по проверке: исходные файлы и общая лента комментариев в карточке |
| `src/web/inspection_notes.py` | Website form for visit context, backed by the existing report notes |
| `src/web/inspection_remediation.py` | Чек-лист исправлений в карточке принятой проверки и решения проверяющего |
| `src/web/inspection_timeline.py` | Динамика проверок по датам; количество отдельно по годам или месяцам |
| `src/web/inspection_titles.py` | Формулировки пунктов методики по коду — для деталей проверки в API Swarm (D391) |
| `src/web/inspections.py` | Раздел «Проверки»: что показать и чем это взято |
| `src/web/item_labels.py` | Пункт чек-листа для человека на экранах веба: «Порядок 13», а не `CLN13` (20.10.2026) |
| `src/web/letter_draft.py` | Письмо уходит в черновики почты вошедшего (T352, D174, D176, D185, #332) |
| `src/web/mailing_copy.py` | Список копий УК для «Копии» черновика письма (D608, #1130): одна дверь на все виды |
| `src/web/mailings_screen.py` | Вкладка «Письма и уведомления» раздела «Администрирование» (D608, #1130, #977) |
| `src/web/mailings_template.py` | Шаблон письма партнёру по проверке во вкладке «Письма и уведомления» (D550, D608, #977, #1130) |
| `src/web/methodology.py` | Раздел «Методика»: правка состава чек-листа той же дверью, что MCP и CLI |
| `src/web/methodology_view.py` | Экран чек-листа (D197): отбор, группировка и соседи пункта |
| `src/web/onboarding.py` | «Начало работы» партнёра (D756, D759 п.6): какие шаги у роли и что из них сделано |
| `src/web/onboarding_facts.py` | Факты для «Начала работы»: что есть у человека и в его пространстве (D756) |
| `src/web/onboarding_screen.py` | «Начало работы» и тур по интерфейсу: карточка, пометки человека, данные для оболочки (D756) |
| `src/web/onboarding_tour.py` | Тур по интерфейсу (D756, D759 п.6): какие шаги увидит человек и что в них написано |
| `src/web/osb.py` | Страница «ОСБ»: очереди предписаний сети (D599, D606; шаг 1 спеки 2026-10-21-osb-prescriptions) |
| `src/web/overview.py` | Экран «Обзор сети»: что показать и чем это взято |
| `src/web/plan_archive.py` | Read-only administration archive for the paused electronic action-plan workflow |
| `src/web/plan_roundtrip.py` | Файл «туда и обратно» электронного плана на экране (#1168, шаг 3) |
| `src/web/plan_rows.py` | Строки электронного плана в вебе: запись партнёра и вердикты УК (#1168, D613, D617, D618, D621) |
| `src/web/plan_sheet.py` | Электронный план исправлений — `.xlsx` туда и обратно (шаг 3 эпика #1168) |
| `src/web/plan_template.py` | Шаблон экшн-плана — `.xlsx` из записей проверки (#976, ступень 1) |
| `src/web/prescriptions.py` | Предписания в вебе: вкладка «Предписания» «Действий» и записи (D266, D270, D275, D526, D599) |
| `src/web/proofread.py` | «Добавить нарушение» на вычитке: подбор пункта по словам и кадрам (D535) |
| `src/web/quality_cells.py` | Ячейки таблицы «Качества»: текст значения, движение к прошлому месяцу, подсветка |
| `src/web/quality_clusters.py` | Представления «Кластеры» и «Разбор кластера» страницы качества (D817) |
| `src/web/quality_detail.py` | Country indicator selection and presentation; calculations remain in quality_data |
| `src/web/quality_evidence.py` | Пояснение качества: исходные метрики, охват, история и параметры действующего расчёта |
| `src/web/quality_history.py` | Помесячная динамика метрик качества: отложенное чтение в охвате пользователя |
| `src/web/quality_inputs.py` | Ручные месячные оценки на странице «Качество», с правом управления рейтингами |
| `src/web/quality_page.py` | Экран «Качество»: рабочая страница здоровья по странам и пиццериям за период |
| `src/web/quality_visuals.py` | Представления качества: готовые оценки и предварительные визуальные ориентиры |
| `src/web/ratings.py` | Раздел «Рейтинги» (спека 2026-10-08) и подраздел «Загрузки» |
| `src/web/ratings_calendar.py` | Период раздела «Рейтинги»: «‹ 2026 Q3 ›», по щелчку — календарь «с — по» |
| `src/web/ratings_freshness.py` | Таблица свежести под значком «?» у заголовка «Рейтингов» (D659) |
| `src/web/ratings_line.py` | График средних раздела «Рейтинги» (D396): линия по периодам рейтинга |
| `src/web/ratings_matrix.py` | Compact country groups for rating period matrices; one pinned identity column |
| `src/web/ratings_nav.py` | Разделы «Рейтингов» и подменю в общей навигации (D660) |
| `src/web/ratings_overview.py` | Pizzeria comparison from the exact source facts already loaded by the overview |
| `src/web/ratings_platforms.py` | Разделы «Агрегаторы» и «Карты» (D660): охват пиццерий площадками |
| `src/web/ratings_risk.py` | Раздел «Пиццерии в зоне риска» (D658): собирает источники и отдаёт общий список |
| `src/web/ratings_scope.py` | Ratings country selection: a shareable subset, seeded from the saved preference |
| `src/web/ratings_sheet.py` | Блок «Таблица контроля» на «Загрузках»: когда забирали, чем кончилось, кнопка (D464) |
| `src/web/ratings_trends.py` | Small rating histories as geometry and adjacent changes, without grading |
| `src/web/ratings_words.py` | Периоды и месяцы раздела «Рейтинги» словами, а не ключами (`2026-Q3`, `2026-10`) |
| `src/web/registry_chart.py` | «Проверки»: итог, месяцы и график баллов во времени (D795) |
| `src/web/registry_period.py` | Период реестра проверок: «с — по» по дате обхода |
| `src/web/registry_view.py` | Реестр проверок: отбор строк и подписи периода — без прав и без оценок |
| `src/web/review.py` | Чек-лист той версии, по которой считали проверку, — для правки записей на вычитке (D535) |
| `src/web/revision.py` | Правка записи на приёмке с пересчётом отчёта (D200) |
| `src/web/safe_link.py` | Безопасная ссылка на источник проверки (`source_ref`) |
| `src/web/space_limits_view.py` | Лимиты пространства для экрана «Пространства» (D759 п.5, #1670) |
| `src/web/technical_condition.py` | Отдельный просмотр холодильников и технической истории пиццерии в её охвате |
| `src/web/to_inspect.py` | «Где не проведено» на «Проверках» (D399; D418, D466, D497 — переезды; D501 — вернулся сюда) |
| `src/web/training_page.py` | Экран «Обучение»: обученность пиццерий по данным iSpring (D574, D575, D578, #906) |
| `src/web/training_roles_view.py` | Разрез экрана «Обучение» по должностям: ячейки матрицы, воронка пиццерии, материалы |
| `src/web/trip_dates.py` | Даты новой поездки: посещения определяют период, отдельный диапазон необязателен |
| `src/web/unit_add.py` | Новая пиццерия из веб-админки: экран страны → «Добавить пиццерию» (#437, D240) |
| `src/web/unit_card.py` | Карточка точки: где пиццерия сейчас, куда движется и что у неё не чинится |
| `src/web/unit_links.py` | Ссылки на экран пиццерии и страны из «Качества» и «Рейтингов» (#1603) |
<!-- map:end -->

### Вход, пользователи и доступ

Вход паролем и Google, сессия в подписанной куке, заслон происхождения формы,
экран «Пользователи» с карточкой человека, раздел «Администрирование» (D639) с вкладкой
«Подключения» (состояние подключений, D638) и «Ключи и API» (ключи сервисов и ключи API, D650), подключение
Claude входом через сайт (OAuth).

<!-- map:begin files src/web/{space_limits_view,onboarding_tour,onboarding_screen,onboarding_facts,onboarding,feedback_telegram,feedback,unit_links,trip_dates,technical_condition,calendar_tracking,model_availability,space_model_keys,access_policy,calendar_connect,photo_upload,dodois_connect,dodois_screen,account_menu,accounts,auth,notifications,product_updates,connections_form,demo_entry,landing,connections_screen,google_auth,google_link,google_profile,guard,journal,journal_screen,login_alert,oauth,service_keys_screen,origin,administration,admin_health,partner_spaces,people,profile,passkey_login,peek,proxy,remote,security_headers,reauth,prove_return,second_step,security_screen,settings_screen,ui_lang,usage_screen,usage_view,users_claude,users_mcp,users_page,users_screen,users_deletion_screen,users_view}.py -->
| Файл | Что делает |
|---|---|
| `src/web/access_policy.py` | Кто кого ведёт на экране «Пользователи» (#585, D362, D364) — одно правило на экран |
| `src/web/account_menu.py` | Меню учётки (D468): состояние подключений для строки «Подключения» |
| `src/web/accounts.py` | Учётки админки так, как их видит экран (T338, #322) |
| `src/web/admin_health.py` | Блок «Состояние подключений» вкладки «Подключения» (D638, #1251): строки и итог |
| `src/web/administration.py` | Раздел «Администрирование» (D639, #1251): все настройки сервиса, вкладки по роли |
| `src/web/auth.py` | Вход в админку: форма, сессия в подписанной куке, выход (T323, D155) |
| `src/web/calendar_connect.py` | Подключить и отключить Google Календарь из «Настроек» (D740, D741, #1590) |
| `src/web/calendar_tracking.py` | Observed calendar-consent stages: issued response, explicit POST, OAuth outcome |
| `src/web/connections_form.py` | Разбор формы «Подключить сервис» и правки сервиса (D425) |
| `src/web/connections_screen.py` | Вкладки «Подключения» и «Ключи и API» раздела «Администрирование» (D638, D639, D650) |
| `src/web/demo_entry.py` | Вход в открытое демо (D524): выбор роли и сессия без пароля — только на стенде демо |
| `src/web/dodois_connect.py` | Публичная страница входа в Dodo IS по ссылке-приглашению (D640b, #951) |
| `src/web/dodois_screen.py` | Вкладка «Dodo IS» раздела «Администрирование»: входы по странам и ссылки (D640b, D641, #951) |
| `src/web/feedback.py` | Кнопка «Обратная связь» (D761 п.6) и одноимённая вкладка «Администрирования» |
| `src/web/feedback_telegram.py` | Отправка отзыва из кнопки «Обратная связь» в чат Telegram команды (D761 п.6) |
| `src/web/google_auth.py` | Вход в админку по учётке Google (T332, D163, D168) |
| `src/web/google_link.py` | Привязка своей почты Google из «Настроек» (D447, D450, D430) |
| `src/web/google_profile.py` | Имя и фото из Google в учётку (D468): скачать фото один раз и записать |
| `src/web/guard.py` | Заслон прав веба: каждый маршрут спрашивает матрицу (`src/domain/permissions.py`) |
| `src/web/journal.py` | Журналы входов и действий на стороне веба (D462, `0067`) |
| `src/web/journal_screen.py` | Экраны журналов (D462): «Журнал» главного админа и «Журнал входов» человека |
| `src/web/landing.py` | Посадочная страница продукта (D524): что такое Decimus, «Войти» и «Открыть демо» |
| `src/web/login_alert.py` | Сообщение владельцу о каждом входе главного админа в админку (D720) |
| `src/web/model_availability.py` | Подсказка о ключе и ссылка на настройки без значения секрета |
| `src/web/notifications.py` | Колокольчик и красные точки: уведомления в приложении (#1129, D604, D614) |
| `src/web/oauth.py` | Сервер авторизации OAuth для подключения нейросетей к MCP (D417, D695) |
| `src/web/onboarding.py` | «Начало работы» партнёра (D756, D759 п.6): какие шаги у роли и что из них сделано |
| `src/web/onboarding_facts.py` | Факты для «Начала работы»: что есть у человека и в его пространстве (D756) |
| `src/web/onboarding_screen.py` | «Начало работы» и тур по интерфейсу: карточка, пометки человека, данные для оболочки (D756) |
| `src/web/onboarding_tour.py` | Тур по интерфейсу (D756, D759 п.6): какие шаги увидит человек и что в них написано |
| `src/web/origin.py` | Заслон происхождения: пропустить отправку формы только со своей же страницы |
| `src/web/partner_spaces.py` | Пространства партнёров на экране «Пользователи» (#585, D364) |
| `src/web/passkey_login.py` | Вход ключом доступа без логина (D485): ключ открывает сессию сам, без второй ступени |
| `src/web/peek.py` | Переключатель пространств главного админа: дверь и заслон «только просмотр» (D726) |
| `src/web/people.py` | Правка человека на вкладке «Пользователи»: роль и почта входа через Google (#399) |
| `src/web/photo_upload.py` | Загрузка кадров к черновику загрузки проверки по подписанному адресу (мимо Claude) |
| `src/web/product_updates.py` | Account-bound release cards, explicit read receipts and release history |
| `src/web/profile.py` | Свой пароль с экрана (#324): что форма пропускает к базе и что отвечает |
| `src/web/prove_return.py` | Возврат после подтверждения второго шага: куда вести и что принимать (D670) |
| `src/web/proxy.py` | Что сказать `waitress` про звенья перед нами — и кому из соседей верить |
| `src/web/reauth.py` | Свежий вход для действий, создающих долгоживущий доступ (аудит безопасности 12.10) |
| `src/web/remote.py` | Чей это адрес: кто пришёл на страницу, когда между нами стоит туннель |
| `src/web/second_step.py` | Вторая ступень входа: «Подтвердите вход» после Google или пароля (D463) |
| `src/web/security_headers.py` | Заголовки безопасности админки: один набор на КАЖДЫЙ ответ (#489) |
| `src/web/security_screen.py` | Экран «Вход и защита» (`/settings/security`, D463): способы подтверждения входа |
| `src/web/service_keys_screen.py` | Блок «Наши ключи к внешним сервисам» на «Ключах и API»: проверить, заменить, удалить (D576) |
| `src/web/settings_screen.py` | Экран «Настройки» (`/settings`): настройки своего профиля — всё подключение в одном месте |
| `src/web/space_limits_view.py` | Лимиты пространства для экрана «Пространства» (D759 п.5, #1670) |
| `src/web/space_model_keys.py` | Ключ OpenAI пространства: собственный счёт партнёра и явный допуск к ключу УК |
| `src/web/technical_condition.py` | Отдельный просмотр холодильников и технической истории пиццерии в её охвате |
| `src/web/trip_dates.py` | Даты новой поездки: посещения определяют период, отдельный диапазон необязателен |
| `src/web/ui_lang.py` | Язык сайта: из профиля учётки, `?lang=` — разовый перекрёсток (D447) |
| `src/web/unit_links.py` | Ссылки на экран пиццерии и страны из «Качества» и «Рейтингов» (#1603) |
| `src/web/usage_screen.py` | Экран «Расход модели» (D537): сколько токенов и денег ушло на модель |
| `src/web/usage_view.py` | Расход модели (D537): из сумм базы — то, что рисует экран «Расход модели» |
| `src/web/users_claude.py` | Плитка «Нейросети» в «Настройках» (D417, D695): адрес MCP и подключения через сайт |
| `src/web/users_deletion_screen.py` | Удаление людей: только главный админ, срок и повторная проверка прав — в БД |
| `src/web/users_mcp.py` | Личный токен Claude в «Настройках»: выпустить себе и отозвать (D447, D448) |
| `src/web/users_page.py` | Сборка страницы «Пользователи»: список слева, карточка выбранного справа |
| `src/web/users_screen.py` | Действия экрана «Люди» (`/users/*`): один экран доступа, охват по роли (#585) |
| `src/web/users_view.py` | Вид экрана «Пользователи»: названия ролей, фильтры, выбор человека, адреса |
<!-- map:end -->

### API для сервисов

<!-- map:begin files src/web/{space_limits_view,onboarding_tour,onboarding_screen,onboarding_facts,onboarding,feedback_telegram,feedback,unit_links,trip_dates,technical_condition,api_feed,swarm_api}.py -->
| Файл | Что делает |
|---|---|
| `src/web/api_feed.py` | Ответы API для сервисов (D426, D723): агрегаторы, топ нарушений проверок, продажи пиццерий |
| `src/web/feedback.py` | Кнопка «Обратная связь» (D761 п.6) и одноимённая вкладка «Администрирования» |
| `src/web/feedback_telegram.py` | Отправка отзыва из кнопки «Обратная связь» в чат Telegram команды (D761 п.6) |
| `src/web/onboarding.py` | «Начало работы» партнёра (D756, D759 п.6): какие шаги у роли и что из них сделано |
| `src/web/onboarding_facts.py` | Факты для «Начала работы»: что есть у человека и в его пространстве (D756) |
| `src/web/onboarding_screen.py` | «Начало работы» и тур по интерфейсу: карточка, пометки человека, данные для оболочки (D756) |
| `src/web/onboarding_tour.py` | Тур по интерфейсу (D756, D759 п.6): какие шаги увидит человек и что в них написано |
| `src/web/space_limits_view.py` | Лимиты пространства для экрана «Пространства» (D759 п.5, #1670) |
| `src/web/swarm_api.py` | API чтения для сервисов, v1 (#567, D387, D390, D426, D723): рейтинги, нарушения, проверки, карты, агрегаторы, продажи пиццерий |
| `src/web/technical_condition.py` | Отдельный просмотр холодильников и технической истории пиццерии в её охвате |
| `src/web/trip_dates.py` | Даты новой поездки: посещения определяют период, отдельный диапазон необязателен |
| `src/web/unit_links.py` | Ссылки на экран пиццерии и страны из «Качества» и «Рейтингов» (#1603) |
<!-- map:end -->

### Тексты

Каталог `TEXTS[ключ][язык]` собирается в `texts.py` из словарей `texts_*.py`; тест
`tests/test_web_texts.py` требует, чтобы каждый ключ был заполнен на обоих языках.

<!-- map:begin files src/web/texts*.py -->
| Файл | Что делает |
|---|---|
| `src/web/texts.py` | Тексты веб-админки: каталог по ключам, язык — параметр |
| `src/web/texts_administration.py` | Тексты раздела «Администрирование» (D639), вкладок «Подключения» (D638) и «Ключи и API» (D650) |
| `src/web/texts_aggregators_admin.py` | Тексты административного охвата агрегаторов (#1391) |
| `src/web/texts_app.py` | Тексты мини-аппа как приложения аудитора (D373): главная и настройки |
| `src/web/texts_batch.py` | Тексты пакетного ввода нарушений в обходе: несколько кадров со словами |
| `src/web/texts_batch_letter.py` | Тексты общего письма по нескольким проверкам (D739): кнопка, выбор, окно, отказы правила |
| `src/web/texts_calendar_tracking.py` | Observed Google Calendar connection stages, RU/EN with English fallback |
| `src/web/texts_card_hints.py` | Подсказки к статусам и кнопкам карточки проверки (#2173, отзыв 22.10.2026) |
| `src/web/texts_clients.py` | Клиентские оценки: язык интерфейса не меняет источник и вес данных |
| `src/web/texts_connections.py` | Тексты вкладки «Подключения» экрана «Пользователи» (D425, #568) |
| `src/web/texts_constructor.py` | Human-facing constructor labels; configuration and language lists are data |
| `src/web/texts_country.py` | Тексты экрана «Страны» (D467, D504, D536): колонка, шапка, плитки, пиццерии, панели |
| `src/web/texts_country_contacts.py` | Country contact directory and read-only references (D690) |
| `src/web/texts_demo.py` | Тексты открытого демо и лендинга (D524): выбор роли, плашка, посадочная страница |
| `src/web/texts_dodois.py` | Тексты входов в Dodo IS по странам (D640b, #951): блок «Dodo IS» на «Подключениях» и публичная страница входа по ссылке |
| `src/web/texts_edit.py` | Manual edit history and recoverable, revision-bound edit drafts |
| `src/web/texts_feedback.py` | Тексты кнопки «Обратная связь» (D761 п.6) и вкладки «Обратная связь» в «Администрировании» |
| `src/web/texts_grade.py` | Тексты «почему такая буква» и «расшифровка оценки» на карточке проверки (D490) |
| `src/web/texts_hints.py` | Тексты подсказок и обучения мини-аппа (D444) |
| `src/web/texts_home.py` | Тексты «Главной» (D378, D398, D418, D471): внимание, проверки, «Рейтинги», фильтры |
| `src/web/texts_inspection_followup.py` | Подписи файлов проведённой работы и обсуждения проверки, RU/EN |
| `src/web/texts_inspection_notes.py` | Visit-context comments in an inspection card |
| `src/web/texts_inspection_remediation.py` | Подписи чек-листа исправлений принятой проверки, RU/EN |
| `src/web/texts_inspection_timeline.py` | Подписи общей истории проверок: страна и раздел рейтингов |
| `src/web/texts_journal.py` | Тексты журналов входов и действий (D462): подписи действий и экран «Журнал» |
| `src/web/texts_level.py` | A selected item's severity is a read-only criterion check, never a fallback guess |
| `src/web/texts_mailings.py` | Тексты вкладки «Письма и уведомления» раздела «Администрирование» (D608, #1130) |
| `src/web/texts_master.py` | Тексты метки «главный чек-лист» и шапки «Методики» (D440) |
| `src/web/texts_methodology_technical.py` | RU/EN labels and refusals for versioned important checkpoints in methodology |
| `src/web/texts_notifications.py` | Тексты уведомлений в приложении (#1129, D604, D614): колокольчик и фразы событий |
| `src/web/texts_oauth.py` | Тексты подключения нейросетей входом через сайт (D417, D695): согласие, отказ, плитка |
| `src/web/texts_onboarding.py` | Тексты онбординга (D756, D759 п.6, #1668): «Начало работы», тур по интерфейсу, готовность |
| `src/web/texts_peek.py` | Тексты переключателя пространств главного админа (D726) |
| `src/web/texts_plan_file.py` | Тексты файла «туда и обратно» электронного плана (#1168, шаг 3): выгрузка, итог, конфликт |
| `src/web/texts_plan_rows.py` | Тексты электронного плана исправлений (#1168): строки, путь, начало отсчёта, события |
| `src/web/texts_plans.py` | Тексты экшн-планов (волна 2) и раздела «Действия» (D526): вкладка, панель, блоки, карточки |
| `src/web/texts_prescriptions.py` | Тексты предписаний (волна 3): раздел УК, раздел партнёра, блок экрана страны |
| `src/web/texts_quality.py` | Тексты экрана «Качество»: фильтры, таблицы, блоки, пояснение, пустые состояния |
| `src/web/texts_quality_clusters.py` | Тексты главной страницы качества «Кластеры» и разбора кластера (D817) |
| `src/web/texts_quality_detail.py` | Country detail navigation and honest data availability labels |
| `src/web/texts_quality_explain.py` | Пояснения метрик и методики страницы качества; язык интерфейса — параметр |
| `src/web/texts_ratings.py` | Тексты раздела «Рейтинги» и подраздела «Загрузки» (спека 2026-10-08) |
| `src/web/texts_ratings_sections.py` | Тексты разделов «Рейтингов» (D660): подменю, шапка раздела, плитки, «Агрегаторы» |
| `src/web/texts_refusals.py` | Тексты отказов раздела «Методика»: хранилище методики и формы экрана (#475) |
| `src/web/texts_registry.py` | Тексты раздела «Проверки» в раскладке «список слева, карточка справа» |
| `src/web/texts_review_window.py` | Срок правки проверки (72 часа после завершения) и подсказка приёмки, RU/EN |
| `src/web/texts_second_factor.py` | Тексты второй ступени входа (D463): «Подтвердите вход» и «Вход и защита» |
| `src/web/texts_service_keys.py` | Тексты блока «Наши ключи к внешним сервисам» на вкладке «Ключи и API» (D491, D576) |
| `src/web/texts_settings.py` | Тексты экрана «Настройки» (D447): подключения, Google, пароль |
| `src/web/texts_space_merge.py` | Space-management strings in every supported UI language |
| `src/web/texts_space_model_keys.py` | Ключи моделей и плательщик пространства: RU/EN, без значений секретов |
| `src/web/texts_split.py` | Human split and its source history; shared by the walk and history card |
| `src/web/texts_technical.py` | Technical condition report and comparison labels, RU/EN |
| `src/web/texts_technical_errors.py` | Server refusals for explicit technical checkpoint confirmations |
| `src/web/texts_technical_ui.py` | Подписи экрана явного контроля технического состояния в обходе |
| `src/web/texts_training.py` | Тексты экрана «Обучение» (D578, #906): фильтры, плитки, списки, пустое состояние |
| `src/web/texts_trips.py` | Тексты поездок «Календаря» (D505, D506): сетка, карточка, план, отказы |
| `src/web/texts_units.py` | Тексты заведения пиццерии из веб-админки (#437, D233, D240) |
| `src/web/texts_usage.py` | Тексты экрана «Расход модели» (D537): вкладка «Администрирования», расход токенов |
| `src/web/texts_users.py` | Тексты экрана «Пользователи» вместе с карточкой человека (#585, переделка экрана) |
| `src/web/texts_walk.py` | Тексты мини-аппа обхода (#418) — сливаются в общий каталог `texts.TEXTS` |
| `src/web/texts_walk_log.py` | Тексты блока «Журнал обхода» на карточке проверки (D710) |
<!-- map:end -->

### Мини-апп обхода

<!-- map:begin files src/web/auditor/{catalogue,live,state}.py -->
| Файл | Что делает |
|---|---|
| `src/web/auditor/catalogue.py` | Translate the selected or pinned edition to UI data; scoring stays in the engine |
| `src/web/auditor/live.py` | Authenticated UI adapter for existing inspections; no separate state or scoring model |
| `src/web/auditor/state.py` | UI drafts belong to the actual inspection; confirmed changes use the shared domain |
<!-- map:end -->

Отдельный сервис (`python -m src.web.walk_main`) со своим томом на запись; админка
передаёт ему адреса `/tg/walk*` (`walk_proxy.py`). Вход — по подписи Telegram, не по
куке админки.

<!-- map:begin files src/web/walk*.py -->
| Файл | Что делает |
|---|---|
| `src/web/walk.py` | Мини-апп обхода в Telegram: что на точке ещё не осмотрено и что было здесь в прошлый раз (#418) |
| `src/web/walk_access.py` | Кого пускает мини-апп — ровно тех, кого пускает бот (D372) |
| `src/web/walk_aliases.py` | Выученные формулировки пунктов для поиска пункта в мини-аппе обхода |
| `src/web/walk_app.py` | Сервис мини-аппа обхода: только адреса `/tg/walk*` и статика к ним |
| `src/web/walk_auth.py` | Кто открыл мини-апп обхода — по подписи Telegram, а не по куке админки (#418) |
| `src/web/walk_batch.py` | Мини-апп обхода: пакетный подбор нарушений — `POST /tg/walk/batch` |
| `src/web/walk_chat_photo.py` | Кадр, снятый в чате бота, для мини-аппа обхода (#1933) |
| `src/web/walk_evidence.py` | Current-visit photo choices; historical evidence never enters the picker |
| `src/web/walk_finish.py` | Общая сборка отчёта для miniapp и запасного завершения через чат |
| `src/web/walk_finish_review.py` | Read-only miniapp review of the current run; the engine owns every score |
| `src/web/walk_level.py` | Classify only the selected item, using its complete pinned criterion and fresh facts |
| `src/web/walk_log_view.py` | Журнал обхода на карточке проверки (D710): шаги человеческими словами |
| `src/web/walk_main.py` | Точка входа сервиса мини-аппа обхода: `python -m src.web.walk_main` |
| `src/web/walk_model_session.py` | The search and selected-item check share one bounded auditor model session |
| `src/web/walk_oversight.py` | Optional oversight HTTP/effect adapter; no core storage or report writes |
| `src/web/walk_oversight_host.py` | Product ports: trusted pinned snapshots, short core locks and bounded parallel effects |
| `src/web/walk_preview.py` | Authenticated mini-app access and embedded launch of the new auditor UI |
| `src/web/walk_preview_gateway.py` | Serve the working UI locally and adapt its requests to the shared inspection domain |
| `src/web/walk_proxy.py` | Адреса мини-аппа обхода в админке — передача сервису обхода, без своей логики |
| `src/web/walk_rate.py` | Предел частоты запросов мини-аппа обхода по чату (#529, #710) |
| `src/web/walk_search_tags.py` | Semantic search shortcuts: edition data selects codes; no class or model decisions |
| `src/web/walk_settings.py` | Мини-апп как приложение аудитора (D373): настройки и завершение проверки |
| `src/web/walk_start.py` | Начало проверки из мини-аппа (D392): те же шаги, что у мастера бота, — полями на одном экране |
| `src/web/walk_steps.py` | Журнал шагов обхода (D710): запись шага из обработчиков мини-аппа |
| `src/web/walk_suggest.py` | Мини-апп обхода: поиск пункта по кадру и словам (D330) — `POST /tg/walk/suggest` |
| `src/web/walk_technical.py` | Authenticated acknowledgement of technical checkpoints in the current walk |
| `src/web/walk_translate.py` | Мини-апп обхода: перевод свободного текста на другой язык (D394) — `POST /tg/walk/translate` |
| `src/web/walk_unseen.py` | Мини-апп обхода: «Ещё не смотрели» — пункты зоны, по которым записи пока нет (#837, D492b) |
| `src/web/walk_updates.py` | Signed Telegram adapter for account-bound product update receipts |
| `src/web/walk_voice.py` | Мини-апп обхода: голос → текст в поле (D652) — `POST /tg/walk/transcribe` |
| `src/web/walk_write.py` | Запись из мини-аппа обхода (D312): кадр, нарушение, замер, рекомендация, сведения о визите |
| `src/web/walk_write_timing.py` | Numeric-only, request-local HTTP write timing, including early/raised refusals |
| `src/web/walk_zone.py` | Мини-апп обхода: зона записи после того, как пункт найден (D445) |
<!-- map:end -->

### Шаблоны и статика

Jinja-шаблоны по разделам и статика с отпечатком в адресе (`assets.py`). Файлы
`dodo-ds.css` и `decimus-domain.css` — копии дизайн-системы, правятся не здесь
(`src/web/static/SOURCE.md`).

<!-- map:begin tree src/web/templates -->
| Каталог | Файлов | Какие |
|---|---|---|
| `src/web/templates/` | 32 | _account_menu.html, _account_menu_connections.html, _compact.html, _info_tip.html, _inspection_timeline.html, _inspections_branch.html, _langpick.html, _login_lang.html, … (+24) |
| `src/web/templates/actions/` | 11 | _columns.html, _list_plans.html, _list_rx.html, _panel_fragment.html, _panel_plan.html, _panel_rx.html, _plan_file.html, _plan_rows.html, … (+3) |
| `src/web/templates/administration/` | 17 | _content_editor.html, _coverage.html, _health.html, _nav.html, _parts.html, _ratings_aggregators.html, aggregators.html, connections.html, … (+9) |
| `src/web/templates/calendar/` | 2 | _trip.html, index.html |
| `src/web/templates/country/` | 9 | _batch.html, _contacts.html, _head.html, _mine.html, _parts.html, _reference.html, _settings.html, _summary.html, … (+1) |
| `src/web/templates/demo/` | 3 | app.html, locked.html, pick.html |
| `src/web/templates/dodois/` | 2 | connect.html, revoked.html |
| `src/web/templates/inspections/` | 18 | _card_body.html, _card_parts.html, _chart.html, _letter_form.html, _panel.html, _panel_fragment.html, _registry_list.html, _repairs.html, … (+10) |
| `src/web/templates/journal/` | 2 | _calendar.html, page.html |
| `src/web/templates/mailings/` | 2 | document.html, plan_letter.html |
| `src/web/templates/methodology/` | 9 | _configuration.html, _fields.html, _important.html, _technical.html, apply.html, broken.html, checklists.html, index.html, … (+1) |
| `src/web/templates/oauth/` | 2 | consent.html, refused.html |
| `src/web/templates/overview/` | 2 | _start.html, index.html |
| `src/web/templates/peek/` | 2 | _switch.html, readonly.html |
| `src/web/templates/prescriptions/` | 1 | not_found.html |
| `src/web/templates/quality/` | 13 | _cluster.html, _cluster_parts.html, _clusters.html, _comparison.html, _country_detail.html, _evidence.html, _history_table.html, _manual.html, … (+5) |
| `src/web/templates/ratings/` | 17 | _country_picker.html, _macros.html, _period.html, _period_tiles.html, _s_agg.html, _s_clients.html, _s_compare.html, _s_maps.html, … (+9) |
| `src/web/templates/settings/` | 5 | _ai.html, confirm.html, continue.html, index.html, security.html |
| `src/web/templates/training/` | 1 | index.html |
| `src/web/templates/units/` | 3 | _profile.html, card.html, new.html |
| `src/web/templates/usage/` | 1 | page.html |
| `src/web/templates/users/` | 14 | _card.html, _connections.html, _key_refusal.html, _merge.html, _model_connection_form.html, _model_connections.html, _model_key.html, _service_key_panel.html, … (+6) |
<!-- map:end -->

<!-- map:begin tree src/web/static -->
| Каталог | Файлов | Какие |
|---|---|---|
| `src/web/static/` | 115 | SOURCE.md, actions.js, apple-touch-icon.png, bell.js, calendar-tracking.js, country.js, decimus-actions.css, decimus-administration.css, … (+107) |
| `src/web/static/fonts/` | 13 | golos-text-cyrillic-ext.woff2, golos-text-cyrillic.woff2, golos-text-latin-ext.woff2, golos-text-latin.woff2, ibm-plex-mono-cyrillic-400.woff2, ibm-plex-mono-cyrillic-500.woff2, ibm-plex-mono-cyrillic-600.woff2, ibm-plex-mono-latin-400.woff2, … (+5) |
| `src/web/static/landing/` | 15 | actions-en.webp, actions-ru.webp, match-en.webp, match-ru.webp, network-en.webp, network-ru.webp, pizzerias-en.webp, pizzerias-ru.webp, … (+7) |
| `src/web/static/vendor/driver/` | 4 | LICENSE, SOURCE.md, driver.css, driver.js |
<!-- map:end -->

## src/db — база и хранилище

Единственное место, где живёт SQL и права. Схема правится только миграциями
(`src/db/migrations/`, раннер `migrate.py`); продукт ходит под ролью приложения, а
снятие, перенос и приёмка — под ролью администратора истории
(`DATABASE_RETRACTION_URL`). Решений и расчётов здесь нет.

### Подключение, схема, файлы

<!-- map:begin files src/db/{oversight,dictionary_publication,space_creation,space_merge,auto_accept,space_limits,space_freeze,partner_events,feedback,technical,document_cache,batch_letters,calendar_notice,calendar_store,checksum,config,database_target,errors,migrate,models,photos,pool,previews,reading,recipe_audit,reports,request_memo,service_settings,space,space_guard,stamp,storage,storage_reconcile,target_refusal,timeouts}.py -->
| Файл | Что делает |
|---|---|
| `src/db/auto_accept.py` | Добровольная приёмка собственных новых обходов: авторство — по привязке бота |
| `src/db/batch_letters.py` | D739 (#1579): общее письмо партнёру по нескольким проверкам, зафиксированное человеком |
| `src/db/calendar_notice.py` | Safe deduplicated calendar-consent stages in the existing action journal |
| `src/db/calendar_store.py` | Доступ человека к Google Календарю и события срока отчёта в базе (D740, D741, #1590) |
| `src/db/checksum.py` | Отпечаток миграции: что в нём участвует, а что нет (#258) |
| `src/db/config.py` | Окружение блока: где Postgres |
| `src/db/database_target.py` | Куда ведёт строка подключения — и все ли подключения ведут в одну базу (#487) |
| `src/db/dictionary_publication.py` | Moderated synonym publication into the existing dictionary, with atomic CAS and receipts |
| `src/db/document_cache.py` | Immutable derived translations and letter drafts, scoped to their inspection |
| `src/db/errors.py` | Отказы блока `db` |
| `src/db/feedback.py` | D761 п.6: отзывы из кнопки «Обратная связь» — запись, чтение для админки, отметки |
| `src/db/migrate.py` | Накат SQL-миграций |
| `src/db/models.py` | Типы, которыми блок `db` разговаривает наружу |
| `src/db/oversight.py` | One tenant/run JSON aggregate, serialized with a PostgreSQL row lock |
| `src/db/partner_events.py` | События в пространствах партнёров для экрана «Пользователи» (D759, миграция `0140`) |
| `src/db/photos.py` | T094: выгрузка кадров проверки в хранилище |
| `src/db/pool.py` | Общий помощник подключения к базе: пул соединений на каждый DSN |
| `src/db/previews.py` | Сжатая копия кадра для показа в админке (D219) |
| `src/db/reading.py` | Подключение на время чтения: отказ базы — `DbError`, а не пустая выдача |
| `src/db/recipe_audit.py` | T203 (#170): можно ли снять прежний рецепт отпечатка на ЭТОЙ базе |
| `src/db/reports.py` | T336 (#317): готовый отчёт проверки уезжает в хранилище |
| `src/db/request_memo.py` | Память одного HTTP-запроса для чтений, которые страница просит из разных блоков |
| `src/db/service_settings.py` | Manual service settings; no backlog processing or notifications on toggle |
| `src/db/space.py` | Пространство, от имени которого идёт обращение к базе (аудит 12.10, F-037, F-005) |
| `src/db/space_creation.py` | Country-driven, race-safe creation; names are presentation, codes are identity |
| `src/db/space_freeze.py` | Заморозка всего пространства партнёра одной кнопкой (D759, миграция `0140`) |
| `src/db/space_guard.py` | Пространство записи обязано быть заведено — опечатка в коде это отказ (#481) |
| `src/db/space_limits.py` | Лимиты пространства партнёра в базе (D759, `0141`): чтение, правка, расход за месяц |
| `src/db/space_merge.py` | Explicit PostgreSQL/vault effect adapter |
| `src/db/stamp.py` | Видимый штамп на кадре проверки: когда, где, кто снял и откуда кадр (D619, D621, D625) |
| `src/db/storage.py` | Хранилище кадров за S3-совместимым интерфейсом (D004, D054) |
| `src/db/storage_reconcile.py` | Сверка хранилища файлов с таблицами: экшн-планы и ответы на предписания (#496) |
| `src/db/target_refusal.py` | Расхождение баз в цепочке отказа — узнать и записать в журнал (#515, #521) |
| `src/db/technical.py` | Previous technical snapshot of the same unit, space and checklist, within reach |
| `src/db/timeouts.py` | Пределы ожидания базы по умолчанию для обычных соединений (F-119) |
<!-- map:end -->

### Проверки, справочники, чтение

<!-- map:begin files src/db/{space_limits,space_freeze,partner_events,feedback,technical,document_cache,accept,duplicates,photo_intake,bot_langs,bot_links,auditor_card,checklist_langs,directory,fingerprint,finish_modes,imports,imports_legacy,inspection_edits,inspection_notes,letters,mcp_access,move,push,pushed,queries,reach,retract,review_edit,review_deadline,technical_photos,revise,spaces,swarm_read,synonyms,translate_modes,trips,unit_limits,unit_profiles,unit_scores,units}.py -->
| Файл | Что делает |
|---|---|
| `src/db/accept.py` | Приёмка проверки вручную или по истечении 72 часов вычитки |
| `src/db/auditor_card.py` | Имя проверяющего из карточки человека (D642) |
| `src/db/bot_langs.py` | Язык бота, выбранный человеком (D303, #411): чтение и запись |
| `src/db/bot_links.py` | Привязка бота к учётке через веб (D286): выпуск ссылки, погашение, привязка, отвязка |
| `src/db/checklist_langs.py` | Язык чек-листа, выбранный аудитором при старте проверки (D451): чтение и запись |
| `src/db/directory.py` | T092: справочник точек и карта синонимов |
| `src/db/document_cache.py` | Immutable derived translations and letter drafts, scoped to their inspection |
| `src/db/duplicates.py` | Та же проверка, заведённая второй раз с другой датой (#1635) |
| `src/db/feedback.py` | D761 п.6: отзывы из кнопки «Обратная связь» — запись, чтение для админки, отметки |
| `src/db/fingerprint.py` | Отпечаток содержимого завершённой проверки |
| `src/db/finish_modes.py` | Режим «Завершить» в мини-аппе, выбранный аудитором (D449): чтение и запись |
| `src/db/imports.py` | Загрузка проверки задним числом поштучно: черновик, записи, кадры (D305–D310, D334) |
| `src/db/imports_legacy.py` | Записи исторической проверки (`origin = 'legacy'`, D332): без движка |
| `src/db/inspection_edits.py` | Журнал правок записей проверки на приёмке (F-134, `0081`) |
| `src/db/inspection_notes.py` | Add or revise canonical NOTE/R entries under the inspection's edit policy |
| `src/db/letters.py` | T333 (#310): письмо партнёру, зафиксированное человеком |
| `src/db/mcp_access.py` | Личный доступ к MCP: токены учёток сайта (T253, D098; аудит 12.10, D448) |
| `src/db/move.py` | Перенос проверки по дате и пиццерии — с историей каждой правки (D195) |
| `src/db/partner_events.py` | События в пространствах партнёров для экрана «Пользователи» (D759, миграция `0140`) |
| `src/db/photo_intake.py` | Приём кадра по ссылке загрузки: тип — по сигнатуре байт, а не по имени и заголовку клиента |
| `src/db/push.py` | T093: слив завершённой проверки в базу |
| `src/db/pushed.py` | Где проверка чата лежит в истории и ждёт ли она приёмки (напоминание боту, 27.10.2026) |
| `src/db/queries.py` | Чтение уже слитых проверок |
| `src/db/reach.py` | Охват чтения: что видит пространство (волна 1, #340; D283, D284, D289) |
| `src/db/retract.py` | T210, T233: снятие сданной проверки из истории |
| `src/db/review_deadline.py` | Bounded discovery of completed field inspections whose review time elapsed |
| `src/db/review_edit.py` | Добавление, удаление находок и изменение фото в общем окне редактирования |
| `src/db/revise.py` | Правка пунктов своего пространства в течение 72 часов после завершения |
| `src/db/space_freeze.py` | Заморозка всего пространства партнёра одной кнопкой (D759, миграция `0140`) |
| `src/db/space_limits.py` | Лимиты пространства партнёра в базе (D759, `0141`): чтение, правка, расход за месяц |
| `src/db/spaces.py` | Пространства и их страны — заводит команда проекта (D284, D287, волна 1 — #340) |
| `src/db/swarm_read.py` | Чтение для API Swarm (#567, D387): рейтинги, собираемость, нарушения, проверки |
| `src/db/synonyms.py` | T284: карта синонимов формулировок — где живёт выученное (D119) |
| `src/db/technical.py` | Previous technical snapshot of the same unit, space and checklist, within reach |
| `src/db/technical_photos.py` | Append-only photo versions, scoped through their original inspection |
| `src/db/translate_modes.py` | Перевод комментариев на язык отчёта, выбранный аудитором (D443): чтение и запись |
| `src/db/trips.py` | Поездки «Календаря» (D497, D505, D506): чтение и запись |
| `src/db/unit_limits.py` | Лимит проверок на пиццерию у пространств партнёров на время теста (D755) |
| `src/db/unit_profiles.py` | Справочник сведений о пиццериях (`unit_profiles`, миграция 0046): запись и чтение |
| `src/db/unit_scores.py` | Оценки последних проверок пиццерий — для раздела «Пиццерии в зоне риска» (D658) |
| `src/db/units.py` | Нормализация названия точки для сопоставления повторного ввода |
<!-- map:end -->

### Учётки, экшн-планы, предписания, рейтинги

<!-- map:begin files src/db/{space_limits,space_freeze,partner_events,feedback,technical,document_cache,action_plans,plan_backfill,plan_file,plan_flow,plan_notify,plan_rows,agg_store,dodois_logins,country_contacts,country_report_langs,inspection_timeline,inspection_followup,inspection_notes,inspection_remediation,mailing_cc,mailing_templates,prescription_notice,api_access,busy_lock,job_lock,journals,maps_store,maps_reviews_store,model_connections,model_key,model_usage,walk_log,notifications,service_keys,health_store,coverage_store,oauth_store,prescriptions,prescriptions_write,rate_window,ratings,ratings_read,ratings_violations,ratings_sync,second_factor,secret_crypto,web_access,user_deletion,web_own_profile,web_throttle,web_unlock,learning_store,training_names,training_read,quality_read,quality_snapshot,quality_snapshot_sql,quality_manual,performance,dodois_metrics,dodois_metrics_sql,dodois_metrics_store,customer_ratings,source_units}.py -->
| Файл | Что делает |
|---|---|
| `src/db/action_plans.py` | Экшн-планы: запрос, версии файла, приём и возврат (волна 2, D263–D274); строки плана (#1168) |
| `src/db/agg_store.py` | Оценки в агрегаторах доставки в базе (схема `agg`, миграция 0050) |
| `src/db/api_access.py` | Сервисные токены внешнего API и журнал обращений (D356, D388, #568) |
| `src/db/busy_lock.py` | Замок «уже выполняется» между процессами (F-110): дедуп дорогих операций |
| `src/db/country_contacts.py` | Country partner contacts and inspection mail recipients; HQ-only personal data |
| `src/db/country_report_langs.py` | Языки отчёта страны, перекрывающие файл методики (0098, D640) |
| `src/db/coverage_store.py` | Что лежит в базе по каждой паре «страна × источник» данных рейтингов (D704, D706, #1444) |
| `src/db/customer_ratings.py` | Месячные оценки клиентов и журнал их сбора для выбранного среза рейтингов |
| `src/db/document_cache.py` | Immutable derived translations and letter drafts, scoped to their inspection |
| `src/db/dodois_logins.py` | Входы в Dodo IS по странам и ссылки-приглашения в базе (D640b, миграция `0096`) |
| `src/db/dodois_metrics.py` | Чтение данных Dodo IS для страницы «Качество» (D671, миграция `0105`): продажи, агрегаторы, КР |
| `src/db/dodois_metrics_sql.py` | Shared parameterized source queries for individual reads and quality snapshots |
| `src/db/dodois_metrics_store.py` | Запись данных Dodo IS для «Качества» (D671, миграция `0105`): замена месяца и журнал загрузки |
| `src/db/feedback.py` | D761 п.6: отзывы из кнопки «Обратная связь» — запись, чтение для админки, отметки |
| `src/db/health_store.py` | Двери базы для вкладки «Подключения» (D638): исходы проб и последние заходы сборов |
| `src/db/inspection_followup.py` | Файлы проведённой работы и комментарии к принятой проверке: неизменяемая история |
| `src/db/inspection_notes.py` | Add or revise canonical NOTE/R entries under the inspection's edit policy |
| `src/db/inspection_remediation.py` | Состояния исправлений находок, решения проверяющего и неизменяемая история |
| `src/db/inspection_timeline.py` | История принятых проверок по датам и месяцам, без лимита реестра |
| `src/db/job_lock.py` | Замки плановых загрузчиков бота (F-125): один процесс на загрузку |
| `src/db/journals.py` | Журнал входов и журнал действий (D462, `0067`): запись и чтение |
| `src/db/learning_store.py` | Обучение в базе (схема `learning`, миграция 0085): запись снимка дня и журнал загрузок |
| `src/db/mailing_cc.py` | Списки копий писем УК по видам рассылки (0103, D608, #1130) |
| `src/db/mailing_templates.py` | Шаблоны писем УК с историей версий (0104, D550, D608, #977, #1130) |
| `src/db/maps_reviews_store.py` | Оценки на картах поштучно (схема `maps`, миграция 0127): запись, ход загрузки, чтение |
| `src/db/maps_store.py` | Оценки на картах в базе (схема `maps`, миграция 0044): запись снимка и чтение |
| `src/db/model_connections.py` | Connection metadata; all credentials remain in vault.secrets, never in readback |
| `src/db/model_key.py` | Выбор ключа OpenAI и явного допуска пространства к оплате УК |
| `src/db/model_usage.py` | Расход модели (D537, `0078`): запись вызова и чтение сводки для экрана |
| `src/db/notifications.py` | Уведомления в приложении (#1129, D604, D614): запись событий и чтение своих |
| `src/db/oauth_store.py` | Хранилище OAuth: клиенты, коды, подключения и токены (D417, миграция `0054`) |
| `src/db/partner_events.py` | События в пространствах партнёров для экрана «Пользователи» (D759, миграция `0140`) |
| `src/db/performance.py` | Оконный кеш операционных метрик, native LFL и состояние загрузки для Swarm |
| `src/db/plan_backfill.py` | Догон строк для старых открытых запросов плана (#1168, спека «Что со старыми запросами») |
| `src/db/plan_file.py` | Файл «туда и обратно» электронного плана: сверка строк файла с планом (шаг 3 эпика #1168) |
| `src/db/plan_flow.py` | Ход электронного плана исправлений: заполнение, согласование, выполнение (#1168) |
| `src/db/plan_notify.py` | Уведомления электронного плана исправлений — только внутри приложения (#1168, D604, D614) |
| `src/db/plan_rows.py` | Строки электронного плана исправлений: модель, чтение, заведение (шаг 2 эпика #1168) |
| `src/db/prescription_notice.py` | Чтение для сборки предписания: английские формулировки записей проверки (шаг 3) |
| `src/db/prescriptions.py` | Предписания: черновик, согласование ОСБ, отправка через Gmail, ответ партнёра, закрытие |
| `src/db/prescriptions_write.py` | Предписания: запись — черновик, согласование, отправка, закрытие (УК), ответ партнёра |
| `src/db/quality_manual.py` | Ручные оценки агрегаторов: месячный приоритет над сборщиком и история изменений |
| `src/db/quality_read.py` | Чтения для экрана «Качество» (docs/21-quality.md): РКО, РС и проверки по месяцам |
| `src/db/quality_snapshot.py` | Typed quality sources from one SQL statement; lifetime is one read request |
| `src/db/quality_snapshot_sql.py` | One statement for the quality calculation's complete source snapshot |
| `src/db/rate_window.py` | Общее скользящее окно частоты запросов (F-110, миграция `0082`) |
| `src/db/ratings.py` | Запись рейтингов РС/РКО: журнал загрузок и строки схемы `ratings` (0039) |
| `src/db/ratings_read.py` | Чтение рейтингов для сводки и экрана «Загрузки», правка справочников (0039) |
| `src/db/ratings_sync.py` | Забор общей таблицы контроля: состояние по листам и заявки «Забрать сейчас» (D464) |
| `src/db/ratings_violations.py` | D746: scoped source rows for ratings violations, without writes or photo claims |
| `src/db/second_factor.py` | Вторая ступень входа (D463, `0068`): хранение и одноразовые переходы |
| `src/db/secret_crypto.py` | Шифрование секретов, которые лежат в базе (D491): AES-256-GCM, ключ — вне базы |
| `src/db/service_keys.py` | Ключи внешних сервисов из базы (D576, обобщение ключа модели D491) |
| `src/db/source_units.py` | Официальный реестр для чтения метрик: первичен справочник рейтингов (#1391) |
| `src/db/space_freeze.py` | Заморозка всего пространства партнёра одной кнопкой (D759, миграция `0140`) |
| `src/db/space_limits.py` | Лимиты пространства партнёра в базе (D759, `0141`): чтение, правка, расход за месяц |
| `src/db/technical.py` | Previous technical snapshot of the same unit, space and checklist, within reach |
| `src/db/training_names.py` | Столбцы счётчиков обучения (миграция 0085) — общие для записи и чтения |
| `src/db/training_read.py` | Чтение обучения для экрана «Обучение» (схема `learning`, миграция 0085; D574, D578) |
| `src/db/user_deletion.py` | Удаление аккаунта с 30-дневным сроком отмены; сроки назначает только БД |
| `src/db/walk_log.py` | Журнал шагов обхода (D710, `0119`): запись шага и чтение для карточки проверки |
| `src/db/web_access.py` | Учётки и сессии веб-админки: кто входит и чем это подтверждается (T323) |
| `src/db/web_own_profile.py` | Свой профиль с экрана «Настройки» (D447): почта Google и язык сайта — уровень базы |
| `src/db/web_throttle.py` | Ограничитель перебора пароля на форме входа (T325, решения D154 и D155) |
| `src/db/web_unlock.py` | Снятие запрета на вход: дверь роли администратора истории (T328, D158) |
<!-- map:end -->

### Миграции

Файл применяется один раз в своей транзакции; применённый не правится (отпечаток
не совпадёт, накат откажет). Новая миграция — следующий номер, см. таблицу «по
задаче» ниже. Какие таблицы заводит каждая — в [`inventory.md`](inventory.md).

<!-- map:begin migrations -->
| Миграция | Что заводит |
|---|---|
| `0001_initial_schema.sql` | Схема блока db (T091): арендатор, точка, проверка, находка, кадр |
| `0002_unit_directory.sql` | T092: справочник точек и карта синонимов |
| `0003_tenant_scoped_reads.sql` | T110: чтение проверок стало обязательно арендаторским (`list_inspections` больше не отдаёт чужие проверки и не отдаёт всё разом) |
| `0004_finalized_write_protection.sql` | T111: завершённую проверку нельзя переписать и нельзя удалить |
| `0005_reads_by_period.sql` | T114: чтение научилось отбирать период и читать находки, и схеме от этого нужны другие индексы, чем от чтения «последних N по дате слива» (0003) |
| `0006_kind_is_a_code.sql` | T178: колонка `inspections.kind` хранит КОД вида проверки, а не слово, — и до этой миграции схема об этом молчала |
| `0007_model_suggestion.sql` | T164 (D077): предложение модели сохраняется рядом с итоговой записью |
| `0008_auditor_words.sql` | T185: сырые слова аудитора сохраняются рядом с записью |
| `0009_inspection_info.sql` | T200 (#163): информационная часть проверки получает место в базе |
| `0010_retracted_inspections.sql` | T210, T233: сданную проверку можно СНЯТЬ из истории |
| `0011_mcp_personal_access.sql` | T253, решения D098 и D099: доступ к MCP выпускается ЧЕЛОВЕКУ, а не стороне |
| `0012_phrase_aliases.sql` | T284: карта синонимов формулировок |
| `0013_phrase_alias_curation.sql` | T292: неверный синоним снимается и переправляется — правом, а не накатом |
| `0014_web_accounts.sql` | T323, решения D154 и D155: у веб-админки появляется вход |
| `0015_web_login_attempts.sql` | T325, решения D154 и D155: перебор пароля на форме входа перестаёт быть бесплатным |
| `0016_web_unlock.sql` | T328, решение D158: запертый вход открывается не только временем |
| `0017_unit_geography.sql` | T335: у точки появляется география |
| `0018_inspection_reports.sql` | T336 (#317): готовый отчёт проверки перестаёт жить только в телеграме |
| `0019_partner_letters.sql` | T333 (#310): правленое письмо партнёру перестаёт исчезать |
| `0020_web_user_roles.sql` | T338 (#322): учётками управляют из админки, а не из командной строки |
| `0021_web_user_email.sql` | T332 (#308): вход через учётку Google опознаёт человека по почте |
| `0022_web_password_change.sql` | T340 (#323): паролю учётки нужна смена |
| `0023_inspection_checklist_code.sql` | T345 (#262): продукт работает не с одним чек-листом, а с несколькими (D177), и проверка обязана помнить, ПО КАКОМУ из них её считали |
| `0024_finding_repeat.sql` | #359 (D191): повтор нарушения стоит вдвое, и проверка обязана помнить, какая запись была засчитана как повтор |
| `0025_inspection_moves.sql` | D195: у проведённой проверки можно сменить дату и пиццерию, и каждая такая правка остаётся в истории |
| `0026_photo_previews.sql` | D219: у записи в карточке проверки видны прикреплённые кадры — сжатой копией, «не в максимальном качестве, а в достаточном, чтоб было видно» |
| `0027_tenant_hq.sql` | Код тенанта — ключ, а не подпись: он стоит в восьми таблицах, и в четырёх из них — внутри составной ссылки на точку `(tenant_code, unit_id)` |
| `0028_login_across_spaces.sql` | Волна 1 пространств (#340, D282): у каждого человека свой логин, уникальный во всей системе, и один адрес админки на все пространства |
| `0029_space_countries.sql` | Волна 1 пространств (#340, D284): одна страна — один партнёр |
| `0030_inspection_unit_of_space.sql` | Волна 1 пространств (#340, D284): справочник пиццерий один |
| `0031_bot_bindings.sql` | D286: бот привязывается через веб |
| `0032_web_own_password.sql` | #324: человек меняет СВОЙ пароль с экрана |
| `0033_definer_search_path.sql` | Функции владельца (`security definer`) — с `pg_temp` ПОСЛЕДНИМ в пути поиска и с полными именами таблиц |
| `0034_inspection_acceptance.sql` | D199: у проверки появляется этап приёмки |
| `0035_bot_ui_langs.sql` | D303 (#411): аудитор сам выбирает язык бота, и выбор живёт за ЧЕЛОВЕКОМ — переживает проверки и перезапуск бота |
| `0036_action_plans.sql` | Экшн-планы, волна 2 спеки «Страна, предписания и экшн-планы» (D263–D265, D267–D269, D272, D274) |
| `0037_prescriptions.sql` | Предписания, волна 3 спеки «Страна, предписания и экшн-планы» (D266, D268–D270, D275) |
| `0038_inspection_import.sql` | D305–D310: исторические проверки загружаются через MCP поштучно |
| `0039_ratings.sql` | Рейтинги РС и РКО (спека docs/superpowers/specs/2026-10-08-ratings-design.md, D317–D329) |
| `0040_control_role.sql` | Роль веб-учётки «контроль» (D319, спека «Рейтинги»): загружает рейтинги и правит их справочники; чек-листы, методику, веса и людей не трогает |
| `0041_superadmin.sql` | Главный админ и пространства партнёров с экрана «Пользователи» (#585, D362, D364) |
| `0042_import_modes.sql` | D332, D334: загрузка проверок через MCP работает в ДВУХ явно разграниченных режимах, и режим — это происхождение проверки |
| `0043_ratings_layout.sql` | Компоновка страницы «Рейтинги» (D368, D370): какие блоки показывать и в каком порядке |
| `0044_maps.sql` | Оценки пиццерий на картах (Google, Яндекс и др.) из Pointer API (docs/09-pointer-api.md) |
| `0045_maps_link.sql` | Связь филиала Pointer с пиццерией Dodo (docs/09-pointer-api.md) |
| `0046_unit_profiles.sql` | Справочные сведения о пиццерии из «Свода пиццерий» девелопмента (D374–D376): адрес, партнёр и его почта, статус, даты запуска ресторана и доставки, закрытие, помещение |
| `0047_maps_excluded.sql` | Филиал на картах, который не пиццерия (тестовая карточка, учебный центр), — исключается из оценок стран и пиццерий (D453) |
| `0048_ratings_clusters.sql` | Кластер страны IMF для сводки рейтингов (D383, D384): CEE — вся Европа, остальные — OTHER (Other countries) |
| `0049_api_tokens.sql` | Сервисные токены внешнего API и журнал обращений (D356, D388, #568) |
| `0050_aggregators.sql` | Оценки пиццерий в агрегаторах доставки — Wolt, Glovo, Bolt Food, Яндекс Еда, Yemeksepeti и другие (#638, D389, docs/17-aggregators.md) |
| `0051_units_registry.sql` | Реестр пиццерий Dodo для экрана «Пиццерии на площадках» и автопоиска точек в агрегаторах (D424, docs/17-aggregators.md) |
| `0052_api_methods.sql` | Права сервисного токена — по методам API, а не двумя крупными кусками (D425) |
| `0053_agg_requests.sql` | Заявка на обновление оценок агрегаторов вне суточного расписания (D420, docs/17-aggregators.md) |
| `0054_oauth.sql` | Подключение Claude к decimus входом через сайт (D417): OAuth 2.1 с PKCE |
| `0055_maps_ratings_index.sql` | Индекс под выборки «последняя оценка филиала на карте» (`maps_store.latest`) и «оценка пиццерии на карте на дату» (`maps_store.unit_scores`) |
| `0056_finish_modes.sql` | D449: «Завершить» в мини-аппе работает в одном из двух режимов, и каждый аудитор выбирает свой в настройках приложения: `summary` — сначала сводка в чат, `report` … |
| `0057_checklist_langs.sql` | D451: язык чек-листа, выбранный аудитором на старте проверки в мини-аппе, запоминается за ЧЕЛОВЕКОМ — на следующем старте экран подставляет его же |
| `0058_translate_modes.sql` | D443: перевод комментариев на язык отчёта — автоматически или по кнопке, и каждый аудитор выбирает свой в настройках мини-аппа: `button` — переводит сам по кнопке под… |
| `0059_mcp_token_identity.sql` | Личный токен MCP принадлежит учётке сайта и получает срок; круг доступа к MCP снимается (аудит 12.10.2026, F-017/F-022/F-023/F-035/F-036; решения D417, D420, D447, D448) |
| `0060_d440_roles.sql` | Роли УК по D440: «бизнес-девелопер» (`developer`) вместо аудитора УК и «гость» (`guest`) — вся сеть на чтение |
| `0061_web_own_google_lang.sql` | «Настройки» (D447): человек сам привязывает и снимает свою почту Google и хранит язык сайта в профиле |
| `0062_space_isolation.sql` | Изоляция пространств на уровне базы (аудит 12.10, F-037, F-005) |
| `0063_freeze.sql` | «Заморозить» (D462, шаг 1): отключение учётки становится заморозкой — одним действием закрывается всё, чем человек входил, и записывается, кто заморозил |
| `0064_ratings_sheet.sql` | Общая таблица контроля «база рейтингов» как источник РС и РКО (D464, docs/15-ratings.md) |
| `0065_web_own_google_profile.sql` | Имя и фото из Google в блоке учётки (D468) |
| `0066_move_with_action_plan.sql` | Перенос проверки в пиццерию другой страны не оставляет по ней экшн-план (приватный advisory GHSA-wqh3-3qcr-cccp) |
| `0067_journals.sql` | Два журнала на случай взлома учётки (D462, шаг 2): «кто и откуда входил» и «что делали админы» |
| `0068_second_factor.sql` | Вторая ступень входа (D463): ключ доступа (passkey, Touch ID), код из приложения- аутентификатора (TOTP, RFC 6238) и одноразовые резервные коды |
| `0069_passkey_login.sql` | Вход ключом идёт с формы входа, до того как известно, кто пришёл: вызов выдаётся браузеру без учётки (ключ находится по номеру, а не по логину) |
| `0070_model_key.sql` | Раньше ключ жил только в окружении процессов (`OPENAI_API_KEY`), и сменить его значило править `.env` на площадке |
| `0071_finding_reading.sql` | #855 (D495): показание термометра, которое аудитор подтвердил или исправил (#836), — факт проверки и обязано пережить сдачу |
| `0072_ratings_clusters_four.sql` | Четыре кластера стран вместо двух (D502): CEE — Европа, TR — Турция (большой отдельный проект), CAUCASUS — Кавказ, OTHER — остальные страны |
| `0073_inspection_by_process.sql` | D507: «Где сеть теряет проценты» на главной читается по процессам (блокам методики), а не по зонам |
| `0074_trips.sql` | Поездки на «Календаре» (D497, D505, D506): кто едет, куда, с какого по какое число и план по дням — время, что происходит, пиццерия, заметка |
| `0075_email_unique_live.sql` | Почта входа через Google уникальна только среди ЖИВЫХ учёток (аудит 12.10, F-031) |
| `0076_google_sub.sql` | Номер аккаунта Google (`sub`) за учёткой (аудит 12.10, F-027) |
| `0077_web_country_filter.sql` | «Страны» (D536): постоянный отбор стран у человека — «мне нужен только Кавказ» |
| `0078_model_usage.sql` | Расход модели (D537): одна строка на каждый вызов провайдера — когда, какого вида, какая модель, сколько токенов на входе и выходе (или секунд звука), кто спросил, в… |
| `0079_units_merged_into.sql` | D538: название пиццерии — латиницей по справочнику (`unit_profiles`); другие написания («Тбилиси-1») — только синонимы |
| `0080_ratings_layout_compare.sql` | D551 (#972): блок «Сравнение девелоперов и стран» на «Рейтингах» — только УК |
| `0081_inspection_edits.sql` | Журнал правок записей проверки на приёмке (аудит F-134, #1006) |
| `0082_rate_windows.sql` | Общее скользящее окно частоты запросов (аудит F-110, #1006) |
| `0083_ratings_layout_aggregators.sql` | D585: агрегаторы на «Рейтингах» — своя плитка выше, а не часть блока карт |
| `0084_service_keys.sql` | Таблица `vault.secrets` (0070) с первого дня хранила один секрет — `model_key` — и стерегла это `check`-ом по имени |
| `0085_learning.sql` | Обучение пиццерий из iSpring (D574, D575, D578, #906) |
| `0086_osb_role.sql` | Роль ОСБ (отдел сопровождения бизнеса) — D599, спека 2026-10-21-osb-prescriptions-design |
| `0087_prescription_review.sql` | Согласование предписания ОСБ (D599, D600, шаг 1 спеки 2026-10-21-osb-prescriptions-design) |
| `0088_country_contracts.sql` | Блок «Договор» в карточке страны (шаг 2 спеки 2026-10-21-osb-prescriptions-design, D603, D606): юрлицо партнёра, договор одной строкой и КОНТАКТЫ ПО ДКК — почты, которые… |
| `0089_inspection_edits_delete.sql` | Журнал правок на приёмке (0081) принимает и снятие записи (#1164): владелец 21.10.2026 — «добавь в проверки, которые на вычитке, возможность удаления каких-то пунктов… |
| `0090_notifications.sql` | Уведомления в приложении (#1129, D604, D614): колокольчик в левой панели и красная точка на пункте меню, где есть новое |
| `0091_units_merge_guard_search_path.sql` | Сторож слияния точек (`units_merge_guard`, 0079) — функция владельца (`security definer`) — был заведён с путём поиска `pg_catalog, public` без `pg_temp` |
| `0092_action_plan_rows.sql` | Электронный план исправлений, шаг 2 эпика #1168 (спека 2026-10-22-electronic-action-plan-design; D612, D613, D617, D618, D621) |
| `0093_ratings_rko_service_marks.sql` | «Дисквалифицировать пиццу» в фото-проверке РКО — не нарушение, а служебная пометка контроля: отчёт ресторана не идёт в пул баллов по продукту |
| `0094_action_plan_file_parsed.sql` | Файл «туда и обратно» электронного плана, шаг 3 эпика #1168 (спека 2026-10-22-electronic-action-plan-design, «Файл туда и обратно») |
| `0095_health_checks.sql` | Постоянная проверка подключений (D638, #1251) |
| `0096_dodois_logins.sql` | Входы в Dodo IS по странам (D640, #951) |
| `0097_dodois_invite_result.sql` | Новый вход заменяет рабочий вход страны только после проверки: учётка должна открывать хоть одну пиццерию |
| `0098_country_report_langs.sql` | Языки отчёта страны, изменяемые из веба (D640, #1251, вкладка «Администрирование → Страны») |
| `0099_health_alerts.sql` | Оповещения владельцу о смене состояния подключений (D641) |
| `0100_web_user_name_latin.sql` | Имя проверяющего латиницей в карточке человека (D644) |
| `0101_ratings_layout_clients.sql` | D658: страница «Рейтинги» — три яруса блоков, в среднем новый блок `clients` («Оценки клиентов», источник — Dodo IS, #1303) |
| `0102_ratings_layout_d658_order.sql` | D658: порядок блоков «Рейтингов» по ярусам — верхний «Средний», «Нарушения», «Top-10»; средний «Оценки клиентов», «Карты», «Агрегаторы», «Стабильно ниже»; нижний «Хард»… |
| `0103_mailing_cc.sql` | Списки копий раздела «Письма и уведомления» (D608, #1130, #977): почты сотрудников УК, которые подставляются в «Копию» черновика письма |
| `0104_mailing_templates.sql` | Шаблоны писем УК (D550, D608, #977, #1130): текст письма партнёру по проверке, который правит админ УК, с историей версий |
| `0105_dodois_metrics.sql` | Данные Dodo IS для страницы «Качество» по пиццериям и месяцам (D671): продажи по источнику и каналу, заказы агрегаторов, оценки клиентов (КР), оценки РКО и РС по… |
| `0106_inspection_timing.sql` | Historical rows deliberately stay NULL; no inference or backfill |
| `0107_inspection_info_photo_answers.sql` | Info and photo metadata are inserted in the same push transaction, so this invariant is checked at commit rather than before the photo INSERT exists |
| `0108_finding_split_history.sql` | Existing rows and legacy remain NULL; no accepted inspection is rewritten |
| `0109_service_settings.sql` | (нет описания) |
| `0110_country_contacts.sql` | Country partner contacts and inspection mailing recipients, private to HQ |
| `0111_measurement_sets.sql` | Existing inspection RLS and finalized-row protection apply to this column |
| `0112_country_mailing_recipients.sql` | an empty configured list suppresses fallback |
| `0113_mailing_content_templates.sql` | (нет описания) |
| `0114_service_key_health_lock.sql` | The real probe timestamp is preserved; admin cannot fabricate a fresh probe |
| `0115_prescription_findings.sql` | Сборка предписания из проверки (шаг 3 спеки 2026-10-21-osb-prescriptions-design, D601, D602, D606): вид предписания и нарушения из проверки-основания |
| `0116_drop_country_mailing_recipients.sql` | Особый список «Кому» страны (`0112`) снят: адресаты предписаний и экшн-планов берутся из общего списка рассылки страны (`country_contacts`, вид `mailing`), который… |
| `0117_drop_country_contracts.sql` | Блок «Договор» карточки страны (`0088`, D603) снят: договоров страны в decimus нет, их здесь не контролируют (D702) |
| `0118_agg_unit_absent_point_links.sql` | Ручные решения по охвату агрегаторов (D700): отметка «пиццерии нет на площадке» и закреплённая привязка точки к пиццерии (docs/17-aggregators.md) |
| `0119_walk_log.sql` | Журнал шагов обхода (D710): что аудитор ввёл и что ответила система на каждом шаге записи нарушения в мини-аппе — подбор пункта, определение класса, уточнение фактов… |
| `0120_walk_log_retention_30d.sql` | Владелец, 05.11.2026: «Хранить 180 дней нет смысла |
| `0121_api_sales_scope.sql` | Право `sales:month` — метод `GET /api/v1/sales` (D723): продажи пиццерий за месяц из Dodo IS, которые Децимус собирает раз в сутки в `dodois.unit_sales_month` |
| `0122_session_acting_tenant.sql` | Переключатель пространств главного админа (D726): `web_sessions.acting_tenant` — в чьё пространство сессия сейчас смотрит |
| `0123_session_peeks_table.sql` | Переключатель пространств (D726): состояние «в чьё пространство смотрит сессия» уходит из колонки `web_sessions.acting_tenant` (`0122`) в отдельную таблицу… |
| `0124_service_settings_home_attention.sql` | Пиццерии в карточке «Требует внимания» на «Главной» (D728) включаются настройкой сети |
| `0125_dodois_invite_contour.sql` | Контур Dodo IS приглашения (D729) |
| `0126_dodois_logins_delete.sql` | Отключение страны от Dodo IS (#1551): главный админ снимает вход страны на вкладке «Dodo IS» |
| `0127_maps_reviews.sql` | Оценки на картах поштучно (D732, D733, #1562): карта в «Качестве» считается по оценкам, поставленным за месяц, а не по общей оценке карточки на конец месяца |
| `0128_batch_letters.sql` | D739 (#1579): общее письмо партнёру по нескольким проверкам одной страны, зафиксированное человеком |
| `0129_calendar_deadline.sql` | D740, D741 (#1590): срок отчёта по проверке УК — событием в Google Календаре проверяющего |
| `0130_close_invariants.sql` | Три красных инварианта базы на main (проверки `test_db_definer_search_path` и `test_db_space_isolation`), закрываются новым файлом: применённые `0123` и `0128` заморожены |
| `0131_mailing_templates_lang.sql` | Язык шаблона письма больше не пара `ru`/`en` (#541, #1619): список языков отчёта живёт в коде (`src/domain/models.py: REPORT_LANGS`), и третий язык не должен упираться в… |
| `0132_photo_backfill_fairness.sql` | Отметка задаёт порядок попыток, а не бессрочную аренду |
| `0133_user_deletion.sql` | История проверок и журнал остаются связаны с обезличенным техническим UUID |
| `0134_inspection_followup.sql` | Дополнения хранятся отдельно от замороженного отчёта |
| `0135_performance.sql` | знаменатели средних, валюты, покрытие и происхождение без строк заказов и клиентов |
| `0136_inspection_remediation.sql` | Состояния исправлений и неизменяемый журнал решений проверяющего |
| `0137_report_languages.sql` | Переводы и заготовки сохраняются отдельно от исходного текста проверки |
| `0138_technical_snapshot.sql` | NULL means that this inspection did not collect technical confirmations |
| `0139_technical_confirmation_edits.sql` | A checkpoint has no finding UUID when its answer is OK or not applicable |
| `0140_partner_space_safety.sql` | Защита пространства партнёра (D759, пункты 1–3): три независимых куска одной миграции |
| `0141_space_limits.sql` | D755, D759 п.5 (#1670): настраиваемые лимиты пространства партнёра |
| `0142_web_onboarding.sql` | Онбординг партнёра (D756, D759 п.6, #1668): две личные пометки учётки |
| `0143_feedback.sql` | D761 п.6: кнопка «Обратная связь» на всех страницах веба |
| `0145_moldova.sql` | (нет описания) |
| `0146_history_no_score.sql` | D794: историческая проверка без оценки — визит был, а в старом отчёте нет процента (только текст замечаний, таблица без итога, пустая строка с датой, письмо без балла) |
| `0147_technical_review_freeze.sql` | The acceptance role already updates the review status; grant only this snapshot column |
| `0148_quality_sources.sql` | Automatic collectors write agg.ratings and cannot overwrite these observations |
| `0150_product_updates.sql` | simultaneous first-page requests |
| `0151_technical_photos.sql` | (нет описания) |
| `0152_technical_photo_edits.sql` | (нет описания) |
| `0153_inspection_review_window.sql` | (нет описания) |
| `0154_ratings_clusters_six.sql` | Шесть кластеров стран вместо четырёх (D817), как на главной странице качества: MENA, Турция, Беларусь, Европа (прежний CEE без Беларуси, с Молдовой), Новые страны… |
| `0155_space_model_keys.sql` | (нет описания) |
| `0156_model_key_pilot_expiry.sql` | (нет описания) |
| `0157_model_usage_provider.sql` | (нет описания) |
| `0158_technical_requirement_setting.sql` | (нет описания) |
| `0159_calendar_notice_journal.sql` | (нет описания) |
| `0160_space_merge.sql` | (нет описания) |
| `0161_merged_usage_reads.sql` | (нет описания) |
| `0162_oauth_purge_client_retention.sql` | Claude Code кеширует регистрацию клиента (DCR) бессрочно; после суток чистка удаляла клиента, и вход тем же client_id отвечал «клиент не зарегистрирован» |
| `0163_model_connections.sql` | (нет описания) |
| `0164_walk_oversight.sql` | (нет описания) |
<!-- map:end -->

## src/mcp — MCP-сервер

JSON-RPC поверх одного POST на локальной петле, личный токен в заголовке. Каталог
инструментов — `catalogue.py` (`TOOLS`); какой вид инструмента открыт какой роли —
`policy.py`. Полный перечень с описаниями — [`inventory.md`](inventory.md).

<!-- map:begin files src/mcp/*.py -->
| Файл | Что делает |
|---|---|
| `src/mcp/__main__.py` | Запуск MCP-сервера: `python -m src.mcp` (или `make mcp`) |
| `src/mcp/annotations.py` | Классы инструментов MCP и их аннотации в `tools/list` (#1338; образец — Swarm `annotations.ts`) |
| `src/mcp/audit.py` | Журнал изменяющих вызовов MCP: кто, какой инструмент, чем кончилось |
| `src/mcp/batch_letter.py` | Общее письмо партнёру по нескольким проверкам одной страны для протокола MCP (D739) |
| `src/mcp/business_read.py` | Продажи и месячное «Качество» через MCP: общий расчёт с вебом, только чтение |
| `src/mcp/catalogue.py` | Каталог инструментов MCP: чем агент партнёра может спросить у базы проверок и чем поправить |
| `src/mcp/checklist.py` | Хранилище версий методики: правка через агента идёт в новую версию, а не поверх боевой |
| `src/mcp/checklist_config.py` | Versioned configuration edits shared by the human constructor and MCP |
| `src/mcp/checklist_layout.py` | Раскладка хранилища методик: пространство, чек-лист, издания |
| `src/mcp/checklist_source.py` | Исходник эталона для того, кого по нему проверяют (T315, D132) |
| `src/mcp/checklist_tools.py` | Инструменты методики: что агент может прочитать и изменить в чек-листе |
| `src/mcp/checklists.py` | Чек-листы как сущности: перечень, заведение с нуля, состояние, применение к проду |
| `src/mcp/checklists_tools.py` | Инструменты MCP уровня чек-листа: перечень, заведение, состояние, применение к проду |
| `src/mcp/cli.py` | Точка запуска сервера, отделённая от `__main__` ради проверяемости |
| `src/mcp/config.py` | Окружение MCP-сервера: чей токен, чьи проверки, на каком адресе слушать |
| `src/mcp/confirm.py` | Двухшаговое подтверждение правящих инструментов MCP (F-130, #1006) |
| `src/mcp/db_target.py` | Непригодное окружение базы — «не задано» или «ведёт не туда» (#521) |
| `src/mcp/dodois_read.py` | Состояние подключений Dodo IS по странам через Claude: `dodois_status` (только чтение) |
| `src/mcp/errors.py` | Отказы блока `mcp` |
| `src/mcp/import_batch.py` | `import_add_findings`: пакетная запись подтверждённых находок (#1017) |
| `src/mcp/import_catalogue.py` | Каталог инструментов загрузки проверок задним числом (D305–D310, D332–D335): описания для агента |
| `src/mcp/import_draft.py` | Общее для подбора пункта по находке (#1015, #1033): издание черновика и карта слов |
| `src/mcp/import_info.py` | Информационная часть загруженной проверки: `import_info_fields`, `import_set_info` |
| `src/mcp/import_match.py` | `import_match_findings`: пункт, класс и зона по замечаниям конвейером бота (#1033) |
| `src/mcp/import_modes.py` | Два режима загрузки проверок задним числом (D332, D334): что каждый принимает |
| `src/mcp/import_photo_link.py` | `import_upload_photos`: команда для песочницы, по которой кадры к черновику идут мимо модели |
| `src/mcp/import_photos.py` | Кадры записей загруженного черновика: список с размерами, снятие одного и всех (D627, #1206) |
| `src/mcp/import_suggest.py` | `import_suggest_items`: подбор пункта по словам ОДНОЙ находки (#1015, #1033) |
| `src/mcp/imports.py` | Инструменты загрузки проверок задним числом поштучно (D305–D310, D332–D335) |
| `src/mcp/info_part.py` | Информационная часть записанной проверки в карточке чтения (T207) |
| `src/mcp/install.py` | Скрипт установки, который сервер отдаёт по публичному GET (#244, D112) |
| `src/mcp/instructions.py` | Текст `instructions` рукопожатия MCP: как вести загрузку проверки (#1018) |
| `src/mcp/lang_fields.py` | Поля «<поле>_<язык>» инструментов правки методики: набор языков берётся из `REPORT_LANGS` |
| `src/mcp/letter_save.py` | Инструмент «сохранить письмо партнёру в проверку» (D665) — тот же путь, что у сайта |
| `src/mcp/letters.py` | Письмо партнёру по записанной проверке — для протокола MCP |
| `src/mcp/methodologies.py` | Какими методиками оценены проверки ряда — справка, а не запрет (D365) |
| `src/mcp/move.py` | Инструмент «исправить дату или пиццерию проверки» (D195) — та же функция, что у веба |
| `src/mcp/photo_cues.py` | Карта слов: правка через агента, версиями (T144, issue #115) |
| `src/mcp/photo_decode.py` | Bounded inline photo decoding: byte signatures, EXIF rotation and JPEG compression |
| `src/mcp/photo_quality.py` | Предупреждение о ужатом кадре, пришедшем в MCP base64-строкой (#1196) |
| `src/mcp/phrases.py` | Карта синонимов формулировок глазами управляющей компании (T294) |
| `src/mcp/plans.py` | Электронный план исправлений через Claude (#1168, шаг 6; D620) |
| `src/mcp/policy.py` | Права MCP по роли учётки сайта — по той же матрице, что веб и бот (D408, D417) |
| `src/mcp/ratelimit.py` | Предел частоты запросов к MCP: по токену и по адресу клиента |
| `src/mcp/ratings_read.py` | Чтение рейтингов через Claude (D420): сводка, пиццерии, состояние агрегаторов |
| `src/mcp/ratings_tools.py` | Управление рейтингами через Claude: загрузка (D320) и заявка на обновление агрегаторов (D420) |
| `src/mcp/retraction.py` | Инструмент «отклонить проверку из истории» (T211, решения D086 и D089) |
| `src/mcp/route.py` | Порядок обхода точки: правка `route.csv` через агента (T317, хвост T313) |
| `src/mcp/rpc.py` | Разбор сообщений MCP: JSON-RPC 2.0 поверх одного POST-запроса |
| `src/mcp/scoring.py` | Ставки вычетов и начальный процент версии методики — чтение (T348) |
| `src/mcp/server.py` | Транспорт MCP-сервера: HTTP на локальной петле, личный токен в заголовке |
| `src/mcp/suggestions.py` | Предложения для управляющей компании: где модель промахнулась и что дописать в карту слов |
| `src/mcp/tools.py` | Инструменты чтения: что именно агент может спросить у базы проверок |
| `src/mcp/uncovered.py` | Накопитель непокрытых формулировок глазами управляющей компании (T270) |
| `src/mcp/untrusted.py` | Прожектор на недоверенный текст в ответах MCP (#1338; образец — Swarm `untrusted.ts`) |
<!-- map:end -->

## src/bot — телеграм-бот

Диалог аудитора: мастер начала проверки, фиксация с кадра или словами, правка в
чате, завершение с PDF и письмом. Сборка диспетчера — `app.py`; обработчики по
командам и кнопкам — `routers/`. Состояние проверки — файлы, не база (читает и
пишет `src/domain`).

<!-- map:begin files src/bot/*.py -->
| Файл | Что делает |
|---|---|
| `src/bot/__main__.py` | Запуск бота: `python -m src.bot` |
| `src/bot/access.py` | Кто работает ботом и в каком пространстве (D286, волна 1 — #340) |
| `src/bot/account_cleanup.py` | Удаление учёток после 30 дней ожидания |
| `src/bot/agg_loader.py` | Раз в сутки (D389) и по заявке (D420) — оценки пиццерий в агрегаторах доставки (docs/17-aggregators.md) |
| `src/bot/albums.py` | Склейка альбома по `media_group_id` в один материал (задача T054) |
| `src/bot/app.py` | Сборка бота: диспетчер, роутеры, доступ, запуск (задача T050) |
| `src/bot/auditor.py` | Имя проверяющего по Telegram ID (задача T063, решение D032) |
| `src/bot/auto_accept.py` | Приёмка после сохранения завершённого обхода; общая для бота и мини-аппа |
| `src/bot/calendar_loader.py` | Событие срока отчёта в календаре проверяющего — фоновая сводка (D740, D741, #1590) |
| `src/bot/config.py` | Окружение бота: токен, кому отвечать, как запускаться |
| `src/bot/dates.py` | Разбор даты из живой фразы аудитора — перенесён в домен (`src/domain/dates.py`) |
| `src/bot/dodois_loader.py` | Входы в Dodo IS по странам: ночью продлевает, раз в час проверяет «открыто X из Y» (D640b) |
| `src/bot/dodois_metrics_loader.py` | Данные Dodo IS для «Качества» по странам: продажи, агрегаторы, оценки клиентов (D671) |
| `src/bot/errors.py` | Отказы блока `bot` |
| `src/bot/finish_archive.py` | Retry acknowledged report archives from durable snapshots without chat messages |
| `src/bot/finish_translate.py` | Автоперевод производного представления отчёта; исходный снимок не меняется |
| `src/bot/frame_copies.py` | Копии присланных кадров на диске площадки, на 7 дней (#367, решение владельца D179) |
| `src/bot/health_loader.py` | Постоянная проверка подключений (D638, #1251): раз в 15 минут — пробы ключей и служб |
| `src/bot/image_convert.py` | Приведение присланной картинки к JPEG (#1023) |
| `src/bot/image_input.py` | Кадр, присланный файлом, а не фото (#1023) |
| `src/bot/info.py` | Информационная часть проверки: какие поля спрашиваются и чем они разные (T158) |
| `src/bot/inspection.py` | Чтение проверки так, чтобы бот не онемел ни на одной форме порчи (T126) |
| `src/bot/item_labels.py` | Пункт чек-листа для аудитора в чате: «Порядок 13», а не `CLN13` (20.10.2026) |
| `src/bot/journal.py` | Журнал разбора проверки: что система увидела, предложила и что сделал человек (#367, D179) |
| `src/bot/keyboards.py` | Инлайн-клавиатуры мастера начала проверки (T050, T051, T052) |
| `src/bot/lang.py` | Языки этого чата — так, чтобы на них нельзя было упасть (T126) |
| `src/bot/lang_choice.py` | Кто говорит с ботом прямо сейчас и какой язык он выбрал (D303, #411) |
| `src/bot/learning_loader.py` | Раз в сутки — обучение пиццерий из iSpring в нашу базу (D574, D575, #906; docs/20-training.md) |
| `src/bot/lines.py` | Строки материала: несколько нарушений из одного комментария или кадра (D718, D713) |
| `src/bot/maps_loader.py` | Раз в сутки — оценки пиццерий на картах из Pointer (docs/09-pointer-api.md) |
| `src/bot/material.py` | Связывание фото нарушения с комментарием аудитора |
| `src/bot/mcp_setup.py` | Команда установки MCP — одна строка с личным токеном (#222, D103, D112) |
| `src/bot/merged.py` | Кадр того же нарушения — в уже занятую запись (#443, решения D243, D247) |
| `src/bot/pending.py` | Что в этом чате ждёт нажатия кнопки: вопрос «Разобрать?» и показанные предложения |
| `src/bot/pending_links.py` | Привязка по юзернейму — для людей, чей числовой Telegram ID неизвестен (27.10.2026) |
| `src/bot/photo_backfill.py` | Дозагрузка кадров, не легших в хранилище на сдаче (#459) |
| `src/bot/photos.py` | Получение файлов из телеграма: кадры для разбора и для отчёта, голос для транскрипции |
| `src/bot/phrases.py` | Карта синонимов формулировок со стороны разговора (T285, решение D119) |
| `src/bot/preliminary.py` | Напоминание под отчётом: он предварительный, проверку надо принять в вебе (27.10.2026) |
| `src/bot/propose.py` | Предложения по кадрам и словам аудитора — общее ядро бота и мини-аппа (D330) |
| `src/bot/reading.py` | Показание термометра: разбор ответа аудитора и подпись числа (#836) |
| `src/bot/refusal.py` | Отказ движка — сырьё, а не сообщение (задача T127) |
| `src/bot/repeats.py` | Вопрос о повторе: такой же пункт уже был нарушением в предыдущей проверке точки |
| `src/bot/reply_words.py` | Короткие ответы словами, которые правят запись без разбора (D254, D255) |
| `src/bot/report_lang.py` | Язык отчёта в конце проверки (D415): какие языки предложить этой пиццерии |
| `src/bot/review_deadline.py` | Accept unreviewed field inspections after 72 hours, without sending messages |
| `src/bot/roster.py` | Связки «юзернейм → Telegram ID», собранные по приглашениям до D286 (#230) |
| `src/bot/run_guard.py` | Память бота о проверке и чужой старт: сверка личности проверки (D392) |
| `src/bot/sealed.py` | Сданная проверка не правится (задача T201, решение владельца D080) |
| `src/bot/serial.py` | Обновления разных чатов идут параллельно, одного чата — строго по очереди (GHSA-7gm6-hc9m-w3vc) |
| `src/bot/sheet_loader.py` | Раз в несколько часов и по заявке — забор общей таблицы контроля «база рейтингов» (D464, docs/15-ratings.md) |
| `src/bot/shown.py` | Карты «сообщение → запись»: чем бот показал запись и из чего она выросла |
| `src/bot/sidecar.py` | Заметки бота рядом с проверкой: то, чего нет ни у движка, ни в отчёте |
| `src/bot/start_options.py` | Что предлагает начало проверки: открытые чек-листы пространства человека |
| `src/bot/states.py` | Состояния диалога старта проверки (T050, T051, T052) |
| `src/bot/stops.py` | Отказы, которые останавливают мастер проверки: журнал и счётчик (#436) |
| `src/bot/texts.py` | Тексты интерфейса бота: каталог по ключам, язык — параметр |
| `src/bot/unit_pick.py` | Пиццерия проверки — из справочника, а не из написанного (D196) |
| `src/bot/upload_sweeper.py` | Уборка брошенных кадров мини-аппа по расписанию (F-033, #531) и старых записей журналов |
| `src/bot/usage.py` | Учёт расхода модели в боте (D537): чья проверка стоит за вызовом |
| `src/bot/version.py` | Версия сборки: чем именно отвечает этот процесс (T246, #201) |
| `src/bot/view.py` | Из чего складываются строки, которые аудитор читает в чате |
| `src/bot/voice_intake.py` | Run-bound voice originals and typed recovery; no transcription or inferred findings |
| `src/bot/voice_transcription.py` | Voice transport/STT adapter: keep originals and expose a recoverable typed path |
| `src/bot/zones.py` | Зона из слов аудитора (задача T124, решения D047 и D048, правило 6) |
<!-- map:end -->

### Роутеры бота

<!-- map:begin files src/bot/routers/*.py -->
| Файл | Что делает |
|---|---|
| `src/bot/routers/correct.py` | Правка записи ОТВЕТОМ на сообщение бота (задача T204, решение D081) |
| `src/bot/routers/edit.py` | Правки записи прямо в чате: кнопки «Зона» и «Удалить», ответ на вопрос о повторе (T056) |
| `src/bot/routers/fallback.py` | Последний рубеж нажатий: кнопка, которую некому обработать (T134, issue #105) |
| `src/bot/routers/finish.py` | Завершение проверки: итог, предвычитка, отчёт и письмо (T058, T068) |
| `src/bot/routers/help.py` | Краткая справка «как работать с ботом» (#257) |
| `src/bot/routers/info.py` | Информационная часть в конце проверки (T158, решения D069, D070) |
| `src/bot/routers/lang.py` | Выбор языка бота человеком (D303, #411): `/lang` и кнопки языков |
| `src/bot/routers/material.py` | Приём материала: кадры, альбомы и связывание с комментарием (T053, T054, T059) |
| `src/bot/routers/record.py` | Разбор материала и фиксация записи (T055, T057, T067, T117, T121) |
| `src/bot/routers/records.py` | Показ записанного посреди обхода: «что я записал» (T139, задача #110) |
| `src/bot/routers/resend.py` | Повторная выдача PDF без создания нового визита |
| `src/bot/routers/start.py` | Начало проверки и продолжение незавершённой (T050, T051, T052, T063) |
| `src/bot/routers/stops.py` | `/stops` — счётчик отказов мастера за период, только админам (#436) |
| `src/bot/routers/unit.py` | «Сменить пиццерию» посреди обхода (D628): если проверку завели не на ту точку |
| `src/bot/routers/version.py` | Команда «какая это сборка» (T246, #201) |
<!-- map:end -->


## Google Календарь: срок отчёта (`src/gcal/`)

Событие срока отчёта в календаре проверяющего (`docs/39-calendar-deadline.md`, D740, D741): клиент Google, сводка календаря с проверками, отключение. Расписание — `src/bot/calendar_loader.py`, согласие — `src/web/calendar_connect.py`, хранение — `src/db/calendar_store.py`, правило срока — `src/domain/report_deadline.py`.

<!-- map:begin files src/gcal/*.py -->
| Файл | Что делает |
|---|---|
| `src/gcal/client.py` | Разговор с Google Календарём: продление доступа, события, отзыв ключа |
| `src/gcal/grant.py` | Отключить календарь: убрать события, отозвать ключ у Google, стереть у себя (D741, #1590) |
| `src/gcal/slots.py` | Pure local-calendar scheduling and absolute reminder arithmetic |
| `src/gcal/sync.py` | Событие срока отчёта в календаре проверяющего: свести календарь с проверками (D740, #1590) |
<!-- map:end -->

## src/learning — обучение из iSpring

Загрузка раздела «Обучение» (`docs/20-training.md`, D574, D575): клиент iSpring Learn,
дерево подразделений, один заход «подразделения → результаты → счётчики → база».
Расписание — `src/bot/learning_loader.py`, запись и чтение — `src/db/learning_store.py`,
`training_read.py`, определения показателей — `src/domain/training_metrics.py`.

<!-- map:begin files src/learning/*.py -->
| Файл | Что делает |
|---|---|
| `src/learning/__main__.py` | Ручная загрузка обучения из iSpring: `python -m src.learning` |
| `src/learning/departments.py` | Дерево подразделений iSpring → страны, пиццерии, офисы; сопоставление с рейтингами |
| `src/learning/ispring.py` | Клиент iSpring Learn API: подразделения и результаты прохождения курсов |
| `src/learning/keys.py` | Ключи iSpring для загрузчика: база, затем окружение (`resolve` из `src.db.service_keys`) |
| `src/learning/sync.py` | Один заход загрузки: подразделения → результаты по пиццериям → агрегаты → база |
<!-- map:end -->

## src/health — проверка подключений

Вкладка «Администрирование → Подключения» (D638, #1251): реестр подключений, пробы ключей
и служб. Пробует бот раз в 15 минут (`src/bot/health_loader.py`) и веб по кнопке
«Проверить сейчас»; исходы — `src/db/health_store.py` (`health.checks`), цвета —
`src/domain/health.py`, их сборка в строки (общая для плиток и оповещений) — `rows.py`.
Оповещения владельцу о смене состояния (D641) — `alerts.py` (правила — `src/domain/health_alerts.py`,
последнее оповещённое — `health.alerts`).
Покрытие данных рейтингов «страна × источник» (D704, D706) — `coverage_check.py` (правила —
`src/domain/coverage_rules.py`, счётчики — `src/db/coverage_store.py`): раз в сутки владельцу
уходит одно сообщение о пустых и неполных источниках, таблица — на вкладке «Подключения».

<!-- map:begin files src/health/*.py -->
| Файл | Что делает |
|---|---|
| `src/health/alert_texts.py` | Тексты оповещений о подключениях (D641): ru — для владельца, en — запасной |
| `src/health/alerts.py` | Оповещения владельцу о смене состояния подключений (D641) |
| `src/health/checks.py` | Реестр подключений вкладки «Подключения» (D638) и пробы тех, что пробуются |
| `src/health/coverage_check.py` | Постоянная проверка покрытия данных рейтингов «страна × источник» (D704, D706, #1444) |
| `src/health/coverage_texts.py` | Тексты оповещений о дырах в данных рейтингов (D704, D706): ru — для владельца, en — запасной |
| `src/health/probes.py` | Проверка ключа у провайдера до записи (D576): один дешёвый вызов с введённым значением |
| `src/health/rows.py` | Строки состояния подключений: реестр + факты из базы → цвет каждой (D638, D641) |
| `src/health/space_model_keys.py` | Проверки ключей пространств: только состояние, без сообщений людям |
<!-- map:end -->

## src/notify — отправка в канал FURCA

Одна отправка сообщения владельцу (D438, D439, D641): адрес и ключ из `FURCA_NOTIFY_URL`,
`FURCA_SECRET`, `POST /notify`. Зовут тревога агрегаторов, загрузка обучения и оповещения
о подключениях (`src/health/alerts.py`).

<!-- map:begin files src/notify/*.py -->
| Файл | Что делает |
|---|---|
| `src/notify/furca.py` | Канал FURCA: одна отправка сообщения владельцу (D438, D439, D641) |
<!-- map:end -->

## src/dodois — входы в Dodo IS по странам

Вкладка «Dodo IS» в «Администрировании» (`docs/24-dodois.md`, D640b, D641, #951): device flow
`auth.dodois.com` / `auth.dodois.io` (контур выбирается в ссылке, D729), продление и проверка «открыто X из Y». Расписание — `src/bot/dodois_loader.py`,
правила — `src/domain/dodois.py`, база — `src/db/dodois_logins.py`, экраны — `src/web/dodois_screen.py`,
`src/web/dodois_connect.py`.

<!-- map:begin files src/dodois/*.py -->
| Файл | Что делает |
|---|---|
| `src/dodois/client.py` | Разговор с Dodo IS: вход устройства, продление, имя учётки, счёт открытых пиццерий (D640b) |
| `src/dodois/flow.py` | Вход по ссылке: сервер начинает device flow, сам опрашивает Dodo IS и пишет вход (D640b) |
| `src/dodois/metrics.py` | Суточный сбор данных Dodo IS для «Качества» по странам (D671): продажи, агрегаторы, КР |
| `src/dodois/performance.py` | Bounded background collection of exact operating windows; no OAuth refresh |
| `src/dodois/performance_daily.py` | Actual country sales by day; source gaps are never distributed from monthly totals |
| `src/dodois/performance_parse.py` | Строгий разбор операционных ответов Dodo IS без сети и персональных данных |
| `src/dodois/refresh_outbox.py` | Encrypted durable refresh handoff, serialized per country across processes |
| `src/dodois/service.py` | Входы в Dodo IS по странам: записать вход, продлить, проверить «открыто X из Y» (D640b) |
<!-- map:end -->

## src/ratings — рейтинги и оценки площадок

Раздел «Рейтинги»: разбор выгрузок РС/РКО, расчёты сводки, оценки на картах
(Pointer) и в агрегаторах. Чистые функции над прочитанным; запись и чтение —
`src/db/ratings*.py`, `maps_store.py`, `agg_store.py`.

<!-- map:begin files src/ratings/*.py -->
| Файл | Что делает |
|---|---|
| `src/ratings/base.py` | Листы общей таблицы контроля «база рейтингов» (D464) |
| `src/ratings/clients.py` | Сводка клиентских оценок: только целые месячные агрегаты, вес — число оценок |
| `src/ratings/compare.py` | Сравнение девелоперов и стран рядом (D551, #972) — только для УК |
| `src/ratings/countries.py` | Страны выгрузок рейтинга → код ISO |
| `src/ratings/coverage.py` | Охват пиццерий на площадках — картах и агрегаторах (D424) |
| `src/ratings/csvio.py` | Чтение CSV выгрузок: кодировка, разделитель, номера строк |
| `src/ratings/directory_feed.py` | Справочник пиццерий из рейтингов РС и РКО (D556, #981) |
| `src/ratings/feed.py` | Ответы API Swarm по рейтингам (#567, D387): чистая сборка над прочитанными строками |
| `src/ratings/formats.py` | Три CSV-выгрузки рейтинга Dodo IS и узнавание формата по заголовку |
| `src/ratings/freshness.py` | Свежесть источников рейтингов — таблица под значком «?» у заголовка (D659) |
| `src/ratings/importer.py` | Дверь загрузки рейтингов: байты → разбор → одна транзакция → отчёт |
| `src/ratings/links.py` | Ссылки Dodo IS в выгрузках рейтинга: id пиццерии, проверки и периода |
| `src/ratings/loads.py` | Какие загрузки рейтингов показывать как действующие (backlog#2332, D464) |
| `src/ratings/maps.py` | Оценки на картах: загрузка из Pointer и сводка по странам для страницы рейтингов |
| `src/ratings/maps_link.py` | Связь филиала Pointer с пиццерией Dodo — по координатам |
| `src/ratings/maps_reviews.py` | Оценки на картах поштучно: загрузка из Pointer `/reviews` и сверка со счётчиком карточки |
| `src/ratings/matching.py` | Сопоставление пиццерии рейтинга без id (D323): нормализация, разбор, допуск опечаток |
| `src/ratings/matrix.py` | RS/RKO period matrices and saved weekly restaurant/delivery collection |
| `src/ratings/model.py` | Общие типы рейтингов РС и РКО: что разборщики отдают импортёру |
| `src/ratings/periods.py` | Период отчёта: месяц, квартал, период рейтинга РС (спека «Словарь», решение плана 12) или произвольный отрезок «с — по» из календаря |
| `src/ratings/pointer.py` | Клиент Pointer API: сети и филиалы с текущими оценками на картах |
| `src/ratings/quality_data.py` | Сборка данных «Качества» за месяц: из чтений — пиццерии и страны (docs/21-quality.md) |
| `src/ratings/report.py` | Сводка раздела «Рейтинги» (D324): отбор → чтение → расчёты `summary` |
| `src/ratings/risk_sources.py` | Раздел «Пиццерии в зоне риска» (D658) по любому источнику: РС, РКО, агрегаторы, наши проверки |
| `src/ratings/sales.py` | Единые группы источников и каналы продаж для «Качества» и MCP |
| `src/ratings/sheet.py` | Лист «Качество по пиццериям» таблиц контроля (`sheet-scores`, D324) |
| `src/ratings/sheet_sync.py` | Забор общей таблицы контроля «база рейтингов» самим decimus (D464) |
| `src/ratings/snapshot.py` | Снимок рейтинга Dodo IS (JSON) — то, что Claude собирает в браузере сотрудника |
| `src/ratings/source_periods.py` | D746: actual source windows, with the same per-unit fallback as Quality |
| `src/ratings/summary.py` | Расчёты сводки рейтингов (D324): чистые функции над уже прочитанными фактами |
| `src/ratings/svod.py` | «Свод пиццерий» девелопмента → справочник `unit_profiles` (D374–D376) |
| `src/ratings/units_view.py` | Оценки пиццерий одним списком: РС, РКО, карта и агрегаторы (D420) |
| `src/ratings/violations_view.py` | D746 violation analytics: one case denominator and the same scoped drilldown |
<!-- map:end -->

### Агрегаторы доставки

Один модуль на площадку; общий обход, привязка к пиццериям и страж — `collect.py`.
Бот запускает сбор раз в сутки (`src/bot/agg_loader.py`).

<!-- map:begin files src/ratings/aggregators/*.py -->
| Файл | Что делает |
|---|---|
| `src/ratings/aggregators/__main__.py` | Руками (на площадке — `docker exec decimus-bot-1 python -m src.ratings.aggregators …`): |
| `src/ratings/aggregators/alert.py` | Уведомление о сбое суточного сбора агрегаторов (D434) |
| `src/ratings/aggregators/base.py` | Общее для сборщиков агрегаторов: найденная точка, HTTP с паузой и повтором |
| `src/ratings/aggregators/bolt.py` | Bolt Food: публичный поиск заведений у координат |
| `src/ratings/aggregators/chowdeck.py` | Chowdeck (Нигерия): оценка известной точки по id заведения |
| `src/ratings/aggregators/collect.py` | Сбор оценок во всех агрегаторах: обход, привязка к пиццериям, страж, запись |
| `src/ratings/aggregators/glovo.py` | Glovo: оценка известной точки по id магазина и координатам доставки |
| `src/ratings/aggregators/glovo_browser.py` | Public Glovo visitor session, with an explicit delivery location per request |
| `src/ratings/aggregators/glovo_link.py` | Glovo: новые точки находятся сами или привязываются по ссылке (D424, #648) |
| `src/ratings/aggregators/migros.py` | Migros Yemek (Турция): оценка известной точки по адресу её страницы |
| `src/ratings/aggregators/migros_link.py` | Привязка пиццерии к Migros Yemek по ссылке на страницу магазина (#717) |
| `src/ratings/aggregators/migros_relay.py` | Ретранслятор площадок на домашнем сервере (D434, D661) |
| `src/ratings/aggregators/pyszne.py` | Pyszne.pl (Just Eat Takeaway, Польша): витрина у координат |
| `src/ratings/aggregators/queue.py` | Заявка на обновление оценок агрегаторов вне расписания (D420) |
| `src/ratings/aggregators/summary.py` | Сводка оценок агрегаторов по группам сводки (кластер, страна, срез) |
| `src/ratings/aggregators/trendyol.py` | Trendyol Go (бывший Trendyol Yemek, Турция): подсказки поиска и карточка |
| `src/ratings/aggregators/wolt.py` | Wolt: каталог заведений у координат пиццерии |
| `src/ratings/aggregators/yandex_eda.py` | Яндекс Еда: поиск у координат пиццерии, затем карточка заведения |
| `src/ratings/aggregators/yemeksepeti.py` | Yemeksepeti (Delivery Hero, Турция): витрина заведений у координат |
<!-- map:end -->

## src/domain — предметная область

Методика, состояние проверки, маршрут обхода, вызов движка подпроцессом. Не знает ни
Telegram, ни HTTP, ни SQL.

<!-- map:begin files src/domain/*.py -->
| Файл | Что делает |
|---|---|
| `src/domain/action_plan_rule.py` | Запрос плана по счётчикам движка: любое нарушение D1/D2/D3, независимо от оценки |
| `src/domain/assessment_scope.py` | Pinned assessment presentation mode; scoring remains exclusively in the engine |
| `src/domain/auditor_name.py` | Написание имени проверяющего: латиницей, одно место для всех (D644) |
| `src/domain/auditor_preview.py` | Short-lived HQ preview tickets; no Telegram credentials cross the preview boundary |
| `src/domain/bot_checklists.py` | Чек-листы, по которым аудитор может начать проверку в боте (волна 3, D221) |
| `src/domain/checklist.py` | Чтение методики: пункты чек-листа, зоны, допустимые классы, версия набора |
| `src/domain/checklist_store.py` | Раскладка хранилища методик — та её часть, которую читает бот (#455) |
| `src/domain/clarifications.py` | Bounded human answers paired with untrusted clarification questions |
| `src/domain/client_ip.py` | Чей это адрес у сервера MCP: клиент за общим прокси (D462, журнал действий) |
| `src/domain/completion.py` | Durable run snapshots awaiting archival after the auditor received the PDF |
| `src/domain/config.py` | Окружение блока: где лежит методика, где состояние, где движок |
| `src/domain/country_currency.py` | Валюта выручки Dodo IS по стране (D723): справочник, а не догадка по сумме |
| `src/domain/coverage_exempt.py` | Где источник данных рейтингов Додо не обслуживает — и потому его пустота не дыра (D704, D706) |
| `src/domain/coverage_rules.py` | Когда пара «страна × источник» данных рейтингов считается дырой (D704, D706, #1444) |
| `src/domain/criteria.py` | One criteria extractor, with a consistent active-inspection edition snapshot |
| `src/domain/dates.py` | Разбор даты из живой фразы аудитора (задача #220) |
| `src/domain/demo.py` | Открытое демо: учётки ролей и переключатели — контракт между посевом и входом |
| `src/domain/dodois.py` | Входы в Dodo IS по странам (D640b, #951): правила без базы и сети |
| `src/domain/dodois_metrics.py` | Данные Dodo IS для страницы «Качество» (D671): разбор ответов и свёртка в «пиццерия × месяц» |
| `src/domain/edition.py` | Издание методики, на котором идёт проверка, и его снимок рядом с состоянием |
| `src/domain/engine.py` | Вызов движка подпроцессом — единственный способ, которым блок его трогает |
| `src/domain/errors.py` | Отказы блока `domain` |
| `src/domain/features.py` | Operational feature switches; a paused workflow preserves its stored history |
| `src/domain/findings.py` | Операции над записями проверки: фиксация, правка, удаление, фотографии |
| `src/domain/geo.py` | Страны и города сети: названия для людей, страна города, местные написания |
| `src/domain/handover.py` | Сдана ли проверка: признак, который ставит бот, а читают и бот, и мини-апп (D080, D312) |
| `src/domain/health.py` | Цвет подключения на вкладке «Подключения» (D638): правила, без базы и сети |
| `src/domain/health_alerts.py` | Когда подключение оповещает владельца (D641): правила, без базы и сети |
| `src/domain/info.py` | Информационные поля проверки — блок `info` состояния (T158, решения D069, D070) |
| `src/domain/info_fields.py` | Состав информационной части проверки: какие поля и каким способом вводятся (T158, D312) |
| `src/domain/inspection_notes.py` | Free-text visit notes: validation and optimistic revision, without scoring |
| `src/domain/item_label.py` | Пункт чек-листа для человека: «Порядок 13», а не `CLN13` (решение владельца 20.10.2026) |
| `src/domain/journal.py` | Что и как попадает в журналы входов и действий (D462, `0067`) |
| `src/domain/kinds.py` | Вид проверки: код — сущность, слово — перевод (T152, задача #123) |
| `src/domain/letter_template.py` | Шаблон письма партнёру: слоты, подстановки-блоки и проверка текста (D550, D608, #977, #1130) |
| `src/domain/log_ids.py` | Идентификаторы людей и пространств в журнале — меткой, а не как есть (F-015) |
| `src/domain/mailing_content.py` | Plain-text message/document templates |
| `src/domain/maps_month.py` | Карта за месяц по оценкам, поставленным в этом месяце (D732, D733, docs/21-quality.md) |
| `src/domain/measurement_sets.py` | Human-confirmed product measurements grouped by explicit line and physical zone |
| `src/domain/model_usage.py` | Расход модели (D537, `0078`): виды вызова и кто за ним стоит |
| `src/domain/models.py` | Типы предметной области, которыми блок разговаривает с остальными |
| `src/domain/offline.py` | Run-bound prepared clients and durable completion manifests over the shared engine state |
| `src/domain/oversight.py` | Pure oversight contracts |
| `src/domain/peek.py` | Переключатель пространств главного админа: куда можно заглянуть и кому (D726) |
| `src/domain/performance.py` | Окна операционной аналитики и точные сравнения без сети и базы |
| `src/domain/performance_feed.py` | JSON операционных метрик: точные окна, отсутствующие данные и native LFL |
| `src/domain/performance_series.py` | Calendar-aligned daily series from recorded observations, including explicit gaps |
| `src/domain/permissions.py` | Матрица «роль × действие» и проверка `can` — единственное место, где решается, что роли можно (D408; роли — D440, D420, D429; партнёр — D341, D346, D367) |
| `src/domain/photo_upload_link.py` | Адрес загрузки кадров к черновику загрузки проверки: подписанный токен без срока |
| `src/domain/plan_due.py` | Срок ответа партнёра планом исправлений — один на письмо, бот и веб (D617) |
| `src/domain/product_updates.py` | Published product releases: stable ids and translated content, no build-SHA releases |
| `src/domain/public_urls.py` | Публичные адреса админки и MCP — для подключения Claude через OAuth (D417) |
| `src/domain/quality.py` | Расчёты страницы «Качество» (docs/21-quality.md): средние КР, карт и агрегаторов, доли заказов, веса и итоговый рейтинг по методике аналитика (D719) |
| `src/domain/quality_clusters.py` | Свёртка готовых оценок пиццерий в выборку: кластер, страна, вся сеть (D817) |
| `src/domain/quality_manual.py` | Проверка месячного наблюдения агрегатора до записи в базу |
| `src/domain/repeat_rule.py` | Правило «пункт уже был нарушением в прошлой проверке» (D191, D255) |
| `src/domain/report_deadline.py` | Срок отправки отчёта партнёру и название события в календаре проверяющего (D740) |
| `src/domain/report_langs.py` | Языки отчёта по странам (D415): перечень — данные, а не код |
| `src/domain/review_window.py` | One immutable deadline for completed field inspection review and corrections |
| `src/domain/revision.py` | Отпечаток состояния проверки: поймать правку между «увидел» и «запечатал» |
| `src/domain/revisions.py` | Stable record identity shared by manual edits and human splits |
| `src/domain/route.py` | Маршрут обхода: в каком порядке аудитор идёт по зонам и по пунктам внутри них |
| `src/domain/run_options.py` | Explicit completion choices belong to one inspection and its durable snapshot |
| `src/domain/scoring.py` | Оценка проверки |
| `src/domain/second_factor.py` | Вторая ступень входа (D463): правила без базы и без веба |
| `src/domain/service_keys.py` | Реестр ключей внешних сервисов, которые главный админ ставит на экране (D576, #906) |
| `src/domain/shape.py` | Оценочная форма издания: чем считали, а не что написано (T349, #337) |
| `src/domain/space_limits.py` | Лимиты пространства партнёра (D755, D759 п.5): правило без базы и сети |
| `src/domain/space_merge.py` | Pure input and plan contracts for consolidation; effects live in db.space_merge |
| `src/domain/split.py` | Human-confirmed split, staged through the existing engine and committed once |
| `src/domain/state.py` | Состояние проверки: чтение, старт и собственные поля блока |
| `src/domain/technical.py` | Explicit technical checkpoints over the same findings as the ordinary walk |
| `src/domain/technical_photos.py` | Photo correction window, independent of upload and persistence adapters |
| `src/domain/technical_policy.py` | Reviewed completion policies shared by live and stored technical snapshots |
| `src/domain/technical_requirement.py` | Operational completion gate; pinned checklist content and saved answers stay intact |
| `src/domain/tenants.py` | Код тенанта управляющей компании и перевод старого кода (D234, #439) |
| `src/domain/timing.py` | Server visit timestamps; elapsed time is derived once from the primary pair |
| `src/domain/training_metrics.py` | Метрики экрана «Обучение» — определения в одном месте (D574, D575, #906; docs/20-training.md) |
| `src/domain/training_roles.py` | Должности экрана «Обучение»: курс → должность по названию и нормы (docs/20-training.md) |
| `src/domain/translation.py` | Поля методики, заполненные не на том языке, на котором их напечатают (T186) |
| `src/domain/uncovered.py` | Накопитель непокрытых формулировок — случай, когда записи не появилось |
| `src/domain/unit_change.py` | Сменить пиццерию начатой проверки (D628) |
| `src/domain/unit_match.py` | Сопоставление точек справочника `units` со сведениями о пиццериях `unit_profiles` (#316, #909) |
| `src/domain/unit_name.py` | Имя пиццерии «Город-N» по-английски — из написанного как угодно (D233) |
| `src/domain/unit_new.py` | Новая пиццерия справочника из веб-админки: что заводится и почему нет (#437) |
| `src/domain/unit_resolve.py` | Одно правило имени пиццерии на бота, мини-апп, MCP, админку и загрузки (D538) |
| `src/domain/upload_sweep.py` | Уборка кадров мини-аппа, не попавших ни в одну проверку (F-033, #531) |
| `src/domain/uploads.py` | Кадры, снятые в мини-аппе обхода (D312): где лежат и как на них сослаться |
| `src/domain/version.py` | Идентификатор версии методики: имя набора, дата публикации, отпечаток данных |
| `src/domain/walk_users.py` | Кому открыт мини-апп обхода (#418): все проверяющие или только тестеры |
<!-- map:end -->

## src/recognize — разбор моделью

Единственное место, где продукт говорит с провайдером модели. Модель предлагает —
фиксирует человек. Правила разбора слов лежат данными (`language_rules.json`), имя
модели — параметр.

<!-- map:begin files src/recognize/*.py -->
| Файл | Что делает |
|---|---|
| `src/recognize/anthropic_client.py` | Native Anthropic Messages boundary; no OpenAI endpoint or credential fallback |
| `src/recognize/availability.py` | Доступность ИИ для интерфейса: только метаданные, без чтения значения ключа |
| `src/recognize/classify.py` | T031: разбор комментария аудитора в предложения записей |
| `src/recognize/client.py` | T031: единственное место, где блок разговаривает с провайдером модели |
| `src/recognize/config.py` | Настройки разбора |
| `src/recognize/cues.py` | Словарь синонимов (D523; в коде — «карта», файл `photo-cues.md`): слова → какие пункты показать |
| `src/recognize/deepseek_client.py` | Fixed official Chat Completions boundary; text-only V4 Pro, no fallback |
| `src/recognize/errors.py` | Отказы блока `recognize` |
| `src/recognize/failover.py` | Bounded failover for buffered structured inference only; never tools, writes or streams |
| `src/recognize/fastpath.py` | T113 (D063): быстрый путь — пункт без вызова модели, когда слова однозначны |
| `src/recognize/guard.py` | Границы на свободный текст ответа модели (F-131) |
| `src/recognize/hint.py` | Мгновенная подсказка: 2–3 пункта по карте слов, без модели (#1267, D646 п |
| `src/recognize/language.py` | T192 (#157): правила разбора слов аудитора — данные, а не константы в коде |
| `src/recognize/level.py` | Класс нарушения по критериям пункта: второй, узкий вопрос к модели (#1033) |
| `src/recognize/manual.py` | T034: модель недоступна — перечень пунктов для ручного выбора кнопками |
| `src/recognize/merge.py` | Свести комментарий записи, к которой лёг ещё один кадр (#443, решение D247) |
| `src/recognize/models.py` | Что блок отдаёт наружу: предложения, а не решения |
| `src/recognize/pricing.py` | Оценка стоимости вызовов модели в долларах (D537) |
| `src/recognize/process_hint.py` | Указание аудитора «<описание>, это <процесс>» (T166, D077) |
| `src/recognize/prompt.py` | T031/T032: текст запроса к модели — правила фиксации и перечень кандидатов |
| `src/recognize/provenance.py` | Photo evidence indices from untrusted model/client data; no ownership decisions |
| `src/recognize/provider_errors.py` | Allowlisted provider error metadata for operational diagnostics |
| `src/recognize/providers.py` | Public catalog and capabilities of the explicitly selected space connection |
| `src/recognize/revise.py` | Правка записи ответом словами (#454, решения D294, D295) |
| `src/recognize/rules_check.py` | T032: страховка после модели — код-уровневая проверка формулировки |
| `src/recognize/schema.py` | T031: схема ответа модели |
| `src/recognize/selected_level.py` | Selected-item criterion request and a result bound to the exact factual context |
| `src/recognize/shortlist.py` | T030: перечень кандидатов, который уходит в запрос к модели |
| `src/recognize/spend_cap.py` | Потолок расхода модели на пространство в месяц (D759 п.5, #1670) |
| `src/recognize/split.py` | Разделить комментарий аудитора на отдельные нарушения (D713) |
| `src/recognize/timing.py` | #1253: monotonic request-local timing; never captures input or model output |
| `src/recognize/transcribe.py` | T033: голосовое сообщение аудитора → текст |
| `src/recognize/translate.py` | Перевод свободного текста аудитора на язык отчёта (D394, #542) |
| `src/recognize/zone_words.py` | Зона из слов аудитора: обиходные названия мест и разбор текста (T124, D047, D048) |
<!-- map:end -->

## src/report — отчёт и письмо

Сборка PDF и письма партнёру вызовом `engine/report.py` подпроцессом; пересборка, а
не пересчёт.

<!-- map:begin files src/report/*.py -->
| Файл | Что делает |
|---|---|
| `src/report/batch_letter.py` | Общее письмо партнёру по нескольким проверкам одной страны (D739) |
| `src/report/batch_letter_texts.py` | Тексты общего письма по нескольким проверкам (D739): словарь «ключ → язык → текст» |
| `src/report/build.py` | Сборка отчёта и письма партнёру |
| `src/report/current_pdf.py` | Актуальный сохранённый PDF проверки для веба, почты и повторной выдачи ботом |
| `src/report/detail_pdf.py` | PDF-отчёт из актуального снимка проверки в базе, по её версии методики |
| `src/report/documents.py` | Prepare RU/EN documents once, retaining the inspection and sent-letter history |
| `src/report/engine.py` | Вызов `engine/report.py` подпроцессом — единственный способ собрать отчёт |
| `src/report/engine_call.py` | Общее для тех, кто зовёт движок подпроцессом: где он лежит, сколько ждать, что печатать |
| `src/report/errors.py` | Отказы блока `report` |
| `src/report/explain.py` | Почему оценка такая — ответ движка по записанной проверке (D490) |
| `src/report/info_titles.py` | Подписи полей информационной части — формулировки вопросов по кодам |
| `src/report/letter_markup.py` | Разметка письма партнёру: белый список из четырёх элементов (T353, D169, #332) |
| `src/report/letters.py` | Письмо партнёру по уже записанной проверке — пересборка, а не пересчёт |
| `src/report/localized.py` | Language-specific document text; the recorded inspection is never overwritten |
| `src/report/notice.py` | Отбор нарушений для предписания по проверке (D602, D606, шаг 3 спеки 2026-10-21) |
| `src/report/notice_pdf.py` | PDF предписания по проверке: текст шаблона, таблица нарушений, приложение с фото (шаг 3) |
| `src/report/photos.py` | Где взять кадр, приложенный к записи или к информационному полю, и что считать его пропажей |
| `src/report/plan_terms.py` | Сроки и формулировки строк экшн-плана — только из ответа движка (#1168, CLAUDE.md) |
| `src/report/rescore.py` | Пересчёт записанной проверки движком — для правки на приёмке (D200) |
| `src/report/snapshot_text.py` | Derived delivery translations, shared by PDF, letter and archived document cache |
| `src/report/technical.py` | Technical checkpoint history: explicit observations, never inferred good results |
<!-- map:end -->

## engine/ — движок

Считает оценку и собирает PDF; запускается подпроцессом, данные берёт из
`CHECKLIST_DIR` и `INSPECTION_FILE`. Оценку не считает больше никто.

<!-- map:begin files engine/*.py -->
| Файл | Что делает |
|---|---|
| `engine/audit.py` | Движок проверки пиццерии: чек-лист, фиксация нарушений, расчёт оценки |
| `engine/manage.py` | Правка самого чек-листа: добавить, убрать, изменить вопрос; импорт из xlsx-шаблона IMF |
| `engine/process_score.py` | Opt-in process budgets and one scored unit per checklist item (T375) |
| `engine/report.py` | Собирает итоговый PDF-отчёт и черновик письма партнёру из inspection.json |
| `engine/technical_report.py` | Technical evidence appendix from the frozen inspection input, without scoring |
<!-- map:end -->

## tools/ и scripts/ — операционка

Сиды демо, замеры, учётки веб-админки, сервисные токены, проверки доступа к MCP,
бэкап состояния; раскатка и смоук. Каждая цель, которая их зовёт, — в
[`inventory.md`](inventory.md) (раздел «Makefile»).

<!-- map:begin files tools/*.py tools/*.sh tools/walk_mockup/*.py -->
| Файл | Что делает |
|---|---|
| `tools/api_token.py` | Сервисные токены внешнего API: выпустить, перечислить, отозвать (D356, D388) |
| `tools/backfill_by_process.py` | Разбивка по процессам для проверок, принятых до миграции 0073 — разовый доливщик (D507) |
| `tools/backfill_previews.py` | Сжатые копии для кадров, выгруженных до D219 — разовый доливщик |
| `tools/bench_dataset.py` | Оснастка задачи T035: офлайн-набор кадров для замера точности разбора |
| `tools/bench_run.py` | T035: замер точности разбора на боевых данных — число, а не мнение |
| `tools/comment_only_measure.py` | T202: цена решения D081 «кадр с комментарием разбирается по комментарию» |
| `tools/demo_refresh.sh` | Обновление демо-стенда из `main` (задача T102, решение D059) |
| `tools/dodois_import.py` | Перенос нынешнего входа в Dodo IS в базу — разовый, по одной стране (D640b, #951) |
| `tools/fastpath_measure.py` | T113, T125: доля срабатываний быстрого пути — так, как его зовёт живой бот |
| `tools/gen_map.py` | Карта кода: перегенерация таблиц в docs/ между маркерами (`make map`, #731) |
| `tools/image_preflight.py` | Check copied source readability and application imports under the runtime UID |
| `tools/import_checklist_bundle.py` | Validate and install a separate checklist bundle without changing the production default |
| `tools/inspection_release_smoke.py` | Живой смоук перед выездами: демо-вход и экраны, публичные двери прода |
| `tools/install_chrome.py` | Install the pinned Linux Chrome for Testing used by the Glovo reader |
| `tools/landing_shots.py` | Снимки живых экранов для посадочной страницы (D545) — одной командой |
| `tools/loadcheck.py` | Замер потолка нагрузки: сколько одновременных проверок продукт держит |
| `tools/loadcheck_live.py` | Живой замер: настоящие вызовы модели, настоящие кадры (T101, решение D062) |
| `tools/mcp_bridge.sh` | Мост stdio ↔ HTTP для MCP-сервера проверок (T095) |
| `tools/mcp_business_smoke.py` | Read-only HTTP smoke for monthly sales/Quality and existing MCP read tools |
| `tools/mcp_healthcheck.py` | Проба здоровья MCP-сервера — изнутри его контейнера (задача T255, #210) |
| `tools/mcp_install.sh` | Установщик подключения к MCP-серверу проверок (#244, решение D112) |
| `tools/mcp_install_chatgpt.sh` | Установщик decimus для настольного ChatGPT на Mac (D695, #1439) |
| `tools/mcp_outside.py` | Смоук доступа к MCP-серверу С ЧУЖОЙ МАШИНЫ (задача T256, #211) |
| `tools/mcp_watch.py` | Сторож доступности продукта снаружи: MCP (#243) и вход в админку (F-111) |
| `tools/methodology_leak.py` | Проверка: методика управляющей компании не цитируется в репозитории (#138, #854) |
| `tools/oauth_smoke.py` | Сквозной прогон подключения Claude входом через сайт (D417) против живого стенда |
| `tools/open_demo_notices.py` | Предписания открытого демо: страница «ОСБ» и «Compliance notices» стран — не пустые |
| `tools/open_demo_people.py` | Люди и партнёры открытого демо: учётки с почтой и ролями, партнёры стран |
| `tools/open_demo_ratings.py` | Рейтинги открытого демо (D524): РС и РКО пиццерий демо-сети — тем же импортёром, что у продукта |
| `tools/open_demo_reviews.py` | Оценки площадок открытого демо: агрегаторы доставки и карты — теми же дверями, что у сборщиков |
| `tools/open_demo_training.py` | Обучение открытого демо (D524): тем же загрузчиком, что у продукта, из выдуманного iSpring |
| `tools/plan_rows_backfill.py` | Строки для старых открытых запросов экшн-плана — разовый доливщик (#1168) |
| `tools/porcha_core.py` | Порча ядра (#268): испорченный расчёт обязан уронить прогон |
| `tools/porcha_mcp.py` | Порча обёртки чужого текста и аннотаций MCP (#1338): сломанная защита обязана уронить тест |
| `tools/porcha_permissions.py` | Порча матрицы прав (D408): каждая сломанная защита обязана уронить свой тест |
| `tools/porcha_ratings.py` | Порча защит рейтингов: каждая сломанная защита обязана уронить свой тест |
| `tools/porcha_second_factor.py` | Порча второй ступени входа (D463): каждая сломанная защита обязана уронить свой тест |
| `tools/porcha_walk.py` | Порча защит мини-аппа обхода (D312): каждая сломанная защита обязана уронить свой тест |
| `tools/pre-push-guard.sh` | Сторож пуша: не пускает наружу значения из приватного списка |
| `tools/prepare_partner_release.py` | Prepare source overlays against exact running images; never build or deploy |
| `tools/preview_methodology_snapshot.py` | Prepare a complete preview edition from the canonical methodology file registry |
| `tools/process_hint_measure.py` | T166 (D077): сколько раз признак «<описание>, это <процесс>» срабатывает зря |
| `tools/regress_check.py` | Регрессионный якорь: цифры на боевых данных не должны меняться |
| `tools/seed_demo.py` | Идемпотентный сид демо-набора (задачи T074, T100; блок infra) |
| `tools/seed_open_demo.py` | Посев открытого демо (D524): выдуманная сеть пиццерий на отдельном стенде |
| `tools/seed_ratings_demo.py` | Демо-рейтинги для веб-админки (`make web-demo`): английский, вымышленные пиццерии |
| `tools/seed_technical_preview.py` | Seed an isolated technical-control preview with fictional visits and real confirmations |
| `tools/seed_walk_stand.py` | Стенд мини-аппа обхода (#418): середина проверки и прошлая проверка той же точки |
| `tools/seed_web_demo.py` | Демо-история в базе: то, что показывает веб-админка |
| `tools/smoke_match.py` | Смоук подбора пункта конвейером бота (#1033): пять фраз → код, класс, зона, время |
| `tools/space.py` | Пространства и их страны: завести, привязать к странам, перечислить |
| `tools/state_backup.py` | Бэкап тома состояния стенда (`STATE_DIR`) в каталог бэкапа (задача #233) |
| `tools/storage_reconcile.py` | Сверка хранилища файлов с таблицами — экшн-планы и предписания (#496) |
| `tools/technical_activate.py` | Stage technical checkpoints over the published edition, then publish explicitly |
| `tools/technical_import.py` | Импорт уточнений технического обхода из DOCX в отдельное издание методики |
| `tools/translate_methodology.py` | Перевод методики на язык отчёта: новое издание с заполненными колонками `*_<язык>` (#1619) |
| `tools/unit_canon.py` | Справочник пиццерий к каноническим именам «Город-N» по-английски (D233, #440) |
| `tools/units.py` | Справочник точек сети: загрузка с сайтов стран и заведение руками |
| `tools/units_normalize.py` | Привести справочник пиццерий `units` к эталону `unit_profiles` (#316, #909) |
| `tools/walk_healthcheck.py` | Проба здоровья сервиса мини-аппа обхода — изнутри его контейнера |
| `tools/walk_mockup/build.py` | Кликабельный макет мини-аппа обхода (#418) — один HTML-файл для отзывов коллег |
| `tools/walk_mockup/important.py` | Twelve agreed checkpoints on synthetic codes, only in the review prototype |
| `tools/walk_mockup/methodology.py` | Render the current methodology UI on a disposable synthetic checklist |
| `tools/web_unlock.py` | Запрет на вход: показать запертых и снять запрет |
| `tools/web_user.py` | Учётки веб-админки: завести, перечислить, заморозить |
| `tools/worktree_new.sh` | Рабочая копия для блока стройки — одинаково каждый раз |
| `tools/zone_coverage.py` | T272: покрытие словаря зон — сколько формулировок доходит до зоны и что дописать |
| `tools/zone_words_measure.py` | T242 (#198): узнаётся ли зона, названная НЕ в именительном падеже |
<!-- map:end -->

### scripts/

<!-- map:begin files scripts/*.py scripts/*.sh -->
| Файл | Что делает |
|---|---|
| `scripts/accept-clone.sh` | Свежий клон main для приёмки: клонирует, подкладывает данные вне git, ставит окружение |
| `scripts/check_run_complete.py` | Сторож полноты прогона: краснеет, когда проверки не выполнялись |
| `scripts/deploy.sh` | Раскатка на площадку одной командой (T246, #201) |
| `scripts/duplicate_visits.py` | Найти проверки-дубли — одну проверку в базе дважды с разными датами (#1635) |
| `scripts/prod-update.sh` | Обновление прода на Linux (VPS) — запускается НА САМОМ СЕРВЕРЕ из каталога репозитория |
| `scripts/smoke.sh` | Смоук раскатанного бота на целевой площадке |
| `scripts/verify-source.sh` | Сверка источника перед сборкой образа (см |
<!-- map:end -->

## front/ — Cloudflare Worker'ы

Постоянные адреса админки и MCP: Worker принимает запрос и пересылает его на сервер
без своей логики (`docs/34-platform-edge.md`, §8.9).

<!-- map:begin tree front -->
| Каталог | Файлов | Какие |
|---|---|---|
| `front/` | 8 | .deploy.env.example, deploy.sh, package-lock.json, package.json, wrangler.admin.template.jsonc, wrangler.demo.template.jsonc, wrangler.mcp.template.jsonc, wrangler.stand.template.jsonc |
| `front/src/` | 2 | index.js, proxy.js |
| `front/test/` | 1 | proxy.test.mjs |
<!-- map:end -->

## По задаче → куда идти

Каждая строка сверена с кодом на 12.10.2026 (строки о демо, стендах, раскатке, мини-аппе и посадочной — на 21.10.2026); поменялось устройство — поправьте
строку тем же изменением.

| Задача | Куда идти |
|---|---|
| Поправить текст экрана админки | `src/web/texts.py` или `texts_<раздел>.py`: ключ `TEXTS[ключ] = {"ru": …, "en": …}`; оба языка обязательны, `tests/test_web_texts.py` это проверяет |
| Поправить текст бота | `src/bot/texts.py` — тот же каталог по ключам; `tests/test_bot_texts.py` |
| Поправить текст письма партнёру или PDF | Тексты отчёта и письма — в `engine/report.py` (`letter_text`, `build_letter`); пересборка по записанной проверке — `src/report/letters.py`; разметка письма в почте — `src/report/letter_markup.py` |
| Поправить общее письмо по нескольким проверкам страны (D739) | Правило выбора, сборка и тексты — `src/report/batch_letter.py`, `batch_letter_texts.py` (слова проверки приходят от `engine/report.py letter-parts`); окно на экране страны — `src/web/batch_letter.py`, `templates/country/_batch.html`, `texts_batch_letter.py`; запись — `src/db/batch_letters.py`; MCP — `src/mcp/batch_letter.py`; описание — `docs/37-batch-letter.md` |
| Добавить страницу или маршрут веба | Модуль с `install(app, conf)` по образцу `src/web/prescriptions.py`, вызов — в `create_app` (`src/web/app.py`); шаблон — `src/web/templates/<раздел>/`; тексты — `texts_<раздел>.py` и подключение в `texts.py`. Новый раздел навигации — ещё `SECTIONS` в `src/web/sections.py`, `SCREENS` в `app.py` (приложение не соберётся, если они разошлись) и `view.<раздел>` в матрице `src/domain/permissions.py`. Пишущий маршрут объявляет действие `@guard.action(...)` — без него он закрыт (403) и роняет `tests/test_web_guard.py` |
| Сделать адрес открытым без входа | Только через `OPEN_ENDPOINTS` в `src/web/auth.py` — по умолчанию закрыто всё; зачем и что открыто — `docs/18-access-map.md` |
| Дать или закрыть роли действие, ограничить раздел по роли | Одна матрица «роль × действие» — `src/domain/permissions.py` (`MATRIX`, граница — `_boundary`); веб спрашивает её заслоном `src/web/guard.py`, MCP — `src/mcp/policy.py`, бот — `src/bot/access.py`. Партнёру закрыто всё, что матрица не объявила открытым его пространству (`guard.open_to_tenant`, 404 в `_install_hq_gate` `src/web/app.py`; необъявленный маршрут называет `tests/test_web_guard.py`); «кто кем управляет» — `src/web/access_policy.py`; охват чтения — `src/db/reach.py`; потом `docs/18-access-map.md` и `make porcha-permissions` |
| Роль и права MCP | Инструмент → действие матрицы: `src/mcp/policy.py` (`action_of`, `TOOL_ACTIONS`); закрытое в Claude сверх матрицы — `CLAUDE_CLOSED` в `src/domain/permissions.py` |
| Добавить инструмент MCP | Описание и схема — запись `ToolSpec` в `TOOLS` (`src/mcp/catalogue.py`), обработчик — рядом с похожими (`tools.py`, `checklist_tools.py`, `ratings_tools.py`); какой роли он открыт, решает действие матрицы (`policy.action_of`: по виду или `TOOL_ACTIONS`); перечень — `docs/inventory.md` (`make map`), контракт — `docs/furca/blocks/mcp.md` |
| Новая миграция | Файл `src/db/migrations/NNNN_<смысл>.sql` со следующим номером, заголовок-комментарий «зачем» (первая фраза уйдёт в эту карту); накат — `make migrate`; применённый файл не править. Тест с базой — по образцу `tests/test_db_*.py` (`tests/db_harness.py`) |
| Изменить расчёт оценки, ставки, пороги букв | Расчёт — `engine/audit.py` (`score`); ставки и пороги — `scoring.json` методики, в коде не дублируются; разбор ответа движка — `src/domain/scoring.py`. После правки — `make regress` |
| Добавить или изменить пункт чек-листа, зону, критерий | Данные методики вне git; правка одной дверью — `engine/manage.py` / MCP (`src/mcp/checklist.py`) / экран «Методика» (`src/web/methodology.py`). Версии и издания — `src/domain/version.py`, `src/domain/edition.py` |
| Новая команда или кнопка бота | Роутер в `src/bot/routers/` по образцу `version.py` или `help.py`, подключение — в `src/bot/app.py` (`include_router`); тексты — `src/bot/texts.py` |
| Изменить разбор комментария моделью | Запрос — `src/recognize/prompt.py`, схема ответа — `schema.py`, быстрый путь без модели — `fastpath.py`, карта слов — `cues.py`; замеры — `make fastpath`, `make zonecov` |
| Рейтинги: новый раздел страницы | Состав и порядок разделов — `SECTIONS` в `src/web/ratings_nav.py`; расчёты — `src/ratings/summary.py`, `report.py`; экран — `src/web/ratings.py`; тексты — `src/web/texts_ratings.py`; контракт — `docs/15-ratings.md` |
| Рейтинги: новый формат выгрузки | Узнавание по заголовку — `src/ratings/formats.py`, разбор — `csvio.py`, загрузка в транзакции — `importer.py` |
| Обучение (iSpring): новый показатель или страница | Определение — только в `src/domain/training_metrics.py` (и таблица в `docs/20-training.md`); загрузка — `src/learning/` (клиент `ispring.py`, дерево `departments.py`, заход `sync.py`), расписание — `src/bot/learning_loader.py`; база — `src/db/learning_store.py` (запись), `training_read.py` (чтение), миграция `0085`; экран — `src/web/training_page.py`, `templates/training/index.html`. Данных о сотрудниках в базе и логе нет (D575): новый столбец с текстом краснит `tests/test_db_learning_schema.py` |
| Особенность выгрузки по стране (Dodo IS, карты, агрегаторы, пояс) | `docs/countries/<КОД>.md` — файл страны, шаблон и общие правила в `docs/countries/README.md`; новая особенность дописывается тем же коммитом (D737) |
| Подключить агрегатор доставки | Модуль в `src/ratings/aggregators/` по образцу `wolt.py` (поиск у координат) или `glovo.py` (известная точка), затем строка в `SEARCHERS` или `KNOWN` в `collect.py`; описание — `docs/17-aggregators.md` |
| Метод API чтения для Swarm | Адрес и право — `src/web/swarm_api.py`, сборка ответа — `src/web/api_feed.py`, чтение — `src/db/swarm_read.py`, `src/ratings/feed.py`; права ключей — `src/db/api_access.py`; контракт — `docs/31-swarm-api.md`, «API чтения для Swarm» |
| Новая переменная окружения | Читается в `config.py` своего блока (`src/<блок>/config.py`) с понятным отказом на мусор; впишите в `.env.example` с комментарием — тест `tests/test_docs_map.py` требует; `make map` обновит `docs/inventory.md` |
| Добавить язык интерфейса или отчёта, выгрузить проверку на другом языке | `docs/40-languages.md` — какие бывают языки, где зашита пара ru/en, что переводится словарём, а что моделью, порядок добавления |
| Роль «администратор истории»: снять, принять, перенести проверку | `src/db/retract.py`, `src/db/accept.py`, `src/db/move.py` — под `DATABASE_RETRACTION_URL`; веб-двери — `src/web/review.py`, `src/web/revision.py`; права держит база (миграции `0010`, `0025`, `0034`) |
| Загрузить историческую проверку | `src/mcp/imports.py`, `import_modes.py`, запись — `src/db/imports.py`, `imports_legacy.py`; процедура — `docs/14-history-import.md` |
| Пространство и страны | Завести и привязать — `tools/space.py` (`make space`), логика — `src/db/spaces.py`, `src/db/reach.py` |
| Завести учётку веб-админки или ключ API | `tools/web_user.py` (`make web-user`), `tools/web_unlock.py` (`make web-unlock`), `tools/api_token.py` |
| Открытое демо (публичное, для коллег) | VPS, `/srv/decimus-demo`: `deploy/demo/` (надстройка, `reset.sh` раз в час, `update.sh` после выкладки прода — иначе демо отстаёт), посев `tools/seed_open_demo.py` (+ `open_demo_ratings.py`, `open_demo_reviews.py`, `open_demo_notices.py`, `open_demo_people.py`, `open_demo_training.py`), запреты демо — `src/web/demo_entry.py`; `docs/08-deploy.md` §8.21 |
| Показать доработку владельцу до прода | Превью-стенд на MUSPELHEIM: `deploy/preview/compose.preview.yaml`, `C:\projects\decimus-preview`, `https://<TAILNET_HOST>:9443` (только tailnet); собирать **`web` и `walk`** — мини-апп в своём образе; `docs/35-platform-services.md` §8.22 |
| Стенд Виктории (рейтинги) | MUSPELHEIM `decimus-viktoria`, ветка `stand/viktoria`, сам обновляется раз в 2 минуты; адрес `https://decimus-stand.vasiliy-garro.workers.dev`; `docs/34-platform-edge.md` §8.9.1 |
| Демо и стенд разработчика | `make demo` (бот), `make web-demo` и `make web-up` (админка), сиды — `tools/seed_*.py`; стенды — только на MUSPELHEIM, на Маке их нет |
| Подключить страну Dodo IS, починить «данные Dodo IS не приходят», собрать страну руками | `docs/24-dodois.md` (таблицы `dodois.*`, фоновые задачи, где видно сбой) |
| Вход, доступ, роли, пространства в вебе | `docs/26-web-access.md`; матрица прав — `docs/18-access-map.md` |
| Вкладка «Администрирование» (настройки, ключи, письма, рейтинги, подключения) | `docs/27-web-administration.md` |
| Экран проверок в вебе: карточка, приёмка, «Проверки», «Страны», «Календарь» | `docs/28-web-inspections.md` |
| Экшн-планы, предписания, письмо партнёру | `docs/29-action-plans.md` |
| Общие правила веб-экрана (каркас, шапка, статика, заголовки безопасности) | `docs/30-web-screen-rules.md` |
| Сломалось: что смотреть и что делать (логи, экран здоровья, тревоги, каждая выгрузка, таблица фоновых задач бота) | `docs/38-runbook.md` |
| Срок отчёта по проверке в календаре проверяющего (Google Календарь, ключ, отключение, сбои) | `docs/39-calendar-deadline.md`; код — `src/gcal/`, `src/bot/calendar_loader.py`, `src/web/calendar_connect.py`, `src/db/calendar_store.py`, `src/domain/report_deadline.py` |
| Бэкап и восстановление | `docs/33-backup-restore.md` |
| MCP и вход снаружи, Cloudflare, OAuth | `docs/34-platform-edge.md` |
| Хранилище кадров, `walk`, превью-стенд, цепочка поставки | `docs/35-platform-services.md` |
| Откуда взялось: подъём на MUSPELHEIM, журнал раскаток | `docs/history/` — исторические, не инструкции |
| Раскатка и откат | `docs/08-deploy.md`; на VPS — `cd /srv/decimus && git pull --ff-only && scripts/prod-update.sh` (надстройку площадки `compose.edge.yaml` скрипт подключает сам; без неё `web` теряет сеть прокси — 502), затем `deploy/demo/update.sh` в `/srv/decimus-demo`; внешний HTTP-смоук — `tools/inspection_release_smoke.py` |
| Мини-апп обхода: экран, форма записи | Отдельный сервис `walk` (`src/web/walk_main.py`, свой образ — пересобирать вместе с `web`); экран — `src/web/static/walk.js`, форма — `walk-sheet.js`, «Ещё не смотрели» — `walk-unseen.js`, старт — `walk-app.js` + `src/web/walk_start.py`; запись — `walk_write.py`, поиск пункта — `walk_suggest.py`; тексты — `texts_walk.py`, `texts_app.py`; описание — `docs/13-walk-mini-app.md` |
| Посадочная страница | `src/web/landing.py`, `templates/landing.html`, `static/decimus-landing.css`, `static/landing.js`; снимки — `make landing-shots`; `docs/32-landing-demo.md`, раздел о посадочной |
| Написать тест | Блоки без базы — `tests/test_<блок>_*.py` с общей оснасткой `tests/*_harness.py`; с базой — `tests/test_db_*.py` (`tests/db_harness.py`), на CI пропускаются; методика тестов — `tests/methodology/` |

<!-- map:begin files src/settings_read.py -->
| Файл | Что делает |
|---|---|
| `src/settings_read.py` | Read-only infrastructure adapter below domain; no product-layer imports |
<!-- map:end -->
