# Calendar monitoring и скрытие ОСБ: установка 23.12.2026

Активировано 23.12.2026 **09:54:17 Europe/Belgrade** (08:54:17 UTC).
Web pause: 09:53:04–09:54:17, **73 секунды** до healthy.
Предшествующий IDLE_UNCONFIRMED не использовался как подтверждение простоя:
этот выпуск отдельно разрешён с короткой паузой независимо от idle.

## Состав

Source/BUILD_SHA `16351035a1aea22a50b1447c295230862c837232`.
Web image `sha256:62560cfa39816ab3710ac7f4a704f73c8aae9a37ceee78bcb5790b4f318715f6`.
Parent/rollback web `sha256:260488b6cc6fdaaa82f247fdd64b6310d38fdd67d5b17cebcac044a273334f58`.
Миграция `0159_calendar_notice_journal.sql` применена штатным migrate до старта
нового web и подтверждена в schema_migrations. Сохранён весь ordered stack из
24 compose-файлов, последним добавлен pinned image/BUILD_SHA override пакета.

Неизменные healthy peers:

| Сервис | Image ID |
|---|---|
| walk | `sha256:ab6667901c7cc5094201e819aa110a82e269bd87a38a371f0326c9781589039a` |
| bot | `sha256:0b169de3383d45744034d2e7e1f057a4f77283abd3d93bdb06907d4e0b002327` |
| MCP | `sha256:05eef98608c9e44790a4fb493eb209f9c9da47da2f3073ae69ca12b480608241` |

У web/walk до выпуска было 24 compose labels, у bot/MCP — 23: последний
checklist-finish overlay к ним не применялся. Их контейнеры не пересоздавались.
BYOK/DeepSeek/mini-context и timed calendar сохраняются через наследование
проверенного web parent и неизменные peer IDs; новых provider calls не было.
Demo web/walk healthy, их образы и данные этим выпуском не менялись.

## Backup и безопасность переключения

До остановки под штатным prod-update.lock получен успешный target backup:
`checkpoint-20261223T095250/pg-decimus.dump`, 11 390 749 байт (11,39 МБ).
pg_dump -Fc и pg_restore --list успешны, encrypted vault включён.
SHA256 `6b6b9fc6cc27af920442f5956de15c11e1e33af8b2601e5c65efd2257ec0fa0f`.
Preflight: доступно около 3,94 ГБ RAM, load 3,81/6 CPU, IO full avg10 0,02%.
Остановлен только web с graceful timeout; DB/storage/proxy/cron/peers не трогались.
Старый stack и точная команда возврата сохранены в activation directory;
возврат использует прежний web image, не восстанавливает дамп поверх живой БД.
Схема/журнал 0159 при таком возврате сохраняются.

## Приёмка и наблюдаемость

На установленном образе: 16 source hashes, наследование parent layers,
BUILD_SHA/full stack и SECRETS_KEY parity без вывода значений подтверждены.
Внутренний и публичный login RU/EN — HTTP 200; публичный вход с Mac также 200.
Синтетический контракт в отдельном процессе установленного web подтвердил:
собственный POST → `/settings?tile=google#calendar`, HQ superadmin journal guard,
отказ developer/чужому tenant, неизвестное состояние не становится отсутствием,
безопасные OAuth outcomes в RU/EN render. Реальных journal/consent writes не было.
Дедупликация и callback outcomes используют ранее прошедшие синтетические SQL/HTTP
receipts; повторные записи на production ради проверки не создавались.
Функция журнала не отдаёт строки без авторизованной сессии.

Monitoring: Администрирование → Журнал → Google Календарь
(`/administration?tab=journal&view=calendar`), только главный администратор HQ.
Этап выдачи/перехода/OAuth отделён от текущего grant; прочтение и popup не доказаны.
ОСБ исключена из общего registry меню desktop/mobile; `/osb`, права и данные сохранены.
Персональные реакции/согласия и события Calendar за людей не создавались.

Remote receipts/manifest/rollback command:
`/home/garva/.local/state/decimus/calendar-tracking-1223/activation-20261223T085248Z/`.
Manifest и checkpoint находятся уровнем выше. Безопасные копии receipts — во
внутреннем workbench `internal/decimus-calendar-tracking-1223`.
После приёмки prod-update.lock свободен; постоянных fixtures/private env не было,
одноразовый migrate удалён штатным --rm. Production images сохранены.
