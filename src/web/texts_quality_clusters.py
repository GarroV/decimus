"""Тексты главной страницы качества «Кластеры» и разбора кластера (D817)."""

from __future__ import annotations

_MONTHS_TO_RU = (
    "январю", "февралю", "марту", "апрелю", "маю", "июню",
    "июлю", "августу", "сентябрю", "октябрю", "ноябрю", "декабрю",
)  # fmt: skip
_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip

QUALITY_CLUSTER_TEXTS: dict[str, dict[str, str]] = {
    "quality.visual.variant.clusters": {"ru": "Кластеры", "en": "Clusters"},
    "quality.visual.variant.cluster": {"ru": "Разбор кластера", "en": "Cluster analysis"},
    "quality.cl.kicker": {"ru": "Сводка по кластерам", "en": "Clusters overview"},
    "quality.cl.kicker.cluster": {"ru": "Качество · кластер", "en": "Quality · cluster"},
    "quality.cl.back": {"ru": "Все кластеры", "en": "All clusters"},
    "quality.cl.network": {"ru": "Итог сети, из 5", "en": "Network score, out of 5"},
    "quality.cl.cluster_total": {"ru": "Итог кластера, из 5", "en": "Cluster score, out of 5"},
    "quality.cl.zones": {"ru": "Пиццерии по зонам итога", "en": "Pizzerias by score zone"},
    "quality.cl.in_sample": {"ru": "{n} в выборке", "en": "{n} in selection"},
    "quality.cl.clusters": {"ru": "Кластеры", "en": "Clusters"},
    "quality.cl.clusters_hint": {
        "ru": (
            "Итог кластера — среднее по пиццериям, у которых он рассчитан. Доли — от всех "
            "пиццерий кластера."
        ),
        "en": (
            "A cluster score is the mean of pizzerias that have one. Shares are of all "
            "pizzerias in the cluster."
        ),
    },
    "quality.cl.open": {"ru": "Открыть разбор кластера {name}", "en": "Open cluster {name}"},
    "quality.cl.blocks_vs": {"ru": "Блоки против сети", "en": "Areas against the network"},
    "quality.cl.scale": {"ru": "риска — сеть, шкала 3–5", "en": "tick — network, scale 3–5"},
    "quality.cl.vs_network": {"ru": "к сети", "en": "vs network"},
    "quality.cl.no_values": {"ru": "нет данных", "en": "no data"},
    "quality.cl.attention": {"ru": "Что требует внимания", "en": "Needs attention"},
    "quality.cl.countries": {"ru": "Страны", "en": "Countries"},
    "quality.cl.units": {"ru": "Пиццерии", "en": "Pizzerias"},
    "quality.cl.units_hint": {
        "ru": "Сначала самые низкие по итогу, без итога — в конце",
        "en": "Lowest score first, pizzerias without a score last",
    },
    "quality.cl.col.country": {"ru": "Страна", "en": "Country"},
    "quality.cl.col.unit": {"ru": "Пиццерия", "en": "Pizzeria"},
    "quality.cl.col.total": {"ru": "Итог", "en": "Score"},
    "quality.cl.col.delta": {"ru": "Изменение", "en": "Change"},
    "quality.cl.col.zones": {"ru": "Пиццерии по зонам", "en": "Pizzerias by zone"},
    "quality.cl.col.zone": {"ru": "Зона", "en": "Zone"},
    "quality.cl.filter.cluster": {"ru": "Кластер", "en": "Cluster"},
    "quality.cl.filter.countries": {"ru": "Страны", "en": "Countries"},
    "quality.cl.filter.units": {"ru": "Пиццерии", "en": "Pizzerias"},
    "quality.cl.filter.all": {"ru": "Все {n}", "en": "All {n}"},
    "quality.cl.filter.some": {"ru": "{n} из {total}", "en": "{n} of {total}"},
    "quality.cl.filter.apply": {"ru": "Применить", "en": "Apply"},
    "quality.cl.filter.reset": {"ru": "Сбросить", "en": "Reset"},
    "quality.cl.filter.search": {"ru": "Найти пиццерию", "en": "Find a pizzeria"},
    "quality.cl.foot.formula": {
        "ru": (
            "Итог = клиентский опыт 50% + стандарты 25% + аудит девелопера 25%, шкала 0–5. "
            "Веса предварительные."
        ),
        "en": (
            "Score = customer experience 50% + standards 25% + developer audit 25%, scale "
            "0–5. Weights are provisional."
        ),
    },
    "quality.cl.foot.zones": {
        "ru": (
            "Зоны: 4.5 и выше — устойчиво, 4.0–4.49 — внимание, ниже 4.0 — слабо. Ориентиры "
            "предварительные."
        ),
        "en": (
            "Zones: 4.5 and above — stable, 4.0–4.49 — attention, below 4.0 — weak. "
            "Thresholds are provisional."
        ),
    },
    "quality.cl.foot.mean": {
        "ru": "Итог выборки — среднее по её пиццериям, у которых он рассчитан.",
        "en": "A selection score is the mean of its pizzerias that have a score.",
    },
    "quality.cl.foot.delta": {
        "ru": "Изменение — к предыдущему периоду той же длины.",
        "en": "Change is against the previous period of the same length.",
    },
    "quality.cl.unit.one": {"ru": "{n} пиццерия", "en": "{n} pizzeria"},
    "quality.cl.unit.few": {"ru": "{n} пиццерии", "en": "{n} pizzerias"},
    "quality.cl.unit.many": {"ru": "{n} пиццерий", "en": "{n} pizzerias"},
    "quality.cl.country.one": {"ru": "{n} страна", "en": "{n} country"},
    "quality.cl.country.few": {"ru": "{n} страны", "en": "{n} countries"},
    "quality.cl.country.many": {"ru": "{n} стран", "en": "{n} countries"},
    "quality.cl.zone.good": {"ru": "Устойчиво", "en": "Stable"},
    "quality.cl.zone.watch": {"ru": "Внимание", "en": "Attention"},
    "quality.cl.zone.risk": {"ru": "Слабо", "en": "Weak"},
    "quality.cl.zone.none": {"ru": "Без итога", "en": "No score"},
    "quality.cl.range.good": {"ru": "4.5 и выше", "en": "4.5 and above"},
    "quality.cl.range.watch": {"ru": "4.0–4.49", "en": "4.0–4.49"},
    "quality.cl.range.risk": {"ru": "ниже 4.0", "en": "below 4.0"},
    "quality.cl.none_split": {
        "ru": "{partial} — неполные данные, {nodata} — без данных",
        "en": "{partial} — incomplete data, {nodata} — no data",
    },
    "quality.cl.status.good": {"ru": "Устойчиво", "en": "Stable"},
    "quality.cl.status.watch": {"ru": "Внимание", "en": "Attention"},
    "quality.cl.status.risk": {"ru": "Слабо", "en": "Weak"},
    "quality.cl.status.none": {"ru": "Нет итога", "en": "No score"},
    "quality.cl.unit_zone.good": {"ru": "Устойчиво", "en": "Stable"},
    "quality.cl.unit_zone.watch": {"ru": "Внимание", "en": "Attention"},
    "quality.cl.unit_zone.risk": {"ru": "Слабо", "en": "Weak"},
    "quality.cl.unit_zone.partial": {"ru": "Без итога", "en": "No score"},
    "quality.cl.unit_zone.nodata": {"ru": "Нет данных", "en": "No data"},
    "quality.cl.title.lko": {"ru": "Клиентский опыт", "en": "Customer experience"},
    "quality.cl.title.rs": {"ru": "Стандарты", "en": "Standards"},
    "quality.cl.title.audit": {"ru": "Аудит", "en": "Audit"},
    "quality.cl.block.lko": {"ru": "клиентский опыт", "en": "customer experience"},
    "quality.cl.block.rs": {"ru": "стандарты", "en": "standards"},
    "quality.cl.block.audit": {"ru": "аудит", "en": "audit"},
    "quality.cl.short.lko": {"ru": "КО", "en": "CX"},
    "quality.cl.short.rs": {"ru": "РС", "en": "STD"},
    "quality.cl.short.audit": {"ru": "Аудит", "en": "Audit"},
    "quality.cl.no_total": {"ru": "нет итога", "en": "no score"},
    "quality.cl.no_data": {"ru": "нет данных", "en": "no data"},
    "quality.cl.coverage": {
        "ru": "рассчитан у {n} из {total} пиццерий",
        "en": "available for {n} of {total} pizzerias",
    },
    "quality.cl.with_total": {"ru": "{n} из {total} с итогом", "en": "{n} of {total} scored"},
    "quality.cl.total.none": {"ru": "итог не рассчитан", "en": "no score yet"},
    "quality.cl.delta.none": {
        "ru": "нет сравнения с прошлым периодом",
        "en": "no previous period to compare",
    },
    "quality.cl.delta.month": {"ru": "к {month}", "en": "vs {month}"},
    "quality.cl.delta.period": {"ru": "к прошлому периоду", "en": "vs previous period"},
    "quality.cl.total_is": {"ru": "итог {v}", "en": "score {v}"},
    "quality.cl.weak": {
        "ru": "Блок ниже 4.0 — у {n} из {total} пиццерий",
        "en": "An area below 4.0 — {n} of {total} pizzerias",
    },
    "quality.cl.weak.none": {"ru": "Ни одного блока ниже 4.0", "en": "No area below 4.0"},
    "quality.cl.weak_units": {"ru": "у {n} есть блок ниже 4.0", "en": "{n} have an area below 4.0"},
    "quality.cl.verdict.empty": {
        "ru": "В выборке нет пиццерий.",
        "en": "No pizzerias in the selection.",
    },
    "quality.cl.verdict.no_total": {
        "ru": "Итог не рассчитан ни у одной пиццерии в выборке.",
        "en": "No pizzeria in the selection has a score yet.",
    },
    "quality.cl.verdict.mix": {
        "ru": "{good} пиццерий устойчивы, {low} — в зоне внимания или ниже.",
        "en": "{good} of pizzerias are stable, {low} are in attention or below.",
    },
    "quality.cl.verdict.weakest": {
        "ru": "Слабее всего — {block}: {v}.",
        "en": "Weakest area — {block}: {v}.",
    },
    "quality.cl.att.lowest": {"ru": "Ниже всех по итогу", "en": "Lowest score"},
    "quality.cl.att.lowest.none": {
        "ru": "Итог не рассчитан ни у одной пиццерии",
        "en": "No pizzeria has a score",
    },
    "quality.cl.att.drops": {"ru": "Сильнее всего упали", "en": "Biggest drops"},
    "quality.cl.att.drops.none": {
        "ru": "Падений к прошлому периоду нет",
        "en": "No drops vs the previous period",
    },
    "quality.cl.att.weak": {"ru": "Блок ниже 4.0", "en": "Area below 4.0"},
    "quality.cl.att.weak.none": {"ru": "Таких пиццерий нет", "en": "No such pizzerias"},
    "quality.cl.att.rises": {"ru": "Сильнее всего выросли", "en": "Biggest gains"},
    "quality.cl.att.rises.none": {
        "ru": "Роста к прошлому периоду нет",
        "en": "No gains vs the previous period",
    },
    "quality.cl.empty": {
        "ru": "В вашем охвате нет стран с кластером.",
        "en": "No countries with a cluster in your scope.",
    },
    "quality.cl.in_progress": {
        "ru": "Месяц ещё идёт — цифры обновляются каждый день",
        "en": "The month is still running — figures update daily",
    },
}


def delta_month(month_index: int, lang: str) -> str:
    """«к ноябрю» / «vs November»: месяц в дательном падеже для подписи изменения."""
    return (_MONTHS_TO_RU if lang == "ru" else _MONTHS_EN)[month_index - 1]
