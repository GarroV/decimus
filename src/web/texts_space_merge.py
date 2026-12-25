"""Space-management strings in every supported UI language."""

TEXTS = {
    "merge.retired_keys": {
        "ru": (
            "Невыбранные подключения будут удалены из Decimus. Ключи в кабинетах "
            "провайдеров не отзываются; для повторного подключения понадобится исходный ключ."
        ),
        "en": (
            "Unselected connections will be removed from Decimus. Keys are not revoked "
            "at the providers; reconnecting will require the original key."
        ),
    },
    "merge.reason.methodology": {
        "ru": "Собственная методика источника",
        "en": "Custom source methodology",
    },
    "merge.reason.open": {
        "ru": "Незавершённые проверки",
        "en": "Unfinished inspections",
    },
    "merge.reason.key": {
        "ru": "Выбранное подключение отсутствует",
        "en": "The selected connection is missing",
    },
    "merge.reason.directory": {
        "ru": "Собственный справочник пиццерий источника",
        "en": "The source has its own unit directory",
    },
    "merge.reason.phrases": {
        "ru": "Собственный словарь формулировок источника",
        "en": "The source has its own phrase dictionary",
    },
    "merge.reason.trips": {"ru": "Планы поездок источника", "en": "Source trip plans"},
    "merge.reason.letters": {"ru": "Письма источника", "en": "Source letters"},
    "merge.reason.plans": {"ru": "Планы и обращения источника", "en": "Source plans and requests"},
    "merge.reason.related": {
        "ru": "Связанные данные, для которых перенос пока не поддержан",
        "en": "Related data whose transfer is not yet supported",
    },
    "merge.completed": {
        "ru": (
            "Источник объединён с этим пространством. Его самостоятельная работа "
            "закрыта; ссылки на объекты сохраняются в рамках текущих прав."
        ),
        "en": (
            "The source has been merged into this space and is closed for "
            "independent use. Object links remain available within current "
            "permissions."
        ),
    },
    "merge.used": {"ru": "Учтено проверок: {count}", "en": "Inspections counted: {count}"},
    "spaces.all_people": {"ru": "Все люди", "en": "All people"},
    "spaces.back": {"ru": "Пространства и доступы", "en": "Spaces & access"},
    "spaces.menu": {"ru": "Действия с пространством", "en": "Space actions"},
    "spaces.create_auto": {
        "ru": "Выберите страну. Название и международный код определятся автоматически.",
        "en": ("Choose a country. Its name and international code are assigned automatically."),
    },
    "spaces.country_invalid": {
        "ru": "Выберите одну страну из справочника.",
        "en": "Choose one country from the directory.",
    },
    "spaces.country_collision": {
        "ru": (
            "Международный код уже занят другим пространством. Создание "
            "остановлено; существующие коды сохранены."
        ),
        "en": (
            "The international code is already used by another space. Creation "
            "stopped; existing codes are unchanged."
        ),
    },
    "merge.open": {"ru": "Объединить с другим…", "en": "Merge with another space…"},
    "merge.effect": {
        "ru": (
            "Все участники обеих команд получат доступ ко всем странам итогового "
            "пространства в рамках своей роли. Каждый администратор сможет "
            "управлять всей общей командой. Отдельные права по прежним "
            "пространствам не сохраняются."
        ),
        "en": (
            "Members of both teams will access every country in the resulting space"
            " according to their role. Every administrator will manage the entire "
            "combined team. Separate permissions for the former spaces will not "
            "remain."
        ),
    },
    "merge.target": {"ru": "Останется рабочим", "en": "Space to keep"},
    "merge.source": {"ru": "Пространство, которое войдёт в него", "en": "Space to absorb"},
    "merge.key": {"ru": "Итоговое подключение модели", "en": "Resulting model connection"},
    "merge.key_target": {"ru": "Ключ целевого пространства", "en": "Keep the target space key"},
    "merge.key_source": {"ru": "Ключ исходного пространства", "en": "Use the source space key"},
    "merge.key_none": {"ru": "Без подключения модели", "en": "No model connection"},
    "merge.inspections": {
        "ru": "Итоговый лимит проверок на пиццерию",
        "en": "Resulting inspection limit per unit",
    },
    "merge.spend": {
        "ru": "Итоговый месячный потолок оплаты УК, USD",
        "en": "Resulting monthly HQ funding cap, USD",
    },
    "merge.policy_hint": {
        "ru": (
            "Укажите каждый лимит числом или отметьте «Без лимита». Использование "
            "не обнуляется; оплата УК после объединения выключена и требует "
            "отдельного разрешения."
        ),
        "en": (
            "Enter each limit as a number, or select Unlimited. Existing usage is "
            "retained; HQ funding is off after merging and requires a separate "
            "grant."
        ),
    },
    "merge.preview": {"ru": "Предварительный результат объединения", "en": "Merge preview"},
    "merge.failed": {
        "ru": (
            "Объединение не выполнено. Проверьте выбор, конфликты и актуальность "
            "предварительного результата; откройте его заново. Изменения не "
            "сохранены."
        ),
        "en": (
            "The merge was not performed. Check your choices, conflicts and preview"
            " freshness, then create a new preview. No changes were saved."
        ),
    },
    "merge.countries": {"ru": "Страны после объединения", "en": "Countries after merging"},
    "merge.history": {
        "ru": (
            "Проверок в общей истории: {count}. Идентификаторы, авторство и оценки "
            "сохраняются. Источник закроется; его адрес будет вести к результату с "
            "проверкой прав."
        ),
        "en": (
            "Inspections in the combined history: {count}. Identifiers, authors and"
            " scores are retained. The source will close; its address will lead to "
            "the result after an access check."
        ),
    },
    "merge.no_hq": {"ru": "Автоматической оплаты УК не будет", "en": "No automatic HQ funding"},
    "merge.choice.target": {"ru": "Выбран ключ цели", "en": "Target key selected"},
    "merge.choice.source": {"ru": "Выбран ключ источника", "en": "Source key selected"},
    "merge.choice.none": {"ru": "Выбрано отсутствие модели", "en": "No model selected"},
    "merge.limits": {"ru": "Лимиты", "en": "Limits"},
    "merge.unlimited": {"ru": "Без лимита", "en": "Unlimited"},
    "merge.final_policy": {
        "ru": (
            "После объединения: {inspections} проверок на пиццерию; потолок УК — "
            "{spend} USD в месяц."
        ),
        "en": ("After merging: {inspections} inspections per unit; HQ cap: {spend} USD per month."),
    },
    "merge.usage": {
        "ru": (
            "Использование с начала месяца UTC по прежним пространствам, владельцу "
            "оплаты и модели (входные/выходные токены, секунды аудио). История и "
            "плательщик сохраняются; счётчики не обнуляются."
        ),
        "en": (
            "Usage since the start of the UTC month by original space, payer and "
            "model (input/output tokens, audio seconds). History and payer are "
            "retained; counters are not reset."
        ),
    },
    "merge.blocked": {"ru": "Объединение заблокировано", "en": "Merge blocked"},
    "merge.conflict": {
        "ru": (
            "Требуется отдельное разрешение конфликта: {subject}. Никакие данные не переносятся."
        ),
        "en": ("This conflict requires separate resolution: {subject}. No data will be moved."),
    },
    "merge.direction": {
        "ru": "Для подтверждения введите {direction}",
        "en": "Type {direction} to confirm",
    },
    "merge.accept": {
        "ru": (
            "Подтверждаю общий охват, полномочия администраторов, выбранный ключ, "
            "плательщика и лимиты; прежние входы команды источника будут закрыты."
        ),
        "en": (
            "I confirm combined access, administrator permissions, the selected "
            "key, payer and limits; the source team's existing sign-ins will be "
            "closed."
        ),
    },
    "merge.confirm": {"ru": "Подтвердить объединение", "en": "Confirm merge"},
}
