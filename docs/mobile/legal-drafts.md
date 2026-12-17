# Черновики privacy, условий и удаления

**DRAFT — НЕ ПУБЛИКОВАТЬ.** Это редакционная заготовка для владельца,
не подтверждение юридической достаточности. Поля в квадратных скобках обязательны.
После заполнения сверить с фактической сборкой, договорами обработчиков,
территориями работы и применимым правом. Владелец подтверждает итоговый текст.

## Недостающие сведения

Оператор/издатель и адрес; контакт поддержки и privacy; применимые основания
обработки; перечень обработчиков и места обработки; сроки для профиля,
рабочих материалов/AI/логов/backup; процесс удаления; аудитория/страны;
дата редакции. Источник полей — [owner-inputs.json](metadata/owner-inputs.json).
Ресторанные записи и личный профиль имеют разный жизненный цикл.

## Privacy — RU

«DECIMUS — приложение для рабочих проверок пиццерий. Оператор:
[полное юридическое имя, адрес]. По вопросам данных: [контакт]. Редакция: [дата].

Мы обрабатываем сведения вашей рабочей учётки и доступа, введённые ответы,
замечания, выбранные фотографии и сведения о проверке для проведения аудита,
сохранения истории и подготовки отчёта. Голос, техническая диагностика и
уведомления обрабатываются только в объёме реально включённых функций,
описанных ниже: [уточнённый перечень].

Материалы доступны уполномоченным пользователям вашей организации и
получателям, которым разрешена передача отчёта. Инфраструктура и обработчики:
[конкретный перечень, цели, места обработки]. Перед применимым AI-запросом
приложение раскрывает передаваемые сведения и поставщика и получает необходимое
разрешение. При отказе доступен ручной путь. Не добавляйте в кадры и комментарии
лишние сведения о посетителях и сотрудниках.

Основания и сроки обработки по категориям: [таблица]. Передача за пределы
страны и применимые меры: [уточнение]. Запросить сведения, исправление или
удаление можно через [экран/публичная ссылка] либо [контакт]. После запроса
личные данные обрабатываются по [порядок/срок]; необходимые рабочие документы
могут сохраняться по [конкретное основание/срок], с [обезличивание/ограничение доступа].
Срок удаления копий из backup: [порядок]. Отключение доступа не является удалением.

Приложение предназначено для [подтверждённая аудитория]. Об изменениях этой
политики сообщаем через [канал]. Контакты и порядок обращения по применимым
правам: [уточнение]».

## Privacy — EN

“DECIMUS is a workplace tool for pizzeria inspections. Operator:
[full legal name and address]. Data contact: [contact]. Version: [date].

We process your work-account and access details, inspection answers,
observations, selected photos and inspection records to conduct audits,
maintain history and prepare reports. Voice, diagnostics and notifications
are processed only for the enabled functions described here: [actual scope].

Inspection materials are available to authorized users of your organization
and permitted report recipients. Infrastructure and processors:
[specific list, purposes and processing locations]. Before an applicable AI
request, the app explains the data and provider involved and obtains the
necessary permission. Manual entry remains available if you decline.
Do not include unnecessary personal details about visitors or employees.

Processing grounds and retention by category: [table]. International transfers
and applicable safeguards: [details]. To request information, correction or
deletion, use [in-app screen/public URL] or contact [contact]. Requests are
handled under [procedure/time]; necessary business records may be retained
under [specific ground/period], with [de-identification/access restrictions].
Backup deletion process: [details]. Disabling access is not account deletion.

The app is intended for [confirmed audience]. Changes are communicated through
[channel]. Contacts and procedures for applicable rights: [details].”

## Условия использования — RU/EN

RU: «DECIMUS предоставляется [издатель] уполномоченным рабочим пользователям
[на каких условиях организация получает доступ]. Пользователь работает только
в разрешённых организациях и не передаёт свою учётку другим людям. Материалы
проверки должны быть достоверными и загружаться с необходимыми правами.
Подсказки автоматической обработки подтверждает человек; итоговый отчёт
проверяется ответственным сотрудником. Поддержка: [контакт]. Права на материалы,
доступ, применимое право и порядок разрешения споров: [согласованные условия]».

EN: “DECIMUS is provided by [publisher] to authorized business users under
[organization access terms]. Users must stay within their permitted organizations
and must not share account access. Inspection materials must be accurate and
uploaded with the necessary rights. Automated suggestions require human
confirmation; the responsible employee reviews the final report. Support:
[contact]. Content rights, access rules, governing law and dispute procedure:
[approved terms].”

Не придумывать подписку, платёж, штраф, отказ от ответственности или юрисдикцию
без решения владельца и реального договора.

## Страница удаления — содержание для реализации

Название приложения и оператор; кто может обратиться; ссылка на обычный
аутентифицированный запрос или описанный безопасный альтернативный процесс;
что удалится и что сохраняется, основание/сроки, локальные данные и backup;
срок ответа и контакт. Не просить пароль/OAuth token по email.

RU CTA: «Запросить удаление аккаунта». EN CTA: “Request account deletion”.
Нужно подтверждение пользователя и проверка личности; чужую организацию или
общие ресторанные документы удалять запросом одного сотрудника нельзя.
Публичная страница должна открываться без входа; сам запрос защищается отдельно.
Страница и операция ещё не реализованы этим пакетом.
