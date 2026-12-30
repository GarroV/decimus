"""Ключи моделей и плательщик пространства: RU/EN, без значений секретов."""

TEXTS = {
    "connections.save": {"ru": "Сохранить подключение", "en": "Save connection"},
    "connections.disabled": {"ru": "Выключено", "en": "Disabled"},
    "connections.add": {"ru": "Добавить подключение", "en": "Add connection"},
    "connections.label": {"ru": "Название", "en": "Label"},
    "connections.priority": {"ru": "Порядок (меньше — раньше)", "en": "Order (lowest first)"},
    "connections.enabled": {"ru": "Включено", "en": "Enabled"},
    "connections.order": {
        "ru": "Ключи вызываются по порядку. Укажите OpenAI №1, №2, №3, затем Anthropic. "
        "Общий бюджет проекта может быть одинаковым у нескольких ключей. "
        "Голос требует OpenAI; Anthropic не заменяет расшифровку или эмбеддинги.",
        "en": "Keys are tried in order. Place OpenAI #1, #2, #3 before Anthropic. "
        "Several keys may share a project budget. "
        "Voice requires OpenAI; Anthropic does not replace transcription or embeddings.",
    },
    "connections.replace": {
        "ru": "Пустое поле сохраняет прежний ключ. Новый ключ заменяет только это подключение.",
        "en": "Leave blank to retain the key. A new key replaces only this connection.",
    },
    "connections.models_ok": {
        "ru": "Проверка списка моделей подтверждает доступ к API, но не генерацию и не баланс.",
        "en": "A models-list check confirms API access, not generation or available credit.",
    },
    "connections.state.unchecked": {"ru": "Не проверено", "en": "Unchecked"},
    "connections.state.models_ok": {"ru": "API доступен", "en": "API accessible"},
    "connections.state.generation_ok": {"ru": "Генерация успешна", "en": "Generation succeeded"},
    "connections.state.auth": {"ru": "Ключ отклонён", "en": "Key rejected"},
    "connections.state.quota": {"ru": "Квота исчерпана", "en": "Quota exhausted"},
    "connections.state.rate": {"ru": "Ограничение частоты", "en": "Rate limited"},
    "connections.state.network": {"ru": "Связь недоступна", "en": "Connection unavailable"},
    "space_key.overview": {"ru": "Ключи и пилоты пространств", "en": "Space keys and pilots"},
    "space_key.pilot_until": {"ru": "Пилот до {date}", "en": "Pilot through {date}"},
    "space_key.pilot_off": {"ru": "Пилот выключен", "en": "Pilot disabled"},
    "space_key.cost_estimate": {"ru": "оценка", "en": "estimate"},
    "space_key.ai.required": {
        "ru": "Нужен ключ модели пространства.",
        "en": "A space provider key is required.",
    },
    "space_key.ai.expired": {
        "ru": "Пилот на ключе УК завершён. Нужен собственный ключ модели.",
        "en": "The company-funded pilot has ended. Connect your own provider key.",
    },
    "space_key.ai.rejected": {
        "ru": "Провайдер отклонил ключ пространства.",
        "en": "The provider rejected the space key.",
    },
    "space_key.ai.unavailable": {
        "ru": "Не удалось проверить настройки ключа пространства.",
        "en": "Space key settings could not be checked.",
    },
    "space_key.ai.manage": {"ru": "Настроить ключ", "en": "Set up key"},
    "space_key.ai.contact": {
        "ru": "Обратитесь к администратору пространства.",
        "en": "Contact your space administrator.",
    },
    "space_key.until": {"ru": "Пилот действует до", "en": "Pilot ends on"},
    "space_key.until_note": {
        "ru": (
            "Включая выбранный день по UTC. Пусто — без срока. "
            "После этой даты оплата УК отключится."
        ),
        "en": (
            "Through this UTC date. Leave blank for no end date. Company funding stops afterwards."
        ),
    },
    "space_key.until_invalid": {
        "ru": "Укажите корректную дату окончания пилота.",
        "en": "Enter a valid pilot end date.",
    },
    "space_key.expired": {
        "ru": "Пилот на ключе УК закончился {date}. Для ИИ нужен собственный ключ.",
        "en": "The company-funded pilot ended on {date}. AI requires your own key.",
    },
    "space_key.ending": {
        "ru": "Пилот на ключе УК заканчивается {date}. Подключите собственный ключ заранее.",
        "en": "The company-funded pilot ends on {date}. Connect your own key in advance.",
    },
} | {
    "space_key.hq_owner_note": {
        "ru": "Вызовы оплачиваются со счёта управляющей компании.",
        "en": "Requests are billed to the management company account.",
    },
    "space_key.hq_env": {
        "ru": "Ключ УК настроен на площадке. Заменить его можно здесь.",
        "en": "The company key is configured on the server. You can replace it here.",
    },
    "space_key.security": {
        "ru": "Безопасность учётки",
        "en": "Account security",
    },
    "space_key.title": {
        "ru": "Ключ модели",
        "en": "Model key",
    },
    "space_key.own": {
        "ru": "Собственный ключ подключён",
        "en": "Your own key is connected",
    },
    "space_key.hq": {
        "ru": "Используется ключ управляющей компании",
        "en": "Using the management company's key",
    },
    "space_key.none": {
        "ru": "Ключ не подключён",
        "en": "No key connected",
    },
    "space_key.unavailable": {
        "ru": "Настройки ключа недоступны. Обновите страницу.",
        "en": "Key settings are unavailable. Reload the page.",
    },
    "space_key.own_note": {
        "ru": (
            "Вызовы оплачиваются с вашего счёта провайдера. Балансом и бюджетом вы управляете в "
            "OpenAI. Лимит УК к вашему ключу не применяется."
        ),
        "en": (
            "Requests are billed to your provider account. Manage your balance and budget "
            "with your provider. The management company's limit does not apply to your key."
        ),
    },
    "space_key.hq_note": {
        "ru": (
            "УК разрешила этому пространству использовать свой ключ в пределах "
            "установленного лимита."
        ),
        "en": (
            "The management company has allowed this space to use its key within the "
            "configured limit."
        ),
    },
    "space_key.none_note": {
        "ru": (
            "Подключите ключ, чтобы использовать ИИ. Ручное ведение проверки доступно без ключа."
        ),
        "en": "Connect a key to use AI. Manual inspections remain available without a key.",
    },
    "space_key.fallback_note": {
        "ru": (
            "При ошибке своего ключа перехода на ключ УК нет. Удаление ключа также не "
            "включает оплату УК."
        ),
        "en": (
            "A failed own key never falls back to the management company's key. Removing "
            "your key does not enable company funding either."
        ),
    },
    "space_key.changed": {
        "ru": "Заменён {date} · {by}",
        "en": "Updated {date} · {by}",
    },
    "space_key.input": {
        "ru": "Новый API key",
        "en": "New API key",
    },
    "space_key.save": {
        "ru": "Проверить и сохранить",
        "en": "Verify and save",
    },
    "space_key.check": {
        "ru": "Проверить подключение",
        "en": "Check connection",
    },
    "space_key.remove": {
        "ru": "Удалить ключ",
        "en": "Remove key",
    },
    "space_key.remove_confirm": {
        "ru": (
            "Удалить ключ? ИИ станет недоступен, пока вы не подключите новый ключ или УК "
            "явно не разрешит свой."
        ),
        "en": (
            "Remove this key? AI will be unavailable until you connect a new key or the "
            "management company explicitly authorizes its key."
        ),
    },
    "space_key.get": {
        "ru": "Создать API key у провайдера",
        "en": "Create a provider API key",
    },
    "space_key.usage": {
        "ru": "Посмотреть расход",
        "en": "View usage",
    },
    "space_key.funding": {
        "ru": "Доступ к ключу УК",
        "en": "Company-key access",
    },
    "space_key.allow": {
        "ru": "Разрешить этому пространству ключ УК",
        "en": "Allow this space to use the company key",
    },
    "space_key.allow_note": {
        "ru": (
            "Только главный администратор управляет допуском. Новым пространствам доступ "
            "не выдаётся автоматически."
        ),
        "en": (
            "Only the main administrator controls this access. New spaces are not "
            "authorized automatically."
        ),
    },
    "space_key.apply": {
        "ru": "Сохранить допуск",
        "en": "Save access",
    },
    "space_key.confirm_note": {
        "ru": (
            "Изменение ключа требует двухэтапного входа и его свежего подтверждения. Сам "
            "ключ после сохранения не показывается."
        ),
        "en": (
            "Key changes require two-step sign-in and recent confirmation. The full key "
            "is never shown after saving."
        ),
    },
    "space_key.saved": {
        "ru": "Ключ проверен и сохранён. Оплата теперь идёт по вашему счёту провайдера.",
        "en": "Key verified and saved. Requests now use your provider account.",
    },
    "space_key.removed": {
        "ru": "Ключ удалён. Доступ к ключу УК не включён.",
        "en": "Key removed. Company-key access has not been enabled.",
    },
    "space_key.funding_saved": {
        "ru": "Допуск к ключу УК сохранён.",
        "en": "Company-key access saved.",
    },
    "space_key.rejected": {
        "ru": "Провайдер не принял ключ. Проверьте его в своём кабинете провайдера.",
        "en": "The provider rejected the key. Check it in your provider account.",
    },
    "space_key.invalid": {
        "ru": "Вставьте API key без пробелов.",
        "en": "Enter an API key without spaces.",
    },
    "space_key.probe.ok": {
        "ru": "Провайдер принял ключ",
        "en": "The provider accepted the key",
    },
    "space_key.probe.rejected": {
        "ru": "Ключ не работает: OpenAI его отклонил",
        "en": "Key is not working: The provider rejected it",
    },
    "space_key.probe.unavailable": {
        "ru": (
            "Проверить подключение не удалось. Возможны ограничения баланса или временный "
            "сбой провайдера."
        ),
        "en": (
            "Could not verify the connection. Check your balance or try again after an "
            "provider outage."
        ),
    },
    "space_key.probe.none": {
        "ru": "Эта версия ключа ещё не проверена",
        "en": "This key version has not been checked yet",
    },
    "space_key.checked": {
        "ru": "Проверено {date}",
        "en": "Checked {date}",
    },
    "space_key.factor": {
        "ru": (
            "Для изменения ключа сначала настройте и подтвердите двухэтапный вход в "
            "безопасности учётки."
        ),
        "en": ("Set up and confirm two-step sign-in in account security before changing the key."),
    },
    "space_key.rate": {
        "ru": "Слишком много попыток. Повторите позже.",
        "en": "Too many attempts. Try again later.",
    },
    "space_key.payers": {
        "ru": "Чьим ключом оплачены вызовы",
        "en": "Which account paid for requests",
    },
    "space_key.payer.space": {
        "ru": "Собственный ключ пространства",
        "en": "Space's own key",
    },
    "space_key.payer.hq": {
        "ru": "Ключ управляющей компании",
        "en": "Management company's key",
    },
    "space_key.estimate": {
        "ru": (
            "Здесь оценка расхода по таблице цен модели. Точная сумма и бюджет — в вашем "
            "кабинете провайдера Usage."
        ),
        "en": (
            "These are estimates from the model price table. Check exact charges and your "
            "budget in provider Usage."
        ),
    },
    "space_key.hq_cap": {
        "ru": "Лимит расхода на ключе УК",
        "en": "Spending limit on the company key",
    },
}

TEXTS.update(
    {
        "space_key.changed_by": {"ru": "Изменил: {by}", "en": "Updated by {by}"},
        "space_key.checked_label": {"ru": "Последняя проверка", "en": "Last checked"},
        "space_key.provider": {"ru": "Провайдер", "en": "Provider"},
        "space_key.deepseek_note": {
            "ru": (
                "DeepSeek V4 Pro: только текст; анализ фото и голос здесь недоступны. Фото можно "
                "сохранять как доказательства. Текст запроса передаётся DeepSeek."
            ),
            "en": (
                "DeepSeek V4 Pro: text only; photo analysis and voice are unavailable here. Photos "
                "can still be saved as evidence. Request text is sent to DeepSeek."
            ),
        },
        "space_key.replace_note": {
            "ru": (
                "У пространства одно активное подключение. Сохранение нового провайдера и ключа "
                "заменяет прежние; неактивные ключи не сохраняются. Сначала проверяется новый "
                "ключ; при отказе прежний остаётся."
            ),
            "en": (
                "A space has one active connection. Saving a new provider and key replaces the "
                "previous connection; inactive keys are not retained. The new key is checked "
                "first; rejection preserves the previous connection."
            ),
        },
        "space_key.voice_note": {
            "ru": "Anthropic: текст и фото. Голос недоступен — введите текст.",
            "en": "Anthropic supports text and photos here. Voice is unavailable — enter text.",
        },
    }
)
