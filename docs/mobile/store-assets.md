# Материалы магазинов и review

Все тексты — черновики для согласования. Файлы карточек RU/EN:
[metadata/store-ru.json](metadata/store-ru.json),
[metadata/store-en.json](metadata/store-en.json).
Они описывают предлагаемый аудит-MVP и не обещают неподтверждённый offline,
голосовой ввод, push, аналитическую платформу целиком или публикацию отчёта без участия человека.

## Набор материалов

| Материал | Подготовлено | Что завершить |
|---|---|---|
| Название, краткое и полное описания RU/EN | Черновики JSON | Согласовать с фактическими функциями release candidate |
| Категория | Предложение Business | Утвердить в консолях и заполнить аудиторию/content rating |
| Support/privacy/deletion URLs | Поля owner inputs | Действующие публичные HTML страницы, реальные контакты оператора |
| Иконка | В web уже есть 192/512/maskable | Проверить право на бренд; подготовить native/master и финальные store assets |
| Screenshots | Сценарий ниже | Снять из установленной итоговой сборки, не из макета |
| Google feature graphic | Спецификация ниже | Согласовать композицию и экспортировать после подтверждения бренда |
| Reviewer credentials | Сценарий ниже, без пароля | Завести разрешённый стабильный синтетический доступ |

Финальных native screenshots, app iconset и feature graphic здесь **нет**:
нативное приложение ещё не реализовано, изображать web-макет как готовую сборку нельзя.

## Графика — проверенные требования на 17.12.2026

Google: icon **512×512**, 32-bit PNG, до 1024KB; feature graphic **1024×500**,
JPEG/24-bit PNG без alpha.
[Google assets](https://support.google.com/googleplay/android-developer/answer/9866151).

Apple: JPEG/JPG/PNG без alpha, 1–10 изображений на device set.
Текущий обязательный iPhone-набор — Dynamic Island medium:
например **1206×2622** или **1179×2556**. Если iPad поддерживается,
нужен 13-inch набор: **2048×2732** или **2064×2752**.
Не путать screenshot с app preview и не растягивать готовый web screenshot до
размера устройства. Перед export сверить актуальную таблицу консоли.
[Apple screenshots](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/).
Иконка приложения отдельно проверяется по требованиям выбранного Xcode/консоли.

Для Android предлагается портретный набор 1080×1920 из реального устройства/
эмулятора; это выбранный формат подготовки, не утверждение о единственном допустимом размере.

## Сценарий пяти screenshots, отдельно RU/EN

1. Список доступных проверок/пиццерий — synthetic tenant, понятная принадлежность.
2. Чек-лист и прогресс обхода — видимые ответы и разделы.
3. Замечание с фотографией — синтетический кадр, ручное подтверждение.
4. Итог проверки и отчёт — значение штатного движка на тех же данных.
5. История — несколько синтетических проверок и переход к отчёту.

В кадрах нет ФИО сотрудников, действующих ресторанных данных, ключей и реальных
контактов. Подписи описывают только реализованный экран. Все изображения
согласуются с языком соответствующей карточки и возрастной аудиторией.

## Reviewer access: подготовленный сценарий

Не скрывать функциональность от review и не менять её по признаку Apple/Google.
Выделить обычный tenant с синтетическими данными и реальной матрицей прав.
Reviewer должен пройти тот же вход и основной сценарий без участия сотрудника,
без действующего Telegram на личный номер и без доступа к данным клиентов.
Если основной продукт требует MFA, подготовить поддерживаемый воспроизводимый
тестовый путь в рамках его штатной модели, а не отключать защиту всем.

До создания production-учётки требуется отдельное явное разрешение владельца
на роль, цель и срок. Стендовый synthetic tenant не является уже созданной учёткой.
Доступ сохраняется на период review, backend стабилен, credentials передаются
через защищённые поля консолей, не через git или screenshots.

### Черновик Review Notes / App access (EN)

“DECIMUS is an inspection tool for authorized business teams. Access is provided
by the organization. The supplied review account contains synthetic data only.
Sign in using the credentials in the secure review-access field, open the seeded
inspection, add a photo or a manual observation, confirm it, and complete the
inspection to view the generated report. The app uses the same workflow and
permissions for review and regular users.”

Заполнить фактические шаги, имя synthetic-пиццерии, способ входа, контакт и
инструкции при permission denial только после приёмки M08/M09.
Не подавать этот черновик без работающей сборки и проверенного доступа.
