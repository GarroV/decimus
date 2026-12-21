"""Экран «Качество»: доступ, охват партнёра, честные пустые состояния, вывод цифр.

База не нужна: чтения подменены на границах модулей-источников. Формулы проверяет
`tests/test_quality.py`; здесь — что экран собирает входы и показывает числа ядра.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date
from decimal import Decimal as D

import pytest
from flask.testing import FlaskClient
from web_harness import войти, подменить_двери, собрать

from src.db import (
    agg_store,
    dodois_logins,
    dodois_metrics,
    maps_reviews_store,
    quality_manual,
    quality_read,
)
from src.db import ratings_read as read
from src.db.reach import Reach
from src.web import ratings_freshness

MONTH = date(2026, 9, 1)
PL1, PL2 = "a" * 32, "b" * 32
BG1 = "c" * 32


def _countries() -> tuple[read.CountryRow, ...]:
    return (
        read.CountryRow("PL", "Польша", "Poland", None, True),
        read.CountryRow("BG", "Болгария", "Bulgaria", None, True),
        read.CountryRow("RU", "Россия", "Russia", None, False),
    )


def _scores(countries: object, month: date) -> tuple[quality_read.PeriodScore, ...]:
    if month != MONTH:
        return ()
    rows = []
    for unit, name, country, rko, rs in (
        (PL1, "Warsaw-1", "PL", "90.89", "92"),
        (PL2, "Krakow-1", "PL", "80", "85"),
        (BG1, "Sofia-1", "BG", "95", "90"),
    ):
        rows.append(quality_read.PeriodScore(unit, name, country, "rko", D(rko), 5, None))
        rows.append(quality_read.PeriodScore(unit, name, country, "rs", D(rs), None, None))
    return tuple(rows)


def _poland_sales(code: str | tuple[str, ...], month: date) -> list[dodois_metrics.UnitSales]:
    if "PL" not in code or month != MONTH:
        return []
    return [
        dodois_metrics.UnitSales(PL1, "Aggregator", "Delivery", 35, D("3500"), "PLN"),
        dodois_metrics.UnitSales(PL1, "MobileApp", "Delivery", 25, D("2500"), "PLN"),
        dodois_metrics.UnitSales(PL1, "Dine-in", "Dine-in", 40, D("4000"), "PLN"),
    ]


@pytest.fixture
def чтения(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.db import quality_snapshot

    monkeypatch.setattr(quality_snapshot, "prepare", lambda *_a, **_kw: None)
    monkeypatch.setattr(maps_reviews_store, "providers", lambda: ((1, "Yandex"), (2, "Google")))
    monkeypatch.setattr(quality_manual, "monthly", lambda *_: ())
    monkeypatch.setattr(quality_read, "months_before", lambda *_: ())
    monkeypatch.setattr(quality_read, "history_candidates", lambda *_: {})
    monkeypatch.setattr(
        quality_read,
        "unit_names",
        lambda countries: tuple(
            row
            for row in ((PL1, "Warsaw-1", "PL"), (PL2, "Krakow-1", "PL"), (BG1, "Sofia-1", "BG"))
            if row[2] in countries
        ),
    )
    monkeypatch.setattr(read, "countries", _countries)
    monkeypatch.setattr(read, "period_months", lambda: (MONTH,))
    monkeypatch.setattr(quality_read, "period_scores", _scores)
    monkeypatch.setattr(
        quality_read,
        "audit_observations",
        lambda reach, countries, month: {
            PL1: quality_read.AuditObservation(D("90"), "id", MONTH, D("90"))
        },
    )
    monkeypatch.setattr(
        maps_reviews_store,
        "monthly_stats",
        lambda provider, *, until: maps_reviews_store.MonthlyStats(
            {PL1: {MONTH: (100, D("438"))}} if provider == 2 else {}, MONTH
        ),
    )
    monkeypatch.setattr(agg_store, "units", lambda countries=None: ())
    monkeypatch.setattr(
        agg_store,
        "latest",
        lambda countries, until=None: (
            agg_store.LatestRating("PL", "wolt", PL1, 8.2, 10, 50, date(2026, 9, 25)),
        ),
    )
    monkeypatch.setattr(dodois_logins, "list_logins", lambda: ())
    monkeypatch.setattr(dodois_metrics, "unit_sales", _poland_sales)
    monkeypatch.setattr(
        dodois_metrics,
        "unit_aggregator_orders",
        lambda code, month: (
            [
                dodois_metrics.UnitAggregatorOrders(PL1, "Wolt", 30, D("3000")),
                dodois_metrics.UnitAggregatorOrders(PL1, "Pyszne", 5, D("500")),
            ]
            if "PL" in code and month == MONTH
            else []
        ),
    )
    monkeypatch.setattr(
        dodois_metrics,
        "unit_kr",
        lambda code, month: (
            [dodois_metrics.UnitKr(PL1, D("4.6"), 10, D("4.7"), 30)]
            if "PL" in code and month == MONTH
            else []
        ),
    )
    monkeypatch.setattr(dodois_metrics, "load_states", lambda: [])
    monkeypatch.setattr(dodois_metrics, "months_with_data", lambda code: [MONTH])
    monkeypatch.setattr(dodois_metrics, "unit_rating_periods", lambda code, month: [])
    monkeypatch.setattr(ratings_freshness, "build", lambda *_a, **_k: None)


def _client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    tenant: str = "HQ",
    role: str | None = "admin",
    countries: tuple[str, ...] | None = None,
) -> Iterator[FlaskClient]:
    подменить_двери(monkeypatch, tenant=tenant, role=role)
    if countries is not None:
        monkeypatch.setattr("src.web.auth.reach_of", lambda t: Reach(t, None, countries))
    with собрать(tenant=tenant).test_client() as client:
        assert войти(client).status_code == 302
        yield client


@pytest.fixture
def ук(monkeypatch: pytest.MonkeyPatch, чтения: None) -> Iterator[FlaskClient]:
    yield from _client(monkeypatch)


def test_network_table_has_one_row_per_country_and_skips_non_imf(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09").get_data(as_text=True)
    assert "Poland" not in html and "Польша" in html and "Болгария" in html
    assert "Россия" not in html
    assert "Все страны" in html and "country=PL" in html
    # Сеть — как прототип аналитика (D722): оценка рядом с весом, без РС, выручки и проверки.
    head = html[html.index("<thead>") : html.index("</thead>")]
    top, bottom = head.split("</tr>")[:2]
    pick = r"<a class=\"qa-sort\"[^>]*>([^<]+?)(?: [▲▼])?</a>"
    assert re.findall(pick, top) == ["Страна", "Рейтинг, из 5", "ЛКО, из 5 · 50%"]  # на оба этажа
    assert re.findall(pick, bottom) == [
        "Из 100",
        "Из 5",
        "Из 100",
        "Из 5",
        "РКО, из 100",
        "РКО adj, из 5",
        "Проверок в нед.",
        "Вес",
        "Оценка",
        "Вес",
        "Оценка",
        "Вес (20%)",
        "Оценка",
        "Вес",
        "Охват заказов",
        "Агрегаторы",
        "Приложение и сайт",
        "Прочее",
    ]
    for group in (
        "РС · 25%",
        "Аудит девелопера · 25%",
        "РКО",
        "КР",
        "Карты",
        "Агрегаторы",
        "Доли заказов",
    ):
        assert f'class="qa-group qa-edge">{group}' in head, group
    for gone in ("Зал", "Доставка", "Выручка"):
        assert gone not in head, gone


def test_country_page_shows_all_blocks_and_core_numbers(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)
    for block in (
        "Пиццерии",
        "Агрегаторы",
        "Выручка",
        "Источник заказа",
        "Клиентский рейтинг",
        "Карты",
        "Периоды РКО и РС",
    ):
        assert block in html, block
    assert "Warsaw-1" in html and "Krakow-1" in html
    assert "PLN" in html and "Зал" in html and "Доставка" in html
    assert "4.68" in html or "4.67" in html  # КР: (4.6*10 + 4.7*30) / 40, не прочерк
    assert "Wolt" in html and "Pyszne" in html
    assert "Приложение" in html  # источник заказа переведён, а не «MobileApp»


def test_unit_name_and_audit_cell_link_to_unit_screen(
    ук: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1603: имя пиццерии ведёт на её экран, «Проверка» — к самой проверке; у пиццерии вне
    справочника (нет цели) имя остаётся текстом."""
    from src.db import directory

    monkeypatch.setattr(
        directory,
        "list_units",
        lambda **_: [directory.Unit("unit-pl1", "Warsaw-1", PL1, (), "PL")],
    )
    monkeypatch.setattr(quality_read, "audit_inspections", lambda *a, **k: {PL1: "insp-7"})
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)
    assert re.search(r'<a href="/units/unit-pl1[^"]*">Warsaw-1</a>', html)
    assert re.search(r'<a href="/inspections/insp-7[^"]*">90\.0</a>', html)
    assert "<td>Krakow-1</td>" in html  # в справочнике его нет — текст, не ссылка
    period = ук.get("/quality?country=PL&from=2026-08-01&to=2026-09-30").get_data(as_text=True)
    assert "/units/unit-pl1" in period
    assert "inspection=insp-7" not in period  # several months do not identify one inspection


def test_periods_block_falls_back_to_stored_scores_when_dodois_has_none(
    ук: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1604: периодов Dodo IS нет, а РКО и РС в таблице есть (из `ratings.scores`) — блок
    «Периоды» показывает те же записанные оценки, статус публикации — как записан."""
    wk = (date(2026, 9, 7), date(2026, 9, 13))
    rows = (
        quality_read.PeriodScore(PL1, "Warsaw-1", "PL", "rko", D("90"), 5, None, *wk, "calculated"),
        quality_read.PeriodScore(PL2, "Krakow-1", "PL", "rko", D("80"), 5, None, *wk, "calculated"),
        quality_read.PeriodScore(
            PL1, "Warsaw-1", "PL", "rs", D("92"), None, None,
            date(2026, 8, 31), date(2026, 9, 13), "published",
        ),
    )  # fmt: skip
    monkeypatch.setattr(quality_read, "period_scores", lambda countries, month: rows)
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)
    block = html.split("Периоды РКО и РС", 1)[1]
    assert "07.09–13.09" in block and "31.08–13.09" in block
    assert "<td>РКО, неделя</td>" in block and "<td>РС</td>" in block
    assert "85.0" in block  # средняя двух пиццерий за неделю: (90 + 80) / 2 — записанные значения
    assert "опубликовано" in block and "предварительно" in block.lower()


def test_country_without_dodois_says_it_is_not_connected(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=BG&month=2026-09").get_data(as_text=True)
    assert "страна не подключена" in html
    assert "Sofia-1" in html


def test_no_country_ranking_or_obsolete_labels(ук: FlaskClient) -> None:
    """D804: рейтинг трёх блоков доступен; мест стран и прежних ярлыков нет."""
    banned = ("ЭС", "Лучший клиентский", "Эталон стандартов")
    for url in (
        "/quality?month=2026-09",
        "/quality?country=PL&month=2026-09",
        "/quality?month=2026-09&lang=en",
        "/quality?country=PL&month=2026-09&lang=en",
    ):
        html = ук.get(url).get_data(as_text=True)
        for word in banned:
            assert word not in html, (url, word)
        assert "место" not in html


def test_country_page_shows_total_weights_and_how_it_is_computed(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)

    assert "Рейтинг, из 5" in html and "Вес (20%)" in html and ">Веса<" not in html
    assert (
        "простое среднее готовых рейтингов пиццерий" in html
    )  # итог страны — по строке страны (D722)
    assert "Как считается итог" in html
    # Пороги веса РКО и вес карт — из констант, словами.
    assert "нет проверок — 0%" in html and "меньше 2 — 10%" in html
    assert "меньше 5 — 30%" in html and "5 и больше — 50%" in html
    assert "Вес карт — 20%" in html and "делится на 20" in html
    # Веса пиццерии в процентах целыми: у Warsaw-1 есть карты, КР и агрегаторы.
    assert "20%" in html and "ЛКО" in html  # колонка стран слева: «Итог … · РКО … · РС …»
    en = ук.get("/quality?country=PL&month=2026-09&lang=en").get_data(as_text=True)
    assert "How the total is computed" in en and "Rating, of 5" in en
    assert "simple mean of calculated pizzeria ratings" in en and "Weight (20%)" in en


def test_total_column_sorts(ук: FlaskClient) -> None:
    assert ук.get("/quality?country=PL&month=2026-09&sort=total&dir=desc").status_code == 200
    assert ук.get("/quality?month=2026-09&sort=w_kr&dir=asc").status_code == 200


def test_rko_below_thresholds_is_tinted_like_ratings(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)

    assert "qa-tone--mid" in html  # Krakow-1: РКО 80 — жёлтая зона (80–90)
    assert "qa-tone--bad" not in html  # красного (ниже 80) здесь нет


def test_units_sort_by_column_with_missing_values_last(ук: FlaskClient) -> None:
    desc = ук.get("/quality?country=PL&month=2026-09&sort=rko&dir=desc").get_data(as_text=True)
    asc = ук.get("/quality?country=PL&month=2026-09&sort=rko&dir=asc").get_data(as_text=True)

    # Сортируется таблица; приоритеты управленческого обзора от неё не зависят.
    desc = desc.split('id="quality-details"', 1)[1]
    asc = asc.split('id="quality-details"', 1)[1]
    assert desc.index("Warsaw-1") < desc.index("Krakow-1")  # РКО 90.89 против 80
    assert asc.index("Krakow-1") < asc.index("Warsaw-1")
    assert "aria-sort" in desc


def test_month_without_data_is_an_honest_empty_state(
    ук: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(quality_read, "unit_names", lambda *_: ())
    html = ук.get("/quality?country=PL&month=2026-08").get_data(as_text=True)
    assert "нет данных качества" in html


def test_default_month_is_the_current_one_and_marked_in_progress(ук: FlaskClient) -> None:
    html = ук.get("/quality").get_data(as_text=True)

    assert "месяц идёт" in html
    assert f"from={date.today():%Y-%m}-01" in html  # ссылки несут период явно


def test_past_month_is_not_marked_in_progress(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09").get_data(as_text=True)

    # Выбран прошлый месяц: пометки «месяц идёт» нет нигде.
    assert "месяц идёт" not in html


def test_foreign_country_is_404(ук: FlaskClient) -> None:
    assert ук.get("/quality?country=RU").status_code == 404


def test_rko_month_rule_is_explained_under_the_question_mark(ук: FlaskClient) -> None:
    ru = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)
    en = ук.get("/quality?country=PL&month=2026-09&lang=en").get_data(as_text=True)
    assert "РКО за месяц — все недели, задевшие месяц." in ru
    assert "RKO for a month — every week touching the month." in en


def test_english_texts_exist(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09&lang=en").get_data(as_text=True)
    assert "Order source" in html and "Pizzerias" in html and "Revenue" in html


def test_partner_sees_only_own_countries(monkeypatch: pytest.MonkeyPatch, чтения: None) -> None:
    for client in _client(monkeypatch, tenant="LV", role="admin", countries=("PL",)):
        html = client.get("/quality?month=2026-09").get_data(as_text=True)
        assert "Польша" in html and "Болгария" not in html
        assert client.get("/quality?country=BG").status_code == 404


def test_database_failure_shows_message_not_traceback(
    monkeypatch: pytest.MonkeyPatch, ук: FlaskClient
) -> None:
    from src.db.errors import RatingsError

    def boom(*_a: object, **_k: object) -> None:
        raise RatingsError("down")

    monkeypatch.setattr(quality_read, "period_scores", boom)
    response = ук.get("/quality?month=2026-09")
    assert response.status_code == 200
    assert "не прочитались" in response.get_data(as_text=True)


def test_dodois_not_collected_for_connected_country(
    monkeypatch: pytest.MonkeyPatch, ук: FlaskClient
) -> None:
    login = type("L", (), {"country": "BG"})()
    monkeypatch.setattr(dodois_logins, "list_logins", lambda: (login,))
    html = ук.get("/quality?country=BG&month=2026-09").get_data(as_text=True)
    assert "ещё не собраны" in html


def test_quality_renders_on_demo_stand_without_dodois_data(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    # Демо: данных Dodo IS нет (сборщик на демо не засеян), рейтинги и карты — как есть.
    monkeypatch.setattr(dodois_metrics, "unit_sales", lambda code, month: [])
    monkeypatch.setattr(dodois_metrics, "unit_aggregator_orders", lambda code, month: [])
    monkeypatch.setattr(dodois_metrics, "unit_kr", lambda code, month: [])
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    with собрать(tenant="HQ", demo=True).test_client() as client:
        assert войти(client).status_code == 302
        for url in ("/quality", "/quality?country=PL", "/quality?country=BG&month=2026-09"):
            response = client.get(url)
            assert response.status_code == 200, url
            assert "не прочитались" not in response.get_data(as_text=True), url


def test_empty_later_month_links_to_saved_data_without_changing_default(
    ук: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def latest(countries):
        calls.append(tuple(countries))
        return MONTH

    monkeypatch.setattr(dodois_metrics, "latest_available_month", latest)
    response = ук.get("/quality?country=PL&month=2026-10&lang=ru")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Последний месяц с сохранёнными данными Dodo IS" in html
    assert "from=2026-09-01" in html and "to=2026-09-30" in html
    assert calls == [("PL",)]


BG2, BG3 = "d" * 32, "e" * 32


def _registry_only_units(monkeypatch: pytest.MonkeyPatch) -> None:
    """Пиццерии BG2 и BG3 есть только в реестре; за месяц у них лишь оценки агрегатора и карт."""
    monkeypatch.setattr(
        agg_store,
        "units",
        lambda countries=None: (
            agg_store.UnitRow(BG2, "BG", "Plovdiv-1", 0.0, 0.0, True, MONTH, MONTH),
            agg_store.UnitRow(BG3, "BG", "Varna-1", 0.0, 0.0, True, MONTH, MONTH),
        ),
    )
    monkeypatch.setattr(
        agg_store,
        "latest",
        lambda countries, until=None: (
            agg_store.LatestRating("BG", "glovo", BG2, 9.0, 10, 20, date(2026, 9, 25)),
        ),
    )
    monkeypatch.setattr(
        maps_reviews_store,
        "monthly_stats",
        lambda provider, *, until: maps_reviews_store.MonthlyStats(
            {BG3: {MONTH: (40, D("168"))}} if provider == 2 else {}, MONTH
        ),
    )


def test_unit_with_only_aggregator_or_map_rating_is_not_lost(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    from src.ratings import quality_data

    _registry_only_units(monkeypatch)
    found = quality_data.load_month(Reach("HQ", None, ("BG",)), ("BG",), MONTH)["BG"]
    by_name = {u.name: u for u in found.units}

    assert {"Sofia-1", "Plovdiv-1", "Varna-1"} <= set(by_name)
    assert by_name["Plovdiv-1"].values["aggs"] == D("4.5")  # 9 из 10 → 4.5 из 5
    assert by_name["Varna-1"].values["maps"] == D("4.2")
    assert found.values["maps"] == D("4.2") and found.values["aggs"] == D("4.5")


def test_network_moves_countries_without_values_under_the_table(
    monkeypatch: pytest.MonkeyPatch, ук: FlaskClient
) -> None:
    monkeypatch.setattr(
        read,
        "countries",
        lambda: (*_countries(), read.CountryRow("SK", "Словакия", "Slovakia", None, True)),
    )
    html = ук.get("/quality?month=2026-09").get_data(as_text=True)
    table = html[html.index("<tbody>") : html.index("</tbody>")]

    assert "Польша" in table and "Болгария" in table  # есть РКО и РС
    assert "Словакия" not in table
    assert "Нет данных за сентябрь 2026 (1): " in html
    assert "qa-nodata" in html and "country=SK" in html.split("qa-nodata")[1]


def test_header_has_two_floors_with_groups(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)

    assert 'colspan="4"' in html and 'colspan="2"' in html and 'rowspan="2"' in html
    assert "qa-edge" in html


def test_maps_header_has_how_it_is_computed_tip_in_both_languages(ук: FlaskClient) -> None:
    for url, phrase in (
        ("/quality?month=2026-09", "среднее оценок, поставленных в этом месяце"),
        ("/quality?country=PL&month=2026-09", "среднее оценок, поставленных в этом месяце"),
        ("/quality?country=PL&month=2026-09&lang=en", "mean of the ratings given in that month"),
    ):
        html = ук.get(url).get_data(as_text=True)
        assert phrase in html, url
        assert html.count("info-qmaps") >= 1, url


def _between(html: str, start: str, end: str) -> str:
    first = html.index(start)
    return html[first : html.index(end, first)]


def test_no_left_column_and_filters_block_has_country_select_and_period(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09").get_data(as_text=True)

    assert "pk-rail" not in html and "pk-shell--solo" in html
    filters = _between(html, 'class="cstrip"', "</table>")
    select = _between(filters, "<select", "</select>")
    assert "Все страны" in select and "Польша" in select and "Болгария" in select
    assert "Россия" not in select  # вне охвата IMF
    assert "country=PL" in select
    assert "data-pcal" in filters and "speriod" in filters  # общий календарь периода
    assert 'name="from"' in filters and 'value="2026-09-01"' in filters


def test_compact_top_has_one_h1_no_kicker_and_filters_in_strip(ук: FlaskClient) -> None:
    for url in ("/quality?month=2026-09", "/quality?country=PL&month=2026-09"):
        html = ук.get(url).get_data(as_text=True)

        assert html.count("<h1") == 1, url
        assert "КАЧЕСТВО · СЕТЬ" not in html.upper() and "pk-kicker" not in html, url
        assert "pk-title" not in html and "qa-filters" not in html, url
        header = _between(html, 'class="page-heading"', "</header>")
        assert "info-quality" in header and "info-qfresh" in header, url  # оба «?» у заголовка
        strip = _between(html, 'class="cstrip"', "cbar__title")
        assert "<select" in strip and "data-pcal" in strip, url
        assert "cbar" in html, url  # шапка блока таблицы — общим block_bar


def test_country_filter_keeps_period_and_sort(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09&sort=total&dir=desc").get_data(as_text=True)
    select = _between(html, '<select class="pickselect" data-pick-nav', "</select>")

    assert "country=PL" in select and "from=2026-09-01" in select
    assert "sort=total" in select and "dir=desc" in select


def test_period_form_keeps_country_and_sort(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09&sort=rko&dir=asc").get_data(as_text=True)
    form = _between(html, "data-pcal", "pcal__native")

    assert 'name="country" value="PL"' in form and 'name="sort" value="rko"' in form
    assert 'name="dir" value="asc"' in form


def test_country_page_has_country_selected_and_no_rail(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)

    assert "pk-rail" not in html
    assert re.search(r'<option value="[^"]*country=PL[^"]*" selected>', html)


def test_old_month_address_opens_that_month(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09").get_data(as_text=True)

    row = _between(html, "<td>Warsaw-1</td>", "</tr>")
    assert "90.9" in row
    assert 'value="2026-09-01"' in html and 'value="2026-09-30"' in html


def test_period_from_to_opens_the_month_it_touches(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&from=2026-09-10&to=2026-09-20").get_data(as_text=True)

    assert "90.9" in _between(html, "<td>Warsaw-1</td>", "</tr>")


def test_two_month_period_averages_units_and_says_by_months(
    monkeypatch: pytest.MonkeyPatch, ук: FlaskClient
) -> None:
    # Октябрь: РКО Warsaw-1 — 70, Krakow-1 нет. За два месяца: Warsaw-1 (90.89 + 70) / 2.
    october = date(2026, 10, 1)
    base = _scores

    def scores(countries: object, month: date) -> tuple[quality_read.PeriodScore, ...]:
        if month == october:
            return (quality_read.PeriodScore(PL1, "Warsaw-1", "PL", "rko", D("70"), 5, None),)
        return base(countries, month)

    monkeypatch.setattr(quality_read, "period_scores", scores)
    html = ук.get("/quality?country=PL&from=2026-09-01&to=2026-10-31").get_data(as_text=True)
    row = _between(html, "<td>Warsaw-1</td>", "</tr>")

    assert "80.4" in row and "90.9" not in row  # (90.89 + 70) / 2 = 80.445
    assert "Считается по месяцам: сен–окт 2026." in html
    krakow = _between(html, "<td>Krakow-1</td>", "</tr>")
    assert "80.0" in krakow  # единственный месяц с данными — не тянет к нулю


def test_future_start_falls_back_to_current_month(ук: FlaskClient) -> None:
    html = ук.get("/quality?from=2099-01-01&to=2099-02-01").get_data(as_text=True)

    assert "месяц идёт" in html


def test_foreign_country_is_404_with_period(ук: FlaskClient) -> None:
    assert ук.get("/quality?country=RU&from=2026-09-01&to=2026-10-31").status_code == 404


def test_filters_in_english(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09&lang=en").get_data(as_text=True)

    assert "All countries" in html and ">Country<" in html and ">Period<" in html


def test_period_sums_orders_and_revenue_and_shares_come_from_the_sums(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    from src.ratings import quality_data

    october = date(2026, 10, 1)
    monkeypatch.setattr(
        dodois_metrics,
        "unit_sales",
        lambda code, month: (
            _poland_sales(code, month)
            if month == MONTH
            else [dodois_metrics.UnitSales(PL1, "Dine-in", "Dine-in", 60, D("6000"), "PLN")]
            if "PL" in code and month == october
            else []
        ),
    )
    found = quality_data.load_period(Reach("HQ", None, ("PL",)), ("PL",), (MONTH, october))["PL"]
    values = found.units[0].values if found.units[0].dodo_id == PL1 else found.units[1].values

    assert values["rev_dine"] == D("10000")  # 4000 + 6000
    # доля «прочих» — от сумм заказов: (40 + 60) / (100 + 60) = 62.5%, а не среднее 40% и 100%
    assert values["share_other"] == D("0.625")
    assert found.values["rev_dine"] == D("10000") and found.currency == "PLN"


def test_question_mark_is_short(ук: FlaskClient) -> None:
    """Подсказка «?» — несколько коротких строк, а не простыня (владелец 12.11.2026)."""
    from src.web import quality_page

    rows = quality_page._freshness_rows("ru", show_audit=True)
    method = [r for r in rows if not r.startswith(("Dodo IS", "РКО и РС"))]
    assert len(method) <= 5
    assert all(len(r) <= 90 for r in method), method
