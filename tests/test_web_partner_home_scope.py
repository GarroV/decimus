"""The partner landing identifies its country and keeps multiple-country scope selectable."""

from dataclasses import replace

import pytest
from test_web_overview import снимок
from web_harness import войти, подменить_двери, собрать

from src.db.reach import Reach
from src.web import auth, home_page, overview


@pytest.mark.parametrize("codes", [("SI",), ("RS", "AM", "KG")])
def test_partner_landing_has_explicit_scope_and_no_duplicate_filter_panel(monkeypatch, codes):
    подменить_двери(monkeypatch, tenant="PARTNER", role="admin")
    monkeypatch.setattr(auth, "reach_of", lambda _: Reach("PARTNER", None, codes))
    monkeypatch.setattr(home_page, "_groups", lambda _: ({}, {}))
    calls = []

    def load(**kw):
        calls.append(kw)
        return replace(снимок(), countries=tuple((c, 3) for c in codes))

    monkeypatch.setattr(overview, "load", load)
    client = собрать(tenant="PARTNER").test_client()
    assert войти(client).status_code == 302
    response = client.get("/overview")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "hm-partner-details" in html and "hm-filters__body" not in html
    assert calls[-1]["reach"].countries == codes
    if len(codes) == 1:
        assert "Главная · Словения" in html
        assert calls[-1]["selection"].country == "SI"
        assert "/country/SI" in html and "hm-partner-country" not in html
    else:
        assert "hm-partner-country" in html
        for code in codes:
            assert "country=" + code in html
    response = client.get("/overview?country=TR")
    assert response.status_code == 200 and calls[-1]["selection"].country != "TR"
