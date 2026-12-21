# Архив подготовки DeepSeek до14:28 CET

Этот gate позднее завершён; пакет **активирован в14:36:47 CET**.
Актуальный состав и результат — [запись активации](2026-12-21-deepseek-activation.md).
Ниже сохранено состояние подготовки до этого продолжения.

На 21.12.2026 основной production остаётся на
`439c1632dd3b7d86a6e054cfa65d177dd5e7d383` + календарном `a7e7a0b8`;
все четыре consumer healthy. Полные действующие IDs и 19 overlays —
[предыдущая активация](2026-12-21-partner-activation.md) и новый
`cleanup-final.json`. Миграция 0157 к production **не применена**.

## Подготовленный пакет

Основной source кандидата: `d5f036c1f9c30fc3783b31304939e8cf77c92bd3`;
код функции — commit `5d59ff30`, последующие документационные исправления
не меняют его runtime payload. Новых package dependencies нет.

| Consumer | Неактивированный final image ID |
|---|---|
| web/migrate | `sha256:e26485aa9f493cfc26e8e677feb996c3bfde12a4e14078ff1870427018f6e053` |
| walk | `sha256:f68a0a6842e24f4fab3053ae65849fe34fa75efb39428fdf6ca9af21ea316248` |
| bot | `sha256:14e5301acc109711abdebdb9e49ccb050c1a0b5bbb823d61244cf5d307cd97c5` |
| mcp | `sha256:9c4e22adf7546490ca94e40b18a2ed31ff35c34be6297e1382faec19e3d1e329` |

Все четыре FROM+COPY сборки прошли последовательно, CPU1/RAM500 МБ,
no-network/no-pull/no-install, каждая в пределах 600 секунд. Parents — точные
действующие BYOK/mini-context/calendar images. Для каждого подтверждены ancestry,
14 source hashes, uid10001, импорты, каталог DeepSeek и synthetic HTTP JSON;
bot dispatcher собран без polling. Существующие mini-context и timed calendar
наследуются от действующих parents, не из старого checkout.

Локально:93 адресных provider/tenant/roles/CRUD/mask/no-fallback/JSON/unsupported
media/OpenAI/Anthropic tests,153 проверки карты/длины документации,2 проверки
исправленного demo callback. Эти проверки не являются live inference.

## Попытка поставки и оставшийся gate

По явному разрешению владельца main consumers остановлены 14:08:17 CET;
получен свежий target dump10 956 431 байт, проверенный через pg_restore--list,
с vault внутри. Изолированный DB/runtime fixture остановился на 4-секундном
Docker pg_isready timeout. Before-open rollback автоматически вернул исходный
совместимый stack в 14:14:25 CET: пауза 367,95 секунды, DeepSeek не открывался,
миграция 0157 не запускалась. Затем подтверждены прежние four healthy IDs.

Повтор fixture вне production maintenance дошёл до запуска web (healthy),
но не получил HTTP receipt из-за 5-секундного Docker exec timeout; первоначальный
cleanup12 секунд также оказался недостаточным. Остатки удалены отдельной
ограниченной операцией с проверкой собственных labels. Успешного **полного**
storage/runtime receipt пока нет; ready_for_activation остаётся false.

Во время штатного demo reset наблюдались load15,23 на 6CPU и fullIO9,35%;
после его завершения/очистки своих fixtures последний check14:23:56 CET:
load9,08/6CPU, fullIO2,03% (avg60=3,55%). Новый fixture/freeze/build при этом
не запускался. Общие службы/daemon/cache/schedules не менялись.

Оставшаяся работа после нормализации ресурса: завершить только storage/runtime
fixture с исправленными 25-секундным HTTP exec и 60-секундным cleanup budget;
не повторять уже успешные builds/content/synthetic tests. Затем повторить
baseline, свежий target backup, применить 0157 и активировать готовые pinned IDs
последним overlay после существующих 19 файлов с обязательным BUILD_SHA override.
До открытия нового provider возможен возврат к текущим parents; после сохранения
DeepSeek credentials — forward fix с сохранением vault, без HQ/provider fallback.

## Восстановленное демо

При приёмке обнаружены отсутствующие web/walk и 0inspections/10web_users в
отдельной demo DB. В журнале reset был отказ `decimus.space is not set`:
подготовленный ранее wrapper вызывал seed без service scope штатного __main__.
С разрешения владельца/координатора исправлен callback; он ставит тот же
`acting_space(SYSTEM_SPACE)`, а существующие учётки не создаёт повторно.
RLS/роли базы не менялись. Canonical source — `deploy/demo/seed_with_memo.py`,
`approved_memo.py`, mounts в `compose.demo.yaml`; commit `0bcdaa62`.

Под существующим demo reset lock сохранён отдельный pg_dump764898 байт с
успешным pg_restore--list, проверена физическая отдельность DB/storage и
demo guard. Один разрешённый seed без reset/rm/down-v восстановил 28 отчётов;
все поля 10 существовавших web_users сравнились до/после без изменений.
В 14:23:09 CET запущены прежние demo web4231852d/walk0cef25a3; DB/storage не
пересоздавались этой восстановительной операцией. При up создан ранее
отсутствовавший demo methodology volume; прежние тома не удалялись.

Выбранный synthetic report `8f6cadf6-cb57-4ee4-a184-7bbfbc7de6a1`:
RU PDF301831 байт и EN PDF299488 байт, оба 200/application-pdf, тексты memo
извлечены и совпадают с утверждёнными RU/EN; A99% в обоих.
Работает обычный partner demo login. Live LLM вызовов/отправок не было.
Следующий hourly reset читает исправленный wrapper; расписание сохранено.
Полный reset вручную не запускался; один ранее запущенный cron reset завершился
сам до восстановления, его lock не перехватывался.

## Evidence и возобновление

Private remote root: `/home/garva/.local/state/decimus/deepseek-1221/`;
локальная копия: `~/Documents/workbench/internal/decimus-deepseek-1221/`.
Manifest содержит parents,14hashes и полный ordered stack; `images.json` —
подготовленный overlay, **не подтверждение установки**.
Receipts: `contexts/flat-build/receipt.json`, `verify-receipt.json`,
`activation/receipt.json`, `checkpoint-20261221T140925/receipt.json`,
`fixture-readiness-4s-failure.json`, `fixture-retry.log`,
`demo-repair-receipt.json`, `demo-pdf-receipt.json`, `cleanup-final.json`.
Скрипты `fixture.py` и `activate2.py` подготовлены для bounded продолжения;
последний отказывает без успешного verify/runtime receipt, автоматически не запускается.

Собственные runtime containers/volumes/networks/private env отсутствуют,
prod-update/reset locks свободны, candidate и production images сохранены.
Live DeepSeek key не предоставлен; Anthropic live также не подтверждён.
Матрица возможностей/права страны/API первоисточники —
[контракт коннектора](../44-space-model-keys.md).
