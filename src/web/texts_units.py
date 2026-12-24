"""Тексты заведения пиццерии из веб-админки (#437, D233, D240).

Отдельным модулем, а не строками в `texts.py`: тот уже длиннее предела файла.
Сливаются в общий каталог (`texts.TEXTS`) — `t()` знает один словарь. Коды
отказов — из `src/domain/unit_new.py`: экран переводит код, а не текст домена.
"""

from __future__ import annotations

UNIT_TEXTS: dict[str, dict[str, str]] = {
    "unitnew.open": {"ru": "Добавить пиццерию", "en": "Add a pizzeria"},
    "unitnew.title": {"ru": "Новая пиццерия", "en": "New pizzeria"},
    "unitnew.back": {"ru": "К стране", "en": "Back to the country"},
    "unitnew.name": {"ru": "Город и номер", "en": "City and number"},
    "unitnew.name_hint": {
        "ru": "Как называют внутри компании: город и номер. Можно на любом языке — "
        "имя сведётся к английскому, например «Белград 6» станет Belgrade-6.",
        "en": "The way the company names it: city and number. Any language works — "
        "the name is brought to English, e.g. «Белград 6» becomes Belgrade-6.",
    },
    "unitnew.submit": {"ru": "Добавить", "en": "Add"},
    "unitnew.address": {"ru": "Адрес", "en": "Address"},
    "unitnew.partner": {"ru": "Партнёр", "en": "Partner"},
    "unitnew.stage": {"ru": "Стадия", "en": "Stage"},
    "unitnew.opened": {"ru": "Дата открытия", "en": "Opening date"},
    "unitnew.dodo_id": {"ru": "Код Dodo", "en": "Dodo ID"},
    "unitnew.optional": {"ru": "необязательно", "en": "optional"},
    "unitnew.prefill": {"ru": "Подставить из справочника", "en": "Fill in from the directory"},
    "unitnew.dodo_id_tip": {
        "ru": (
            "Идентификатор пиццерии в Dodo IS: 32 знака 0–9 и a–f. По нему она связывается со "
            "справочником и рейтингами."
        ),
        "en": (
            "The pizzeria's identifier in Dodo IS: 32 characters 0–9 and a–f. It links it to the "
            "directory and the ratings."
        ),
    },
    "unitnew.prefill_tip": {
        "ru": (
            "Найти пиццерию по названию в справочнике и заполнить поля её сведениями. Ничего не "
            "сохраняется, пока не нажато «Добавить»."
        ),
        "en": (
            "Look the pizzeria up by name in the directory and fill the fields from it. Nothing is "
            "saved until you press Add."
        ),
    },
    "unitnew.extras_hint": {
        "ru": "Кроме названия всё необязательно. Название есть в справочнике пиццерий — "
        "«Подставить из справочника» заполнит поля его сведениями, а пустые поля при "
        "добавлении добираются оттуда сами. Код Dodo — 32 знака 0–9 и a–f: по нему пиццерия "
        "связывается со справочником и рейтингами.",
        "en": "Everything but the name is optional. If the name is in the pizzeria directory, "
        "«Fill in from the directory» fills the fields from it, and empty fields are completed "
        "from there on adding. Dodo ID is 32 characters 0–9 and a–f: it links the pizzeria to "
        "the directory and the ratings.",
    },
    "unitnew.refused.dodo_id": {
        "ru": "Код Dodo — 32 знака: цифры и буквы a–f.",
        "en": "Dodo ID is 32 characters: digits and letters a–f.",
    },
    "unitnew.refused.stage": {"ru": "Такой стадии нет.", "en": "There is no such stage."},
    "unitnew.refused.opened": {
        "ru": "Дата открытия — в виде ГГГГ-ММ-ДД.",
        "en": "The opening date must look like YYYY-MM-DD.",
    },
    "unitnew.profile_failed": {
        "ru": "Пиццерия добавлена, но адрес и другие сведения в справочник не легли — "
        "добавьте их позже.",
        "en": "The pizzeria was added, but the address and other details did not reach the "
        "directory — add them later.",
    },
    "unitnew.confirm.title": {
        "ru": "Города «{city}» нет в словаре сети",
        "en": "The city «{city}» is not in the network's dictionary",
    },
    "unitnew.confirm.text": {
        "ru": "Пиццерия заведётся как {name} в стране {country}. Если это район или "
        "адрес, а не город, исправьте название.",
        "en": "The pizzeria will be added as {name} in {country}. If this is a district "
        "or an address rather than a city, correct the name.",
    },
    "unitnew.confirm.submit": {
        "ru": "Да, новая пиццерия {name}",
        "en": "Yes, new pizzeria {name}",
    },
    "unitnew.exists": {
        "ru": "Пиццерия {name} в справочнике уже есть.",
        "en": "The pizzeria {name} is already in the directory.",
    },
    "unitnew.exists.open": {"ru": "Открыть её карточку", "en": "Open its card"},
    "unitnew.failed": {
        "ru": "Справочник не ответил, пиццерия не заведена. Попробуйте ещё раз.",
        "en": "The directory did not respond; the pizzeria was not added. Try again.",
    },
    "unitnew.refused.empty": {
        "ru": "Напишите город и номер пиццерии.",
        "en": "Enter the city and the pizzeria's number.",
    },
    "unitnew.refused.too_long": {
        "ru": "Название длиннее {limit} знаков.",
        "en": "The name is longer than {limit} characters.",
    },
    "unitnew.refused.too_long_bytes": {
        "ru": "Название не влезет в имя файла отчёта: больше {limit} байт. В нём много "
        "непростых знаков (эмодзи, нелатинские буквы) — сократите его.",
        "en": "The name does not fit the report file name: over {limit} bytes. It has many "
        "complex characters (emoji, non-Latin letters) — shorten it.",
    },
    "unitnew.refused.need_number": {
        "ru": "В «{typed}» нет номера. Пиццерия называется городом и номером: Belgrade-6.",
        "en": "«{typed}» has no number. A pizzeria is named by city and number: Belgrade-6.",
    },
    "unitnew.refused.other_country": {
        "ru": "{name} — пиццерия другой страны ({country}). Заведите её на экране своей страны.",
        "en": "{name} belongs to another country ({country}). Add it from that country's screen.",
    },
    "unitnew.refused.unknown_country": {
        "ru": "Такой страны в словаре сети нет.",
        "en": "This country is not in the network's dictionary.",
    },
    "unitnew.alias_taken": {
        "ru": "Написание, которым её завели, синонимом не сохранено: его уже занимает другая "
        "пиццерия справочника.",
        "en": "The spelling used to add it was not saved as a synonym: another pizzeria in "
        "the directory already holds it.",
    },
    "unitnew.added": {
        "ru": "Пиццерия {name} добавлена в справочник. Проверок у неё пока нет.",
        "en": "The pizzeria {name} was added to the directory. It has no inspections yet.",
    },
}
