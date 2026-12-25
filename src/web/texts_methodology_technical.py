"""RU/EN labels and refusals for versioned important checkpoints in methodology."""

TEXTS = {
    "methodology.important.version_title": {
        "ru": "Настройки версии чек-листа",
        "en": "Checklist edition settings",
    },
    "methodology.important.project_title": {
        "ru": "Обязательность в проекте",
        "en": "Project completion requirement",
    },
    "methodology.important.project_hint": {
        "ru": (
            "Действует сразу для текущих и новых проверок. Список важных пунктов, "
            "ответы и фото сохраняются. Новая версия чек-листа не требуется."
        ),
        "en": (
            "Applies immediately to current and new inspections. Important checks, answers "
            "and photos are retained. No new checklist edition is needed."
        ),
    },
    "methodology.important.project_on": {
        "ru": "Требовать заполнения важных пунктов",
        "en": "Require important-check completion",
    },
    "methodology.important.project_off": {
        "ru": "Не блокировать завершение",
        "en": "Allow skipping important checks",
    },
    "methodology.important.title": {"ru": "Важные пункты", "en": "Important checks"},
    "methodology.important.hint": {
        "ru": "Выберите пункты, которые нужно отдельно подтвердить во время обхода.",
        "en": "Select the checks to confirm separately during an inspection.",
    },
    "methodology.important.block": {
        "ru": "Требовать ответы перед завершением проверки",
        "en": "Require answers before completing the inspection",
    },
    "methodology.important.block_hint": {
        "ru": "Если выключить, список останется виден, а пропуски не будут блокировать завершение.",
        "en": (
            "When disabled, the list remains visible and unanswered checks do not block completion."
        ),
    },
    "methodology.important.selected": {
        "ru": "Включить в важные пункты",
        "en": "Include in important checks",
    },
    "methodology.important.edit": {"ru": "Формулировка и пояснения", "en": "Wording and guidance"},
    "methodology.important.empty": {
        "ru": "Добавьте контрольные точки в карточках пунктов методологии.",
        "en": "Add checkpoints in the methodology item cards.",
    },
    "methodology.important.save": {"ru": "Сохранить настройки", "en": "Save settings"},
    "methodology.important.version_hint": {
        "ru": (
            "Изменения сохраняются новой версией. Опубликуйте её для новых "
            "проверок; начатые проверки сохранят прежние настройки."
        ),
        "en": (
            "Changes create a new edition. Publish it for new inspections; ongoing "
            "inspections retain their previous settings."
        ),
    },
    "methodology.technical.title": {
        "ru": ("Важные контрольные точки"),
        "en": ("Important checkpoints"),
    },
    "methodology.technical.hint": {
        "ru": (
            "Важная точка и её уточнения появятся в техническом контроле после публикации "
            "версии. Идущие и завершённые проверки сохранят прежние настройки."
        ),
        "en": (
            "Important checkpoints and their guidance appear in technical control after "
            "publishing this version. Ongoing and completed inspections keep their "
            "previous settings."
        ),
    },
    "methodology.technical.add": {
        "ru": ("Добавить контрольную точку"),
        "en": ("Add checkpoint"),
    },
    "methodology.technical.disabled": {
        "ru": ("Снята"),
        "en": ("Disabled"),
    },
    "methodology.technical.enabled": {
        "ru": ("Важная точка включена"),
        "en": ("Important checkpoint enabled"),
    },
    "methodology.technical.title_ru": {
        "ru": ("Название · RU"),
        "en": ("Title · RU"),
    },
    "methodology.technical.title_en": {
        "ru": ("Название · EN"),
        "en": ("Title · EN"),
    },
    "methodology.technical.guidance_ru": {
        "ru": ("Уточнения · RU"),
        "en": ("Guidance · RU"),
    },
    "methodology.technical.guidance_en": {
        "ru": ("Уточнения · EN"),
        "en": ("Guidance · EN"),
    },
    "methodology.technical.applicability_ru": {
        "ru": ("Условия применимости · RU"),
        "en": ("Applicability · RU"),
    },
    "methodology.technical.applicability_en": {
        "ru": ("Условия применимости · EN"),
        "en": ("Applicability · EN"),
    },
    "methodology.technical.zones": {
        "ru": ("Зоны"),
        "en": ("Zones"),
    },
    "methodology.technical.countries": {
        "ru": ("Страны"),
        "en": ("Countries"),
    },
    "methodology.technical.all_countries": {
        "ru": ("Все страны"),
        "en": ("All countries"),
    },
    "methodology.technical.countries_hint": {
        "ru": ("Двухбуквенные коды через запятую. Пусто — все страны."),
        "en": ("Two-letter codes separated by commas. Leave empty for all countries."),
    },
    "methodology.technical.kind": {
        "ru": ("Тип контроля"),
        "en": ("Checkpoint type"),
    },
    "methodology.technical.kind.violation": {
        "ru": ("Проверка нарушения"),
        "en": ("Violation check"),
    },
    "methodology.technical.kind.info": {
        "ru": ("Информационная запись"),
        "en": ("Information record"),
    },
    "methodology.technical.required": {
        "ru": ("Ответ обязателен для завершения"),
        "en": ("Answer required to finish"),
    },
    "methodology.technical.photo": {
        "ru": ("Требуется фотография"),
        "en": ("Photo required"),
    },
    "methodology.technical.save": {
        "ru": ("Сохранить контрольную точку"),
        "en": ("Save checkpoint"),
    },
    "refusal.edit_stale": {
        "ru": ("Методика уже изменена. Обновите страницу и повторите правку."),
        "en": ("The methodology has changed. Refresh the page and apply your change again."),
    },
    "refusal.edit_busy": {
        "ru": ("Методика сейчас сохраняется. Повторите правку позже."),
        "en": ("The methodology is being saved. Try again shortly."),
    },
    "refusal.technical_invalid": {
        "ru": (
            "Проверьте контрольную точку: нужны названия RU/EN, существующий пункт и "
            "зоны, двухбуквенные коды стран."
        ),
        "en": (
            "Check the checkpoint settings: RU/EN titles, an existing item and zones, and "
            "two-letter country codes are required."
        ),
    },
}
