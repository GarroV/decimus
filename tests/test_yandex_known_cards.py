"""A restaurant hidden from delivery search still has its own public rating."""

from dataclasses import replace
from datetime import date
from unittest.mock import Mock

import pytest

from src.db.agg_store import PointRow, RatingRow
from src.ratings.aggregators import base, collect, migros_relay
from src.ratings.aggregators import yandex_eda as yandex
from src.ratings.maps_link import DodoUnit

UNIT = DodoUnit("1" * 32, "Минск-3", 53.946328, 27.688062, "BY")
POINT = PointRow(
    "yandex_eda",
    "dodo_pjv6n",
    "BY",
    "Додо пицца",
    None,
    UNIT.lat,
    UNIT.lng,
    UNIT.dodo_id,
    UNIT.name,
    0,
    {},
)


def payload(slug="dodo_pjv6n", name="Додо пицца", lat=UNIT.lat, lng=UNIT.lng):
    return {
        "payload": {
            "foundPlace": {
                "place": {
                    "slug": slug,
                    "name": name,
                    "rating": 4.7,
                    "ratingCount": 102,
                    "address": {"location": {"latitude": lat, "longitude": lng}},
                }
            }
        }
    }


def test_exact_public_card_has_no_delivery_location_and_uses_relay(monkeypatch):
    monkeypatch.setenv("MIGROS_RELAY_URL", "https://relay.example")
    http = Mock()
    http.get.return_value = payload()
    found = yandex.refresh(http, POINT)
    assert (found.point_key, found.score, found.votes, found.is_open) == (
        POINT.point_key,
        4.7,
        102,
        None,
    )
    assert http.get.call_args.args[0] == "https://relay.example/yandex/catalog/dodo_pjv6n"
    assert (
        migros_relay.yandex_card_target("/yandex/catalog/dodo_pjv6n")
        == "https://eda.yandex.by/api/v2/catalog/dodo_pjv6n"
    )
    assert (
        migros_relay.yandex_card_target("/yandex/catalog/dodo_pjv6n?host=uz")
        == "https://eda.yandex.uz/api/v2/catalog/dodo_pjv6n"
    )


@pytest.mark.parametrize(
    "response", [payload(slug="another"), payload(name="Other restaurant"), {}]
)
def test_unexpected_card_is_rejected(monkeypatch, response):
    monkeypatch.delenv("MIGROS_RELAY_URL", raising=False)
    http = Mock()
    http.get.return_value = response
    with pytest.raises(base.AggregatorError):
        yandex.refresh(http, POINT)


def test_regional_404_uses_the_public_common_catalog_api(monkeypatch):
    monkeypatch.setenv("MIGROS_RELAY_URL", "https://relay.example")
    http = Mock()
    http.get.side_effect = [base.AggregatorError("HTTP 404"), payload()]
    assert yandex.refresh(http, POINT).score == 4.7
    assert [call.args[0] for call in http.get.call_args_list] == [
        "https://relay.example/yandex/catalog/dodo_pjv6n",
        "https://relay.example/yandex/catalog/dodo_pjv6n?host=ru",
    ]
    assert (
        migros_relay.yandex_card_target("/yandex/catalog/dodo_pjv6n?host=ru")
        == "https://eda.yandex.ru/api/v2/catalog/dodo_pjv6n"
    )


@pytest.mark.parametrize("status", [403, 429, 502])
def test_catalog_fallback_does_not_retry_access_denial_or_rate_limits(monkeypatch, status):
    monkeypatch.delenv("MIGROS_RELAY_URL", raising=False)
    http = Mock()
    http.get.side_effect = base.AggregatorError(f"HTTP {status}")
    with pytest.raises(base.AggregatorError):
        yandex.refresh(http, POINT)
    http.get.assert_called_once()


def test_collection_refreshes_known_unit_before_delivery_discovery(monkeypatch):
    http = Mock()
    http.get.return_value = payload()
    monkeypatch.setattr(collect.base, "Http", lambda *a, **k: http)
    monkeypatch.setattr(collect.agg_store, "known_points", lambda *a, **k: (POINT,))
    search = Mock(return_value=[])
    monkeypatch.setattr(yandex, "search", search)
    points, ratings, errors, _, _ = collect._search_one(yandex, [UNIT], date(2026, 12, 18))
    assert len(points) == len(ratings) == 1
    assert errors == 0
    assert points[0].dodo_id == UNIT.dodo_id and ratings[0].score == 4.7
    search.assert_not_called()


def test_wrong_location_never_replaces_the_requested_restaurant(monkeypatch):
    http = Mock()
    http.get.return_value = payload(lat=53.933624, lng=27.652157)
    monkeypatch.setattr(collect.base, "Http", lambda *a, **k: http)
    monkeypatch.setattr(collect.agg_store, "known_points", lambda *a, **k: (POINT,))
    search = Mock(return_value=[])
    monkeypatch.setattr(yandex, "search", search)
    points, ratings, _, _, _ = collect._search_one(yandex, [UNIT], date(2026, 12, 18))
    assert not points and not ratings
    search.assert_called_once()


def test_failed_known_card_falls_back_to_discovery(monkeypatch):
    http = Mock()
    http.get.side_effect = base.AggregatorError("HTTP 404")
    monkeypatch.setattr(collect.base, "Http", lambda *a, **k: http)
    monkeypatch.setattr(collect.agg_store, "known_points", lambda *a, **k: (POINT,))
    fresh = yandex.card(payload(slug="new-slug"), "new-slug", True)
    search = Mock(return_value=[fresh])
    monkeypatch.setattr(yandex, "search", search)
    points, ratings, _, _, _ = collect._search_one(yandex, [UNIT], date(2026, 12, 18))
    assert points[0].point_key == "new-slug" and ratings[0].score == 4.7
    search.assert_called_once()


def test_manual_location_pin_is_preserved(monkeypatch):
    http = Mock()
    http.get.return_value = payload(lat=53.933624, lng=27.652157)
    monkeypatch.setattr(collect.base, "Http", lambda *a, **k: http)
    monkeypatch.setattr(collect.agg_store, "known_points", lambda *a, **k: (POINT,))
    monkeypatch.setattr(yandex, "search", Mock(return_value=[]))
    points, ratings, _, _, _ = collect._search_one(
        yandex, [UNIT], date(2026, 12, 18), {POINT.point_key: UNIT.dodo_id}
    )
    assert points[0].dodo_id == UNIT.dodo_id and len(ratings) == 1


def test_known_card_errors_have_product_languages_and_english_fallback():
    from src.web.texts import UI_LANGS

    for code, entry in yandex.CARD_ERRORS.items():
        assert all(entry.get(lang) for lang in UI_LANGS)
        assert str(yandex.card_error(code, "unknown")) == entry["en"]


@pytest.mark.parametrize("missing", [True, False])
def test_missing_known_restaurant_is_reported_while_valid_ratings_are_saved(monkeypatch, missing):
    other = replace(UNIT, dodo_id="2" * 32, name="Минск-19")
    old = replace(POINT, point_key="old-card", dodo_id=other.dodo_id, dodo_name=other.name)
    # A replacement slug still covers the same restaurant identity.
    found = [POINT] if missing else [POINT, replace(old, point_key="new-card")]
    ratings = [
        RatingRow(yandex.KEY, p.point_key, date(2026, 12, 18), 4.7, 5, 102, True, None)
        for p in found
    ]
    known = Mock(return_value=(POINT, old))
    monkeypatch.setattr(collect.agg_store, "known_points", known)
    monkeypatch.setattr(collect.agg_store, "pins", lambda _: {})
    monkeypatch.setattr(collect.agg_store, "last_ok_points", lambda _: 2)
    monkeypatch.setattr(collect, "_search_one", lambda *a, **k: (found, ratings, 0, 2, None))
    save = Mock(side_effect=lambda p, r: (len(p), len(r)))
    log = Mock()
    monkeypatch.setattr(collect.agg_store, "save", save)
    monkeypatch.setattr(collect.agg_store, "log_load", log)
    result = collect.run_one(yandex, [UNIT, other], date(2026, 12, 18))
    assert result.ok is not missing
    assert result.points == len(found)
    assert result.ratings == len(ratings)
    save.assert_called_once_with(found, ratings)
    assert (other.name in (result.error or "")) is missing
    assert log.call_args.kwargs["ok"] is not missing
    known.assert_called_once_with(yandex.KEY, recent_first=True)


def test_coverage_warning_has_product_languages_and_english_fallback():
    from src.web.texts import UI_LANGS

    assert all(collect.COVERAGE_ERRORS.get(lang) for lang in UI_LANGS)
    assert collect.coverage_error([UNIT.name], "unknown") == collect.coverage_error([UNIT.name])
