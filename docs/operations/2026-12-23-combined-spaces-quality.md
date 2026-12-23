# Совместный кандидат пространств и показателей

Статус: подготовлен, собран и проверен на синтетическом runtime; production
не переключён. Выпуск согласован на окно 23:00–06:59 Europe/Belgrade.
Реальное объединение пространств не входит в разрешение выпуска.

## Состав и неизменяемые версии

Combined source: `92cbe8ee6a3b05e86a7809f1acdfc1b862eaa0ef`.
Он содержит исходники управления пространствами `80eeffed` и ровно 17 файлов
согласованной страницы показателей `165f89d1`, включая шапку `cf9238d5`.
Пересечений между 26 файлами пакета пространств и 17 файлами показателей нет;
ручное разрешение конфликтов и изменение утверждённых файлов не понадобились.

| Consumer | Immutable image | BUILD_SHA |
|---|---|---|
| web / migrate | `sha256:a2fbabcf337849f5bacec08d828e4ad35f41fd6636f6784a3b30851368f4082e` | `92cbe8ee6a3b05e86a7809f1acdfc1b862eaa0ef` |
| walk | `sha256:1cc4d6a63d9dea2f9a417c54f2e03e6af6fcf67090df12645efc671591b70c3d` | `80eeffed8709b8ac113abb715e6803896c416c54` |
| bot | `sha256:2d76dd3979d61b302490383e27fe274fd1e860af4f71dc9ac98761ba2d24af5f` | `80eeffed8709b8ac113abb715e6803896c416c54` |
| MCP | `sha256:bbec9cd65cb71441a98610ed9fc6a2f8273717a3c598028f8af863f5a48b5182` | `80eeffed8709b8ac113abb715e6803896c416c54` |

Новый web добавляет COPY-only слой к проверенному `e261f805` (104), чей parent —
production `62560cfa`. Отдельный кандидат `e35e058f` (103) не активируется:
он не содержит 104. Три остальных images повторно не собирались и используют
уже пройденную [runtime-проверку](2026-12-23-spaces-runtime-candidate.md).
Сохранены полные production overlays BYOK трёх провайдеров, календаря,
monitoring, скрытой ОСБ и mini-context; demo не затрагивается.

## Фактические проверки

Contabo: одна сборка web, 64,16 с, CPU 1 / RAM 500 МБ, network none,
pull false, без установки зависимостей. Логи открыты до начала команды.
43 source hashes, UID/GID 10001, BUILD_SHA, импорты и prefix parent layers
подтверждены на конечном image. Все 17 файлов 103/102 совпадают с его manifest.

Собственная временная БД PostgreSQL 16, синтетические учётки/ключи,
настоящая авторизация и реальные app routes/templates:

- создание страны, управление и preview — 200; confirm — 303;
  отказ HQ admin — 403, ссылка закрытого источника — 302;
- сохранены UUID/авторство/оценка/версия/фото, отключение участника и ledger;
  выбран Anthropic пространства, закрытый источник отвергнут до API;
- RU/EN страница показателей — 200, три сводки, одна активная область и график,
  выбранный показатель и сортировка сохранены в URL; чужая страна — 404.
  Только чтения показателей подменены синтетическим адаптером; авторизация,
  шаблоны и маршруты настоящие;
- 0160 и 0161 применены из конечного web на fixture. Четыре resolver совместимы
  с этой схемой: web проверен заново, неизменившиеся peers — по прежним receipts.

Состав production проверен днём: parents и ordered stack совпадают с планом;
157 применённых migration stamps совместимы, последняя — 0159, ожидаются
только `0160_space_merge.sql` и `0161_merged_usage_reads.sql`.
Это чтение метаданных; production schema/data не изменялись.

Браузер, JS в браузере, screenshot и визуальная desktop/mobile-приёмка не
выполнялись. Широкие implementation suites не повторялись. Внешних API,
рассылок и реальных ключей fixture не использовал. Его containers, volume,
network и private env удалены; images и receipts сохранены.

## Готовая операция ночного выпуска

Remote workbench:
`/home/garva/.local/state/decimus/spaces104-task-fe287c02fdd8/combined-release/`.
В нём `release-plan.json` (полные 25 ordered compose paths, их hashes, parents,
BUILD_SHA, source hashes), `combined-images.json`, `rollback-images.json`,
`candidate-migration-stamps.json`, `ready-receipt.json`, build/runtime logs.
Никаких ключей или дампов в архив пакета не включать.

```sh
# Только сверка images, ordered stack, файлов конфигурации и эффектов override.
python3 /home/garva/.local/state/decimus/spaces104-task-fe287c02fdd8/combined-release/activate.py

# Только в согласованное окно; запуск делает единственный ответственный за выпуск.
python3 /home/garva/.local/state/decimus/spaces104-task-fe287c02fdd8/combined-release/activate.py --execute-approved
```

Активация отказывает вне окна и при занятом штатном `.git/prod-update.lock`.
Под lock повторяет сверку parents/ordered stack/хэшей конфигурации/схемы;
drift требует новой адресной упаковки, stale image не применяется.
Общий prod-update.sh не запускается: он собирает main вместо согласованных overlays.

Далее останавливаются только web/walk/bot/MCP; db/storage/demo/proxy остаются.
В приватный каталог активации сохраняются `pg_dump -Fc` (включает vault),
конфигурация `.env` для расшифрования и полный compose stack, state, methodology,
справочник и storage-data с кадрами. Формат дампа проверяется `pg_restore -l`,
архивы — чтением tar, сохраняются размеры/хэши. Это не новая проверка полного
восстановления. Бэкапы содержат секреты, каталог 0700 / файлы 0600, наружу не копируются.
Кадры копируются при остановленных consumers; сам MinIO не останавливается.

Сервис migrate из combined web вызывает штатный `apply_migrations` и применяет
0160 → 0161, не переустанавливая пароли действующих ролей; перед новым resolver
проверяется итоговая схема. Последним добавляется combined override поверх
всех 25 файлов; `up` затрагивает только четыре consumers, без build/pull/deps.
Проверяются health, immutable IDs, BUILD_SHA, установленные 43+26+26+26 хэшей,
routes/templates и RU/EN login через Flask и публичный HTTP.
Защищённые бизнес-экраны/POST на реальных данных не используются для приёмки:
их доказательство — private fixture. Фазы, pause, backup и health пишутся
в приватный durable receipt. Дневной запуск активации не выполнялся.

## Возврат и границы

При ошибке до первого объединения helper проверяет отсутствие `merged_into`
и возвращает точные четыре прежних images поверх того же полного stack.
Добавленные совместимые migrations остаются; дамп поверх live DB не накатывается.
Если объединение уже произошло, автоматический возврат старого runtime запрещён:
только forward fix либо отдельно согласованное восстановление в новой среде.

Первый поддержанный перенос ограничен общей методикой HQ `bizdev` и справочником
пиццерий HQ. Собственная методика источника, незавершённые проверки и
неподдержанные связанные данные блокируют preview. Это не универсальный перенос
tenant. Реальные пространства, люди, ключи и consent при выпуске не создаются
и не объединяются. Полный продуктовый контракт — [пространства](../45-space-management.md)
и [страница качества](../21-quality.md).
