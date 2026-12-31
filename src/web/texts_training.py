"""Тексты экрана «Обучение» (D578, #906): фильтры, плитки, списки, пустое состояние.

Отдельным модулем, как у «Стран» (`texts_country.py`): `texts.py` уже длиннее предела
файла. Сливаются в общий каталог (`texts.TEXTS`) — `t()` знает один словарь.
"""

from __future__ import annotations

TRAINING_TEXTS: dict[str, dict[str, str]] = {
    "section.training.title": {"ru": "Обучение", "en": "Training"},
    "training.network": {"ru": "Все страны", "en": "All countries"},
    "training.title": {"ru": "Обучение", "en": "Training"},
    "training.filter.country": {"ru": "Страна", "en": "Country"},
    "training.filter.unit": {"ru": "Пиццерия", "en": "Pizzeria"},
    "training.filter.all_units": {"ru": "Все пиццерии", "en": "All pizzerias"},
    "training.rail.units": {"ru": "пиццерий: {n}", "en": "pizzerias: {n}"},
    "training.asof": {"ru": "Данные на {date}", "en": "Data as of {date}"},
    "training.asof.hint": {
        "ru": "Состояние на день последней загрузки из iSpring; обновляется раз в сутки.",
        "en": "State on the day of the last iSpring load; refreshed once a day.",
    },
    "training.tile.trained": {"ru": "Обученность", "en": "Trained"},
    "training.tile.trained_sub": {
        "ru": "завершено {done} из {total} курсов",
        "en": "{done} of {total} courses completed",
    },
    "training.tile.trained_hint": {
        "ru": "Завершённые курсы к назначенным: из сумм, а не среднее по пиццериям.",
        "en": "Completed courses over assigned ones: from sums, not an average of pizzerias.",
    },
    "training.tile.people": {"ru": "Полностью обучены", "en": "Fully trained"},
    "training.tile.people_sub": {
        "ru": "{done} из {total} сотрудников",
        "en": "{done} of {total} employees",
    },
    "training.tile.people_hint": {
        "ru": "Сотрудники, у которых завершено всё назначенное. Имён и списков людей не храним.",
        "en": "Employees who completed everything assigned. No names or people lists are stored.",
    },
    "training.tile.overdue": {"ru": "Просрочено", "en": "Overdue"},
    "training.tile.overdue_sub": {
        "ru": "назначений с истёкшим сроком",
        "en": "past-due assignments",
    },
    "training.tile.overdue_hint": {
        "ru": "Назначения с истёкшим сроком, которые не завершены.",
        "en": "Assignments past their due date that are not completed.",
    },
    "training.tile.time": {"ru": "Среднее время на курс", "en": "Average time per course"},
    "training.tile.time_sub": {
        "ru": "по {n} завершённым с данными о времени",
        "en": "over {n} completed with time data",
    },
    "training.tile.time_hint": {
        "ru": "Только завершённые курсы, по которым iSpring отдаёт время.",
        "en": "Completed courses only, where iSpring reports time spent.",
    },
    "training.tile.pass": {"ru": "Сдали тест", "en": "Passed the test"},
    "training.tile.pass_sub": {
        "ru": "по {n} попыткам с итогом",
        "en": "over {n} attempts with a result",
    },
    "training.tile.pass_hint": {
        "ru": "Сдали / (сдали + не сдали); курсы без теста не считаются.",
        "en": "Passed / (passed + failed); courses without a test are not counted.",
    },
    "training.role.pizzamaker": {"ru": "Пиццамейкер", "en": "Pizza maker"},
    "training.role.cashier": {"ru": "Кассир", "en": "Cashier"},
    "training.role.doughmaker": {"ru": "Тестомейкер", "en": "Dough maker"},
    "training.role.courier": {"ru": "Курьер", "en": "Courier"},
    "training.role.shift": {"ru": "Менеджер смены", "en": "Shift supervisor"},
    "training.role.store": {"ru": "Управляющий", "en": "Store manager"},
    "training.kb.pizzamaker": {
        "ru": "Training of a Pizza Maker and Cashier",
        "en": "Training of a Pizza Maker and Cashier",
    },
    "training.kb.cashier": {
        "ru": "Training of a Pizza Maker and Cashier",
        "en": "Training of a Pizza Maker and Cashier",
    },
    "training.kb.doughmaker": {"ru": "Universal Staff Training", "en": "Universal Staff Training"},
    "training.kb.courier": {"ru": "Courier Training", "en": "Courier Training"},
    "training.kb.shift": {"ru": "Shift Supervisor Training", "en": "Shift Supervisor Training"},
    "training.kb.store": {"ru": "Store Manager Training", "en": "Store Manager Training"},
    "training.kb.kicker.login": {"ru": "Начать отсюда", "en": "Start here"},
    "training.kb.kicker.pizzamaker": {"ru": "Пиццамейкер · Кассир", "en": "Pizza maker · Cashier"},
    "training.kb.kicker.universal": {"ru": "Универсал", "en": "Universal"},
    "training.kb.kicker.courier": {"ru": "Курьер", "en": "Courier"},
    "training.kb.kicker.shift": {"ru": "Менеджер смены", "en": "Shift supervisor"},
    "training.kb.kicker.store": {"ru": "Управляющий", "en": "Store manager"},
    "training.kb.title.login": {
        "ru": "Online Courses for Store Staff: How to Find and Log in",
        "en": "Online Courses for Store Staff: How to Find and Log in",
    },
    "training.kb.title.pizzamaker": {
        "ru": "Training of a Pizza Maker and Cashier",
        "en": "Training of a Pizza Maker and Cashier",
    },
    "training.kb.title.universal": {
        "ru": "Universal Staff Training",
        "en": "Universal Staff Training",
    },
    "training.kb.title.courier": {"ru": "Courier Training", "en": "Courier Training"},
    "training.kb.title.shift": {
        "ru": "Shift Supervisor Training",
        "en": "Shift Supervisor Training",
    },
    "training.kb.title.store": {"ru": "Store Manager Training", "en": "Store Manager Training"},
    "training.block.kb": {"ru": "Материалы для обучения", "en": "Training materials"},
    "training.block.kb_hint": {
        "ru": "статьи базы знаний — отправить управляющему вместе с цифрами",
        "en": "knowledge base articles to send to the store manager along with the figures",
    },
    "training.block.matrix_hint": {
        "ru": "обученность по должностям; клик по строке — внутрь",
        "en": "trained share by position; click a row to drill down",
    },
    "training.block.roles": {"ru": "Должности", "en": "Positions"},
    "training.block.roles_hint": {
        "ru": "назначено → начали → завершили",
        "en": "assigned → started → completed",
    },
    "training.legend.done": {"ru": "завершили", "en": "completed"},
    "training.legend.started": {"ru": "начали, не завершили", "en": "started, not completed"},
    "training.legend.not_started": {"ru": "не начали", "en": "not started"},
    "training.norms": {
        "ru": "Норма: от 80% — хорошо, 60–79% — внимание, ниже 60% — плохо",
        "en": "Norm: 80%+ good, 60–79% watch, below 60% poor",
    },
    "training.col.all": {"ru": "Все курсы", "en": "All courses"},
    "training.col.not_started": {"ru": "Не начали", "en": "Not started"},
    "training.col.role": {"ru": "Должность", "en": "Position"},
    "training.col.funnel": {"ru": "Назначено → завершили", "en": "Assigned → completed"},
    "training.col.article": {"ru": "Материал", "en": "Material"},
    "training.total": {"ru": "итог", "en": "total"},
    "training.people_note": {
        "ru": "Имён в Децимусе нет (персональные данные остаются в iSpring). Кого подтолкнуть — "
        "смотрите в отчёте iSpring по пиццерии с фильтром «не начат».",
        "en": "Decimus keeps no names (personal data stays in iSpring). To see who to nudge, "
        "open the iSpring report for the pizzeria filtered by “not started”.",
    },
    "training.tile.active": {"ru": "Активность", "en": "Activity"},
    "training.tile.active_sub": {"ru": "начали {n}", "en": "{n} started"},
    "training.tile.active_hint": {
        "ru": "Начали / назначено: всё, кроме статуса «не начат». Ранний сигнал — обученность "
        "растёт вслед за ней.",
        "en": "Started / assigned: everything except “not started”. An early signal — the "
        "trained share follows it.",
    },
    "training.tile.not_started": {"ru": "Не начали", "en": "Not started"},
    "training.tile.not_started_sub": {"ru": "назначений", "en": "assignments"},
    "training.tile.not_started_hint": {
        "ru": "Назначено, но курс ни разу не открыт (статус iSpring «не начат»).",
        "en": "Assigned but never opened (iSpring status “not started”).",
    },
    "training.tile.stuck": {"ru": "Начали, не завершили", "en": "Started, not completed"},
    "training.tile.stuck_sub": {"ru": "назначений", "en": "assignments"},
    "training.tile.stuck_hint": {
        "ru": "Курс открыт, но не завершён: застряли на середине.",
        "en": "Opened but not completed: stuck midway.",
    },
    "training.tile.below": {"ru": "Ниже 60%", "en": "Below 60%"},
    "training.tile.below_sub": {"ru": "строк списка ниже нормы", "en": "rows below the norm"},
    "training.tile.below_hint": {
        "ru": "Сколько стран или пиццерий списка с обученностью ниже 60% — из всех, где есть "
        "назначения.",
        "en": "How many countries or pizzerias in the list are below 60% trained, out of those "
        "with assignments.",
    },
    "training.tile.place": {"ru": "Место в стране", "en": "Place in country"},
    "training.tile.place_sub": {"ru": "по обученности", "en": "by trained share"},
    "training.tile.place_hint": {
        "ru": "Место пиццерии среди пиццерий страны по обученности; 1 — лучшая.",
        "en": "The pizzeria's rank among the country's pizzerias by trained share; 1 is best.",
    },
    "training.dur.min": {"ru": "{n} мин", "en": "{n} min"},
    "training.dur.hour": {"ru": "{h} ч {m} мин", "en": "{h} h {m} min"},
    "training.block.countries": {
        "ru": "Страны — с низшей оценкой сверху",
        "en": "Countries — lowest score first",
    },
    "training.block.units": {
        "ru": "Пиццерии — с низшей оценкой сверху",
        "en": "Pizzerias — lowest score first",
    },
    "training.block.courses": {"ru": "Курсы", "en": "Courses"},
    "training.block.courses_hint": {
        "ru": "по числу назначений",
        "en": "by number of assignments",
    },
    "training.block.courses_cut": {
        "ru": "Показаны {shown} из {total}",
        "en": "Showing {shown} of {total}",
    },
    "training.col.name": {"ru": "Название", "en": "Name"},
    "training.col.trained": {"ru": "Обученность", "en": "Trained"},
    "training.col.assigned": {"ru": "Назначено", "en": "Assigned"},
    "training.col.completed": {"ru": "Завершено", "en": "Completed"},
    "training.col.overdue": {"ru": "Просрочено", "en": "Overdue"},
    "training.col.time": {"ru": "Время", "en": "Time"},
    "training.nothing": {
        "ru": "У выбранного нет назначенных курсов.",
        "en": "The selection has no assigned courses.",
    },
    "training.lost.title": {"ru": "Не сопоставлены", "en": "Not matched"},
    "training.lost.hint": {
        "ru": "Подразделения iSpring, которые не нашлись среди пиццерий рейтингов: в цифры "
        "страны и сети не входят",
        "en": "iSpring departments with no pizzeria in the ratings: not included in country "
        "and network figures",
    },
    "training.empty.title": {
        "ru": "Данные из iSpring ещё не загружены",
        "en": "iSpring data is not loaded yet",
    },
    "training.empty.text": {
        "ru": "Загрузка идёт раз в сутки, как только заданы ключи iSpring. После первой "
        "загрузки здесь появятся страны и пиццерии.",
        "en": "The load runs once a day as soon as the iSpring keys are set. After the first "
        "load, countries and pizzerias will appear here.",
    },
    "training.empty.keys": {
        "ru": "Ключи iSpring ставятся на экране «Ключи и API»",
        "en": "The iSpring keys are set on the Keys & API screen",
    },
    "training.empty.keys_open": {"ru": "Открыть «Ключи и API»", "en": "Open Keys & API"},
    "training.empty.ask": {
        "ru": "Ключи ставит главный администратор.",
        "en": "The keys are set by the main administrator.",
    },
    "training.failed": {
        "ru": "Данные об обучении сейчас не прочитались. Попробуйте позже.",
        "en": "Training data could not be read right now. Try again later.",
    },
}
