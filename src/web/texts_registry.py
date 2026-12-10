"""Тексты раздела «Проверки» в раскладке «список слева, карточка справа».

Отдельным модулем, а не строками в `texts.py`: тот длиннее предела файла.
Сливаются в общий каталог (`texts.TEXTS`). Здесь только то, что появилось с
правой колонкой и периодом; тексты карточки проверки — в `texts.py` (`card.*`,
`accept.*`, `retract.*`, `move.*`), панель берёт их оттуда же.
"""

from __future__ import annotations

_MONTHS: dict[str, dict[str, str]] = {
    "registry.month.1": {"ru": "Январь", "en": "January"},
    "registry.month.2": {"ru": "Февраль", "en": "February"},
    "registry.month.3": {"ru": "Март", "en": "March"},
    "registry.month.4": {"ru": "Апрель", "en": "April"},
    "registry.month.5": {"ru": "Май", "en": "May"},
    "registry.month.6": {"ru": "Июнь", "en": "June"},
    "registry.month.7": {"ru": "Июль", "en": "July"},
    "registry.month.8": {"ru": "Август", "en": "August"},
    "registry.month.9": {"ru": "Сентябрь", "en": "September"},
    "registry.month.10": {"ru": "Октябрь", "en": "October"},
    "registry.month.11": {"ru": "Ноябрь", "en": "November"},
    "registry.month.12": {"ru": "Декабрь", "en": "December"},
}

_PERIOD: dict[str, dict[str, str]] = {
    "registry.period.label": {"ru": "Период", "en": "Period"},
    "registry.period.all": {"ru": "Всё время", "en": "All time"},
    "registry.period.this_month": {"ru": "Этот месяц", "en": "This month"},
    "registry.period.last_month": {"ru": "Прошлый месяц", "en": "Last month"},
    "registry.period.this_year": {"ru": "Этот год", "en": "This year"},
    "registry.period.last_year": {"ru": "Прошлый год", "en": "Last year"},
    "registry.period.custom": {"ru": "Произвольный период", "en": "Custom period"},
    "registry.period.pick_end": {
        "ru": "Выберите конец периода",
        "en": "Pick the end of the period",
    },
    "registry.period.pick_start": {
        "ru": "Выберите начало периода",
        "en": "Pick the start of the period",
    },
    "registry.period.prev_month": {"ru": "Предыдущий месяц", "en": "Previous month"},
    "registry.period.next_month": {"ru": "Следующий месяц", "en": "Next month"},
    "registry.weekdays": {"ru": "Пн Вт Ср Чт Пт Сб Вс", "en": "Mo Tu We Th Fr Sa Su"},
    "registry.period.from": {"ru": "С", "en": "From"},
    "registry.period.to": {"ru": "По", "en": "To"},
    "registry.period.apply": {"ru": "Применить", "en": "Apply"},
    "registry.period.quick": {"ru": "Быстрый выбор", "en": "Quick pick"},
    "registry.period.prev": {"ru": "Предыдущий период", "en": "Previous period"},
    "registry.period.next": {"ru": "Следующий период", "en": "Next period"},
    "registry.period.empty.title": {
        "ru": "За этот период проверок нет",
        "en": "No inspections in this period",
    },
    "registry.period.empty.text": {
        "ru": "Листните стрелкой назад или откройте всё время.",
        "en": "Step back with the arrow or show all time.",
    },
}

_BAR: dict[str, dict[str, str]] = {
    "registry.search": {"ru": "Пиццерия", "en": "Pizzeria"},
    "registry.search.apply": {"ru": "Найти", "en": "Search"},
    "registry.filter.reset": {"ru": "Сбросить", "en": "Reset"},
    "registry.filters.title": {"ru": "Отбор", "en": "Filters"},
    "registry.rail.inspections": {"ru": "проверок: {n}", "en": "inspections: {n}"},
    "registry.rail.none": {"ru": "проверок за период нет", "en": "no inspections in the period"},
    "registry.head.period": {"ru": "Период: {period}", "en": "Period: {period}"},
    "registry.accepted.title": {"ru": "Принятые", "en": "Accepted"},
    "registry.accepted.hint": {"ru": "Новые сверху.", "en": "Newest first."},
    "registry.accepted.of_total": {"ru": "{shown} из {total}", "en": "{shown} of {total}"},
    "registry.accepted.limit_note": {
        "ru": "Показаны последние {n} из {total} — сузьте период или отбор",
        "en": "Showing the latest {n} of {total} — narrow the period or filters",
    },
    "registry.unchecked.label": {
        "ru": "Пиццерии без проверки",
        "en": "Pizzerias without inspection",
    },
    "registry.unchecked.apply": {"ru": "Применить", "en": "Apply"},
}

_PANEL: dict[str, dict[str, str]] = {
    "registry.drawer.title": {"ru": "Проверка", "en": "Inspection"},
    "registry.panel.pick_title": {"ru": "Выберите проверку", "en": "Pick an inspection"},
    "registry.panel.pick_text": {
        "ru": "Карточка откроется здесь: оценка, потери по блокам, записи и действия.",
        "en": "The card opens here: score, losses by block, findings and actions.",
    },
    "registry.panel.missing.title": {
        "ru": "Такой проверки нет",
        "en": "No such inspection",
    },
    "registry.panel.missing.text": {
        "ru": "Её нет в вашем охвате или ссылка устарела. Выберите проверку в списке.",
        "en": "It is outside your reach or the link is out of date. Pick one from the list.",
    },
    "registry.panel.failed.title": {
        "ru": "Карточка сейчас не открылась",
        "en": "The card did not open just now",
    },
    "registry.panel.failed.text": {
        "ru": "База не ответила на запрос карточки. Список жив; откройте проверку ещё раз.",
        "en": "The database did not answer for the card. The list works; try opening it again.",
    },
    "registry.panel.score": {"ru": "Итог", "en": "Total"},
    "registry.panel.facts": {"ru": "Проверка", "en": "Inspection"},
    "registry.panel.date": {"ru": "Дата обхода", "en": "Visit date"},
    "registry.panel.kind": {"ru": "Вид", "en": "Kind"},
    "registry.panel.checklist": {"ru": "Чек-лист", "en": "Checklist"},
    "registry.panel.retry": {"ru": "Повторить", "en": "Try again"},
    "registry.panel.net_error": {
        "ru": "Не удалось связаться с сервером. Попробуйте ещё раз.",
        "en": "Could not reach the server. Please try again.",
    },
}

# «Где нужно проверить» (D399; с «Главной» на «Проверки» в D418, оттуда в «Календарь» в D466).
_TOCHECK: dict[str, dict[str, str]] = {
    "registry.tocheck.title": {"ru": "Где не проведено", "en": "Not inspected yet"},
    "registry.tocheck.hint": {
        "ru": "Нет проверок за период: ни разу не проверенные — первыми, затем ждущие дольше.",
        "en": "No inspections in the period: never inspected first, then waiting longest.",
    },
    "registry.tocheck.last": {"ru": "последняя {date}", "en": "last {date}"},
    "registry.tocheck.never": {"ru": "ни разу не проверяли", "en": "never inspected"},
    "registry.tocheck.empty": {
        "ru": "За этот период везде проверено.",
        "en": "Every unit has an inspection in this period.",
    },
    "registry.tocheck.failed": {
        "ru": "Список не загрузился: база не ответила. Обновите страницу.",
        "en": "The list did not load: the database did not answer. Reload the page.",
    },
}

# Сетка «Календаря» (D497): дни недели с понедельника, клетка дня, пустой месяц.
_CALENDAR: dict[str, dict[str, str]] = {
    "calendar.period.next_month": {"ru": "Следующий месяц", "en": "Next month"},
    "calendar.wd.1": {"ru": "Пн", "en": "Mon"},
    "calendar.wd.2": {"ru": "Вт", "en": "Tue"},
    "calendar.wd.3": {"ru": "Ср", "en": "Wed"},
    "calendar.wd.4": {"ru": "Чт", "en": "Thu"},
    "calendar.wd.5": {"ru": "Пт", "en": "Fri"},
    "calendar.wd.6": {"ru": "Сб", "en": "Sat"},
    "calendar.wd.7": {"ru": "Вс", "en": "Sun"},
    "calendar.count": {"ru": "проверок: {count}", "en": "inspections: {count}"},
    "calendar.more": {"ru": "ещё {count}", "en": "{count} more"},
    "calendar.empty": {
        "ru": "За этот период проверок нет.",
        "en": "No inspections in this period.",
    },
}

_CHART: dict[str, dict[str, str]] = {
    # --- фильтры одной строкой (D795) ---
    "registry.all_units": {"ru": "Все пиццерии", "en": "All pizzerias"},
    "registry.result.label": {"ru": "Результат", "en": "Result"},
    "registry.result.all": {"ru": "Все", "en": "All"},
    "registry.result.score": {"ru": "С баллом", "en": "With a score"},
    "registry.result.none": {"ru": "Без балла", "en": "Without a score"},
    # --- кнопка и панель «Ждут приёмки» ---
    "registry.review.button": {"ru": "Ждут приёмки", "en": "Awaiting review"},
    "registry.review.banner.title": {
        "ru": "Проверки ждут приёмки",
        "en": "Inspections awaiting acceptance",
    },
    "registry.review.banner.text": {
        "ru": "Эти проверки ещё не приняты и не входят в историю результатов.",
        "en": "These inspections have not been accepted and are not yet included in results.",
    },
    "registry.review.banner.open": {"ru": "Открыть проверки", "en": "Open inspections"},
    # --- итог под графиком ---
    "registry.sum.main": {
        "ru": "проверок: {total}, из них без балла: {unscored} · пиццерий: {units}",
        "en": "inspections: {total}, without a score: {unscored} · pizzerias: {units}",
    },
    "registry.sum.order": {"ru": "новые сверху", "en": "newest first"},
    "registry.sum.avg": {"ru": "средний балл: {avg}", "en": "average score: {avg}"},
    "registry.month.summary": {"ru": "проверок: {n}", "en": "inspections: {n}"},
    "registry.month.avg": {"ru": "средний {avg}", "en": "average {avg}"},
    # --- график ---
    "registry.chart.title": {
        "ru": "Баллы проверок во времени",
        "en": "Inspection scores over time",
    },
    "registry.chart.aria": {"ru": "График баллов проверок", "en": "Chart of inspection scores"},
    "registry.chart.legend.avg": {"ru": "средний балл за месяц", "en": "monthly average"},
    "registry.chart.legend.avg_ref": {"ru": "средний по отбору", "en": "selection average"},
    "registry.chart.legend.good": {"ru": "90 и выше", "en": "90 and above"},
    "registry.chart.legend.mid": {"ru": "80–90", "en": "80–90"},
    "registry.chart.legend.bad": {"ru": "ниже 80", "en": "below 80"},
    "registry.chart.legend.noscore": {"ru": "без балла", "en": "no score"},
    "registry.chart.hint": {
        "ru": (
            "Нажмите на кружок, чтобы открыть проверку. Ромбы внизу — проверки без балла: "
            "визит и дата есть, отчёт — по ссылке."
        ),
        "en": (
            "Click a circle to open the inspection. Diamonds below are inspections without "
            "a score: the visit and date are known, the report is behind the link."
        ),
    },
    "registry.chart.tip_score": {
        "ru": "балл {score}{grade} · нарушений {n}",
        "en": "score {score}{grade} · violations {n}",
    },
    "registry.chart.tip_noscore": {"ru": "без балла · {source}", "en": "no score · {source}"},
    "registry.chart.tip_noscore_plain": {"ru": "без балла", "en": "no score"},
    "registry.chart.hint_diamonds": {
        "ru": (
            "Ромбы — проверки без балла: визит и дата есть, отчёт — по ссылке. "
            "Нажмите на ромб, чтобы открыть проверку."
        ),
        "en": (
            "Diamonds are inspections without a score: the visit and date are known, the "
            "report is behind the link. Click a diamond to open the inspection."
        ),
    },
    "registry.row.source_generic": {"ru": "источник", "en": "source"},
    "registry.source.letter": {"ru": "Письмо", "en": "Letter"},
    "registry.chart.tip_reason": {"ru": "причина: {reason}", "en": "reason: {reason}"},
    # --- строка списка ---
    "registry.row.noscore": {"ru": "без балла", "en": "no score"},
    "registry.row.violations": {"ru": "нарушений: {n}", "en": "violations: {n}"},
    "registry.row.violations_none": {"ru": "без нарушений", "en": "no violations"},
    "registry.row.visit_only": {"ru": "есть запись о визите", "en": "the visit is on record"},
    "registry.row.source_open": {"ru": "{source} ↗", "en": "{source} ↗"},
    "registry.source.decimus": {"ru": "Decimus", "en": "Decimus"},
    "registry.source.legacy": {"ru": "Старый отчёт", "en": "Old report"},
}

REGISTRY_TEXTS: dict[str, dict[str, str]] = {
    **_MONTHS,
    **_PERIOD,
    **_BAR,
    **_PANEL,
    **_TOCHECK,
    **_CALENDAR,
    **_CHART,
}
