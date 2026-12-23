# Пространства и доступы: собранный кандидат

Для согласованного совместного выпуска используется следующий
[combined-кандидат](2026-12-23-combined-spaces-quality.md): его web включает
также страницу показателей. Этот документ сохраняет evidence базового 104;
его отдельный web `e261f805` не является конечным совместным runtime.

Статус: четыре immutable images собраны и проверены на собственном синтетическом
runtime; production/demo не переключались, реальные пространства не объединялись.
Source и `BUILD_SHA`: `80eeffed8709b8ac113abb715e6803896c416c54`.
Позднейшие документационные коммиты не меняют этот source образов.

## Образы

| Consumer | Immutable ID |
|---|---|
| web / migrate | `sha256:e261f80569c2d30c6d46f5af51f2a269e6a58dcf04b215ae5ef275858b185e27` |
| walk | `sha256:1cc4d6a63d9dea2f9a417c54f2e03e6af6fcf67090df12645efc671591b70c3d` |
| bot | `sha256:2d76dd3979d61b302490383e27fe274fd1e860af4f71dc9ac98761ba2d24af5f` |
| MCP | `sha256:bbec9cd65cb71441a98610ed9fc6a2f8273717a3c598028f8af863f5a48b5182` |

Parents совпали с последним установленным составом до сборки и после runtime-gate:
web `62560cfa`, walk `ab666790`, bot `0b169de3`, MCP `05eef986`.
От них сохранены слои BYOK OpenAI/Anthropic/DeepSeek, календаря, monitoring и
скрытой ОСБ. Кандидат содержит собственные source overlays, не пересборку main.
Точное наследование слоёв и полный parent ID записаны в receipts.

## Сборка и проверка

Contabo, отдельный workbench задачи, без изменения daemon/builder/schedules.
Перед сборкой: доступно 3,88 ГБ памяти, 65,9 ГБ диска, load 3,69/6 CPU,
других сборок нет, IO full avg10 0,02%. Четыре COPY-only contexts собраны
последовательно с `DOCKER_BUILDKIT=0`, без pull/install/network,
CPU1/RAM500000000, timeout 600 секунд на образ. Нагрузка не повышалась.
Продолжительность: web 108,20 с, walk 31,73 с, bot 408,14 с, MCP 55,27 с;
всего около 10 минут. Каждый образ собран с первой попытки; stdout/stderr
открыты до начала команды и сохранены целиком.

На конечных images проверены:

- все 104 собственных source hashes, parent layer inheritance, UID/GID 10001,
  `BUILD_SHA`, импорты соответствующих consumers и каталог трёх провайдеров;
- новые миграции `0160_space_merge.sql`, затем `0161_merged_usage_reads.sql`
  из web image на собственной свежей PostgreSQL 16;
- HTTP/render без подмены БД/сессий: создание страны и management/preview — 200,
  подтверждение объединения — 303, старый адрес — 302, отказ HQ admin — 403;
- сохранение UUID, авторства, оценки, версии, связанного фото, отключённого
  участника, истории расхода и прежнего плательщика; закрытие источника и входов;
- resolver каждого из четырёх images на этой БД: выбранный синтетический ключ
  Anthropic принадлежит пространству, закрытый источник отказывается до API,
  скрытого HQ fallback нет.

Provider calls, polling, внешние рассылки и реальные ключи не использовались.
Браузер и визуальная desktop/mobile-приёмка не выполнялись. Прежние source-тесты
не прогонялись заново широкими наборами. В двух подготовительных попытках
исправлены только настройки fixture: `PYTHONPATH=/app` для запуска скрипта
из `/gate` и служебный scope для синтетического seed. Продуктовый код и images
для этого не менялись; пройденные image-проверки переиспользованы по immutable ID.

## Изоляция, receipts и очистка

Владелец fixture — задача `task_c4a478ae61ab`. Префикс ресурсов
`decimus-spaces104-runtime`; внутренняя сеть `10.203.194.0/28`, без host ports.
Максимум одновременно: один app 500 МБ/0,5 CPU и PG 180 МБ/0,5 CPU.
Своими label/lease отмечены containers, PG volume и network. Нет mounts
production/state/env или Docker socket, private env содержит только fixture.

Канонический remote каталог:
`/home/garva/.local/state/decimus/spaces104-task-fe287c02fdd8/candidate-build/`.
В нём `build-receipt.json`, полные `*.stdout.log`/`*.stderr.log`,
`runtime-attempt2/runtime-receipt.json` (image-проверки),
`runtime-attempt3/runtime-receipt.json` (HTTP/resolver и финальная очистка),
`fixture-lease.json` и leases соответствующих попыток. Локальные копии ключевых
receipts — во внутреннем workbench задачи.

Все собственные runtime containers, volume, network и private env после каждой
попытки удалены; их отсутствие подтверждено. Готовые candidate images, source
contexts, scripts и receipts сохранены. Чужие ресурсы не удалялись.

## Порядок будущего выпуска

В том же каталоге находятся `release-plan.json` и `candidate-images.json`.
План фиксирует **полный ordered stack из 25 файлов**, индивидуальные текущие
stacks сервисов (25/24/23/23), все pinned parent IDs и raw SHA-256 двух миграций.
Порядок каждого прежнего stack проверен относительно полного; значения `.env`
для подготовки плана не читались. Override добавляется последним, не заменяет
имеющиеся overlays; все четыре consumers и `migrate` получают immutable ID,
`pull_policy=never` и указанный выше `BUILD_SHA`.

До выполнения необходимы отдельное разрешение владельца и допустимое окно:
повторная сверка parents/stack, штатный release lock и scoped backup с vault,
методиками и объектами. Затем остановка только четырёх consumers, миграции
из candidate web image до запуска нового resolver, добавление последнего
override и штатная минимальная приёмка. Ни один шаг активации здесь не выполнен.

До первого объединения возможен согласованный возврат на точные прежние images
без восстановления дампа поверх живой БД. **После первого объединения старый
runtime небезопасен:** только исправление вперёд либо отдельно согласованное
восстановление в изолированной среде. Автоматического разъединения нет.

Граница переноса прежняя: собственная методика источника, незавершённые проверки
и неподдержанные связанные данные блокируют preview. Это не универсальный
перенос любых tenant; полный контракт — [управление пространствами](../45-space-management.md).
