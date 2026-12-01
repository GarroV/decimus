"""Country-internal inspections are readable by HQ and the matching country only."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import requires_db
from db_harness import привязать_страну, слить_проверку
from test_db_reach import сеть  # noqa: F401
from web_harness import войти, подменить_двери, собрать

from src.db import queries
from src.db.reach import reach_of
from src.web import country, inspections, overview


@requires_db
def test_registry_country_and_direct_cards_respect_internal_country_scope(
    сеть: dict[str, str],  # noqa: F811
    pg_dsn: str,
    db_env: str,
    domain_env: Path,
) -> None:
    привязать_страну(pg_dsn, tenant="AM", country="AM")
    internal_am = слить_проверку(unit="Yerevan-1", tenant="AM")
    pending_am = слить_проверку(unit="Yerevan-1", tenant="AM", accept=False)
    internal_ge = сеть["партнёр_батуми"]
    all_ids = {*сеть.values(), internal_am}

    # Only catalog readers opt in; HQ statistics retain the previous dataset.
    default = {row.id for row in queries.list_inspections(reach=reach_of("HQ"))}
    assert internal_ge not in default and internal_am not in default
    for tenant, code, permitted, forbidden in [
        ("HQ", "AM", all_ids, set()),
        ("GE", "GE", {сеть["уК_батуми"], internal_ge}, {internal_am, pending_am}),
        ("AM", "AM", {сеть["уК_ереван"], internal_am}, {internal_ge}),
    ]:
        reach = reach_of(tenant)
        registry = inspections.load_registry(reach=reach, limit=100)
        visible = {row.id for row in registry.rows}
        assert visible == permitted
        assert registry.place_counts is not None
        assert sum(total for _country, _city, total in registry.place_counts) == len(permitted)
        assert not forbidden & {row.id for row in registry.review}
        for identifier in forbidden:
            assert inspections.load_card(identifier, reach=reach) is None
        for identifier in permitted:
            assert inspections.load_card(identifier, reach=reach) is not None
        view = country.load(
            reach=reach,
            limit=100,
            code=code,
            selection=overview.Selection(period="all"),
        )
        assert view.inspections is not None
        catalog = {row.id for row in view.inspections}
        expected = (
            {сеть["уК_ереван"], internal_am} if code == "AM" else {сеть["уК_батуми"], internal_ge}
        )
        assert catalog == expected


@requires_db
def test_authenticated_partner_cannot_open_foreign_internal_card_or_country(
    сеть: dict[str, str],  # noqa: F811
    pg_dsn: str,
    db_env: str,
    domain_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    привязать_страну(pg_dsn, tenant="AM", country="AM")
    foreign = слить_проверку(unit="Yerevan-1", tenant="AM", accept=False)
    подменить_двери(monkeypatch, tenant="GE", role="admin")
    monkeypatch.setattr("src.web.auth.reach_of", reach_of)
    with собрать(tenant="GE").test_client() as client:
        assert войти(client).status_code == 302
        for path in [f"/inspections/{foreign}", "/country/AM"]:
            response = client.get(path)
            assert response.status_code == 404
            assert "Yerevan" not in response.get_data(as_text=True)
        page = client.get("/inspections").get_data(as_text=True)
        assert 'data-inspection-scope="internal"' in page
        assert 'data-inspection-scope="hq"' in page
        assert "Внутренняя" in page and "Грузия" in page
        assert "Yerevan" not in page
        own = client.get(f"/inspections/{сеть['партнёр_батуми']}")
        assert own.status_code == 200
        assert 'data-inspection-scope="internal"' in own.get_data(as_text=True)
