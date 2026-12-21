"""Главная качества «Кластеры» и разбор кластера (D817): вход, фильтры, охват, роли."""

# ruff: noqa: F811

import pytest
from flask.testing import FlaskClient
from test_web_quality import PL1, _client, ук, чтения  # noqa: F401


def test_quality_opens_on_clusters_with_network_and_cards(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09&lang=en").get_data(as_text=True)
    assert "qa-proposal--clusters" in html
    assert "Network score, out of 5" in html
    # Справочник фикстуры кладёт страны в OTHER: одна карточка с двумя странами.
    assert "variant=cluster&amp;cluster=OTHER" in html
    assert "Bulgaria" in html and "Poland" in html
    assert "Russia" not in html  # не IMF — не в охвате


def test_old_area_overview_address_opens_clusters(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09&variant=map").get_data(as_text=True)
    assert "qa-proposal--clusters" in html


def test_cluster_detail_lists_countries_units_and_links_country_analysis(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09&variant=cluster&cluster=OTHER&lang=en").get_data(
        as_text=True
    )
    assert "qa-proposal--cluster" in html
    assert "Areas against the network" in html and "Needs attention" in html
    assert "Warsaw-1" in html and "Krakow-1" in html and "Sofia-1" in html
    assert "variant=overview&amp;country=PL" in html or "country=PL&amp;" in html


def test_cluster_filter_narrows_to_picked_country_and_units(ук: FlaskClient) -> None:
    by_country = ук.get(
        "/quality?month=2026-09&variant=cluster&cluster=OTHER&c=PL&lang=en"
    ).get_data(as_text=True)
    table = by_country.split("Lowest score first", 1)[1]
    assert "Warsaw-1" in table and "Sofia-1" not in table
    by_unit = ук.get(
        f"/quality?month=2026-09&variant=cluster&cluster=OTHER&u={PL1}&lang=en"
    ).get_data(as_text=True)
    table = by_unit.split("Lowest score first", 1)[1]
    assert "Warsaw-1" in table and "Krakow-1" not in table
    # Выбор не теряется при смене периода: календарь несёт кластер и пиццерию.
    assert f'name="u" value="{PL1}"' in by_unit and 'name="cluster" value="OTHER"' in by_unit


def test_unknown_or_foreign_cluster_is_not_found(ук: FlaskClient) -> None:
    assert ук.get("/quality?month=2026-09&variant=cluster&cluster=MENA").status_code == 404
    assert ук.get("/quality?month=2026-09&variant=cluster&cluster=../x").status_code == 404


def test_cluster_without_audit_right_shows_no_total(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    for client in _client(monkeypatch, role="control", countries=("PL",)):
        html = client.get("/quality?month=2026-09&variant=cluster&cluster=OTHER").get_data(
            as_text=True
        )
    assert "Аудит недоступен вашей роли" in html
    assert "Sofia-1" not in html  # чужая страна охвата не появляется
    assert ">Аудит<" not in html
