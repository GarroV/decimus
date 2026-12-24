"""Подсказки к статусам и кнопкам карточки проверки (#2173, отзыв 22.10.2026).

Отдельным модулем: `texts.py` уже длиннее предела файла. Сливаются в общий каталог
(`texts.TEXTS`). Подсказка — короткая (всплывашка `[data-tip]` до ~260 px): что делает,
кто может, что увидит партнёр. Сказанное здесь повторяет поведение экрана, а не
обещает нового; правишь поведение — правь и подсказку.
"""

from __future__ import annotations

CARD_HINT_TEXTS: dict[str, dict[str, str]] = {
    "hint.state.review": {
        "ru": (
            "Проверка ждёт вычитки: её подтверждает пространство, чья она, кнопкой «Принять». "
            "После этого она входит в историю сети."
        ),
        "en": (
            "Waiting for proofreading: the workspace that owns it confirms it with Accept. "
            "After that it joins the network history."
        ),
    },
    "hint.state.retracted": {
        "ru": "Проверка отклонена: она вне списков и аналитики, причина записана в истории.",
        "en": (
            "The inspection is rejected: it is out of lists and analytics, the reason is in the "
            "history."
        ),
    },
    "hint.act.accept": {
        "ru": (
            "Подтвердить проверку сразу, без вопросов. Записи больше не правятся, вернуть на "
            "приёмку нельзя."
        ),
        "en": (
            "Confirm the inspection at once. Records can no longer be edited and it cannot go back "
            "to review."
        ),
    },
    "hint.act.move": {
        "ru": (
            "Если ошиблись датой или пиццерией при заведении — поправить. Оценка не меняется, "
            "правка остаётся в истории."
        ),
        "en": (
            "If the date or the pizzeria was entered wrong, correct it. The score stays; the "
            "fix is kept in the history."
        ),
    },
    "hint.act.retract": {
        "ru": (
            "Отклонить проверку с причиной: она уйдёт из списков и аналитики. Партнёру ничего не "
            "отправляется."
        ),
        "en": (
            "Reject the inspection with a reason: it leaves lists and analytics. Nothing is sent to"
            " the partner."
        ),
    },
    "hint.act.pdf": {
        "ru": "Скачать отчёт файлом на выбранном языке. Партнёру он не уходит сам.",
        "en": (
            "Download the report as a file in the chosen language. It is not sent to the partner."
        ),
    },
    "hint.act.letter": {
        "ru": (
            "Собрать письмо партнёру по этой проверке. Отправляет человек из почты, система сама не"
            " пишет."
        ),
        "en": (
            "Build the letter to the partner for this inspection. A person sends it from mail; the "
            "system never sends."
        ),
    },
    "hint.act.plan": {
        "ru": (
            "Запросить у партнёра экшн-план исправлений по этой проверке. Доступно управляющей "
            "компании."
        ),
        "en": (
            "Ask the partner for an action plan for this inspection. Available to the management "
            "company."
        ),
    },
    "hint.act.rx": {
        "ru": (
            "Создать предписание на основе этой проверки. Партнёру оно уйдёт отдельным шагом после "
            "согласования."
        ),
        "en": (
            "Create a compliance notice based on this inspection. It reaches the partner as a "
            "separate step after approval."
        ),
    },
}
