"""Observed Google Calendar connection stages, RU/EN with English fallback."""

TEXTS = {
    "calendar.track.title": {"ru": "Google Календарь", "en": "Google Calendar"},
    "calendar.track.help": {
        "ru": (
            "Текущее подключение и последний наблюдаемый этап. "
            "Выдача страницы не доказывает прочтение. Ошибка чтения — неизвестное состояние. "
            "Подключение — сохранённое согласие без известного отказа; "
            "показ popup не отслеживается."
        ),
        "en": (
            "Current connection and last observed stage. Serving a page does not prove reading. "
            "Read errors mean unknown state. Connected means stored consent without a known "
            "failure; popup display is not tracked."
        ),
    },
    "calendar.track.next": {
        "ru": (
            "Нет подключения — человек подключает календарь в своих настройках Google. "
            "При ошибке — проверить подключение; временный сбой не удаляет согласие."
        ),
        "en": (
            "Not connected: the person connects Calendar in their own Google settings. "
            "On error, check the connection; temporary failures do not remove consent."
        ),
    },
    "calendar.track.issued": {"ru": "Выдано страницей", "en": "Served on page"},
    "calendar.track.settings": {"ru": "Перешёл в настройки", "en": "Opened settings"},
    "calendar.track.oauth_started": {
        "ru": "Запущено согласие Google",
        "en": "Google consent started",
    },
    "calendar.track.connected": {"ru": "Подключено", "en": "Connected"},
    "calendar.track.not_connected": {"ru": "Не подключено", "en": "Not connected"},
    "calendar.track.denied": {"ru": "Отказ в согласии", "en": "Consent declined"},
    "calendar.track.error": {"ru": "Ошибка подключения", "en": "Connection error"},
    "calendar.track.calendar_scope": {
        "ru": "Не выдано право на события",
        "en": "Event permission not granted",
    },
    "calendar.track.calendar_account": {
        "ru": "Не совпала учётная запись Google",
        "en": "Google account mismatch",
    },
    "calendar.track.calendar_failed": {"ru": "Ошибка Google", "en": "Google error"},
    "calendar.track.calendar_db": {
        "ru": "Согласие не удалось сохранить",
        "en": "Could not save consent",
    },
    "calendar.track.disconnected": {"ru": "Отключено", "en": "Disconnected"},
    "calendar.track.unknown": {"ru": "Нет наблюдаемого этапа", "en": "No observed stage"},
    "calendar.track.notice": {
        "ru": "Подключите Google Календарь для напоминания о сроке отправки отчёта",
        "en": "Connect Google Calendar for report deadline reminders",
    },
    "calendar.track.open": {
        "ru": "Перейти к подключению календаря",
        "en": "Open Calendar connection settings",
    },
}
