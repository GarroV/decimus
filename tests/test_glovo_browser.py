"""Glovo delivery location: same-brand stores must not share ratings."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import Mock

import pytest

from src.db.agg_store import PointRow
from src.ratings.aggregators import glovo, glovo_browser
from src.ratings.aggregators.base import AggregatorError


def test_browser_transport_is_used_for_the_actual_delivery_location(monkeypatch):
    monkeypatch.setenv("GLOVO_CHROME", "/test/chrome")
    browser = Mock()
    browser.get.return_value = {
        "addressId": 298284,
        "ratingInfo": {"ratingValue": 0.977, "ratingCount": 1224},
    }

    @contextmanager
    def opened(*args, **kwargs):
        yield browser

    monkeypatch.setattr(glovo_browser, "open_client", opened)
    point = PointRow(
        "glovo",
        "298284",
        "RO",
        "Dodo Pizza",
        None,
        44.3850392,
        26.116297,
        None,
        "Bucharest-3",
        None,
        {
            "store_id": 175859,
            "city_code": "BUC",
            "country": "RO",
            "lat": 44.3850392,
            "lng": 26.116297,
        },
    )
    with glovo.client() as http:
        found = glovo.refresh(http, point)
        assert (found.score, found.votes) == (97.7, 1224)
        sent = browser.get.call_args.args[1]
        assert sent["Glovo-Delivery-Location-Latitude"] == "44.3850392"
        assert sent["Glovo-Delivery-Location-Longitude"] == "26.116297"
        browser.get.return_value["addressId"] = 921881
        with pytest.raises(AggregatorError):
            glovo.refresh(http, point)


@pytest.mark.parametrize(
    "url,headers",
    [
        ("https://example.com/v3/stores/1", {}),
        ("https://api.glovoapp.com/v3/stores/1?redirect=1", {}),
        (
            "https://api.glovoapp.com/v3/stores/1",
            {
                "Glovo-Location-City-Code": "BUC",
                "Glovo-Location-Country-Code": "RO",
                "Glovo-Delivery-Location-Latitude": "nan",
                "Glovo-Delivery-Location-Longitude": "26",
            },
        ),
    ],
)
def test_invalid_target_or_location_is_rejected_before_browser_fetch(url, headers):
    with pytest.raises(AggregatorError):
        glovo_browser.delivery_request(url, headers)


def _session(monkeypatch, responses):
    page = Mock()
    request = Mock(url="https://api.glovoapp.com/features/query")
    request.all_headers.return_value = {"glovo-client-info": "public-test-visitor"}
    page.url = glovo_browser.HOME
    page.goto.side_effect = lambda *a, **k: page.on.call_args.args[1](request)
    page.evaluate.side_effect = responses
    monkeypatch.setattr(glovo_browser, "BACKOFF_SEC", 0)
    return glovo_browser.BrowserClient(page, 0), page


def _delivery(lat="44.38", lng="26.11", city="BUC", country="RO"):
    return {
        "Glovo-Delivery-Location-Latitude": lat,
        "Glovo-Delivery-Location-Longitude": lng,
        "Glovo-Location-City-Code": city,
        "Glovo-Location-Country-Code": country,
    }


def test_each_point_has_its_own_location_in_one_visitor_session(monkeypatch):
    session, page = _session(
        monkeypatch,
        [
            {"status": 200, "payload": {"addressId": 298284}},
            {"status": 200, "payload": {"addressId": 474737}},
        ],
    )
    session.get("https://api.glovoapp.com/v3/stores/175859", _delivery())
    session.get(
        "https://api.glovoapp.com/v3/stores/316571", _delivery("52.23", "20.99", "WAW", "PL")
    )
    first, second = [c.args[1]["location"] for c in page.evaluate.call_args_list]
    assert first["glovo-location-country-code"] == "RO"
    assert second["glovo-location-country-code"] == "PL"
    assert second["glovo-delivery-location-latitude"] == "52.23"


def test_browser_retries_transient_failure_but_does_not_retry_forbidden(monkeypatch):
    session, page = _session(
        monkeypatch,
        [
            {"status": 503},
            {"status": 200, "payload": {"addressId": 298284}},
            {"status": 403},
        ],
    )
    assert session.get("https://api.glovoapp.com/v3/stores/175859", _delivery()) == {
        "addressId": 298284
    }
    with pytest.raises(AggregatorError, match="403"):
        session.get("https://api.glovoapp.com/v3/stores/175859", _delivery())
    assert page.evaluate.call_count == 3


def test_browser_diagnostics_cover_interface_languages_and_fall_back_to_english():
    from string import Formatter

    from src.web.texts import UI_LANGS

    for code, entry in glovo_browser.ERRORS.items():
        fields = {name for _, name, _, _ in Formatter().parse(entry["en"]) if name}
        for lang in UI_LANGS:
            assert entry.get(lang)
            assert {name for _, name, _, _ in Formatter().parse(entry[lang]) if name} == fields
        params = dict.fromkeys(fields, 403)
        assert str(glovo_browser.failure(code, "unknown-language", **params)) == entry["en"].format(
            **params
        )
