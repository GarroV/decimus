# Lifecycle подготовленной проверки

Блок защищает локальный контекст проверки при выходе, очистке и обновлении.
Capture drafts/outbox/Blob остаются в существующем хранилище; нового индекса нет.
Это контракт интеграции: SessionProvider и capture consumers подключает интегратор.
Основное описание продукта остаётся в `docs/46-offline-capture.md`; его обновление
и ссылка на этот документ входят в интеграцию, вне ownership данного блока.

## Экспорты и подключение

`apps/auditor/src/session/offline.ts`:

- `Prepared` сохраняет обязательные поля версии 1. Новое optional `lifecycle`:
  `{identity:{actorId,tenantId},contract:{shell,snapshot,catalogue,rules},locked?}`.
  `shell` — версия совместимости shell, не hash сборки. `snapshot` — версия
  контракта данных; `catalogue` и `rules` — идентификаторы закреплённых данных.
  Все четыре поля сравниваются явно, без автоматической миграции методологии.
- `prepared(id,value?,identity?)` сохраняет прежнюю форму записи и чтение старых
  snapshots без metadata. Новый scoped snapshot читается только с совпадающей
  identity; locked snapshot не возвращается. Старые вызовы не получают scoped
  private payload по одной ссылке. Запись — низкоуровневый доверенный adapter.
- `preparedFor(id,identity,contract)` — обязательный вход для нового SessionProvider:
  возвращает payload только при совпадении identity и всех версий. Legacy требует
  отдельной online-проверки ownership; отсутствие metadata не означает чужой tenant
  и не является разрешением доступа. Старое чтение оставлено для совместимости API,
  использовать его как fallback нового guarded entry нельзя.
- `preparedAccess`, `compatiblePrepared`, `sameIdentity`, `lifecycleDecision` —
  чистые guards. `LifecycleReason` различает ready, identity, legacy, locked,
  incompatible, pending, unknown и missing.
- `PendingSummaryPort = (runId:string)=>Promise<"empty"|"pending"|"unknown">` —
  optional read-only seam. Отсутствие adapter, исключение и неверный результат → unknown.
  Порт обязан учитывать незаписанный ввод/фото draft, pending/conflict outbox и
  незавершённые локальные действия. Один `hasUnsentCaptures` недостаточен: он не
  учитывает ввод draft. Нельзя выводить empty только из отсутствия outbox.
- `changePrepared(id,identity,"logout"|"clear",pending?,confirmed?)` проверяет
  pending, затем изменяет только запись prepared в IDB transaction. Перед logout
  с pending/unknown требуется второе явное действие. Logout ставит locked,
  не удаляя snapshot, drafts или Blob. Clear разрешён только при empty, удаляет
  только подготовку. При ошибке transaction ничего не очищается. Во время записи
  заново сверяются identity/runId/contract, чтобы не применять старый pending check
  к заменённому контексту.

`PreparedLifecycle.tsx` экспортирует `PreparedLifecycle`, `PreparedLifecycleProps`
и `PreparedLifecycleKey`. Обязательные props: `runId`, `preparedId`, `identity`,
`contract`, `onChanged`, `onLogout`, `t`; optional `pending`, `update:{contract,apply}`.
`onChanged()` вызывается после успешного действия. Для update требуется empty
и совместимый contract; UI не перезагружает страницу сам и не активирует новый SW.
Разные asset hashes с одинаковым contract допустимы после empty; несовместимый
contract отклоняется даже при empty: текущий run остаётся pinned.

Host должен сохранять/замораживать ввод и останавливать writers на время действия,
включая другие вкладки. Между prepared и capture нет общей IDB transaction;
сам этот компонент не объявляет cross-tab exclusivity. Adapter должен сериализовать
действия с capture writers существующим общим механизмом. При его отсутствии
передавать unknown и блокировать clear/update. Даже ошибочный empty не удаляет capture.
Не монтировать компонент для runId, отличного от runId соответствующего snapshot.

После успешного lock `onLogout` убирает текущий private UI, очищает in-memory/query
cache и завершает авторизованную сессию через штатный host. Новый actor не должен
получать прежний payload из query cache: ключи включают identity/tenant, проверка
выполняется перед монтированием private descendants. Ошибка lock не вызывает logout.
Для возвращения владельца host проверяет online identity, затем переоткрывает
сохранённый snapshot с `locked:false`, сохраняя pinned contract и capture run.
Нельзя перепривязывать данные новому actor или автоматически снимать lock offline.
Доверенная identity приходит из текущего host/session, не из query string; локальная
проверка identity не заменяет server auth/revocation при sync.

## Shell и обновления

`offlineShell.ts` precache получает build-derived static files без credentials.
Redirect/error/private/no-store/JSON ответ отклоняет установку. Private API/photos
не входят в PATHS и не обрабатываются SW. Нет skipWaiting, clients.claim,
автоматического reload, Background Sync или записи API responses в Cache API.
Message `DECIMUS_SHELL_STATUS` через MessageChannel возвращает
`{type,assets:"decimus-shell-<build hash>",contract:{shell:1,snapshot:1}}`.
Host различает `registration.active` и `registration.waiting`: waiting означает
update-ready, а не совместимость с каталогом/правилами. `catalogue/rules` сравнивает
snapshot guard; SW их не меняет. Переключение shell — только после safe gate host.
Storage браузера остаётся best effort: ОС/пользователь могут его очистить.

## Тексты для словарей интегратора

Ключи имеют общий префикс `preparedLifecycle.`; UI получает существующий adapter
через `t`, без locale branches. Продуктовые словари в этом блоке не изменяются.

| Суффикс | RU | EN |
|---|---|---|
| clear | Очистить локальную подготовку | Clear local preparation |
| logout | Выйти | Sign out |
| confirmLogout | Сохранить локальные данные и выйти | Keep local data and sign out |
| update | Применить обновление | Apply update |
| updateReady | Доступно обновление приложения. | An app update is available. |
| ready | Подготовленные данные остаются на устройстве. | Prepared data stays on this device. |
| identity | Эта подготовка принадлежит другому аккаунту или пространству. | This preparation belongs to another account or workspace. |
| legacy | Подтвердите владельца старой подготовки при подключении к сети. | Verify ownership online before using this older preparation. |
| locked | Войдите в тот же аккаунт, чтобы восстановить локальный доступ. | Sign in to the same account to restore local access. |
| incompatible | Завершите и отправьте проверку перед сменой закреплённой версии. | Finish and sync this inspection before changing its pinned version. |
| pending | На устройстве есть неотправленные данные. Отправьте их перед очисткой или обновлением. | Unsynced data remains on this device. Sync it before clearing or updating. |
| unknown | Не удалось проверить неотправленные данные. Очистка и обновление заблокированы; выход сохранит локальные данные. | Cannot verify unsynced data. Clearing and updates are blocked; signing out keeps local data. |
| missing | Подготовка недоступна. | Preparation is unavailable. |
| error | Действие не выполнено. Локальные данные сохранены. | Action failed. Local data has been kept. |

## Адресная проверка и диагностика

`cd apps/auditor && npm run test -- src/session/preparedLifecycle.test.ts src/session/preparedShell.test.ts`:
8 проверок guards, pending/unknown, старого snapshot, actor/tenant, lock, четырёх
версий, credential-free precache, private rejection и status protocol.
`npm run typecheck` и ESLint только изменённых TS/TSX — пройдены.

Synthetic UI fixture: `tests/browser/prepared_lifecycle/`, сборка
`node tests/browser/prepared_lifecycle/build.mjs <absolute-output>` использует
установленные auditor dependencies, без установки пакетов. Статика размещается
в собственном контейнере на MUSPELHEIM, с публикацией только loopback и SSH tunnel.
`python tests/browser/prepared_lifecycle_smoke.py --base http://127.0.0.1:<port> --chrome <CFT> --out <internal-evidence>`.
Нужны Playwright и существующий CFT, новый browser profile. Fixture не имеет API,
runtime secrets, БД, пользователей, внешних сообщений и настоящей авторизации.

Прогон 31.12.2026: CFT headless, 390×844 и 1440×1000; pending/unknown clear/update,
logout с предупреждением и lock, actor/tenant, legacy, shell/schema/catalogue/rules,
Blob после reload, отказ storage после preflight, abort транзакции удаления,
empty clear без удаления capture и совместимое обновление
прошли; page errors = 0. Скриншоты и result.json — внутренний workbench
`~/Documents/workbench/internal/decimus-lifecycle-1231/evidence/`.
SW проверен адресным unit runtime, а не новым cold-start browser suite.
Это приёмка отдельного seam, не интегрированного SessionProvider и не production.

Если clear/update заблокированы: проверить наличие pending port и сохранённого
ввода, синхронизировать данные под прежней identity, повторить проверку summary.
Не менять unknown на empty и не удалять IDB вручную для обхода gate.
При несовместимости открыть прежнюю совместимую сборку и закончить pinned run.
При storage error восстановить доступ к browser storage; snapshot и capture
сохраняются до успешного действия. Backup/export пользовательских материалов
этот блок не добавляет; удаление браузерного профиля необратимо.
