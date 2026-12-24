"""Тексты уведомлений в приложении (#1129, D604, D614): колокольчик и фразы событий.

Отдельным модулем: `texts.py` уже длиннее предела файла. Сливаются в общий
каталог (`texts.TEXTS`) со сверкой пересечений ключей. Фраза вида — `notif.<вид>`
(`src/web/notifications.py`, `SECTION_OF_KIND`); в базе лежат вид и параметры,
текст не хранится.
"""

from __future__ import annotations

NOTIFICATION_TEXTS: dict[str, dict[str, str]] = {
    "notif.title": {"ru": "Уведомления", "en": "Notifications"},
    "notif.bell": {"ru": "Уведомления", "en": "Notifications"},
    "notif.bell_unread": {"ru": "Уведомления: есть новые", "en": "Notifications: new items"},
    "notif.bell_count": {"ru": "Уведомления: новых {n}", "en": "Notifications: {n} new"},
    "notif.new": {"ru": "Новое", "en": "New"},
    "notif.empty": {"ru": "Пока ничего нового.", "en": "Nothing new yet."},
    "notif.failed": {
        "ru": "Не удалось загрузить уведомления. Попробуйте позже.",
        "en": "Could not load notifications. Try again later.",
    },
    "notif.read_all": {"ru": "Отметить все прочитанными", "en": "Mark all as read"},
    "notif.unknown": {"ru": "Новое событие", "en": "New event"},
    # --- предписания ------------------------------------------------------
    "notif.rx_requested": {
        "ru": "{by} просит согласовать предписание «{subject}»",
        "en": "{by} asks you to approve the compliance notice “{subject}”",
    },
    "notif.rx_returned": {
        "ru": "{by} вернул предписание «{subject}» на доработку",
        "en": "{by} returned the compliance notice “{subject}” for rework",
    },
    "notif.rx_approved": {
        "ru": "{by} согласовал предписание «{subject}»",
        "en": "{by} approved the compliance notice “{subject}”",
    },
    "notif.rx_issued": {
        "ru": "Предписание «{subject}» отправлено: черновик письма лёг в почту ({by})",
        "en": "The compliance notice “{subject}” was sent: the draft is in the mailbox ({by})",
    },
    # --- электронный план исправлений -------------------------------------
    "notif.plan_requested": {
        "ru": "Запрошен план исправлений: {unit} ({by})",
        "en": "An action plan was requested: {unit} ({by})",
    },
    "notif.plan_submitted": {
        "ru": "{by} отправил план исправлений на согласование: {unit}",
        "en": "{by} sent the action plan for approval: {unit}",
    },
    "notif.plan_accepted": {
        "ru": "План исправлений принят, можно браться за работу: {unit} ({by})",
        "en": "The action plan is accepted, you can start work: {unit} ({by})",
    },
    "notif.plan_returned": {
        "ru": "План исправлений вернули на доработку: {unit} ({by})",
        "en": "The action plan was returned for rework: {unit} ({by})",
    },
    "notif.plan_row_done": {
        "ru": "{by} отметил строку плана сделанной: {unit}",
        "en": "{by} marked a plan row as done: {unit}",
    },
    "notif.plan_row_confirmed": {
        "ru": "Строка плана подтверждена: {unit} ({by})",
        "en": "A plan row was confirmed: {unit} ({by})",
    },
    "notif.plan_row_returned": {
        "ru": "Строку плана вернули: {unit} ({by})",
        "en": "A plan row was returned: {unit} ({by})",
    },
}

# The release catalog uses the product language registry, including Turkish.
NOTIFICATION_TEXTS.update(
    {
        "notif.product_update": {
            "ru": "Обновление Decimus: что нового",
            "en": "Decimus update: what’s new",
            "tr": "Decimus güncellemesi: yenilikler",
        },
        "updates.history": {
            "ru": "История обновлений",
            "en": "Update history",
            "tr": "Güncelleme geçmişi",
        },
        "updates.details": {"ru": "Что изменилось", "en": "What changed", "tr": "Neler değişti"},
        "updates.read": {
            "ru": "Отметить прочитанным",
            "en": "Mark as read",
            "tr": "Okundu olarak işaretle",
        },
        "updates.read_done": {"ru": "Прочитано", "en": "Read", "tr": "Okundu"},
        "updates.empty": {
            "ru": "Опубликованных обновлений пока нет.",
            "en": "No updates have been published yet.",
            "tr": "Henüz yayımlanmış güncelleme yok.",
        },
        "updates.failed": {
            "ru": "Не удалось загрузить обновления. Повторите позже.",
            "en": "Could not load updates. Try again later.",
            "tr": "Güncellemeler yüklenemedi. Daha sonra tekrar deneyin.",
        },
    }
)
