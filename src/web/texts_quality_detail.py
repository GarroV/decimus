"""Country detail navigation and honest data availability labels."""

QUALITY_DETAIL_TEXTS = {
    "quality.detail.horizon": {
        "ru": (
            "Динамика: 6 календарных месяцев по {end} включительно. "
            "Месячные значения отличаются от итога выбранного периода."
        ),
        "en": (
            "Trend: 6 calendar months through {end}. Monthly "
            "values differ from the selected period result."
        ),
    },
    "quality.detail.date": {
        "ru": (
            "Дата обновления источника не указана. Период данных "
            "— в общем календаре; переносы отмечены отдельно."
        ),
        "en": (
            "Source update date is unavailable. The shared calendar "
            "defines the data period; carried values are marked separately."
        ),
    },
    "quality.detail.table": {"ru": "Точные значения по месяцам", "en": "Exact monthly values"},
    "quality.detail.load": {"ru": "Показать динамику", "en": "Show trend"},
    "quality.detail.method": {"ru": "Как считается", "en": "How it is calculated"},
    "quality.detail.block_weight": {
        "ru": "Вес блока в итоге пиццерии",
        "en": "Area weight in the pizzeria total",
    },
    "quality.detail.source_weight": {
        "ru": "Средний вес внутри ЛКО по пиццериям",
        "en": "Average component weight within customer experience across pizzerias",
    },
    "quality.detail.all_lko": {"ru": "Весь клиентский опыт", "en": "All customer experience"},
    "quality.detail.first": {"ru": "Первые {shown} из {total}", "en": "First {shown} of {total}"},
}
