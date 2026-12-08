"""Domain fallback preserves ratings, source identity and collection failures."""

from __future__ import annotations

from typing import cast
from urllib.parse import parse_qs, urlsplit

import pytest

from src.ratings.aggregators import migros_relay
from src.ratings.aggregators import yandex_eda as y
from src.ratings.aggregators.base import AggregatorError, Http


class Replies:
    def __init__(self, searches, cards):
        self.searches = searches
        self.cards = cards
        self.calls = []

    @staticmethod
    def zone(url):
        parts = urlsplit(url)
        return (
            parse_qs(parts.query).get("host", ["by"])[0]
            if parts.hostname == "relay.example"
            else parts.hostname.rsplit(".", 1)[1]
        )

    def post(self, url, *_):
        zone = self.zone(url)
        self.calls.append(("search", zone))
        slugs = self.searches.get(zone, [])
        if isinstance(slugs, Exception):
            raise slugs
        return {
            "blocks": [
                {"slug": slug, "title": "Dodo Pizza", "brand": {"slug": "dodo"}} for slug in slugs
            ]
        }

    def get(self, url, *_):
        zone = self.zone(url)
        slug = urlsplit(url).path.rsplit("/", 1)[1]
        self.calls.append(("card", zone, slug))
        score = self.cards.get((zone, slug))
        if isinstance(score, Exception):
            raise score
        if score == "malformed":
            return {"payload": {}}
        return {
            "payload": {
                "foundPlace": {
                    "place": {
                        "name": "Dodo Pizza",
                        "rating": score,
                        "ratingCount": "42",
                        "address": {"location": {"latitude": 53.9, "longitude": 27.5}},
                    }
                }
            }
        }

    def run(self, country="BY", cache=None):
        return y.search(cast(Http, self), 53.9, 27.5, country, {} if cache is None else cache)


@pytest.fixture(params=[False, True], ids=["direct", "relay"])
def route(request, monkeypatch):
    if request.param:
        monkeypatch.setenv("MIGROS_RELAY_URL", "https://relay.example")
    else:
        monkeypatch.delenv("MIGROS_RELAY_URL", raising=False)


@pytest.mark.parametrize("country,primary", [("BY", "by"), ("AM", "uz"), ("KG", "uz")])
def test_healthy_primary_does_not_query_backup(route, country, primary):
    http = Replies({primary: ["a"]}, {(primary, "a"): 4.7})
    result = http.run(country)
    assert result[0].score == 4.7
    assert http.calls == [("search", primary), ("card", primary, "a")]


@pytest.mark.parametrize("country,primary,backup", [("BY", "by", "uz"), ("AM", "uz", "by")])
@pytest.mark.parametrize(
    "failure", ["empty", "http", "card_404", "malformed", "missing_rating", "invalid_rating"]
)
def test_recovers_from_primary_failure(route, country, primary, backup, failure):
    searches = {primary: ["a"], backup: ["a"]}
    cards = {(primary, "a"): 4.0, (backup, "a"): 4.8}
    if failure == "empty":
        searches[primary] = []
    elif failure == "http":
        searches[primary] = AggregatorError("HTTP 502 — https://upstream.example/search")
    elif failure == "card_404":
        cards[primary, "a"] = AggregatorError("HTTP 404 — https://upstream.example/card")
    else:
        cards[primary, "a"] = {
            "malformed": "malformed",
            "missing_rating": None,
            "invalid_rating": 7.0,
        }[failure]
    http = Replies(searches, cards)
    result = http.run(country)
    assert len(result) == 1 and result[0].score == 4.8
    assert result[0].url.startswith("https://eda.yandex." + backup + "/")


def test_backup_fills_missing_ratings_without_overwriting_valid_primary(route):
    http = Replies(
        {"by": ["a", "b"], "uz": ["a", "b", "c"]},
        {
            ("by", "a"): 4.9,
            ("by", "b"): None,
            ("uz", "a"): 4.0,
            ("uz", "b"): 4.7,
            ("uz", "c"): 4.6,
        },
    )
    result = http.run()
    assert [(p.point_key, p.score) for p in result] == [("a", 4.9), ("b", 4.7), ("c", 4.6)]


def test_both_empty_is_legitimate_absence(route):
    http = Replies({}, {})
    assert http.run() == []
    assert http.calls == [("search", "by"), ("search", "uz")]


@pytest.mark.parametrize("broken", ["by", "uz"])
def test_error_and_empty_is_not_legitimate_absence(route, broken):
    http = Replies({broken: AggregatorError("HTTP 502 — https://upstream.example/search")}, {})
    with pytest.raises(AggregatorError, match="HTTP 502"):
        http.run()


def test_both_unrated_deduplicates_without_inventing_score(route):
    http = Replies({"by": ["a"], "uz": ["a"]}, {})
    result = http.run()
    assert len(result) == 1 and result[0].score is None


def test_cache_keeps_domains_separate(route):
    http = Replies({"by": ["a"], "uz": ["a"]}, {("by", "a"): 4.2, ("uz", "a"): 4.8})
    cache = {}
    assert http.run("BY", cache)[0].score == 4.2
    assert http.run("AM", cache)[0].score == 4.8
    assert ("card", "by", "a") in http.calls and ("card", "uz", "a") in http.calls


def test_fallback_uses_only_relay_allowlist():
    assert set(y.ZONES) == set(migros_relay.YANDEX_HOSTS) == {"by", "uz"}
