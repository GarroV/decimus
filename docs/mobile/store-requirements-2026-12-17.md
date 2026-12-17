# Требования магазинов

Проверено 17.12.2026 по официальным источникам. Наличие аккаунтов, оплаты,
подписей и заполненных форм издателя не проверено. Числа актуальны на дату
исследования и подлежат сверке перед фактической загрузкой.

## Распространение и издатель

| Вариант | Ограничение | Применение |
|---|---|---|
| Обычный App Store / Google Play | Публичная карточка, доступ к данным ограничивает само приложение | Основной вариант для партнёров с личными телефонами |
| Apple unlisted | Только ссылка, без поиска; ссылка не является защитой доступа | Подходит партнёрам и франчайзи без обязательного MDM |
| Apple Custom Apps | Идентификаторы организаций в Apple Business/School Manager; управляемая выдача или коды | Если получатели уже готовы к такому распространению |
| Apple Enterprise | Внутренние приложения собственным сотрудникам; организация от 100 сотрудников | Не универсальный канал для независимых партнёров |
| Managed Google Play private | Организации получателей и EMM/Managed Play | Если у партнёров есть соответствующая инфраструктура |

Unlisted требует законченной версии, уже поданной на App Review; beta-запрос
не подходит. Установить сможет любой обладатель ссылки — обычная авторизация
остаётся обязательной. [Apple unlisted](https://developer.apple.com/support/unlisted-app-distribution/).

Custom/public выбирается до approval. Для Custom указываются Organization ID;
распространение — MDM или redemption codes.
[Apple Custom Apps](https://developer.apple.com/support/volume-purchase-and-custom-apps/).
Enterprise предназначен для собственного персонала.
[Apple Enterprise](https://developer.apple.com/programs/enterprise/).
Google private → public требует нового package name.
[Managed Google Play](https://support.google.com/googleplay/work/answer/6145139).

Рекомендуются аккаунты организации под контролем владельца продукта.
Apple Developer Program — **99 USD ежегодно**, с региональной ценой;
individual показывает юридическое имя человека, organization — наименование
юрлица. Для организации нужны полномочия, D‑U‑N‑S (с предусмотренными исключениями),
доменная рабочая почта и действующий сайт.
[Apple enrollment](https://developer.apple.com/help/account/membership/program-enrollment/).
Google Play Console — **25 USD однократно**, personal либо organization;
конкретные verification/D‑U‑N‑S требования организации сверяются в форме регистрации.
[Google registration](https://support.google.com/googleplay/android-developer/answer/6112435).

## Риски review и авторизации

[App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/):
§2.1 — рабочий доступ ревьюеру и backend; §4.2 — риск отказа простой оболочке сайта;
§4.8 — сторонний вход может требовать эквивалентную приватную альтернативу.
Для существующих корпоративных аккаунтов есть business/enterprise-исключение,
но применимость к DECIMUS надо обосновать. §5.1 требует учитывать создание/удаление
аккаунта; §5.1.2(i) — раскрывать передачу персональных данных третьим сторонам,
включая AI, и получать явное разрешение до передачи.

Нужен законченный полезный сценарий проверки. Наличие одной камеры или локального
черновика само по себе не гарантирует approval.

Google OAuth нельзя открывать в embedded WebView, управляемом разработчиком;
нужны соответствующие платформе клиенты и минимальные scopes.
Не помещать server client secret в приложение. Публичная страница production
OAuth должна описывать продукт и ссылаться на privacy/terms на подтверждённом домене.
[Google OAuth policies](https://developers.google.com/identity/protocols/oauth2/policies).
Для native-протокола проверить системный authorization session и PKCE,
одноразовый callback, отзыв/повтор входа.
[RFC 8252](https://www.rfc-editor.org/rfc/rfc8252).

## Данные и удаление

Если приложение позволяет создавать аккаунт внутри него, Google требует запрос
удаления внутри приложения и внешний URL. Заморозка не равна удалению; причины
допустимого сохранения данных раскрываются. Для invite-only нельзя автоматически
объявить исключение. Privacy policy — действующий общедоступный HTML URL без
географического ограничения, идентифицирующий приложение/издателя.
Ответственность включает серверную обработку и AI-поставщиков.
[Google User Data](https://support.google.com/googleplay/android-developer/answer/10144311).

Заполнить App Privacy и Data Safety по **реальным** потокам итоговой сборки,
включая SDK. Готовая форма здесь не заявляется.
[Google Data Safety](https://support.google.com/googleplay/android-developer/answer/10787469),
[Apple App Privacy](https://developer.apple.com/app-store/app-privacy-details/).

На Android API33+ широкие READ_MEDIA_IMAGES/VIDEO допустимы, если системного
picker недостаточно для основной функции. Для выбранных фотографий проверки
первым вариантом является Photo Picker.
[Google minimum scope](https://support.google.com/googleplay/android-developer/answer/16935362).
Для native SDK проверить privacy manifests и разрешённые причины covered API;
недостающие required reasons блокируют upload.
[Apple required-reason APIs](https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api).

## Сборки и тестовые каналы

| Платформа | Требование на дату исследования |
|---|---|
| iOS/iPadOS upload | С 28.04.2026 Xcode26+ и SDK iOS/iPadOS26+ |
| Deployment target Apple | С 09.09.2026 iOS/iPadOS13+; framework может требовать выше |
| Новая/обновлённая обычная Android-сборка | С 31.08.2026 target Android16/API36+ |
| Доступность старого Android-приложения | API35+; это не разрешение выпускать новую сборку с API35 |

Google extension до 01.11.2026 истекла. Private exception одной организации
нельзя переносить на публичный DECIMUS.
[Apple requirements](https://developer.apple.com/support/upcoming-requirements/),
[Google target API](https://support.google.com/googleplay/android-developer/answer/11926878).

Новые Play-приложения используют AAB и Play App Signing. Upload key и ключ,
которым Google подписывает доставленные приложения, различаются; OAuth/App Links
проверяют окончательные fingerprints.
[AAB FAQ](https://developer.android.com/guide/app-bundle/faq),
[Android signing](https://developer.android.com/studio/publish/app-signing.html).

Тестировать установку через [TestFlight](https://developer.apple.com/help/app-store-connect/test-a-beta-version/testflight-overview/)
и Play tracks. Для personal-аккаунтов Google, созданных после 13.11.2023,
нужны минимум **12** непрерывно opted-in тестеров в течение **14 дней**, затем
заявка на production access. Это не автоматическое разрешение и не общее правило
для organization. [Google personal testing](https://support.google.com/googleplay/android-developer/answer/14151465).

## Последние декларации

Перед submission: reviewer доступ к синтетическим данным; реальные screenshots;
age/content rating и аудитория; support/privacy URLs; права на бренд;
применимые EU trader и export/encryption ответы. Не назначать возрастной рейтинг
по слову B2B и не считать HTTPS автоматическим exemption.
[EU trader](https://developer.apple.com/help/app-store-connect/manage-compliance-information/manage-european-union-digital-services-act-trader-requirements/),
[Apple export compliance](https://developer.apple.com/help/app-store-connect/manage-app-information/overview-of-export-compliance/).
Классификацию общих фото/комментариев по content/UGC правилам проверить по их
действительной видимости; социальные функции и модерация автоматически не добавляются.

Точные графические форматы и тексты вынесены в [store-assets.md](store-assets.md).
Публикация и принятие договоров требуют отдельного согласования владельца.
