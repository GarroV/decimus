"""Yandex search must reach restaurants beyond the first public result page."""

from copy import deepcopy
from unittest.mock import Mock

import pytest

from src.ratings.aggregators import migros_relay, yandex_eda
from src.ratings.aggregators.base import AggregatorError


def page(slug=None, cursor=None):
    result = {"blocks": []}
    if slug:
        result["blocks"] = [
            {
                "payload": [
                    {
                        "slug": slug,
                        "title": "Додо Пицца",
                        "brand": {"slug": "dodo_picca"},
                        "available": False,
                    }
                ]
            }
        ]
    if cursor:
        result["pagination"] = {"context": cursor}
    return result


def test_restaurant_on_fourth_page_is_collected_and_cards_are_deduplicated(monkeypatch):
    monkeypatch.setenv("MIGROS_RELAY_URL", "https://relay.example")
    http = Mock()
    bodies = []
    responses = iter(
        [page(cursor="one"), page(cursor="two"), page("other", "three"), page("minsk-1")]
    )

    def post(url, body, headers):
        bodies.append(deepcopy(body))
        return next(responses)

    http.post.side_effect = post
    http.get.return_value = {
        "payload": {
            "foundPlace": {
                "place": {
                    "name": "Додо Пицца",
                    "rating": 4.8,
                    "ratingCount": "144",
                    "address": {"location": {"latitude": 53.847363, "longitude": 27.470895}},
                }
            }
        }
    }
    cache = {}
    found = yandex_eda.search(http, 53.847363, 27.470895, "BY", cache)
    assert {p.point_key for p in found} == {"other", "minsk-1"}
    assert all(p.score == 4.8 and p.is_open is False for p in found)
    assert [b.get("pagination") for b in bodies] == [
        None,
        {"context": "one"},
        {"context": "two"},
        {"context": "three"},
    ]
    assert http.get.call_count == 2
    http.post.side_effect = [page("minsk-1", "next"), page("minsk-1")]
    assert len(yandex_eda.search(http, 53.847363, 27.470895, "BY", cache)) == 1
    assert http.get.call_count == 2


@pytest.mark.parametrize(
    "pagination", [{"context": "repeat"}, {"context": 123}, {"unexpected": "cursor"}]
)
def test_invalid_or_repeated_cursor_fails_instead_of_accepting_partial_search(
    monkeypatch, pagination
):
    monkeypatch.delenv("MIGROS_RELAY_URL", raising=False)
    http = Mock()
    http.post.return_value = {"blocks": [], "pagination": pagination}
    with pytest.raises(AggregatorError):
        yandex_eda.search(http, 1.0, 2.0, "BY", {})
    assert http.post.call_count <= 2


def test_search_has_a_page_limit_and_does_not_accept_a_truncated_result(monkeypatch):
    monkeypatch.delenv("MIGROS_RELAY_URL", raising=False)
    http = Mock()
    http.post.side_effect = [page(cursor=str(i)) for i in range(20)]
    with pytest.raises(AggregatorError):
        yandex_eda.search(http, 1.0, 2.0, "BY", {})
    assert http.post.call_count == yandex_eda.MAX_SEARCH_PAGES


def test_relay_forwards_only_validated_pagination_context():
    import json

    body = {
        "text": "Додо",
        "location": {"latitude": 53.8, "longitude": 27.4},
        "pagination": {"context": "a" * 1500},
    }
    assert json.loads(migros_relay.yandex_search_body(json.dumps(body).encode())) == body
    for pagination in (
        {},
        {"context": 42},
        {"context": ""},
        {"context": "a" * 8193},
        {"context": "x", "url": "https://example.com"},
    ):
        assert (
            migros_relay.yandex_search_body(json.dumps({**body, "pagination": pagination}).encode())
            is None
        )


def test_pagination_diagnostics_cover_product_languages():
    from src.web.texts import UI_LANGS

    assert yandex_eda.PAGINATION_MAX_CHARS == migros_relay.PAGINATION_MAX_CHARS
    for code, entry in yandex_eda.PAGINATION_ERRORS.items():
        assert all(entry.get(lang) for lang in UI_LANGS)
        assert str(yandex_eda.pagination_error(code, "unknown")) == entry["en"]
        assert yandex_eda.reason(yandex_eda.pagination_error(code)) == entry["en"]
