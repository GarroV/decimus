"""Human-facing constructor labels; configuration and language lists are data."""

TEXTS = {
    "constructor.scoring.title": {"ru": "Полные правила расчёта", "en": "Complete scoring rules"},
    "constructor.scoring.hint": {
        "ru": (
            "Настройки сохраняются новой версией. Публикация — отдельное действие; "
            "начатые проверки сохранят своё издание."
        ),
        "en": (
            "Settings create a new edition. Publication is separate; ongoing "
            "inspections keep their pinned edition."
        ),
    },
    "constructor.model": {"ru": "Способ расчёта", "en": "Scoring method"},
    "constructor.model.zones": {"ru": "По физическим зонам", "en": "By physical zone"},
    "constructor.model.processes": {
        "ru": "По процессам, один вычет за пункт",
        "en": "By process, one deduction per item",
    },
    "constructor.floor": {"ru": "Минимальный итоговый процент", "en": "Minimum final percentage"},
    "constructor.weights": {"ru": "Веса процессов", "en": "Process weights"},
    "constructor.weights.hint": {
        "ru": (
            "Для процессного расчёта сумма весов должна равняться начальному "
            "проценту. Пустое поле убирает вес процесса."
        ),
        "en": (
            "For process scoring, weights must total the starting percentage. An "
            "empty field removes the process weight."
        ),
    },
    "constructor.grades": {"ru": "Правила присвоения оценки", "en": "Grade rules"},
    "constructor.grades.hint": {
        "ru": (
            "Правила проверяются по порядку. Все заполненные условия одного правила "
            "должны выполняться. Для процессного расчёта используйте только условия "
            "по проценту."
        ),
        "en": (
            "Rules are evaluated in order. Every filled condition in a rule must "
            "match. Process scoring uses percentage conditions only."
        ),
    },
    "constructor.grade.add": {"ru": "Добавить правило", "en": "Add rule"},
    "constructor.grade": {"ru": "Оценка", "en": "Grade"},
    "constructor.grade.label": {
        "ru": "Название оценки · {language}",
        "en": "Grade label · {language}",
    },
    "constructor.order": {"ru": "Порядок", "en": "Order"},
    "constructor.remove": {"ru": "Удалить это правило", "en": "Remove this rule"},
    "constructor.fallback": {
        "ru": "Оценка, если ни одно правило не подошло",
        "en": "Grade when no rule matches",
    },
    "constructor.critical": {
        "ru": "Критические нарушения при расчёте по зонам",
        "en": "Critical violations in zone scoring",
    },
    "constructor.critical.mode": {"ru": "Действие D3", "en": "D3 effect"},
    "constructor.critical.zero_zone_share": {
        "ru": "Обнулить физическую зону",
        "en": "Zero the physical zone",
    },
    "constructor.critical.zero_total": {"ru": "Обнулить общий результат", "en": "Zero the total"},
    "constructor.critical.none": {"ru": "Без обнуления", "en": "No zeroing"},
    "constructor.critical.skip": {
        "ru": "Не учитывать другие вычеты в обнулённой зоне",
        "en": "Skip other deductions in a zeroed zone",
    },
    "constructor.cap": {
        "ru": "Ограничить потерю весом зоны",
        "en": "Cap the loss at the zone weight",
    },
    "constructor.deadlines": {"ru": "Сроки устранения, дней", "en": "Correction deadlines, days"},
    "constructor.plan_due": {
        "ru": "Срок предоставления экшн-плана, дней",
        "en": "Action-plan submission deadline, days",
    },
    "constructor.save": {"ru": "Сохранить новой версией", "en": "Save as a new edition"},
    "constructor.question": {"ru": "Требование · {language}", "en": "Requirement · {language}"},
    "constructor.fields": {"ru": "Дополнительные поля пункта", "en": "Additional item fields"},
    "constructor.fields.hint": {
        "ru": (
            "Поля принадлежат этому изданию. Идентификатор и состояние пункта "
            "меняются отдельными действиями."
        ),
        "en": "Fields belong to this edition. The item identifier and state use separate actions.",
    },
    "constructor.process_code": {
        "ru": "Код процесса для расчёта",
        "en": "Process code used for scoring",
    },
    "constructor.field.add": {
        "ru": "Добавить дополнительное поле",
        "en": "Add an additional field",
    },
    "constructor.field.name": {"ru": "Имя поля", "en": "Field name"},
    "constructor.field.value": {"ru": "Значение", "en": "Value"},
    "constructor.letter_role": {"ru": "Роль в итоговом письме", "en": "Role in the summary letter"},
    "constructor.letter_role.none": {"ru": "Обычный пункт", "en": "Regular item"},
    "constructor.letter_role.strengths": {"ru": "Сильные стороны", "en": "Strengths"},
    "constructor.letter_role.growth": {"ru": "Зоны роста", "en": "Areas for improvement"},
    "constructor.scope": {
        "ru": "Как подтверждать контрольную точку",
        "en": "How to confirm the checkpoint",
    },
    "constructor.scope.inspection": {"ru": "Один раз за проверку", "en": "Once per inspection"},
    "constructor.scope.zone": {"ru": "В каждой выбранной зоне", "en": "In every selected zone"},
    "constructor.linked": {"ru": "Связанные требования", "en": "Linked requirements"},
    "constructor.technical.title": {"ru": "Название · {language}", "en": "Title · {language}"},
    "constructor.technical.guidance": {
        "ru": "Что проверить · {language}",
        "en": "What to check · {language}",
    },
    "constructor.technical.applicability": {
        "ru": "Когда применяется · {language}",
        "en": "When it applies · {language}",
    },
    "refusal.constructor.invalid": {
        "ru": "Проверьте числовые значения, условия и запасную оценку. Изменения не сохранены.",
        "en": "Check numeric values, conditions and the fallback grade. Changes were not saved.",
    },
    "refusal.constructor_invalid": {
        "ru": (
            "Настройки не прошли проверку. Проверьте поля и связанные требования; "
            "новая версия не создана."
        ),
        "en": (
            "Configuration validation failed. Check fields and linked requirements; "
            "no edition was created."
        ),
    },
}
for key, ru, en in [
    ("pct_at_least", "Процент не ниже", "Percentage at least"),
    ("pct_above", "Процент выше", "Percentage above"),
    ("pct_below", "Процент ниже", "Percentage below"),
    ("min_d3", "Минимум D3", "Minimum D3 count"),
    ("min_d2", "Минимум D2", "Minimum D2 count"),
    ("max_d2", "Максимум D2", "Maximum D2 count"),
]:
    TEXTS["constructor.condition." + key] = {"ru": ru, "en": en}

TEXTS["constructor.route.items"] = {
    "ru": "Порядок требований в обходе",
    "en": "Requirement order during the walk",
}

TEXTS["constructor.search"] = {"ru": "Найти требование", "en": "Find a requirement"}
