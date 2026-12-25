"""Срок правки проверки (72 часа после завершения) и подсказка приёмки, RU/EN."""

REVIEW_WINDOW_TEXTS: dict[str, dict[str, str]] = {
    "accept.hint": {
        "ru": (
            "После подтверждения проверка входит в историю сети. Правки доступны 72 часа "
            "после завершения проверки. Без подтверждения она войдёт в историю автоматически "
            "по истечении этого срока."
        ),
        "en": (
            "Once accepted, the inspection joins the network history. Corrections remain available "
            "for 72 hours after completion. Without manual acceptance it joins "
            "the history automatically "
            "at that deadline."
        ),
    },
    "proofread.edit_action": {"ru": "Изменить", "en": "Edit"},
    "review_window.hint": {
        "ru": (
            "Правки доступны 72 часа после завершения проверки. "
            "Приёмка и правки этот срок не продлевают."
        ),
        "en": (
            "Corrections are available for 72 hours after completion. "
            "Acceptance and edits do not extend this window."
        ),
    },
    "review_window.expired": {
        "ru": "Срок редактирования проверки истёк (72 часа после завершения).",
        "en": "The editing window has closed (72 hours after completion).",
    },
}
