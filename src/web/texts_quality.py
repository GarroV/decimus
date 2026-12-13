"""Тексты экрана «Качество»: фильтры, таблицы, блоки, пояснение, пустые состояния.

Отдельным модулем, как у «Обучения» (`texts_training.py`): `texts.py` уже длиннее предела
файла. Сливаются в общий каталог (`texts.TEXTS`) — `t()` знает один словарь.
"""

from __future__ import annotations

from .texts_quality_explain import QUALITY_EXPLAIN_TEXTS

QUALITY_TEXTS: dict[str, dict[str, str]] = {
    **QUALITY_EXPLAIN_TEXTS,
    "quality.visual.map_zoom": {"ru": "Увеличить диапазон данных", "en": "Zoom to data"},
    "quality.visual.map_full": {"ru": "Полная шкала 0–5", "en": "Full scale 0–5"},
    "quality.visual.switch": {
        "ru": "Представление качества",
        "en": "Quality view",
    },
    "quality.visual.variant.overview": {
        "ru": "Разбор страны",
        "en": "Country analysis",
    },
    "quality.visual.variant.compare": {
        "ru": "Сравнение стран",
        "en": "Compare countries",
    },
    "quality.visual.variant.map": {
        "ru": "Сводка блоков",
        "en": "Area overview",
    },
    "quality.visual.variant.metrics": {
        "ru": "Метрики и методология",
        "en": "Metrics and methodology",
    },
    "quality.metrics.intro": {
        "ru": (
            "Из чего складывается результат: исходные оценки, фактические веса, "
            "охват пиццерий и динамика. Ниже — формулы и правила переноса данных."
        ),
        "en": (
            "How the result is built: source scores, actual weights, pizzeria coverage "
            "and trends. Formulas and carry-forward rules are shown below."
        ),
    },
    "quality.visual.overview_intro": {
        "ru": "Сначала состояние страны, затем причины и пиццерии, которым нужно внимание.",
        "en": "Country health first, followed by the causes and pizzerias needing attention.",
    },
    "quality.visual.compare_intro": {
        "ru": (
            "Сравните страны на одинаковых шкалах. Нажмите на страну, чтобы разобрать её "
            "показатели."
        ),
        "en": ("Compare countries on identical scales. Select a country to explore its results."),
    },
    "quality.visual.map_intro": {
        "ru": ("Три блока по странам: оценка, охват и переход к динамике показателя."),
        "en": ("Three areas by country: score, coverage and access to each metric’s history."),
    },
    "quality.visual.lko": {
        "ru": "Клиентский опыт",
        "en": "Customer experience",
    },
    "quality.visual.rs": {
        "ru": "Стандарты · РС",
        "en": "Standards · RS",
    },
    "quality.visual.audit": {
        "ru": "Аудит девелопера",
        "en": "Developer audit",
    },
    "quality.visual.state.risk": {
        "ru": "Есть слабый блок",
        "en": "A weak area needs action",
    },
    "quality.visual.state.missing": {
        "ru": "Картина неполная",
        "en": "Incomplete picture",
    },
    "quality.visual.state.watch": {
        "ru": "Требуется внимание",
        "en": "Needs attention",
    },
    "quality.visual.state.good": {
        "ru": "Показатели устойчивы",
        "en": "Indicators are stable",
    },
    "quality.visual.missing_sources": {
        "ru": "Нужно проверить полноту источников",
        "en": "Check source coverage",
    },
    "quality.visual.verdict.risk": {
        "ru": ("Хотя бы один блок ниже 4 из 5. Начните с него, даже если общий рейтинг высокий."),
        "en": (
            "At least one area is below 4 out of 5. Start there, even if the overall "
            "rating is high."
        ),
    },
    "quality.visual.verdict.missing": {
        "ru": (
            "Высокие оценки ещё не дают полной картины: часть данных отсутствует или ЛКО "
            "собран не полностью."
        ),
        "en": (
            "High scores do not yet provide a complete picture: some inputs are missing or "
            "customer experience is only partly covered."
        ),
    },
    "quality.visual.verdict.watch": {
        "ru": (
            "Один из блоков ниже ориентира 4,5. Посмотрите, какие пиццерии влияют на результат."
        ),
        "en": "An area is below the 4.5 guide. Explore which pizzerias affect the result.",
    },
    "quality.visual.verdict.good": {
        "ru": (
            "Все три блока не ниже 4,5, данные для расчёта есть. Проверьте отдельные "
            "пиццерии: среднее может скрывать отклонения."
        ),
        "en": (
            "All three areas are at least 4.5 and calculation inputs are present. Check "
            "individual pizzerias: averages can hide weak spots."
        ),
    },
    "quality.visual.score": {
        "ru": "Общий рейтинг",
        "en": "Overall rating",
    },
    "quality.visual.out_of": {
        "ru": "из 5",
        "en": "out of 5",
    },
    "quality.visual.delta": {
        "ru": "к предыдущему периоду",
        "en": "vs previous period",
    },
    "quality.visual.no_delta": {
        "ru": "Нет сопоставимого предыдущего итога",
        "en": "No comparable previous total",
    },
    "quality.visual.coverage": {
        "ru": "Итог рассчитан: {n} из {total} пиццерий",
        "en": "Total available: {n} of {total} pizzerias",
    },
    "quality.visual.partial": {
        "ru": "Неполный ЛКО: {n}",
        "en": "Partial customer experience: {n}",
    },
    "quality.visual.carried": {
        "ru": "Есть данные из истории: {n}",
        "en": "Using historical inputs: {n}",
    },
    "quality.visual.restricted": {
        "ru": "Аудит недоступен вашей роли; общий рейтинг не показан.",
        "en": "Your role cannot access audits; the overall rating is hidden.",
    },
    "quality.visual.lko_hint": {
        "ru": "РКО, отзывы клиентов, карты и агрегаторы",
        "en": "RKO, customer feedback, maps and aggregators",
    },
    "quality.visual.rs_hint": {
        "ru": "Регулярная проверка стандартов",
        "en": "Regular standards checks",
    },
    "quality.visual.audit_hint": {
        "ru": "Оценка действует до подтверждённых исправлений",
        "en": "Score remains until fixes are verified",
    },
    "quality.visual.action": {
        "ru": "С чего начать",
        "en": "Where to start",
    },
    "quality.visual.action_hint": {
        "ru": "Сначала слабые блоки, затем пробелы в данных.",
        "en": "Weak areas first, then gaps in data.",
    },
    "quality.visual.unit_partial": {
        "ru": "Часть источников отсутствует",
        "en": "Some sources are missing",
    },
    "quality.visual.unit_detail": {
        "ru": "Показатели пиццерий",
        "en": "Pizzeria details",
    },
    "quality.visual.no_issues": {
        "ru": (
            "Слабых блоков по предложенным ориентирам не найдено. Доступны показатели "
            "каждой пиццерии."
        ),
        "en": (
            "No weak areas under the proposed guides. Individual pizzeria results are available."
        ),
    },
    "quality.visual.others": {
        "ru": "Другие страны",
        "en": "Other countries",
    },
    "quality.visual.focus": {
        "ru": "Страна в фокусе",
        "en": "Country in focus",
    },
    "quality.visual.details": {
        "ru": "Все показатели и источники",
        "en": "All indicators and sources",
    },
    "quality.visual.guide": {
        "ru": (
            "Визуальные ориентиры — предложение: <4 слабый блок; 4–4,49 внимание; ≥4,5 "
            "устойчиво. Это не классы нарушений и не буквы аудита."
        ),
        "en": (
            "Proposed visual guides: <4 weak area; 4–4.49 attention; ≥4.5 stable. These "
            "are not violation classes or audit grades."
        ),
    },
    "quality.visual.method": {
        "ru": "Как читать результат",
        "en": "How to read the result",
    },
    "quality.visual.compare_title": {
        "ru": "На одной шкале",
        "en": "On the same scale",
    },
    "quality.visual.compare_missing": {
        "ru": "Нет оценки:",
        "en": "No score:",
    },
    "quality.visual.compare_selected": {
        "ru": "В фокусе",
        "en": "In focus",
    },
    "quality.visual.map_title": {
        "ru": "Карта здоровья стран",
        "en": "Country health map",
    },
    "quality.visual.map_x": {
        "ru": "Клиентский опыт · ЛКО / 5",
        "en": "Customer experience · / 5",
    },
    "quality.visual.map_y": {
        "ru": "Стандарты · РС / 5",
        "en": "Standards · RS / 5",
    },
    "quality.visual.map_high": {
        "ru": "Оба блока ≥4",
        "en": "Both areas ≥4",
    },
    "quality.visual.map_low": {
        "ru": "Оба блока <4",
        "en": "Both areas <4",
    },
    "quality.visual.map_lko": {
        "ru": "Проверить клиентский опыт",
        "en": "Review customer experience",
    },
    "quality.visual.map_rs": {
        "ru": "Проверить стандарты",
        "en": "Review standards",
    },
    "quality.visual.map_no_axes": {
        "ru": "Без координат: нет ЛКО или РС",
        "en": "Not plotted: customer experience or RS missing",
    },
    "quality.visual.map_legend": {
        "ru": "Аудит:",
        "en": "Audit:",
    },
    "quality.visual.legend.good": {
        "ru": "≥4,5",
        "en": "≥4.5",
    },
    "quality.visual.legend.watch": {
        "ru": "4–4,49",
        "en": "4–4.49",
    },
    "quality.visual.legend.risk": {
        "ru": "<4",
        "en": "<4",
    },
    "quality.visual.legend.missing": {
        "ru": "Нет данных / доступа",
        "en": "No data / access",
    },
    "quality.visual.select_country": {
        "ru": "Выберите страну",
        "en": "Select a country",
    },
    "quality.visual.weakest": {
        "ru": "Самый низкий блок:",
        "en": "Lowest area:",
    },
    "quality.visual.empty": {
        "ru": "Нет стран в доступном охвате.",
        "en": "No countries in your scope.",
    },
    "quality.visual.map_note": {
        "ru": (
            "Положение не учитывает аудит и полноту данных: они показаны отдельно. "
            "Диапазон осей подписан; полная шкала доступна по ссылке. Размер точки одинаков."
        ),
        "en": (
            "Position excludes audit and coverage, shown separately. Axis ranges are labelled; "
            "the full scale is available above. Marker size is constant."
        ),
    },
    "quality.visual.compare_note": {
        "ru": (
            "Шкала от 0 до 5. Страны с пропусками остаются в списке; по неполным данным "
            "места не присваиваются."
        ),
        "en": (
            "Scale runs from 0 to 5. Countries with missing data stay in the list; "
            "incomplete data is not ranked."
        ),
    },
    "quality.visual.no_score": {
        "ru": "Нет полного итога",
        "en": "No complete total",
    },
    "quality.manual.title": {"ru": "Ручные оценки агрегаторов", "en": "Manual aggregator ratings"},
    "quality.manual.hint": {
        "ru": (
            "Ручная оценка действует только в выбранном месяце и имеет приоритет над "
            "сборщиком. Пустое поле снимает ручную оценку. История изменений сохраняется."
        ),
        "en": (
            "A manual rating applies only to the selected month and overrides collection."
            " Clear the field to withdraw it. Changes are retained in history."
        ),
    },
    "quality.manual.current": {"ru": "В расчёте", "en": "Used in calculation"},
    "quality.manual.observation": {"ru": "Ручная оценка и дата", "en": "Manual rating and date"},
    "quality.manual.date": {"ru": "Дата оценки", "en": "Observation date"},
    "quality.manual.scale": {"ru": "Шкала", "en": "Scale"},
    "quality.manual.save": {"ru": "Сохранить", "en": "Save"},
    "quality.manual.add": {"ru": "Добавить оценку площадки", "en": "Add a platform rating"},
    "quality.manual.saved": {
        "ru": "Оценка сохранена. Таблица пересчитана.",
        "en": "Rating saved. The table has been recalculated.",
    },
    "quality.manual.conflict": {
        "ru": "Оценку уже изменили. Проверьте актуальное значение и сохраните снова.",
        "en": "The rating has changed. Check the current value and save again.",
    },
    "quality.manual.failed": {
        "ru": "Оценка не сохранена: база недоступна.",
        "en": "Rating was not saved: the database is unavailable.",
    },
    "quality.agg.manual": {"ru": "есть ручные оценки", "en": "includes manual ratings"},
    "quality.latest_data": {
        "ru": "Последний месяц с сохранёнными данными Dodo IS: {month}.",
        "en": "Latest month with saved Dodo IS data: {month}.",
    },
    "quality.latest_open": {"ru": "Открыть этот месяц", "en": "Open this month"},
    "section.quality.title": {"ru": "Качество", "en": "Quality"},
    "quality.title": {"ru": "Качество", "en": "Quality"},
    "quality.filters.country": {"ru": "Страна", "en": "Country"},
    "quality.filters.period": {"ru": "Период", "en": "Period"},
    "quality.period.by_months": {
        "ru": "Считается по месяцам: {span}.",
        "en": "Calculated by month: {span}.",
    },
    "quality.period.running": {
        "ru": "Последний месяц ещё идёт.",
        "en": "The last month is still in progress.",
    },
    "quality.period.capped": {
        "ru": "Период длиннее {n} месяцев — взяты последние.",
        "en": "The period is longer than {n} months — the latest are taken.",
    },
    "quality.network": {"ru": "Все страны", "en": "All countries"},
    "quality.month.in_progress": {
        "ru": "{title} · месяц идёт",
        "en": "{title} · month in progress",
    },
    "quality.month.title": {"ru": "{month} {year}", "en": "{month} {year}"},
    "quality.failed": {
        "ru": "Данные качества сейчас не прочитались: база не ответила. Попробуйте позже.",
        "en": (
            "Quality data could not be read right now: the "
            "database did not answer. Try again later."
        ),
    },
    "quality.empty.country": {
        "ru": "За этот месяц по стране нет данных качества.",
        "en": "No quality data for this country in this month.",
    },
    "quality.empty.scope": {
        "ru": "Для вашего доступа нет стран с данными качества.",
        "en": "There are no countries with quality data in your access.",
    },
    # --- пояснение под «?»
    "quality.tip.title": {"ru": "Как читать таблицу", "en": "How to read the table"},
    "quality.tip.unit": {
        "ru": "Строка — страна или пиццерия за месяц. Под числом — изменение к прошлому месяцу.",
        "en": "A row is a country or pizzeria per month. Under a number — change vs last month.",
    },
    "quality.tip.overall": {
        "ru": "Рейтинг: 50% ЛКО + 25% РС + 25% аудита. Веса предварительные.",
        "en": "Rating: 50% experience + 25% RS + 25% audit. Provisional weights.",
    },
    "quality.tip.rko": {
        "ru": "РКО за месяц — все недели, задевшие месяц.",
        "en": "RKO for a month — every week touching the month.",
    },
    "quality.tip.tone": {
        "ru": "Красный — РКО или РС ниже 80. Жёлтый — ниже 90 или хуже прошлого месяца.",
        "en": "Red — RKO or RS below 80. Amber — below 90 or worse than last month.",
    },
    "quality.tip.audit": {
        "ru": "Аудит переносится; после подтверждения всех исправлений — 100%.",
        "en": "Audit carries forward; all repairs confirmed means 100%.",
    },
    "quality.audit.corrected": {"ru": "исправления подтверждены", "en": "repairs confirmed"},
    "quality.total.coverage": {
        "ru": "рейтинг есть у {n} из {total} пиццерий",
        "en": "rated pizzerias: {n} of {total}",
    },
    "quality.tip.maps_head": {
        "ru": (
            "Карта за месяц — среднее оценок, поставленных в этом месяце (удалённые не "
            "считаются). Все площадки Pointer учитываются по числу оценок; страна — простое "
            "среднее пиццерий. Если оценок нет или их меньше 10% от среднего за 3 прошлых "
            "месяца — берётся прошлый месяц."
        ),
        "en": (
            "A map's value for the month is the mean of the ratings given in that month "
            "(deleted ones do not count). A pizzeria is the mean of its maps weighted by "
            "rating counts across all Pointer platforms; a country is the simple mean "
            "of its pizzerias. "
            "If there are no ratings or fewer than 10% of the average of the previous 3 "
            "months, the previous month is taken."
        ),
    },
    "quality.tip.maps_carried": {
        "ru": "Карты, месяц перенесён из прошлого (мало оценок), пиццерий: {n} — {items}",
        "en": (
            "Maps, month carried over from an earlier one (too few ratings), "
            "pizzerias: {n} — {items}"
        ),
    },
    "quality.tip.dodois": {"ru": "Dodo IS: собрано {at}", "en": "Dodo IS: collected {at}"},
    "quality.tip.dodois_error": {
        "ru": "Dodo IS: последний сбор упал — {countries}",
        "en": "Dodo IS: the last collection failed — {countries}",
    },
    "quality.tip.source.dodois": {"ru": "РКО и РС: Dodo IS", "en": "RKO and RS: Dodo IS"},
    "quality.tip.source.sheet": {
        "ru": "РКО и РС: таблица контроля",
        "en": "RKO and RS: the control table",
    },
    "quality.tip.source.mixed": {
        "ru": "РКО и РС: Dodo IS, где есть, иначе таблица контроля",
        "en": "RKO and RS: Dodo IS where available, otherwise the control table",
    },
    "quality.tip.dodois_none": {
        "ru": "Dodo IS: сбор ещё не запускался",
        "en": "Dodo IS: collection has not run yet",
    },
    # --- таблица
    "quality.block.network": {"ru": "Страны", "en": "Countries"},
    "quality.block.units": {"ru": "Пиццерии", "en": "Pizzerias"},
    "quality.col.country": {"ru": "Страна", "en": "Country"},
    "quality.col.unit": {"ru": "Пиццерия", "en": "Pizzeria"},
    "quality.total": {"ru": "Вся страна", "en": "Whole country"},
    "quality.col.total": {"ru": "Рейтинг, из 5", "en": "Rating, of 5"},
    "quality.col.w_rko": {"ru": "Вес", "en": "Weight"},
    "quality.col.w_kr": {"ru": "Вес", "en": "Weight"},
    "quality.col.w_maps": {"ru": "Вес ({w})", "en": "Weight ({w})"},
    "quality.col.w_aggs": {"ru": "Вес", "en": "Weight"},
    "quality.cell.incomplete": {
        "ru": "неполный · веса {pct}",
        "en": "incomplete · weights {pct}",
    },
    "quality.col.rko": {"ru": "РКО, из 100", "en": "RKO, of 100"},
    "quality.col.rko_adj": {"ru": "РКО adj, из 5", "en": "RKO adj, of 5"},
    "quality.col.rs": {"ru": "Из 100", "en": "Out of 100"},
    "quality.col.rs_adj": {"ru": "Из 5", "en": "Out of 5"},
    "quality.col.audit_adj": {"ru": "Из 5", "en": "Out of 5"},
    "quality.col.lko": {"ru": "ЛКО, из 5 · 50%", "en": "Customer experience, of 5 · 50%"},
    "quality.group.rs": {"ru": "РС · 25%", "en": "RS · 25%"},
    "quality.group.audit": {"ru": "Аудит девелопера · 25%", "en": "Developer audit · 25%"},
    "quality.col.agg_coverage": {"ru": "Охват заказов", "en": "Order coverage"},
    "quality.cell.carried": {"ru": "перенос: {month}", "en": "from {month}"},
    "quality.method.provisional": {
        "ru": (
            "Веса 50% ЛКО / 25% РС / 25% аудит предварительные. Без нового значения "
            "переносится предыдущее; без истории блока итог не рассчитывается."
        ),
        "en": (
            "Weights of 50% customer experience / 25% RS / 25% audit are provisional. "
            "Missing values carry forward; without a block's history no total is "
            "calculated."
        ),
    },
    "quality.col.checks": {"ru": "Проверок в нед.", "en": "Checks/wk"},
    "quality.col.kr": {"ru": "Оценка", "en": "Score"},
    "quality.col.maps": {"ru": "Оценка", "en": "Score"},
    "quality.col.aggs": {"ru": "Оценка", "en": "Score"},
    "quality.col.share_agg": {"ru": "Агрегаторы", "en": "Aggregators"},
    "quality.col.share_app": {"ru": "Приложение и сайт", "en": "App and site"},
    "quality.col.share_other": {"ru": "Прочее", "en": "Other"},
    "quality.col.rev_dine": {"ru": "Зал", "en": "Dine-in"},
    "quality.col.rev_delivery": {"ru": "Доставка", "en": "Delivery"},
    "quality.group.rko": {"ru": "РКО", "en": "RKO"},
    "quality.group.kr": {"ru": "КР", "en": "CR"},
    "quality.group.maps": {"ru": "Карты", "en": "Maps"},
    "quality.group.aggs": {"ru": "Агрегаторы", "en": "Aggregators"},
    "quality.group.shares": {"ru": "Доли заказов", "en": "Order shares"},
    "quality.group.revenue": {"ru": "Выручка", "en": "Revenue"},
    "quality.no_data": {
        "ru": "Нет данных за {month} ({n}): ",
        "en": "No data for {month} ({n}): ",
    },
    "quality.col.audit": {"ru": "Из 100", "en": "Out of 100"},
    # --- страна
    "quality.col.score": {"ru": "Оценка", "en": "Score"},
    "quality.col.orders": {"ru": "Заказов", "en": "Orders"},
    "quality.col.share": {"ru": "Доля", "en": "Share"},
    "quality.col.units_n": {"ru": "Пиццерий", "en": "Pizzerias"},
    "quality.col.reviews": {"ru": "Отзывов", "en": "Reviews"},
    "quality.col.avg": {"ru": "Средняя", "en": "Average"},
    "quality.col.count": {"ru": "Оценок", "en": "Ratings"},
    "quality.col.channel": {"ru": "Канал продаж", "en": "Sales channel"},
    "quality.col.source": {"ru": "Источник заказа", "en": "Order source"},
    "quality.col.revenue": {"ru": "Выручка", "en": "Revenue"},
    "quality.col.aggregator": {"ru": "Агрегатор", "en": "Aggregator"},
    "quality.col.agg_score": {"ru": "Оценка", "en": "Rating"},
    "quality.col.agg_score5": {"ru": "В пяти баллах", "en": "Five-point"},
    "quality.col.provider": {"ru": "Карта", "en": "Map"},
    "quality.col.period": {"ru": "Период", "en": "Period"},
    "quality.col.span": {"ru": "Даты", "en": "Dates"},
    "quality.col.status": {"ru": "Статус", "en": "Status"},
    "quality.channel.dine_in": {"ru": "Зал", "en": "Dine-in"},
    "quality.channel.takeaway": {"ru": "Самовывоз", "en": "Takeaway"},
    "quality.channel.delivery": {"ru": "Доставка", "en": "Delivery"},
    "quality.channel.other": {"ru": "Другое", "en": "Other"},
    "quality.source.dinein": {"ru": "Зал", "en": "Dine-in"},
    "quality.source.mobileapp": {"ru": "Приложение", "en": "Mobile app"},
    "quality.source.website": {"ru": "Сайт", "en": "Website"},
    "quality.source.kiosk": {"ru": "Киоск", "en": "Kiosk"},
    "quality.source.manager": {"ru": "Менеджер", "en": "Manager"},
    "quality.source.callcenter": {"ru": "Колл-центр", "en": "Call center"},
    "quality.source.aggregator": {"ru": "Агрегаторы", "en": "Aggregators"},
    "quality.block.overall": {"ru": "Как считается итог", "en": "How the total is computed"},
    "quality.overall.rko": {
        "ru": "РКО — из 100 баллов; делится на {divisor}, получается оценка из 5.",
        "en": "RKO is out of 100; divided by {divisor} it becomes a score out of 5.",
    },
    "quality.overall.rko_weight": {
        "ru": "Вес РКО зависит от числа проверок РКО в неделю: {tiers}.",
        "en": "The weight of RKO depends on RKO checks per week: {tiers}.",
    },
    "quality.overall.tier.zero": {"ru": "нет проверок — {w}", "en": "no checks — {w}"},
    "quality.overall.tier.below": {"ru": "меньше {n} — {w}", "en": "fewer than {n} — {w}"},
    "quality.overall.tier.from": {"ru": "{n} и больше — {w}", "en": "{n} or more — {w}"},
    "quality.overall.maps": {"ru": "Вес карт — {w}.", "en": "The weight of maps is {w}."},
    "quality.overall.rest": {
        "ru": (
            "Остаток веса делится между КР и агрегаторами по их долям в заказах «приложение и "
            "сайт + агрегаторы»; прочие каналы не участвуют."
        ),
        "en": (
            "The remaining weight is split between CR and aggregators by their shares of "
            "“app and site + aggregators” orders; other channels do not take part."
        ),
    },
    "quality.overall.sum": {
        "ru": "ЛКО — сумма «вес × оценка» по его компонентам.",
        "en": "Customer experience is the sum of weight × score across its components.",
    },
    "quality.overall.missing": {
        "ru": (
            "Компонент без оценки получает вес 0; если сумма весов стала меньше 100%, итог "
            "делится на неё и помечается «неполный»."
        ),
        "en": (
            "A component without a score gets weight 0; if the weights then add up to less "
            "than 100%, the total is divided by that sum and marked “incomplete”."
        ),
    },
    "quality.overall.country": {
        "ru": (
            "Рейтинг страны — простое среднее готовых рейтингов пиццерий. "
            "Оценки и веса компонентов также усредняются по пиццериям. "
            "Отсутствующие значения не считаются нулём. Заказы и выручка суммируются."
        ),
        "en": (
            "The country rating is the simple mean of calculated pizzeria ratings. "
            "Component scores and weights are also averaged across pizzerias. "
            "Missing values are not zero. Orders and revenue are summed."
        ),
    },
    "quality.overall.blocks": {
        "ru": (
            "Рейтинг качества = 50% ЛКО + 25% (РС ÷ 20) + 25% (аудит ÷ 20). Веса "
            "предварительные; методика букв A–D здесь не меняется."
        ),
        "en": (
            "Quality rating = 50% customer experience + 25% (RS ÷ 20) + 25% (audit ÷ 20)."
            " Weights are provisional; A–D grading is unchanged."
        ),
    },
    "quality.overall.carry": {
        "ru": (
            "При отсутствии нового блока берётся последнее доступное значение. Аудит "
            "становится 100% после подтверждения исправления всех нарушений проверяющим; "
            "прошлые месяцы учитывают события только до своего конца."
        ),
        "en": (
            "A missing block uses its latest available value. Audit becomes 100% once a "
            "reviewer confirms every finding fixed; historical months only use events "
            "before month end."
        ),
    },
    "quality.overall.incomplete": {
        "ru": "; веса страны неполные — {w}",
        "en": "; the country's weights are incomplete — {w}",
    },
    "quality.overall.country_none": {
        "ru": "За этот месяц у страны нет итога.",
        "en": "The country has no total this month.",
    },
    "quality.overall.table": {
        "ru": "Веса и итог каждой пиццерии считаются по ней самой — в таблице выше.",
        "en": (
            "Each pizzeria's weights and total are computed from that pizzeria — see the table "
            "above."
        ),
    },
    "quality.block.revenue": {"ru": "Выручка", "en": "Revenue"},
    "quality.block.aggs": {"ru": "Агрегаторы", "en": "Aggregators"},
    "quality.agg.no_collector": {"ru": "нет сбора оценок", "en": "no ratings collector"},
    "quality.agg.no_score": {"ru": "оценок за месяц нет", "en": "no ratings this month"},
    "quality.block.kr": {"ru": "Клиентский рейтинг (КР)", "en": "Customer rating (CR)"},
    "quality.kr.dine_in": {"ru": "Зал", "en": "Dine-in"},
    "quality.kr.delivery": {"ru": "Доставка", "en": "Delivery"},
    "quality.block.maps": {"ru": "Карты", "en": "Maps"},
    "quality.block.periods": {"ru": "Периоды РКО и РС", "en": "RKO and RS periods"},
    "quality.block.periods_hint": {
        "ru": "из Dodo IS; «предварительно» — оценка ещё не опубликована",
        "en": "from Dodo IS; “preliminary” — the rating is not published yet",
    },
    "quality.period.rko": {"ru": "РКО, неделя", "en": "RKO, week"},
    "quality.period.rs": {"ru": "РС", "en": "RS"},
    "quality.period.preliminary": {
        "ru": "предварительно: {n} из {total}",
        "en": "preliminary: {n} of {total}",
    },
    "quality.period.published": {"ru": "опубликовано", "en": "published"},
    "quality.nothing": {"ru": "нет данных", "en": "no data"},
    # --- Dodo IS
    "quality.dodois.not_connected": {
        "ru": "Нет данных Dodo IS — страна не подключена.",
        "en": "No Dodo IS data — the country is not connected.",
    },
    "quality.dodois.not_collected": {
        "ru": "Данные Dodo IS ещё не собраны.",
        "en": "Dodo IS data has not been collected yet.",
    },
}
