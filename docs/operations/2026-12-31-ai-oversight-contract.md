# Изолированный модуль AI oversight для Decimus160

Модуль подключён к приложению через `walk_oversight_host.py` (интеграция160). Он хранит результат проверки текста,
предложения и человеческие решения, но не меняет findings, оценку или официальный
отчёт самостоятельно. Адаптеры интегратора и жизненный цикл описаны также в `../46-offline-capture.md`.
Новый HTTP endpoint без адаптеров отвечает `503 {error: unavailable}`.

## API и состояния

- `src/domain/oversight.py`: immutable `Actor`, `Source`, `Snapshot`,
  `FindingEffect`, `DictionaryEffect`; чистые `current`, `parse_output`, `decision`.
- `src/db/oversight.py`: `PostgresStore(dsn).edit(tenant, run_id)` — атомарный
  JSON aggregate под row lock; схема — `src/db/migrations/0164_walk_oversight.sql`.
- `src/web/walk_oversight.py`: `Ports`, `Oversight`, `existing_inference`,
  `install(app, conf, ui_lang, identify, respond, *, ports=None)`.
  `respond` оставлен для совместимости подключения; ответы этого endpoint — JSON.
- `OversightPanel`: обязательные `runId`, `recordId`, `checklistVersion`,
  `onChanged`, `transport`, `copy`, `itemLabel`, `canReview`, `canAdmin`.
  Флаги скрывают кнопки; права всегда проверяются сервером.

`Source` включает tenant, run_id, record_id, revision, checklist_version,
identity. Identity — стабильная серверная идентичность содержимого/материалов,
а не имя файла или поле, которому доверились из запроса. Все шесть полей входят
в ключ результата. Старые результаты сохраняются для аудита, но чтение возвращает
только результат для текущего server snapshot. Нужны правила retention при
штатном архивировании запуска; модуль не удаляет core/официальные материалы.

Coverage: `no_support` — источник не поддерживается; `partial` — текст проверен
частично; `pending` — долговечное задание поставлено; `checked` — проверен текст,
а не подтверждён физический осмотр; `unavailable` — нет проверки/деградация.
Ручное покрытие чек-листа и завершение не зависят от этих состояний.
Просроченный pending при чтении становится unavailable/deadline.
Model schema принимает максимум 12 предложений, только разрешённые catalogue
codes и ограниченный текст. Неизвестные поля/коды отклоняются целиком.

Suggestions: pending → rejected или accepted_pending → applied.
Принятие само по себе ничего не применяет. Неподключённый/неуспешный apply port
даёт 503; accepted_pending сохраняется. После finalized принятие и применение
запрещены, отклонение допустимо. Ревизия официального отчёта — отдельный
существующий человеческий flow, не функция этого модуля.

Dictionary proposals сохраняют candidate, code, category (synonym/mapping),
source provenance, base_version, status, cas, reviewer и audit. Нормативные правила
и ставки штрафов через этот API не принимаются. Только admin может принять,
отклонить или явно опубликовать. accepted_pending не означает опубликовано.
Публикация обязана вернуть новую версию и не меняет pinned checklist выезда.

## Обязательные порты и подключение

1. Зарегистрировать endpoint в существующих auth/routes, установить `install` со
   штатным identify. Identify должен использовать существующую подпись/CSRF
   защиту и возвращать actor handle (нынешний Walk Identify — integer chat id).
   Нельзя открывать endpoint без этого контроля.
2. `guard(who, run, record)` при каждом чтении, job и действии проверяет реального
   actor, tenant, роль и доступ к этому run/record. Он читает текущую ревизию и
   pinned версию из core storage. Контекст удерживает **тот же coordinated run
   lock**, что сохранение, смена ревизии и finalize: проверка текущести и запись
   oversight должны быть защищены от concurrent core mutation. Host сначала кратко
   проверяет scope, отпускает core lock, получает bounded PG connection/row lock,
   затем под core guard заново проверяет snapshot. Ожидание БД и inference не
   удерживают core lock; порядок locks при apply сохраняется. Не использовать
   только отдельный oversight mutex. Не доверять body.source/body.tenant/body.role.
   Snapshot.catalogue содержит только разрешённые обычные пункты, а
   catalogue_context — их тексты/критерии закреплённой версии из доверенного
   хранилища. Без контекста existing_inference отказывает: голых кодов недостаточно
   для содержательного review. User observation сериализуется отдельно как данные.
3. `policy(actor, snapshot)` разрешает внешнюю отправку по существующей tenant
   policy; без порта или разрешения нет inference. `snapshot.supported=False`
   используется для источников без AI поддержки.
4. Только после успешного durable core save поставить вызов `service.after_save` с
   actor handle/run/record в bounded host queue: даже ожидание optional metadata БД
   не должно задерживать HTTP save. Функция фиксирует pending до inference submit и
   ловит свои отказы; её boolean не отменяет core save или завершение. Очередь должна
   быть действительно асинхронной. Не вызывать только при завершении/перечитывании.
5. `submit(job)` — существующий ограниченный executor/effect adapter: bounded
   queue/concurrency, отказ false при перегрузке, не новый cron или поток на
   каждую запись. Нужно сохранять только доверенный handle и заново авторизовать
   job; не переносить Flask request context. Recover — резерв после обрыва.
   Модуль допускает до двух submit на source, просрочка pending — 35 секунд;
   одно выполнение имеет deadline публикации 25 секунд. Поздний ответ не
   публикуется. Host executor обязан обеспечить бюджет выполнения/отмену;
   Python callback сам принудительно поток не завершает.
6. `infer(actor, snapshot, monotonic_deadline)` подключается к
   `existing_inference`: штатные `usage_scope`, `load_recognize_settings`,
   `ask_model`, без своих ключей, vault и multikey. Клиент получает оставшийся
   timeout. Его внутренние provider retries остаются штатными; executor должен
   учитывать их в общем бюджете. Реальные provider calls в проверках отсутствуют.
7. `apply_finding(FindingEffect) -> bool`: штатный findings flow с проверкой
   revision/finalized, человеческой ролью, audit и idempotency по operation_id.
   True означает durable применённую правку. Порт вызывается под run guard и
   oversight transaction: он должен использовать согласованный порядок locks,
   не пытаться повторно взять non-reentrant run lock и возвращать сохранённую
   квитанцию при повторе после потери ответа/rollback oversight.
8. `dictionary_version(actor) -> str` читает текущую base version;
   `apply_dictionary(DictionaryEffect) -> new_version | None` публикует через
   штатные admin/version механизмы. **Внутри этого порта** обязательны atomic CAS
   base_version и idempotent receipt: сначала вернуть результат уже применённого
   operation_id, иначе сравнить base version и создать новую версию. Конфликт —
   `Refused('version_conflict')`. Проверка base перед решением есть и в модуле;
   публикация полагается на атомарный CAS порта, иначе появляется TOCTOU.
9. Встроить Panel возле сохранённой записи. Same-origin transport использует
   штатную подпись, кидает ошибку для non-2xx, передаёт AbortSignal и не содержит
   provider secrets. onChanged перечитывает core после действия. UI poll ограничен
   десятью запросами с интервалом 3 секунды; явная кнопка обновления остаётся.

## HTTP wire

Все операции — `POST /tg/walk/oversight`, JSON до 16384 bytes,
`Cache-Control: no-store`. Обязательны `run_id`, `record_id`.
`action=read` (default) возвращает `{source,state,proposals}`;
`action=recover` повторно запускает ограниченное восстановление.
`action=review` требует operation_id (8–100 символов), текущий полный `source`:

| kind | Дополнительные поля |
|---|---|
| suggestion | index, cas, accept: boolean |
| finding_apply | index, cas |
| proposal | candidate, code, category: synonym/mapping |
| proposal_decision | id, cas, accept: boolean |
| proposal_apply | id, cas |

Сохраняется fingerprint actor + record + полного body; повтор возвращает прежний
ответ, другое содержимое с тем же operation_id даёт idempotency_conflict.
При неопределённом результате transport повторяет **тот же body/id**.
Ошибки — безопасные codes: forbidden (403), bad_request (400), stale_source,
decision_conflict, idempotency_conflict, report_finalized, version_conflict (409),
unavailable (503). Coverage error дополнительно различает no_key, quota,
malformed_output, deadline, overloaded, policy_unavailable.
Сырые provider/SQL/исключения не возвращаются и модуль их не журналирует.

## DB/RLS и миграция интегратора

Интеграционная миграция — `0164_walk_oversight.sql`; 0163 не изменяется.
Канонический SQL — `src/db/migrations/0164_walk_oversight.sql`:
`oversight_runs(tenant_code text NOT NULL, run_id text NOT NULL, payload jsonb
NOT NULL, PRIMARY KEY(tenant_code,run_id))`. Default payload содержит objects
sources/operations/proposals. Exact-tenant FORCE RLS проверяет
`current_setting('decimus.space',true)` для USING и WITH CHECK. Без контекста
строк не видно; HQ не получает межтенантную запись. Runtime роль — NOSUPERUSER
NOBYPASSRLS, SELECT/INSERT/UPDATE на таблицу; DELETE только по принятому процессу
retention. DDL/grants выполняет migrator, приложение не создаёт таблицы/роли.
Адаптер использует существующие db.pool.connection и acting_space.
DB failure переводится HTTP в unavailable и не должен блокировать core.
Backup/restore — штатный PostgreSQL backup вместе с таблицей и RLS; overlay
таблицы без соответствующих core revisions не считать актуальными результатами.

## Тексты

`features/oversight/copy.ts` содержит полный минимальный payload EN/RU для
переноса в общие словари интегратором. Ключи под namespace `oversight`:
title, refresh, accept, reject, apply, candidate, code, propose, error, stale;
coverage.{no_support,partial,pending,checked,unavailable};
status.{pending,accepted_pending,rejected,applied,published}.
Copy — typed adapter, выбор языка остаётся в существующем registry;
feature не заводит свой реестр и locale branches. itemLabel берётся по pinned
методике, внутренний code отображается только в поле словарного кандидата.

## Проверка и ограничения

Адресные команды: `python -m unittest discover -s tests -p test_oversight.py -q`
с OVERSIGHT_TEST_DSN собственной synthetic PostgreSQL; без DSN реальные DB
тесты явно пропускаются. Тесты используют resolver/inference effects synthetic.
`npx vitest run src/features/oversight/contracts.test.ts`, ESLint feature и
`npm run typecheck` из apps/auditor; Ruff только новых Python файлов.
Тесты охватывают stale revision, malformed output, no-key/quota, access/tenant,
CAS/idempotency, admin/version conflict, запрет изменения finalized report.
PostgreSQL повторяет те же сценарии через реальный row lock и проверяет RLS
под отдельной NOSUPERUSER NOBYPASSRLS ролью; parallel review допускает один CAS.
Red probe с отключённым parser обнаруживает malformed-output regression.

Для UI есть opt-in `tests/test_oversight_browser.py` и synthetic fixture
`tests/oversight_remote_fixture.py` + feature/__fixtures__. Они не подключены
в приложение. Проверка реального HTTP adapter/PG + собранного Panel выполнялась
на MUSPELHEIM, CFT headless 1280×900 и 390×844; это viewport, не реальный iPhone.
Форма manual completion — synthetic индикатор независимости UI, не повтор
сквозного finalize интегратора. Вызовы настоящих моделей, реальные пользователи,
прод, отправки и общие capture/session проверки не затрагивались.

Task-owned ресурсы: decimus-oversight-1231-pg (18463),
decimus-oversight-1231-ui (18464 → 8268), network decimus-oversight-1231-net,
папка C:\projects\decimus-oversight-1231. Они одноразовые, после проверки удаляются;
нет постоянного deploy или новых jobs. Скриншоты/внутренняя evidence остаются
в workbench/private/decimus/oversight-1231, не в пользовательской выгрузке.

Troubleshooting: 503 без ports — закончить подключение; pending/deadline —
проверить bounded submit и вызвать recover после восстановления; no_key/quota —
штатные подключения/лимит текущего tenant, работа вручную; stale_source —
перечитать текущее наблюдение, не переносить ответ на новый текст; version_conflict —
создать/пересмотреть кандидата с актуальной base version; accepted_pending —
подключить/восстановить apply port и повторить тот же запрос, не объявлять успех.
Откат — снять подключение Panel/endpoint/after_save; core данные не затрагиваются.
