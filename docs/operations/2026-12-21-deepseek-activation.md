# Production: DeepSeek в коннекторе пространства

Дополнение активировано **21.12.2026 в 14:36:47 Europe/Belgrade**.
Maintenance: 14:35:12–14:36:47; 95,83 секунды; после запуска все четыре consumers
healthy. Миграция `0157_model_usage_provider.sql` применена к production.
Новых ключей, учёток и платных provider calls при приёмке не было.

## Точный установленный состав

Runtime source/BUILD_SHA: `d5f036c1f9c30fc3783b31304939e8cf77c92bd3`
(код функции `5d59ff30`, документационное дополнение `d5f036c1`).

| Consumer | Image ID |
|---|---|
| web/migrate | `sha256:e26485aa9f493cfc26e8e677feb996c3bfde12a4e14078ff1870427018f6e053` |
| walk | `sha256:f68a0a6842e24f4fab3053ae65849fe34fa75efb39428fdf6ca9af21ea316248` |
| bot | `sha256:14e5301acc109711abdebdb9e49ccb050c1a0b5bbb823d61244cf5d307cd97c5` |
| mcp | `sha256:9c4e22adf7546490ca94e40b18a2ed31ff35c34be6297e1382faec19e3d1e329` |

Сохранён полный прежний ordered stack из 19 файлов, последним добавлен
`/home/garva/.local/state/decimus/deepseek-1221/images.json` с pinned IDs,
pull_policy=never и обязательным BUILD_SHA для всех consumers/migrate.
Parents — точные предыдущие BYOK/mini-context/calendar images; пересборок в
этом продолжении не было. Secret parity подтверждена без вывода значений.
Непосредственно перед остановкой подтверждены прежние healthy IDs/stack и
свободный номер 0157; удерживался штатный `prod-update.lock`.

## Backup и gate

Свежий scoped target backup при остановленных consumers:
`checkpoint-20261221T143613/pg-decimus.dump`,10 957 264 байта (10,96 МБ),
pg_dump-Fc/pg_restore--list успешны, vault включён. PostgreSQL/storage/proxy
и другие продукты не останавливались; daemon/cache/schedules не менялись.

Перед fixture: main/demo healthy, RAM available3,38 ГБ на 6CPU,
CPU some pressure39,87%/full0%; IO full0,51% (avg10).
Gate потреблял максимум один app 500 МБ/0,5CPU и DB 180 МБ/0,5CPU, без портов,
внутренняя сеть, без build/pull/install; main в это время работал.

Storage receipt подтверждает реальные CRUD/provider swaps в vault, stale probe
CAS, отказ no-key/removed-key без HQ, учёт tenant/provider/key_owner и 0157 на
изолированной БД. После него БД/том/сеть fixture удалены.
Недостающий HTTP gate завершён отдельно без повторения storage: конечные
web/walk images ответили 200 на login/walk, MCP неавторизованному POST —401.
GET к MCP root возвращает 405 и не является корректным auth probe.
Content/imports/uid/ancestry/dispatcher/synthetic-provider checks и 93 адресных
tests повторно не запускались; использована уже сохранённая успешная проверка.

## Production-приёмка

На установленных images подтверждены три опции OpenAI/Anthropic/DeepSeek,
render реального template коннектора с выбранным DeepSeek и маской,
правила своего tenant/чужого tenant/сотрудника и отдельные права superadmin HQ.
Существующее пространство TEST без ключа/active_hq отказало до API.
RU/EN login200 получены внутри сервиса и через публичный вход.
Проверка 23mini-context файлов в web и 3 календарных файлов в bot по hashes
подтвердила сохранение уже установленного mini-context-voice/timed calendar.

Администратор управляет одним подключением своего **tenant**, общим для его
стран: проверить, сохранить/заменить и удалить ключ. Перед заменой проверяется
новый ключ; отказ оставляет прежнюю запись. Неактивные credentials не хранятся.
Ранее сохранённые OpenAI/Anthropic keys не менялись; автоматического переключения
provider/HQ нет, исключение финансирования — только явно разрешённый пилот.

| Провайдер | Текст | Анализ фото | Голос в Decimus |
|---|---|---|---|
| OpenAI | да | да | да |
| Anthropic | да, native Messages | да | нет, текстовый обход |
| DeepSeek V4 Pro | да, Chat Completions/JSON object + local validation | нет; фото можно хранить как доказательство | не подключён, текстовый обход |

DeepSeek установлен как поддерживаемый provider; **реальный DeepSeek account и
live inference не проверены**, ключ не предоставлялся. Anthropic live также не
подтверждён. Новых платных OpenAI probes не было. Стоимость DeepSeek в таблице
Decimus остаётся неизвестной/неполной оценкой, не нулём. Актуальные официальные
API/capabilities ссылки и детали прав — [контракт](../44-space-model-keys.md).

## Демо, cleanup и evidence

В этом продолжении demo/callback не менялись и seed/PDF повторно не запускались.
Повторно использованы receipts восстановленного demo14:23 и RU/EN PDF14:24:
оба 200, правильные memo тексты, A99%; финально demo web/walk healthy на прежних
4231852d/0cef25a3. Расписание штатного reset сохранено.

Private remote root: `/home/garva/.local/state/decimus/deepseek-1221/`;
локальная копия: `~/Documents/workbench/internal/decimus-deepseek-1221/`.
Основные receipts: `store-receipt.json`, `runtime-receipt.json`,
`verify-receipt.json`, `activation-2/receipt.json`,
`checkpoint-20261221T143613/receipt.json`, `production-smoke.json`,
`preservation-receipt.json`, `activation-cleanup.json`.
Manifest фиксирует activated_images и полный 20-file activation_overlays;
images.json теперь соответствует фактическому production.

Собственные containers/volumes/networks/private env отсутствуют, deployment и
demo reset locks свободны. Production/candidate images сохранены.
После записи DeepSeek key старый runtime не является безопасным rollback:
сохранить vault и выполнить forward fix, не подставляя HQ/другого провайдера.
Скрипт activate2 уже исполнен: повторно не запускать без нового baseline.
