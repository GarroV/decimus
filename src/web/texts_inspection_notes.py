"""Visit-context comments in an inspection card."""

NOTE_TEXTS = {
    "visit_notes.title": {"ru": "Комментарий к проверке", "en": "Inspection comment"},
    "visit_notes.hint": {
        "ru": (
            "Как проходила проверка: ожидание, доступ в помещения и другие обстоятельства. "
            "Текст попадёт в «Заметки проверяющего» в отчёте. На оценку не влияет."
        ),
        "en": (
            "Describe how the visit went: waiting, access to rooms and other circumstances. "
            "The text appears in the report under “Auditor’s notes”. It does not affect the score."
        ),
    },
    "visit_notes.add": {"ru": "Добавить комментарий", "en": "Add a comment"},
    "visit_notes.edit": {"ru": "Изменить комментарий", "en": "Edit comment"},
    "visit_notes.text": {"ru": "Текст комментария", "en": "Comment text"},
    "visit_notes.save": {"ru": "Сохранить комментарий", "en": "Save comment"},
    "visit_notes.saved": {"ru": "Комментарий сохранён.", "en": "Comment saved."},
    "visit_notes.unsaved": {
        "ru": "Несохранённый текст — можно скопировать",
        "en": "Unsaved text — available to copy",
    },
    "visit_notes.error.empty": {"ru": "Введите текст комментария.", "en": "Enter a comment."},
    "visit_notes.error.long": {
        "ru": "Комментарий должен быть не длиннее {max} знаков.",
        "en": "The comment must be no longer than {max} characters.",
    },
    "visit_notes.error.missing": {
        "ru": "Комментарий не найден. Обновите карточку проверки.",
        "en": "Comment not found. Refresh the inspection card.",
    },
    "visit_notes.error.conflict": {
        "ru": (
            "Комментарий уже изменён. Сверьте актуальный текст и повторите правку; "
            "ваш текст сохранён в форме."
        ),
        "en": (
            "The comment has changed. Review the current text and edit again; "
            "your text is retained in the form."
        ),
    },
    "visit_notes.error.limit": {
        "ru": "Достигнут предел записей проверки. Дополните существующий комментарий.",
        "en": "The inspection entry limit has been reached. Edit an existing comment.",
    },
    "visit_notes.error.save": {
        "ru": "Не удалось сохранить комментарий. Ваш текст остался в форме; повторите попытку.",
        "en": "The comment could not be saved. Your text is retained in the form; try again.",
    },
}
