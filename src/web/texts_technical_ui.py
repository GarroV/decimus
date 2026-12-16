"""Подписи экрана явного контроля технического состояния в обходе."""

TECHNICAL_UI_TEXTS = {
    "walk.technical.capture": {"ru": "Фото состояния", "en": "Condition photo"},
    "walk.technical.analyze": {"ru": "Разобрать с ИИ", "en": "Analyze with AI"},
    "walk.technical.capture_save": {"ru": "Сохранить фотофиксацию", "en": "Save condition photos"},
    "walk.technical.capture_retry": {
        "ru": "Повторить сохранение фото",
        "en": "Retry saving photos",
    },
    "walk.technical.capture_hint": {
        "ru": (
            "Сфотографируйте состояние, даже если всё исправно. "
            "Фото сохраняются сразу в этом пункте, без анализа ИИ и снижения оценки."
        ),
        "en": (
            "Photograph the condition even when everything is working. "
            "Photos are saved to this checkpoint immediately, "
            "without AI analysis or a score deduction."
        ),
    },
    "walk.technical.whole_inspection": {"ru": "Вся пиццерия", "en": "Whole pizzeria"},
    "walk.technical.issue_zone": {"ru": "Где обнаружено замечание?", "en": "Where is the issue?"},
    "walk.technical.answers_complete": {"ru": "Ответы заполнены", "en": "Answers complete"},
    "walk.technical.answers_needed": {
        "ru": "Нужны ответы: {count}",
        "en": "Answers needed: {count}",
    },
    "walk.technical.answers_optional": {
        "ru": "Ответы не блокируют завершение",
        "en": "Answers do not block completion",
    },
    "walk.technical.back_list": {"ru": "К списку", "en": "Back to list"},
    "walk.technical.list_hint": {
        "ru": "Проверяйте эти пункты по ходу обхода. У каждого пункта отметьте результат.",
        "en": "Check these points during the inspection and record a result for each.",
    },
    "walk.technical.finish_list_hint": {
        "ru": "Перед завершением отметьте оставшиеся обязательные пункты. Ваши записи сохранены.",
        "en": "Complete the remaining required checks before finishing. Your records are saved.",
    },
    "walk.technical.continue_finish": {
        "ru": "Продолжить завершение",
        "en": "Continue to completion",
    },
    "walk.technical.guidance": {"ru": "Что проверить", "en": "What to check"},
    "walk.technical.title": {"ru": "Важные пункты", "en": "Important checks"},
    "walk.technical.subtitle": {
        "ru": "Техническое состояние · подтвердите каждый важный пункт",
        "en": "Technical condition · confirm each important check",
    },
    "walk.technical.progress": {
        "ru": "Подтверждено: {done} из {total}",
        "en": "Confirmed: {done} of {total}",
    },
    "walk.technical.remaining": {
        "ru": "Обязательных без ответа: {count}",
        "en": "Required checks remaining: {count}",
    },
    "walk.technical.open": {
        "ru": "Открыть важные пункты",
        "en": "Open important checks",
    },
    "walk.technical.entry_hint": {
        "ru": "Обязательная часть проверки. Откройте отдельный раздел и подтвердите каждый пункт.",
        "en": "Required before finishing. Open this section and confirm each check.",
    },
    "walk.technical.finish_title": {
        "ru": "Проверьте важные пункты",
        "en": "Complete the important checks",
    },
    "walk.technical.fill": {
        "ru": "Заполнить важные пункты",
        "en": "Complete important checks",
    },
    "walk.technical.return": {"ru": "Вернуться к обходу", "en": "Return to inspection"},
    "walk.technical.zone": {"ru": "Зона", "en": "Zone"},
    "walk.technical.all_zones": {"ru": "Все зоны", "en": "All zones"},
    "walk.technical.show": {"ru": "Показать", "en": "Show"},
    "walk.technical.filter.pending": {"ru": "Без ответа", "en": "Unanswered"},
    "walk.technical.filter.all": {"ru": "Все пункты", "en": "All checks"},
    "walk.technical.filter.issue": {"ru": "С замечаниями", "en": "With issues"},
    "walk.technical.required": {"ru": "Обязательный", "en": "Required"},
    "walk.technical.optional": {"ru": "При наличии", "en": "If applicable"},
    "walk.technical.status.pending": {"ru": "Не проверено", "en": "Not checked"},
    "walk.technical.status.ok": {"ru": "Проверено · всё хорошо", "en": "Checked · all good"},
    "walk.technical.status.issue": {"ru": "Есть замечание", "en": "Issue recorded"},
    "walk.technical.status.recorded": {"ru": "Фото сохранены", "en": "Photos saved"},
    "walk.technical.status.na": {"ru": "—", "en": "—"},
    "walk.technical.ok": {"ru": "✓ Проверено, всё хорошо", "en": "✓ Checked, all good"},
    "walk.technical.issue": {"ru": "Описать нарушение", "en": "Describe an issue"},
    "walk.technical.info": {"ru": "Фото и сведения…", "en": "Photo and information…"},
    "walk.technical.link": {"ru": "Учесть существующую запись…", "en": "Use an existing finding…"},
    "walk.technical.link_hint": {
        "ru": "В обходе уже есть подходящие записи. Подтвердите, какая относится к этому пункту.",
        "en": "Matching findings exist in this walk. Confirm which belongs to this check.",
    },
    "walk.technical.choose": {"ru": "Выберите запись", "en": "Choose a finding"},
    "walk.technical.new": {"ru": "Добавить новую запись", "en": "Add a new finding"},
    "walk.technical.choose_item": {"ru": "Что требует внимания?", "en": "What needs attention?"},
    "walk.technical.na": {"ru": "Не применяется…", "en": "Not applicable…"},
    "walk.technical.reason": {
        "ru": "Почему пункт не применяется?",
        "en": "Why does this check not apply?",
    },
    "walk.technical.reason_hint": {
        "ru": "Например: в пиццерии нет террасы. Причина войдёт в отчёт.",
        "en": "For example: this pizzeria has no terrace. The reason goes into the report.",
    },
    "walk.technical.save": {"ru": "Сохранить причину", "en": "Save reason"},
    "walk.technical.cancel": {"ru": "Отмена", "en": "Cancel"},
    "walk.technical.reset": {"ru": "Снять подтверждение", "en": "Clear confirmation"},
    "walk.technical.empty": {
        "ru": "По выбранному фильтру пунктов нет",
        "en": "No checks match this filter",
    },
    "walk.technical.saved": {"ru": "Ответ сохранён", "en": "Response saved"},
    "walk.technical.after_record": {
        "ru": (
            "После сохранения записи вернитесь в технические параметры "
            "и подтвердите её связь с пунктом."
        ),
        "en": (
            "After saving, return to Technical checks "
            "and confirm the finding belongs to this check."
        ),
    },
    "walk.technical.finish_blocked": {
        "ru": (
            "Не заполнены обязательные технические параметры: {count}. "
            "Нажмите кнопку ниже — откроется список пунктов без ответа. Ваши записи сохранены."
        ),
        "en": (
            "Required technical checks remaining: {count}. "
            "Use the button below to open the unanswered checks. Your findings are saved."
        ),
    },
}
