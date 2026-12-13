# Стенд дополнительных чек-листов

Полный веб и miniapp DECIMUS с отдельными базой, состоянием и шаблонами. Содержимое
исходного workbook загружается только в этот закрытый стенд. Продакшен не меняется.

- MUSPELHEIM: `C:\projects\decimus-additional-1210`.
- Compose: `deploy/additional-checklists/compose.yaml`, проект `decimus-additional-1210`.
- Веб: петля Windows `8336`; база: петля `15436`.
- Вход владельца: `https://muspelheim.tail48dfee.ts.net:9473/demo`, только tailnet.
- «Админ УК» открывает конструктор и результаты; «Партнёр» демонстрирует изоляцию.
- Приложение: `/tg/walk?screen=additional`, без настоящего Telegram и отправок.

`stand.env`, `source.xlsx`, `mapping.json` приватны, в Git не входят. Окружение
генерируется отдельно: свои пароли владельца БД, роли приложения и роли истории;
`DATABASE_*` направлены на `db:5432/additional`, `POSTGRES_USER=additional_owner`,
`POSTGRES_DB=additional`. Веб: `WEB_DEMO=1`, `WEB_HOST=127.0.0.1`, `WEB_PORT=8267`,
`WEB_TENANT=HQ`, случайный `WEB_SECRET_KEY`. Состояние `/app/state`, методики
`/app/methodology`, синтетический основной каталог `/app/demo/data`. Preview-чаты
`999000000701` и `999000000702`; токен Telegram не задаётся. Ключей модели нет.

`WEB_DEMO_PERSISTENT=1` меняет плашку на «Тестовый стенд. Результаты сохраняются»;
этот флаг используется только при отсутствии задачи сброса.

Команды в `cmd` из каталога стенда:

```bat
docker compose -f deploy/additional-checklists/compose.yaml build web
docker compose -f deploy/additional-checklists/compose.yaml up -d --wait db
docker compose -f deploy/additional-checklists/compose.yaml --profile tools run --rm migrate
docker compose -f deploy/additional-checklists/compose.yaml --profile tools run --rm migrate python tools/seed_additional_preview.py
docker compose -f deploy/additional-checklists/compose.yaml --profile tools run --rm migrate python tools/import_additional_workbook.py source.xlsx mapping.json --apply --publish
docker compose -f deploy/additional-checklists/compose.yaml up -d web walk web-link
tailscale serve --bg --https=9473 http://127.0.0.1:8336
```

Импорт запускается из контейнера с приватными файлами, временно смонтированными
в `/private`; вместо относительных путей передаются `/private/source.xlsx` и
`/private/mapping.json`. В продуктовый образ содержимое исходника не копируется.
Посев выполняется один раз в пустой базе и отказывает вне выделенного окружения.

Для обновления исходники стенда синхронизируются с веткой задачи, оба приложения
перезапускаются; тома и исходник сохраняются. Перед миграциями — дамп только этой
базы. Метка `backup.pgdump=true` включает базу в штатный серверный бэкап.
Остановка: `docker compose ... down` (без `-v`) и отключение только serve-порта
9473. Другие контейнеры и маршруты MUSPELHEIM не относятся к этому стенду.

Основной контракт и диагностика: [документация функции](../../docs/operations/2026-12-10-additional-checklists.md).

Повторяемый проход и пересъёмка только этого сценария с Mac (Chrome for Testing,
сервисы продолжают работать на MUSPELHEIM):

```sh
python tools/check_additional_preview_browser.py --base https://muspelheim.tail48dfee.ts.net:9473 --chrome <путь-к-Chrome-for-Testing>
```

Для изменения только реестра и выдвижной панели добавляется `--registry-only`:
фильтры, пустой/неверный период, фото и завершение в панели, Esc, назад/вперёд,
перезагрузка и мобильное меню. Прежние сценарии конструктора повторно не запускаются.

Флаг `--entry-only` проверяет английские реестр и панель на 1440/390 px, затем
переход «Главная → Другие чек-листы» в miniapp. Для этого сценария нужен
синтетический шаблон из `tools.open_demo_additional.seed()`: он создаёт английский
пример и один завершённый результат, повторный запуск не дублирует данные.
Штатный посев открытого демо вызывает этот модуль автоматически. Приватный
workbook и его изображения в открытое демо не переносятся.

При переходе старого стенда с `0148_additional_checklists.sql` на `0149` порядок
сохранения дампа и проверки записи миграции описан в документации функции.

Создаются помеченные QA-шаблон и результаты; шаблон снимается с запуска.
Исходный импортированный чек-лист не редактируется. Сброс по таймеру на этом
стенде не установлен, данные сохраняются между заходами владельца.
