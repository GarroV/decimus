"""Ключи моделей и плательщик пространства: RU/EN, без значений секретов."""

TEXTS = {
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
        "ru": "Ключ модели OpenAI",
        "en": "OpenAI model key",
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
            "Вызовы оплачиваются с вашего счёта OpenAI. Балансом и бюджетом вы управляете в "
            "OpenAI. Лимит УК к вашему ключу не применяется."
        ),
        "en": (
            "Requests are billed to your OpenAI account. Manage your balance and budget "
            "in OpenAI. The management company's limit does not apply to your key."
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
        "ru": "Создать API key в OpenAI",
        "en": "Create an OpenAI API key",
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
        "ru": "Ключ проверен и сохранён. Оплата теперь идёт по вашему счёту OpenAI.",
        "en": "Key verified and saved. Requests now use your OpenAI account.",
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
        "ru": "OpenAI не принял ключ. Проверьте его в своём кабинете OpenAI.",
        "en": "OpenAI rejected the key. Check it in your OpenAI account.",
    },
    "space_key.invalid": {
        "ru": "Вставьте API key без пробелов.",
        "en": "Enter an API key without spaces.",
    },
    "space_key.probe.ok": {
        "ru": "OpenAI принял ключ",
        "en": "OpenAI accepted the key",
    },
    "space_key.probe.rejected": {
        "ru": "Ключ не работает: OpenAI его отклонил",
        "en": "Key is not working: OpenAI rejected it",
    },
    "space_key.probe.unavailable": {
        "ru": (
            "Проверить подключение не удалось. Возможны ограничения баланса или временный "
            "сбой OpenAI."
        ),
        "en": (
            "Could not verify the connection. Check your balance or try again after an "
            "OpenAI outage."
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
            "кабинете OpenAI Usage."
        ),
        "en": (
            "These are estimates from the model price table. Check exact charges and your "
            "budget in OpenAI Usage."
        ),
    },
    "space_key.hq_cap": {
        "ru": "Лимит расхода на ключе УК",
        "en": "Spending limit on the company key",
    },
}
