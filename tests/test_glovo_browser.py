"""Glovo delivery location: same-brand stores must not share ratings."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest

from src.db.agg_store import PointRow
from src.ratings.aggregators import glovo, glovo_browser
from src.ratings.aggregators.base import AggregatorError


def test_temporarily_closed_store_uses_the_public_website_lookup():
    """The old request returned404 for a live branch missing from delivery selection."""
    browser = Mock()

    def public_store(url, headers):
        if parse_qs(urlsplit(url).query) != {
            "includeClosed": ["true"],
            "includeDisabled": ["false"],
        }:
            raise AggregatorError("HTTP 404")
        glovo_browser.delivery_request(url, headers)
        return {
            "addressId": 933377,
            "open": False,
            "ratingInfo": {"ratingValue": 0.96, "ratingCount": 123},
        }

    browser.get.side_effect = public_store
    point = PointRow(
        "glovo",
        "933377",
        "BG",
        "Dodo Pizza",
        None,
        42.424,
        25.626,
        None,
        "Stara Zagora-1",
        None,
        {"store_id": 579071, "city_code": "SZR", "country": "BG", "lat": 42.424, "lng": 25.626},
    )
    found = glovo.refresh(browser, point)
    assert found.point_key == "933377" and found.score == 96 and found.is_open is False


@pytest.mark.parametrize("closed", [AggregatorError("Glovo browser HTTP 404"), {"addressId": 999}])
def test_closed_selection_can_fall_back_only_to_the_exact_original_address(closed):
    point = PointRow(
        "glovo", "921881", "RO", "Dodo", None, 44.45, 26.12, None, None, None, {"store_id": 175859}
    )
    browser = Mock()
    browser.get.side_effect = [
        closed,
        {"addressId": 921881, "ratingInfo": {"ratingValue": 0.978, "ratingCount": 876}},
    ]
    found = glovo.refresh(browser, point)
    assert found.point_key == "921881" and found.score == 97.8
    assert urlsplit(browser.get.call_args_list[1].args[0]).query == ""


@pytest.mark.parametrize("status", [401, 403, 429, 503])
def test_public_store_selection_does_not_fall_back_on_access_or_transient_failure(status):
    point = PointRow(
        "glovo", "921881", "RO", "Dodo", None, 44.45, 26.12, None, None, None, {"store_id": 175859}
    )
    browser = Mock()
    browser.get.side_effect = AggregatorError(f"Glovo browser HTTP {status}")
    with pytest.raises(AggregatorError):
        glovo.refresh(browser, point)
    browser.get.assert_called_once()


def test_partial_glovo_collection_keeps_valid_values_and_reports_failure(monkeypatch):
    from datetime import date

    from src.db import agg_store
    from src.db.agg_store import RatingRow
    from src.ratings.aggregators import collect

    point = PointRow("glovo", "933377", "BG", "Dodo", None, None, None, None, None, None, {})
    ratings = [RatingRow("glovo", point.point_key, date(2026, 12, 18), 96.8, 100, 87, True, False)]
    monkeypatch.setattr(
        collect, "_known_one", lambda *a: ([point], ratings, 1, 2, "Abuja-4: HTTP 404")
    )
    monkeypatch.setattr(agg_store, "last_ok_points", lambda _: 2)
    monkeypatch.setattr(agg_store, "log_load", Mock())
    save = Mock(return_value=(1, 1))
    monkeypatch.setattr(agg_store, "save", save)
    result = collect.run_one(glovo, [], date(2026, 12, 18))
    assert not result.ok and result.ratings == 1
    assert "Abuja-4" in result.error
    save.assert_called_once_with([point], ratings)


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
