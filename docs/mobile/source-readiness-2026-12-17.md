# Готовность исходников

Дата: 17.12.2026. База: `main`, `83470464`. Узкая проверка мобильных контрактов;
это не полный аудит проекта. Пути ниже — относительно корня репозитория.

## Подтверждённая основа

| Область | Источник | Что есть |
|---|---|---|
| UI | `apps/auditor/package.json` | React 19.3.1, Router 8.5.4, Query 5.108.7, Zod 4.6.7 |
| Сборка | `apps/auditor/vite.config.ts` | Vite 8.4.2, TypeScript 6.0.3, Tailwind 4.3.5; `/app/`, `dist` |
| Контракт | `apps/auditor/src/domain/schemas.ts`, `api/stand.ts` | Проверка ответов Zod, типы state/score/photo |
| Сервер | `src/web/auditor/live.py` | Существующий domain, закреплённое издание, штатный `engine/audit.py` |
| Языки | `apps/auditor/src/i18n/` | Словари RU/EN, определение и сохранение выбора |
| Черновик | `session/SessionProvider.tsx:104`, `controller.ts:209` | localStorage и отправка черновика серверу |
| Фото | `api/stand.ts:137`, `session/controller.ts:362` | Загрузка файла серверу, обработка ошибки |
| Manifest | `src/web/static/site.webmanifest` | Имя и иконки 192/512/maskable; нет `start_url`/`display` |
| Удаление | `src/db/migrations/0133_user_deletion.sql`, `src/db/user_deletion.py` | Отложенное удаление по команде админа |

Tracked-поиск `ios/android`, Capacitor, `app.json`, `eas.json`, `Podfile`,
`build.gradle` не дал нативных проектов. Manifest сам по себе не делает продукт
готовым PWA. Наличие installer/simulator/signing в этой проверке кода не оценивалось.

## Существующий React уже в main

`docs/operations/2026-12-14-working-auditor.md` фиксирует включение UI через
`26c1a977` (рабочая реализация `2b5f4598`, PR1819). Соседние рабочие каталоги
`GarroV/auditor-react-2458` (`9a3fcc91`) и `GarroV/Новый-визуал` (`83470464`)
были чистыми. Их полное сравнение не выполнялось; чужие ветки не менялись.

Старый документ об upstream-стенде/одноразовом bridge нельзя применять вместо
текущего `src/web/auditor/live.py`. Он использует общий реальный аудит.

## Telegram пока участвует в авторизации и хранении

`apps/auditor/src/shared/miniHost.ts:1` — подходящий существующий seam:
маршруты `/tg/walk/visual/app`, заголовок `X-Telegram-Init-Data` из родительского
окна, приватные файлы, native actions, язык, доступность technical checks и
префикс локального хранилища по пользователю. За пределами miniapp этот адаптер
опирается на web same-origin credentials; самостоятельного native-входа он не создаёт.

`src/web/walk_auth.py:chat_of` проверяет свежую подпись aiogram и возвращает
Telegram user ID. Synthetic preview — только стенд, не способ входа приложения.
В `src/web/auditor/live.py` пространство определяется через `walk_access.space_of(who)`,
а auto-accept зависит от `bot_links.resolve(who)`. Нельзя подставить выдуманный chat ID
или принимать client-provided user ID вместо аутентификации.

Нужен явный контракт «мобильная сессия → действующая web-учётка → workspace/роль →
автор проверки», совместимый с существующим run. Подмена одного заголовка недостаточна.

## API, черновики и фото

`api/stand.ts` поддерживает state/start/draft/score/finish/focus/catalogue/options,
photo, языки отчёта и PDF/HTML. Ответы проверяются Zod. Ошибка — `ApiError(status, need)`;
идентичность изменения — `run_id`, `revision`, `digest`. Единый каталог всех
машинных кодов ошибок отдельно не подтверждён.

`controller.ts:180–230` сохраняет pending-флаг/base revision/digest в локальном
состоянии; при ошибке серверного сохранения возвращает pending, 409 обозначает
конфликт. Это полезная основа восстановления **текста**, а не доказательство
полного автономного режима.

`controller.ts:362–379` последовательно отправляет выбранные `File`, затем
добавляет серверный photo-reference. Долговечная очередь бинарных файлов после
завершения процесса не установлена. В auditor не найдена реализация IndexedDB,
service worker или `navigator.onLine`; слово offline в `workingExit.test.ts:5`
обозначает искусственную ошибку. Полноценный offline аудит пока обещать нельзя.

Нужны явные pending/uploaded/failed-состояния, восстановление фото после перезапуска,
повтор без дублей, лимиты, отмена, конфликт устройств и очистка при смене пользователя.
Сервер остаётся единственным источником итогового расчёта и завершения.

## Вход, язык, удаление

`src/web/auth.py:488/613/644/1039` — web login, Google start/callback, logout;
cookies HttpOnly/SameSite=Lax/Secure при HTTPS (`:378–380`). Это не подтверждает
перенос браузерной сессии в приложение. Нативные callback, PKCE, безопасное
хранение, обновление и отзыв мобильной сессии предстоит реализовать.

`i18n/index.tsx:41–44` выбирает язык из query, parent locale, localStorage и
`navigator.language`. Для native нужны языковой реестр и English fallback,
профильный выбор и все тексты разрешений на языках продукта.

`src/web/users_deletion_screen.py:15–42`: удалять может только SUPER;
собственная учётка явно исключена. Это **административное** удаление,
не готовый self-service account deletion для магазина.

Публичные privacy/terms/deletion страницы, APNs/FCM и независимый native calendar
контракт этой узкой проверкой не подтверждены. Отсутствие во всём продукте не утверждается.

## Уже имеющаяся проверка

Документ working-auditor описывает MUSPELHEIM с синтетической личностью и реальным
domain: старт, фото, ручное подтверждение, штатный расчёт 99,5/A, stale409 и
чужое фото, TS/Vite/ESLint/Ruff/Mypy. Это прежнее evidence; здесь оно не запускалось
заново и не объявляется проверкой приложения на iPhone/Android.

## Вывод по вариантам

Capacitor позволяет первым проверить переиспользование React DOM, стилей и TS;
нужны независимый auth/platform adapter и работа с жизненным циклом устройства.
React Native/Expo переиспользует сервер/часть чистых TS-контрактов, но обычные DOM/CSS
экраны нельзя перенести без новой реализации интерфейса. PWA сохраняет web-путь,
но не даёт готовые подписанные пакеты двух магазинов.

Это архитектурная рекомендация, не утверждённый выбор. Проверенные первичные
описания: [Capacitor](https://capacitorjs.com/docs),
[Expo web/DOM ограничения](https://docs.expo.dev/workflow/web/).
