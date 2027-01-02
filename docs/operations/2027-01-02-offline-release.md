# Установка подготовленного offline-обхода

02.01.2027, 10:13:42 UTC: production VPS Contabo, проект `decimus`, четыре
consumer healthy. PR1897 merged через разрешённое owner/admin exception;
source head `d18348c905c43743d67845fc1453801c901a6ff6`, merge/BUILD_SHA
`e51cc91329124c6df3defab32b2b3eee14fa6e8d`.

## Разрешение и состав

Разовый выпуск согласован днём при известных audit FAILURE и отсутствии
code-owner approval. Результаты не переписывались, approval не имитировался,
branch protection/CODEOWNERS/ACL не менялись. Checks exact source head — SUCCESS
(run53279438891), audit — FAILURE, main-gate того PR — SKIPPED. Это исключение
для данного выпуска, не изменение постоянных ворот.

Установлены 22 исходных файла пакета и собранная React-оболочка поверх текущих
образов. Все 12 пересечений с ранее установленными файлами согласованы
трёхсторонним слиянием; импорт consumer проверен под uid/gid 10001. Остальные
слои исходных образов сохранены и проверены по RootFS lineage. Общая пересборка
из main не выполнялась: она включила бы посторонние отличия runtime.
Методология не менялась; source и methodology-leak gates прошли.

| Consumer | Установленный image ID (начало) |
|---|---|
| bot | `7173f33e1b14` |
| mcp | `889300dd4661` |
| walk | `c4d68e9bee2f` |
| web | `42c0fa881632` |

Точные IDs, ordered compose sets и хеши payload — в manifest установки.
Проверены BUILD_SHA всех четырёх consumer, 41 файл payload каждого и health.
Зависимости и runtime-конфигурация сохранены, кроме метки BUILD_SHA.
Применена только additive-миграция 0164 с каноническим frozen fingerprint;
посторонняя ожидающая 0162 этим выпуском не накатывалась. DB/storage не
пересоздавались. Входы `/login`, `/tg/walk`, React shell — HTTP 200; публичный
JS bundle совпал с manifest по SHA256.

## Сохранность и приёмка

Перед переключением: действующие контейнеры/compose/environment согласованы,
свежих изменений обхода и walk steps за 15 минут нет. Старые черновики сохранены.
Резерв: проверенный pg_dump 13,03 МБ, state 565,43 МБ, media 798,77 МБ, methodology,
теги прежних образов и rollback configuration. Архивы находятся на сервере в
защищённом каталоге; секретные значения в отчёт не выводились.

Количество строк до/после совпало:414 inspections, 3318 findings, 4607 photos,
272 reports. Дамп поверх живой базы не восстанавливался. Пользовательские
проверки, медиа, ключи и настройки не изменялись ради тестирования.

Новая адресная приёмка: код и bundle фактического walk-кандидата перенесены на
изолированный MUSPELHEIM-контекст с прежним тестовым dependency image, настоящей
synthetic PG, synthetic identity/transport и `no_key`. Фото + typed comment →
durable Blob/outbox → server accepted → local close → native finalize/PDF:
одна запись, одно фото, один настоящий PDF 20 330 байт; модель недоступна.
Пройдён обычный экран завершённой проверки, PDF скачан и проверен по `%PDF`.
Сохранены CFT 390/1440 screenshots. Offline/reopen/lost-ack/quota/no-duplicate
результаты прежнего этапа переиспользованы без повторного полного прогона.

На production проверены установленные артефакты и публичные входы без создания
тестовой учётки/проверки. Сквозной write/finalize выполнялся только на стенде;
сообщения людям и реальные provider calls не выполнялись. iOS/Telegram и live
AI остаются UNKNOWN. Bot recovery c2641358, no-AI PR1890 и multikey PR1891
этим выпуском не поглощены и не объявляются установленными.

## Откат и эксплуатация

Capsule: `/home/garva/.local/state/decimus/offline-task160-20270102/` на Contabo.
Основные файлы: `activation.json`, `baseline.json`, `context/payload-manifest.json`,
`rollback.json`, `rollback.py`, `database.dump`, `state.tar`, `media.tar`,
`methodology.tar`, build/preflight/migration logs. Image IDs и исходные ordered
compose sets проверены командой `python3 <capsule>/rollback.py --check`.

Откат: `python3 <capsule>/rollback.py --apply` под тем же оператором. Он берёт
prod-update lock, проверяет отсутствие следующего выпуска/изменения compose,
возвращает только четыре прежних image и BUILD_SHA, без изменения DB/storage
и пользовательских материалов. Additive 0164 остаётся; удалять её при откате
не требуется. Восстановление дампа — отдельная аварийная процедура, не часть
возврата образов. IDB/очереди не удалять: старый bundle не умеет новую очередь;
для продолжения pending нужен совместимый выпуск.

Сбой core: смотреть health/log нужного consumer и `activation.json`; при
совпавшем manifest вернуть прежние образы. Сбой optional AI: штатный manual
path сохраняется; смотреть oversight metadata/resolver без смены ключей или
методологии. Исходные механизмы backup, deployment и source gates остаются
каноническими; capsule не заменяет их и не включает расписаний.

Временные synthetic app/DB/network/folder/tunnel удаляются после приёмки;
резерв и установленные/rollback images сохраняются. Во внутреннем workbench
`private/decimus/offline-1231/install-2027-01-02` сохранены очищенные JSON
receipts, screenshots и synthetic PDF.
