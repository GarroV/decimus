"""Пояснения метрик и методики страницы качества; язык интерфейса — параметр."""

QUALITY_EXPLAIN_TEXTS: dict[str, dict[str, str]] = {
    "quality.guide.title": {
        "ru": "Схема расчёта: пиццерия → страна",
        "en": "Calculation flow: pizzeria → country",
    },
    "quality.guide.intro": {
        "ru": (
            "Сначала считаем показатели пиццерии за месяц, затем итог пиццерии и среднее "
            "страны. Веса предварительные; ниже показаны параметры действующего расчёта."
        ),
        "en": (
            "First we calculate monthly pizzeria metrics, then the pizzeria total and the "
            "country mean. Weights are provisional; the rules below use the current "
            "calculation parameters."
        ),
    },
    "quality.guide.lko": {
        "ru": "Источники клиентского опыта · ЛКО",
        "en": "Customer experience sources · LKO",
    },
    "quality.guide.kr": {
        "ru": (
            "Клиентский рейтинг: оценки ресторана и доставки из Dodo IS, взвешенные по "
            "количеству оценок."
        ),
        "en": (
            "Customer rating: Dodo IS dine-in and delivery scores, weighted by the number of "
            "ratings."
        ),
    },
    "quality.guide.maps": {
        "ru": (
            "Карты: все доступные площадки Pointer, среднее по количеству отзывов. Вес внутри"
            " ЛКО — {weight}. Если новых отзывов недостаточно, используется история с "
            "указанием месяца источника."
        ),
        "en": (
            "Maps: all available Pointer platforms, weighted by the number of reviews. Their "
            "weight within LKO is {weight}. If there are too few new reviews, history is used"
            " and its source month is shown."
        ),
    },
    "quality.guide.aggs": {
        "ru": (
            "Агрегаторы: последний срез не позже конца месяца, среднее по заказам площадок с "
            "оценками. Ручная оценка имеет приоритет только в своём месяце."
        ),
        "en": (
            "Aggregators: the latest snapshot by month end, weighted by orders on platforms "
            "with ratings. A manual rating takes priority only in its own month."
        ),
    },
    "quality.guide.blocks": {"ru": "Стандарты и аудит", "en": "Standards and audit"},
    "quality.guide.rs": {
        "ru": (
            "РС: среднее доступных оценок месяца в шкале 0–100, затем деление на {divisor}. "
            "Если оценка одна, она не делится на два."
        ),
        "en": (
            "Standards: the mean of available monthly scores on a 0–100 scale, divided by "
            "{divisor}. A single score is not divided by two."
        ),
    },
    "quality.guide.pizzeria": {"ru": "Итог пиццерии", "en": "Pizzeria total"},
    "quality.guide.history": {
        "ru": (
            "Нет нового ЛКО, РС или аудита — переносим последнее доступное значение. Если у "
            "блока нет и истории, общего итога нет. Неполный ЛКО нормируется на сумму "
            "доступных весов и отмечается отдельно."
        ),
        "en": (
            "When there is no new LKO, standards or audit score, the latest available value "
            "is carried forward. If any area has no history either, there is no overall "
            "total. Incomplete LKO is normalized to the available weights and marked "
            "separately."
        ),
    },
    "quality.guide.country": {"ru": "Итог страны", "en": "Country total"},
    "quality.guide.period": {
        "ru": (
            "За несколько месяцев сначала усредняются месяцы каждой пиццерии, затем пиццерии "
            "страны. Заказы и выручка суммируются. Охват показывает, сколько пиццерий имеют "
            "рассчитанный итог."
        ),
        "en": (
            "For multiple months, we first average each pizzeria’s months, then the country’s"
            " pizzerias. Orders and revenue are summed. Coverage shows how many pizzerias "
            "have a calculated total."
        ),
    },
    "quality.guide.source": {
        "ru": "Исходная презентация методологии",
        "en": "Source methodology presentation",
    },
    "quality.sort.label": {"ru": "Сортировка", "en": "Sort by"},
    "quality.sort.asc": {"ru": "По возрастанию", "en": "Ascending"},
    "quality.sort.desc": {"ru": "По убыванию", "en": "Descending"},
    "quality.analysis.back": {"ru": "Все страны и сравнение", "en": "All countries and comparison"},
    "quality.analysis.compare_hint": {
        "ru": (
            "ЛКО, стандарты и аудит рядом. Выберите страну для разбора "
            "или показатель для его динамики."
        ),
        "en": (
            "Customer experience, standards and audit side by side. "
            "Select a country for analysis or a metric for its history."
        ),
    },
    "quality.analysis.scale": {
        "ru": (
            "Оценки приведены к шкале 0–5. Прочерк — нет данных; охват показывает, "
            "сколько пиццерий участвует. Веса 50/25/25 предварительные."
        ),
        "en": (
            "Scores use a 0–5 scale. A dash means no data; coverage shows participating "
            "pizzerias. The 50/25/25 weights are provisional."
        ),
    },
    "quality.analysis.board": {
        "ru": "Состояние блоков по странам",
        "en": "Quality areas by country",
    },
    "quality.analysis.board_hint": {
        "ru": (
            "Названия и значения остаются на своих местах. Откройте показатель страны, "
            "чтобы увидеть причины и историю."
        ),
        "en": (
            "Names and scores stay aligned. Open a country’s metric to see its context and history."
        ),
    },
    "quality.history.open": {"ru": "Динамика за 6 месяцев", "en": "6-month history"},
    "quality.history.loading": {"ru": "Загружаем динамику…", "en": "Loading history…"},
    "quality.history.failed": {
        "ru": "Динамика не загрузилась. Повторить",
        "en": "History could not be loaded. Retry",
    },
    "quality.history.empty": {
        "ru": "За эти месяцы данных нет. Пропуски не считаются нулём.",
        "en": "No data for these months. Missing observations are not zero.",
    },
    "quality.history.coverage": {"ru": "Охват пиццерий", "en": "Pizzeria coverage"},
    "quality.history.carried": {"ru": "Из истории", "en": "Carried forward"},
    "quality.history.period": {"ru": "Месяц", "en": "Month"},
    "quality.history.value": {"ru": "Оценка / 5", "en": "Score / 5"},
    "quality.explain.why_risk_units": {
        "ru": "Блок ниже 4 есть у {n} из {total} пиццерий; средний итог не снимает этот сигнал.",
        "en": (
            "{n} of {total} pizzerias have an area below 4; "
            "the country mean does not clear this signal."
        ),
    },
    "quality.explain.sources_title": {
        "ru": "Исходные показатели · {country}",
        "en": "Source indicators · {country}",
    },
    "quality.explain.method_title": {
        "ru": "Как получен результат",
        "en": "How this result is calculated",
    },
    "quality.explain.provisional": {
        "ru": "Предварительная методика и ориентиры",
        "en": "Proposed methodology and guides",
    },
    "quality.explain.metric.rko": {
        "ru": "РКО",
        "en": "RKO",
    },
    "quality.explain.metric.kr": {
        "ru": "Клиентский рейтинг · КР",
        "en": "Customer rating · CR",
    },
    "quality.explain.metric.maps": {
        "ru": "Отзывы на картах",
        "en": "Map reviews",
    },
    "quality.explain.metric.aggs": {
        "ru": "Оценки агрегаторов",
        "en": "Aggregator ratings",
    },
    "quality.explain.source.dodois": {
        "ru": "Периоды Dodo IS",
        "en": "Dodo IS periods",
    },
    "quality.explain.source.sheet": {
        "ru": "Таблица контроля",
        "en": "Control sheet",
    },
    "quality.explain.source.mixed": {
        "ru": "Dodo IS и таблица контроля",
        "en": "Dodo IS and control sheet",
    },
    "quality.explain.source.unknown": {
        "ru": "Источник периода не определён",
        "en": "Period source unavailable",
    },
    "quality.explain.source.kr": {
        "ru": "Оценки зала и доставки из Dodo IS",
        "en": "Dine-in and delivery feedback from Dodo IS",
    },
    "quality.explain.source.maps": {
        "ru": "Отзывы площадок Pointer",
        "en": "Reviews from Pointer platforms",
    },
    "quality.explain.source.aggs": {
        "ru": "Автоматические срезы площадок",
        "en": "Automated platform snapshots",
    },
    "quality.explain.source.aggs_manual": {
        "ru": "Есть ручные оценки площадок",
        "en": "Includes manually entered platform ratings",
    },
    "quality.explain.weight": {
        "ru": "Вес в ЛКО",
        "en": "Weight in customer experience",
    },
    "quality.explain.coverage": {
        "ru": "Есть у {n} из {total} пиццерий",
        "en": "Available for {n} of {total} pizzerias",
    },
    "quality.explain.used": {
        "ru": "В расчёте у {n} из {total}",
        "en": "Used by {n} of {total}",
    },
    "quality.explain.history": {
        "ru": "Из истории: {n}; месяц источника: {span}",
        "en": "Historical: {n}; source month: {span}",
    },
    "quality.explain.normalized": {
        "ru": "{raw}/100 → {score}/5",
        "en": "{raw}/100 → {score}/5",
    },
    "quality.explain.previous": {
        "ru": "{delta}/5 к предыдущему периоду",
        "en": "{delta}/5 vs previous period",
    },
    "quality.explain.why_partial": {
        "ru": "Неполный состав ЛКО у {n} из {total} пиццерий.",
        "en": "Customer experience inputs are incomplete for {n} of {total} pizzerias.",
    },
    "quality.explain.why_missing": {
        "ru": "{block}: оценка есть у {n} из {total} пиццерий.",
        "en": "{block}: a score is available for {n} of {total} pizzerias.",
    },
    "quality.explain.why_low_units": {
        "ru": (
            "Блок ниже 4,5 есть у {n} из {total} пиццерий: среднее страны скрывает эти отклонения."
        ),
        "en": (
            "{n} of {total} pizzerias have an area below 4.5: the country average hides "
            "these weak spots."
        ),
    },
    "quality.explain.audit_below": {
        "ru": "Ниже 100%: {n} из {total} пиццерий",
        "en": "Below 100%: {n} of {total} pizzerias",
    },
    "quality.explain.audit_fixed": {
        "ru": "После подтверждённых исправлений: {n}",
        "en": "After verified fixes: {n}",
    },
    "quality.explain.lko_weight": {
        "ru": "Включённые веса ЛКО в среднем: {weight} из 100%.",
        "en": "Average included customer experience weights: {weight} of 100%.",
    },
    "quality.explain.lko_normalized": {
        "ru": (
            "Неполный состав нормируется на имеющиеся веса. Высокий ЛКО при пропусках не "
            "подтверждает здоровье всей страны."
        ),
        "en": (
            "Incomplete inputs are normalised by available weights. A high score with "
            "missing inputs does not establish the whole country's health."
        ),
    },
    "quality.explain.weights_note": {
        "ru": ("Здесь средние весов пиццерий; они не применяются заново к средней оценке страны."),
        "en": ("These are average pizzeria weights; they are not reapplied to country averages."),
    },
    "quality.explain.formula": {
        "ru": (
            "Итог пиццерии = ЛКО × {lko} + (РС / {divisor}) × {rs} + (аудит / {divisor}) × {audit}."
        ),
        "en": (
            "Pizzeria total = customer experience × {lko} + (RS / {divisor}) × {rs} + "
            "(audit / {divisor}) × {audit}."
        ),
    },
    "quality.explain.country_rule": {
        "ru": (
            "Страна — простое среднее готовых итогов пиццерий, с одинаковым весом каждой. "
            "Без одного из трёх блоков и его истории итог пиццерии не рассчитывается."
        ),
        "en": (
            "The country is the equal-weight mean of available pizzeria totals. A "
            "pizzeria total requires all three areas, using history when needed."
        ),
    },
    "quality.explain.status_rule": {
        "ru": (
            "Статус проверяет блоки каждой пиццерии: ниже 4 — слабый блок важнее среднего. "
            "Затем проверяется полнота данных; при полной картине блок ниже 4,5 даёт «Внимание»."
        ),
        "en": (
            "Status checks each pizzeria: an area below 4 takes priority over the mean. "
            "Coverage is checked next; with complete data, an area below 4.5 needs attention."
        ),
    },
    "quality.explain.rko_rule": {
        "ru": (
            "Вес РКО по проверкам в неделю: 0 → 0%; <{mid} → {wl}; {mid}–<{hi} → {wm}; "
            "≥{hi} → {wh}."
        ),
        "en": (
            "RKO weight by weekly checks: 0 → 0%; <{mid} → {wl}; {mid}–<{hi} → {wm}; ≥{hi} → {wh}."
        ),
    },
    "quality.explain.lko_rule": {
        "ru": (
            "Карты — {maps}. Остаток после РКО и карт делится между КР и агрегаторами по "
            "заказам приложения/сайта и агрегаторов."
        ),
        "en": (
            "Maps contribute {maps}. The remainder after RKO and maps is split between "
            "customer and aggregator ratings by app/site and aggregator orders."
        ),
    },
    "quality.explain.audit_rule": {
        "ru": (
            "Аудит — последняя принятая проверка, даже если она была полгода или год "
            "назад. В рейтинге становится 100% только после подтверждения всех "
            "исправлений D1–D3. Самоотметка или принятие плана балл не повышают; исходный "
            "отчёт сохраняется."
        ),
        "en": (
            "Audit uses the latest accepted inspection, even six months or a year later. "
            "Its rating becomes 100% only after every D1–D3 fix is verified. "
            "Self-reporting or plan acceptance does not increase it; the original report "
            "is preserved."
        ),
    },
    "quality.explain.context": {
        "ru": "Заказы периода: {orders}. Охват заказов агрегаторов оценками: {coverage}.",
        "en": "Period orders: {orders}. Aggregator order coverage by ratings: {coverage}.",
    },
    "quality.explain.legend_risk": {
        "ru": "<4 — слабый блок",
        "en": "<4 — weak area",
    },
    "quality.explain.legend_watch": {
        "ru": "4–4,49 — внимание",
        "en": "4–4.49 — attention",
    },
    "quality.explain.legend_good": {
        "ru": "≥4,5 — устойчиво при полных данных",
        "en": "≥4.5 — stable with complete data",
    },
    "quality.explain.block_purpose.lko": {
        "ru": "Что чувствует клиент",
        "en": "What the customer experiences",
    },
    "quality.explain.block_purpose.rs": {
        "ru": "Как соблюдаются стандарты",
        "en": "How standards are met",
    },
    "quality.explain.block_purpose.audit": {
        "ru": "Результат проверки и исправлений",
        "en": "Inspection and remediation result",
    },
}
