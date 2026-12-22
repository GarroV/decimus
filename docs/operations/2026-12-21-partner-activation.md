# Production: ключи партнёров и часовые блоки календаря, 21.12.2026

В14:36:47 CET этот состав дополнен DeepSeek с сохранением mini-context/calendar:
[актуальные production images](2026-12-21-deepseek-activation.md).

Активация завершена 21.12.2026 в 11:34:58 Europe/Belgrade по явному разрешению
владельца на дневную остановку только Decimus. Интервал maintenance:
11:29:05–11:34:58, 353,51 секунды от начала graceful stop до four healthy.
PostgreSQL, storage, proxy, другие продукты и общие настройки Docker не останавливались.

## Установленный состав

Основной source: `439c1632dd3b7d86a6e054cfa65d177dd5e7d383`.
Отдельный календарный source: `a7e7a0b85eccb73dee9537171e95a6d8f8aaa5bf`,
только `src/gcal/client.py`, `src/gcal/sync.py`, `src/gcal/slots.py`.
Остальная часть PR1841 не устанавливалась.

| Consumer | Полный image ID |
|---|---|
| web | `sha256:b884fe79f79c67ef397dcc1da4f526f5ada8e955cdbbb578b841db461eb3136c` |
| walk | `sha256:d817d958ec4ddc1ba174a90a0861c11ce8b520a124918c7db7022f7ed8ad2528` |
| bot | `sha256:37de3230249d755fefa9e916666d45cf4fe8033ccf51c14ea3469adc1bbb4615` |
| mcp | `sha256:689f4150b6009f62e3287b563ad0fc9e5d3f7a65aa53ac56a1de39be6855e093` |

У всех четырёх runtime `BUILD_SHA` равен основному source; bot дополнительно
получает `CALENDAR_SOURCE_SHA`. Сохранён полный порядок 17 прежних overlays,
затем `immutable-images.json`, затем bot-only `calendar-images.json`.
Новые web/walk наследуют текущие mini-context-voice parents; календарный bot
наследует проверенный BYOK bot `sha256:222738ff1c59cd7319c3d8712a1fcff204fe06e56c41a74e89f882a87adc67c4`.
Все три flat FROM+COPY сборки выполнены последовательно, без сети/pull/install,
с CPU1 и RAM500 МБ. Layer ancestry и пользователь 10001:10001 подтверждены.

## Backup и проверки

Применены `0155_space_model_keys.sql`, затем `0156_model_key_pilot_expiry.sql`.
До миграций при остановленных consumers получен target `pg_dump -Fc`,
10 924 674 байта (10,92 МБ), с успешным `pg_restore --list`; vault включён.
Secret parity проверена без вывода значений.

Приватный remote каталог evidence:
`/home/garva/.local/state/decimus/partner-release-candidate-af786ca1/night-1221/`.
Основные receipts: `day-activation/receipt.json`,
`checkpoint-20261221T113015/receipt.json`, `adapted-runtime-receipt.json`,
`calendar-smoke-receipt.json`, `production-smoke.json`,
`calendar-acceptance.json`, `day-cleanup-receipt.json`.
Полные build logs: `flat-contexts/flat-build/`; исходные compose bytes и точная
команда восстановления до BYOK сохранены в `day-activation/`.

Web/walk: по 78 файлов (55 BYOK + 23 mini-context), 42 импорта, uid/gid и HTTP
запуск. Календарный bot: 58 файлов, dispatcher без polling, чистая логика слота
и напоминания. Production: все четыре image IDs/BUILD_SHA совпадают, four healthy,
RU/EN login200 внутри сервиса и через публичный вход. У существующего TEST
snapshot отсутствует, active_hq=false: распознавание отказало до API.
Проверены установленные правила ролей и маска ключа; новые ключи и учётки не создавались.
Новый платный probe не выполнялся: дополнительной причины для него не было.

## Календарь и синтетическое демо

В 11:35 CET установленный `sync.run_pass` под `CALENDAR_LOADER_LOCK_KEY`
адресно обновил существующий inspection `5ec48834-1841-47d8-97f3-57bbfa1cf39c`
с `refresh_slot=True`. Google подтвердил тот же event ID
`d9cb98453034d6bc4f7785e0a7fb3e7af2902a3756816be6e407bea5ee07782aa`:
24.12.2026 08:00–09:00 Europe/Belgrade. Повторный расчёт занятого времени
подтвердил выбор свободного часа и предпочтение 09:00 при его доступности.
Popup — 23.12 в 09:00. Повтор без refresh: created0/updated0/failed0;
поиск вернул одно событие, attendees отсутствуют. Ручного Google PATCH не было.

Демо: под существующим reset lock выбран ровно один finalized HQ/Hillcrest-1
по двум утверждённым синтетическим текстам; после штатного reset его текущий ID
`f848befc-b377-44d1-9fea-60a30f1f2865`. Добавлен только RU translation memo.
Оба PDF через обычный partner demo login: HTTP200/application-pdf, тексты RU/EN
извлечены и проверены; обе оценки A99%. Размеры 301828/299489 байт.
В существующем seed изменены только command и два readonly mounts;
штатное расписание на 17-й минуте сохранено. Callback сохранения memo проверен
на текущем синтетическом отчёте; полный очередной reset в этом окне не запускался.
PDF evidence: локальный внутренний каталог `decimus-night-activation-1221/demo-acceptance/`.

## Эксплуатационные ограничения

Первый пилот — OpenAI. Anthropic реализован, но live-ready не подтверждён без
разрешённого реального API key; голос Anthropic-only недоступен, есть текстовый обход.
Слот календаря проверяется при записи, но не резервируется от последующих чужих изменений.
Старые неизменённые all-day события автоматически массово не конвертируются.

После первого BYOK старые images не являются безопасным rollback: сохранить
vault/данные и делать forward fix либо согласованно отключать платные вызовы.
Старые ночные activation scripts — архив подготовки, повторно их не запускать.
Для следующего изменения брать установленный 19-file ordered stack из manifest,
а не исходный production compose и не исторические RC web/walk.

Собственных проверочных containers/private env нет, оба штатных lock освобождены,
jobs не приостанавливались, production images сохранены. Дамп поверх живой БД,
удаление vault, broad reseed, глобальные schedule/daemon/cache изменения не выполнялись.
