"""Тексты журналов входов и действий (D462): подписи действий и экран «Журнал».

Подписи действий строятся из кода (имя маршрута веба или инструмента MCP): в журнале
хранится код, а читаемая фраза рисуется при показе и переводится здесь — переименовать
подпись можно без правки записей. Незнакомый код показывается как есть, а не падением:
журнал не должен пропадать из-за нового маршрута. Что у каждого изменяющего маршрута
и инструмента есть подпись, сверяет `tests/test_web_journal_labels.py`.
"""

from __future__ import annotations

#: Код действия → (русская подпись, английская). Маршруты веба.
_WEB: dict[str, tuple[str, str]] = {
    "calendar_notice_settings": (
        "Изменены личные уведомления календаря",
        "Changed personal calendar notifications",
    ),
    "space_merge_preview": ("Просмотрен результат объединения", "Previewed a space merge"),
    "space_merge_confirm": ("Подтверждено объединение пространств", "Confirmed a space merge"),
    "space_model_key": (
        "Настройки ключа модели пространства изменены",
        "Space model key settings changed",
    ),
    "country_contact_save": ("Контакт страны сохранён", "Country contact saved"),
    "country_contact_delete": ("Контакт страны удалён", "Country contact deleted"),
    "unit_profile_save": ("Контакты пиццерии изменены", "Pizzeria contacts changed"),
    "unit_rename": ("Пиццерия переименована", "Pizzeria renamed"),
    "unit_alias_add": ("Пиццерии добавлен синоним", "Pizzeria synonym added"),
    "home_setting": ("Настройка «Главной» изменена", "Home setting changed"),
    "feedback_send": ("Сообщение из «Обратной связи»", "Feedback message sent"),
    "feedback_review": ("Отметка отзыва «разобрано»", "Feedback review mark changed"),
    "feedback_chat": ("Чат Telegram для отзывов изменён", "Feedback Telegram chat changed"),
    "action_plan_setting": ("Настройка экшн-планов изменена", "Action-plan setting changed"),
    "actions_due": ("Срок по запросу экшн-плана", "Action plan request due date"),
    "actions_new": ("Запрос экшн-плана", "Action plan requested"),
    "actions_review": ("Вердикт по экшн-плану", "Action plan verdict"),
    "photo_upload_post": (
        "Загружены фото к черновику из песочницы Claude",
        "Photos uploaded to a draft from the Claude sandbox",
    ),
    "add_space": ("Заведено пространство партнёра", "Partner space added"),
    "add_user": ("Заведена учётка", "Account created"),
    "bot_unlink": ("Отвязан бот у человека", "Bot unlinked for a person"),
    "checklists_apply": ("Чек-лист применён к проду", "Checklist applied to production"),
    "checklists_create": ("Создан чек-лист", "Checklist created"),
    "checklists_master": ("Переключён главный чек-лист", "Master checklist toggled"),
    "checklists_state": ("Изменён статус чек-листа", "Checklist state changed"),
    "connections_issue": ("Выдан ключ API", "API key issued"),
    "connections_reissue": ("Перевыпущен ключ API", "API key reissued"),
    "connections_revoke": ("Отозван ключ API", "API key revoked"),
    "connections_update": ("Изменены права ключа API", "API key settings changed"),
    "dodois_invite_issue": ("Выдана ссылка входа в Dodo IS", "Dodo IS login link issued"),
    "dodois_invite_revoke": ("Отозвана ссылка входа в Dodo IS", "Dodo IS login link revoked"),
    "dodois_connect_start": (
        "Вход в Dodo IS подтверждён по ссылке",
        "Dodo IS login confirmed via link",
    ),
    "dodois_disconnect": ("Отключён вход в Dodo IS", "Dodo IS login disconnected"),
    "dodois_check": ("Проверен вход в Dodo IS", "Dodo IS login checked"),
    "service_key_check": ("Проверен ключ сервиса", "Service key checked"),
    "connection_health_check": ("Проверено подключение", "Connection checked"),
    "service_key_delete": ("Удалён ключ сервиса", "Service key removed"),
    "service_key_save": ("Задан ключ сервиса", "Service key set"),
    "do_accept": ("Принята проверка", "Inspection accepted"),
    "inspection_repair_submit": (
        "Передача исправления на проверку",
        "Correction submitted for review",
    ),
    "inspection_repair_review": ("Решение по исправлению", "Correction review decision"),
    "inspection_work_add": (
        "Добавлены материалы или комментарий проверки",
        "Inspection follow-up added",
    ),
    "do_add_finding": ("Добавлено нарушение", "Finding added"),
    "do_add_photo": ("Добавлено фото", "Photo added"),
    "do_delete_finding": ("Удалено нарушение", "Finding deleted"),
    "do_delete_photo": ("Удалено фото", "Photo deleted"),
    "do_move": ("Проверка перенесена", "Inspection moved"),
    "do_retract": ("Проверка снята", "Inspection retracted"),
    "do_suggest": ("Подобран пункт для нарушения", "Item matched for a violation"),
    "do_technical_confirm": (
        "Подтверждено техническое состояние",
        "Technical condition confirmed",
    ),
    "do_revise": ("Нарушение исправлено", "Finding revised"),
    "inspection_notes_save": ("Комментарий к проверке сохранён", "Inspection comment saved"),
    "reset_second_factor": (
        "Сброшена вторая ступень входа у человека",
        "Second sign-in step reset for a person",
    ),
    "security_passkey_register": ("Подключён ключ доступа", "Passkey added"),
    "security_passkey_delete": ("Удалён ключ доступа", "Passkey removed"),
    "security_totp_confirm": (
        "Подключено приложение-аутентификатор",
        "Authenticator app connected",
    ),
    "security_totp_remove": (
        "Отключено приложение-аутентификатор",
        "Authenticator app disconnected",
    ),
    "second_step_code": ("Второй шаг входа: код", "Second sign-in step: code"),
    "second_step_passkey_options": (
        "Второй шаг входа: запрос ключа доступа",
        "Second sign-in step: passkey request",
    ),
    "second_step_passkey_verify": (
        "Второй шаг входа: ключ доступа",
        "Second sign-in step: passkey",
    ),
    "second_step_passkey_create_options": (
        "Второй шаг входа: запрос сохранения отпечатка",
        "Second sign-in step: fingerprint save request",
    ),
    "second_step_passkey_create": (
        "Второй шаг входа: отпечаток сохранён",
        "Second sign-in step: fingerprint saved",
    ),
    "passkey_login_options": ("Вход ключом: запрос ключа", "Passkey sign-in: key request"),
    "passkey_login_verify": ("Вход ключом: ключ доступа", "Passkey sign-in: passkey"),
    "security_prove_code": (
        "Подтверждение входа кодом приложения",
        "Sign-in confirmed with an authenticator code",
    ),
    "security_passkey_options": ("Запрос на добавление ключа доступа", "Passkey add request"),
    "security_relogin": ("Выход для повторного входа", "Sign-out to sign in again"),
    "security_totp_start": (
        "Начато подключение приложения-аутентификатора",
        "Authenticator app setup started",
    ),
    "security_backup_generate": ("Выпущены резервные коды", "Backup codes issued"),
    "freeze_user": ("Заморожена учётка", "Account frozen"),
    "unfreeze_user": ("Разморожена учётка", "Account unfrozen"),
    "delete_user": ("Назначено удаление учётки", "Account deletion scheduled"),
    "cancel_user_deletion": ("Отменено удаление учётки", "Account deletion cancelled"),
    "freeze_space": ("Заморожено пространство партнёра", "Partner space frozen"),
    "unfreeze_space": ("Разморожено пространство партнёра", "Partner space unfrozen"),
    "partner_event_seen": ("Отмечено «Видел» у события пространства", "Space event marked seen"),
    "letter_draft": ("Черновик письма", "Letter draft"),
    "batch_letter_draft": ("Черновик общего письма", "Joint letter draft"),
    "batch_letter_save": ("Сохранено общее письмо партнёру", "Joint partner letter saved"),
    "login": ("Вход", "Sign-in"),
    "logout": ("Выход", "Sign-out"),
    "space_peek": ("Переключено пространство просмотра", "Space view switched"),
    "methodology_add": ("Добавлен пункт методики", "Methodology item added"),
    "methodology_bot": ("Доступ бота к чек-листу", "Bot access to checklist"),
    "methodology_disable": ("Пункт методики отключён", "Methodology item disabled"),
    "methodology_important": ("Изменены важные проверки", "Important checks changed"),
    "important_requirement_setting": (
        "Изменена обязательность технического состояния при завершении",
        "Technical condition requirement at completion changed",
    ),
    "methodology_technical": (
        "Изменено техническое состояние пункта методики",
        "Methodology item technical condition changed",
    ),
    "methodology_edit": ("Пункт методики изменён", "Methodology item edited"),
    "methodology_publish": ("Опубликована версия методики", "Methodology version published"),
    "methodology_restore": ("Пункт методики возвращён", "Methodology item restored"),
    "methodology_route": ("Изменён порядок обхода", "Walk route changed"),
    "methodology_scoring": ("Изменены веса и пороги оценки", "Scoring weights and grades changed"),
    "methodology_zone_add": ("Добавлена зона", "Zone added"),
    "methodology_zone_remove": ("Удалена зона", "Zone removed"),
    "methodology_zone_rename": ("Переименована зона", "Zone renamed"),
    "methodology_zone_shares": ("Изменены доли зон", "Zone shares changed"),
    "oauth_authorize": ("Подключение Claude разрешено", "Claude connection decided"),
    "oauth_register": ("Регистрация клиента Claude", "Claude client registered"),
    "oauth_token": ("Выдача токена Claude", "Claude token issued"),
    "order_reply": ("Ответ на предписание", "Prescription reply"),
    "plans_upload": ("Загружен экшн-план", "Action plan uploaded"),
    "plan_file_apply": (
        "Выбор по файлу плана исправлений применён",
        "Action plan file choices applied",
    ),
    "plan_row_save": ("Сохранена строка плана исправлений", "Action plan row saved"),
    "plan_submit": ("План исправлений отправлен на согласование", "Action plan sent for approval"),
    "plan_row_start": ("Строка плана взята в работу", "Action plan row taken into work"),
    "plan_row_done": ("Строка плана отмечена сделанной", "Action plan row marked done"),
    "plan_accept": ("План исправлений принят", "Action plan accepted"),
    "plan_return": ("План исправлений возвращён", "Action plan returned"),
    "plan_row_confirm": ("Строка плана подтверждена", "Action plan row confirmed"),
    "plan_row_reject": ("Строка плана возвращена", "Action plan row returned"),
    "plan_count_from": ("Сдвинуто начало отсчёта срока плана", "Action plan deadline start moved"),
    "ratings_agg_update": ("Обновление оценок агрегаторов", "Aggregator ratings update"),
    "aggregators_absent": ("Отмечено «нет на площадке»", "Marked not on the platform"),
    "aggregators_present": ("Снята отметка «нет на площадке»", "Not-on-platform mark cleared"),
    "aggregators_pin": ("Закреплена привязка точки площадки", "Platform listing link pinned"),
    "aggregators_unpin": ("Снято закрепление точки площадки", "Platform listing link unpinned"),
    "ratings_coverage_link": ("Связана ссылка собираемости", "Coverage link set"),
    "ratings_developer": ("Изменены страны девелопера", "Developer countries changed"),
    "country_filter": ("Изменён отбор стран", "Country filter changed"),
    "country_set_developer": ("Изменён девелопер страны", "Country developer changed"),
    "country_set_space": ("Страна закреплена за партнёром", "Country assigned to a partner"),
    "country_set_report_langs": (
        "Изменены языки отчёта страны",
        "Country report languages changed",
    ),
    "mailing_cc_add": ("Добавлен адрес в копию писем УК", "Address added to HQ letter Cc"),
    "mailing_cc_remove": ("Убран адрес из копии писем УК", "Address removed from HQ letter Cc"),
    "mailing_template_save": ("Сохранён шаблон письма УК", "HQ letter template saved"),
    "mailing_content_save": (
        "Сохранён текст письма или документа",
        "Letter or document text saved",
    ),
    "ratings_rule_add": ("Добавлено жёсткое правило", "Hard rule added"),
    "ratings_rule_remove": ("Удалено жёсткое правило", "Hard rule removed"),
    "quality_manual_save": (
        "Введена ручная оценка агрегатора",
        "Aggregator rating entered manually",
    ),
    "ratings_settings": ("Изменены настройки рейтингов", "Ratings settings changed"),
    "ratings_sheet_sync": ("Синхронизация таблицы рейтингов", "Ratings sheet sync"),
    "ratings_upload": ("Загружены рейтинги", "Ratings uploaded"),
    "reauth_confirm_google": ("Подтверждение входа через Google", "Sign-in confirmed with Google"),
    "reauth_confirm_password": ("Подтверждение входа паролем", "Sign-in confirmed with password"),
    "rx_close": ("Предписание закрыто", "Prescription closed"),
    "rx_create": ("Создано предписание", "Prescription created"),
    "trip_create": ("Заведена поездка", "Trip created"),
    "trip_update": ("Изменена поездка", "Trip updated"),
    "trip_delete": ("Удалена поездка", "Trip deleted"),
    "trip_step_add": ("Добавлен шаг плана поездки", "Trip plan step added"),
    "trip_step_update": ("Изменён шаг плана поездки", "Trip plan step updated"),
    "trip_step_delete": ("Убран шаг плана поездки", "Trip plan step removed"),
    "rx_request": ("Предписание отправлено на согласование", "Prescription sent for approval"),
    "rx_approve": ("Предписание согласовано", "Prescription approved"),
    "rx_return": ("Предписание возвращено автору", "Prescription returned to author"),
    "rx_send": ("Предписание отправлено", "Prescription sent"),
    "rx_update": ("Предписание изменено", "Prescription edited"),
    "notifications_read": ("Уведомление отмечено прочитанным", "Notification marked as read"),
    "product_updates_read": ("Обновление отмечено прочитанным", "Product update marked as read"),
    "notifications_read_all": (
        "Все уведомления отмечены прочитанными",
        "All notifications marked as read",
    ),
    "save_letter": ("Письмо сохранено", "Letter saved"),
    "settings_bot_link": ("Выпущена ссылка привязки бота", "Bot link issued"),
    "settings_onboarding": (
        "Отмечен тур или скрыта карточка «Начало работы»",
        "Tour marked as seen or the Getting started card hidden",
    ),
    "settings_bot_unlink": ("Отвязан свой бот", "Own bot unlinked"),
    "settings_claude_revoke": (
        "Отключено своё подключение Claude",
        "Own Claude connection removed",
    ),
    "settings_claude_token": ("Выпущен личный токен Claude", "Personal Claude token issued"),
    "settings_chatgpt_token": (
        "Выпущен личный токен для настольного ChatGPT",
        "Personal token for the ChatGPT desktop app issued",
    ),
    "settings_claude_token_revoke": (
        "Отозван личный токен Claude",
        "Personal Claude token revoked",
    ),
    "settings_continue": ("Продолжено подтверждённое действие", "Confirmed action continued"),
    "settings_calendar_on": (
        "Начато подключение Google Календаря",
        "Google Calendar connection started",
    ),
    "settings_calendar_off": ("Отключён Google Календарь", "Google Calendar disconnected"),
    "technical_photo_save": (
        "Изменены фотографии технического осмотра",
        "Technical inspection photos changed",
    ),
    "settings_google_link": ("Привязана почта Google", "Google email linked"),
    "settings_google_unlink": ("Отвязана почта Google", "Google email unlinked"),
    "settings_lang": ("Изменён язык сайта", "Site language changed"),
    "settings_own_password": ("Изменён свой пароль", "Own password changed"),
    "settings_sign_out_everywhere": ("Выход везде", "Signed out everywhere"),
    "space_countries": ("Изменены страны пространства", "Space countries changed"),
    "space_limits_save": ("Изменены лимиты пространства", "Space limits changed"),
    "unit_create": ("Заведена пиццерия", "Pizzeria created"),
    "user_email": ("Изменена почта человека", "Person's email changed"),
    "user_name_latin": ("Изменено имя латиницей", "Latin name changed"),
    "user_role": ("Изменена роль человека", "Person's role changed"),
}

#: Действия без маршрута веба: команда с сервера (`tools/web_user.py`) и проход уборки бота.
# Снятые маршруты не участвуют в перечне действующих дверей, но старые события
# журнала должны сохранить человекочитаемую подпись (D660).
_LEGACY_WEB: dict[str, tuple[str, str]] = {
    "ratings_layout": ("Изменён состав блока рейтингов", "Ratings layout changed"),
}

#: Действия, что журнал пишет сам, без изменяющего маршрута: просмотр страниц главным админом,
#: пока он смотрит глазами партнёра (D726).
_VIEW: dict[str, tuple[str, str]] = {
    "peek_view": ("Просмотр страницы глазами партнёра", "Page viewed as a partner"),
}

_CLI: dict[str, tuple[str, str]] = {
    "passkey_expired": (
        "Сняты ключи доступа, которыми не входили 30 дней",
        "Passkeys unused for 30 days removed",
    ),
    "reset_second_factor_cli": (
        "Сброшена вторая ступень входа командой с сервера",
        "Second sign-in step reset by a server command",
    ),
}

#: Инструменты MCP (Claude).
_MCP: dict[str, tuple[str, str]] = {
    "configure_checklist": ("Изменены настройки чек-листа", "Checklist settings changed"),
    "add_checklist_item": ("Добавлен пункт чек-листа", "Checklist item added"),
    "edit_checklist_item": ("Пункт чек-листа изменён", "Checklist item edited"),
    "remove_checklist_item": ("Пункт чек-листа отключён", "Checklist item removed"),
    "restore_checklist_item": ("Пункт чек-листа возвращён", "Checklist item restored"),
    "add_zone": ("Добавлена зона", "Zone added"),
    "remove_zone": ("Удалена зона", "Zone removed"),
    "rename_zone": ("Переименована зона", "Zone renamed"),
    "set_zone_shares": ("Изменены доли зон", "Zone shares changed"),
    "set_scoring": ("Изменены веса и пороги оценки", "Scoring weights and grades changed"),
    "set_route": ("Изменён порядок обхода", "Walk route changed"),
    "add_photo_cue": ("Добавлена подсказка по фото", "Photo cue added"),
    "edit_photo_cue": ("Подсказка по фото изменена", "Photo cue edited"),
    "set_photo_cue_zone": ("Подсказка по фото перенесена в зону", "Photo cue moved to a zone"),
    "remove_photo_cue": ("Подсказка по фото удалена", "Photo cue removed"),
    "retract_learned_phrase": ("Выученная фраза отозвана", "Learned phrase retracted"),
    "repoint_learned_phrase": ("Выученная фраза перенаправлена", "Learned phrase repointed"),
    "publish_checklist_version": ("Опубликована версия методики", "Methodology version published"),
    "retract_inspection": ("Проверка снята", "Inspection retracted"),
    "create_checklist": ("Создан чек-лист", "Checklist created"),
    "rename_checklist": ("Чек-лист переименован", "Checklist renamed"),
    "set_checklist_state": ("Изменён статус чек-листа", "Checklist state changed"),
    "set_checklist_bot_access": ("Доступ бота к чек-листу", "Bot access to checklist"),
    "apply_checklist": ("Чек-лист применён к проду", "Checklist applied to production"),
    "import_ratings": ("Загружены рейтинги", "Ratings uploaded"),
    "request_aggregators_update": ("Обновление оценок агрегаторов", "Aggregator ratings update"),
    "create_unit": ("Заведена пиццерия через Claude", "Unit created via Claude"),
    "import_create_inspection": (
        "Создан черновик старой проверки",
        "Legacy inspection draft created",
    ),
    "import_add_finding": ("Добавлено нарушение в черновик", "Finding added to a draft"),
    "import_add_findings": (
        "Добавлены нарушения в черновик пакетом",
        "Findings added to a draft in a batch",
    ),
    "import_edit_finding": ("Изменено нарушение в черновике", "Finding edited in a draft"),
    "import_edit_inspection": ("Исправлена шапка черновика", "Draft header edited"),
    "move_inspection": ("Перенесена проверка (дата/пиццерия)", "Inspection moved (date/unit)"),
    "save_inspection_letter": ("Сохранено письмо партнёру", "Partner letter saved"),
    "save_batch_letter": ("Сохранено общее письмо партнёру", "Joint partner letter saved"),
    "accept_action_plan": ("План исправлений принят", "Action plan accepted"),
    "return_action_plan": ("План исправлений возвращён", "Action plan returned"),
    "confirm_plan_row": ("Строка плана подтверждена", "Action plan row confirmed"),
    "return_plan_row": ("Строка плана возвращена", "Action plan row returned"),
    "set_plan_count_from": (
        "Сдвинуто начало отсчёта срока плана",
        "Action plan deadline start moved",
    ),
    "fill_plan_row": ("Сохранена строка плана исправлений", "Action plan row saved"),
    "submit_action_plan": (
        "План исправлений отправлен на согласование",
        "Action plan sent for approval",
    ),
    "start_plan_row": ("Строка плана взята в работу", "Action plan row taken into work"),
    "finish_plan_row": ("Строка плана отмечена сделанной", "Action plan row marked done"),
    "import_remove_finding": ("Удалено нарушение из черновика", "Finding removed from a draft"),
    "import_add_photo": ("Добавлено фото в черновик", "Photo added to a draft"),
    "import_upload_photos": (
        "Выдана команда загрузки фото к черновику",
        "Photo upload command issued for a draft",
    ),
    "import_remove_photo": ("Снято фото с записи черновика", "Photo removed from a draft finding"),
    "import_clear_photos": (
        "Сняты все фото записи черновика",
        "All photos removed from a draft finding",
    ),
    "import_set_info": (
        "Записана информационная часть черновика",
        "Draft information part recorded",
    ),
    "import_accept_inspection": ("Принята загруженная проверка", "Imported inspection accepted"),
    "import_discard_draft": ("Отброшен черновик проверки", "Inspection draft discarded"),
}

#: Способы входа и исходы — подписи для таблицы.
_METHODS: dict[str, tuple[str, str]] = {
    "password": ("Пароль", "Password"),
    "google": ("Google", "Google"),
    "oauth-claude": ("Claude (через сайт)", "Claude (via the site)"),
    "personal-mcp-token": ("Личный токен Claude", "Personal Claude token"),
    "bot-link": ("Ссылка привязки бота", "Bot link"),
    "second-step": ("Вторая ступень входа", "Second sign-in step"),
    "passkey": ("Ключ доступа (Touch ID)", "Passkey (Touch ID)"),
}
_RESULTS: dict[str, tuple[str, str]] = {
    "ok": ("Вход выполнен", "Signed in"),
    "bad-password": ("Неверный пароль", "Wrong password"),
    "frozen": ("Учётка заморожена", "Account frozen"),
    "unknown": ("Нет такой учётки", "No such account"),
    "rate-limited": ("Запрещено: много попыток", "Blocked: too many attempts"),
    "refused": ("Способ закрыт для учётки", "Method closed for the account"),
    "bad-code": ("Код не подошёл", "Code rejected"),
    "passkey-fail": ("Ключ доступа не принят", "Passkey rejected"),
    "backup-used": ("Вход по резервному коду", "Signed in with a backup code"),
}
_DOORS: dict[str, tuple[str, str]] = {
    "web": ("Сайт", "Web"),
    "mcp": ("Claude", "Claude"),
    "bot": ("Бот", "Bot"),
}


def _pairs(prefix: str, source: dict[str, tuple[str, str]]) -> dict[str, dict[str, str]]:
    return {f"{prefix}.{код}": {"ru": ru, "en": en} for код, (ru, en) in source.items()}


#: Код → русская и английская подписи; тест сверяет покрытие по приложению и каталогу MCP.
WEB_ACTION_CODES = frozenset(_WEB)
MCP_ACTION_CODES = frozenset(_MCP)

_SCREEN: dict[str, dict[str, str]] = {
    "journal.tab": {"ru": "Журнал", "en": "Log"},
    "journal.sub": {
        "ru": "Кто входил, откуда и что меняли админы.",
        "en": "Who signed in, from where, and what admins changed.",
    },
    "journal.view.logins": {"ru": "Входы", "en": "Sign-ins"},
    "journal.view.actions": {"ru": "Действия", "en": "Actions"},
    "journal.filter.person": {"ru": "Человек", "en": "Person"},
    "journal.filter.everyone": {"ru": "Все", "en": "Everyone"},
    "journal.filter.apply": {"ru": "Показать", "en": "Show"},
    "journal.col.time": {"ru": "Время (UTC)", "en": "Time (UTC)"},
    "journal.col.person": {"ru": "Человек", "en": "Person"},
    "journal.col.ip": {"ru": "Адрес", "en": "Address"},
    "journal.col.browser": {"ru": "Браузер", "en": "Browser"},
    "journal.col.method": {"ru": "Способ", "en": "Method"},
    "journal.col.result": {"ru": "Итог", "en": "Result"},
    "journal.col.door": {"ru": "Вход", "en": "Door"},
    "journal.col.role": {"ru": "Роль", "en": "Role"},
    "journal.col.action": {"ru": "Действие", "en": "Action"},
    "journal.col.target": {"ru": "Над чем", "en": "Target"},
    "journal.col.outcome": {"ru": "Ответ", "en": "Outcome"},
    "journal.unknown_person": {"ru": "неизвестный логин", "en": "unknown login"},
    "journal.no_address": {"ru": "не определён", "en": "unknown"},
    "journal.count": {"ru": "Записей: {count}", "en": "Entries: {count}"},
    "journal.capped": {
        "ru": "Показаны последние {count}; сузьте период, чтобы увидеть остальное.",
        "en": "The latest {count} are shown; narrow the period to see the rest.",
    },
    "journal.empty.title": {"ru": "За этот период записей нет", "en": "No entries in this period"},
    "journal.empty.logins": {
        "ru": "Попытки входа за выбранный период появятся здесь.",
        "en": "Sign-in attempts in the chosen period will appear here.",
    },
    "journal.empty.actions": {
        "ru": "Действия админов за выбранный период появятся здесь.",
        "en": "Admin actions in the chosen period will appear here.",
    },
    "journal.failed.title": {"ru": "Журнал не прочитан", "en": "The log could not be read"},
    "journal.failed.text": {
        "ru": "База не ответила. Повторите чуть позже.",
        "en": "The database did not answer. Try again shortly.",
    },
    "journal.retention.logins": {
        "ru": "Входы хранятся 180 дней.",
        "en": "Sign-ins are kept for 180 days.",
    },
    "journal.retention.actions": {
        "ru": "Действия хранятся 365 дней.",
        "en": "Actions are kept for 365 days.",
    },
    "journal.retention.secrets": {
        "ru": "Пароли, токены и свободный текст в журнал не пишутся.",
        "en": "Passwords, tokens and free text are not recorded.",
    },
    "journal.own.title": {"ru": "Журнал входов", "en": "Sign-in log"},
    "journal.own.sub": {
        "ru": (
            "Куда и как входили в вашу учётку. Увидели чужой вход — нажмите «Выйти везде» "
            "в настройках и смените пароль."
        ),
        "en": (
            "Where and how your account was signed into. See a sign-in that is not yours — "
            "use «Sign out everywhere» in settings and change your password."
        ),
    },
    "journal.own.row": {
        "ru": "Время, адрес, браузер и способ каждого входа в вашу учётку.",
        "en": "Time, address, browser and method of every sign-in to your account.",
    },
    "journal.own.link": {"ru": "Журнал входов", "en": "Sign-in log"},
    "journal.own.back": {"ru": "К настройкам", "en": "Back to settings"},
}


def _build() -> dict[str, dict[str, str]]:
    return {
        **_SCREEN,
        **_pairs("journal.action", {**_MCP, **_LEGACY_WEB, **_WEB, **_VIEW, **_CLI}),
        **_pairs("journal.method", _METHODS),
        **_pairs("journal.result", _RESULTS),
        **_pairs("journal.door", _DOORS),
    }


JOURNAL_TEXTS: dict[str, dict[str, str]] = _build()
JOURNAL_TEXTS["journal.action.product_updates_read"]["tr"] = (
    "Ürün güncellemesi okundu olarak işaretlendi"
)
