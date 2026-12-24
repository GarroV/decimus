"""Repeated blocks share reads only within one page, without merging scopes or dates."""

from datetime import date

from src.db import ratings_read as read
from src.db import request_memo


def test_score_blocks_share_read_but_cannot_mutate_the_next_block(monkeypatch):
    calls = []
    monkeypatch.setattr(read, "_rows", lambda sql, params: calls.append(params) or [("unit",)])
    args = dict(countries=("PL",), begin=date(2026, 11, 1), end=date(2026, 11, 30))
    with request_memo.scope():
        first = read.score_facts(**args)
        first.clear()
        assert read.score_facts(**args) == [("unit",)]
        assert len(calls) == 1
        read.score_facts(**{**args, "countries": ("RS",)})
        read.score_facts(**{**args, "end": date(2026, 12, 1)})
        read.score_facts(**args, period_ids=(1,))
        assert len(calls) == 4
    with request_memo.scope():
        read.score_facts(**args)
    assert len(calls) == 5


def test_source_period_blocks_share_read_without_merging_kind_or_scope(monkeypatch):
    calls = []
    monkeypatch.setattr(read, "_rows", lambda sql, params: calls.append(params) or [])
    args = dict(
        countries=("PL",), rating_type="rs", begin=date(2026, 11, 1), end=date(2026, 11, 30)
    )
    with request_memo.scope():
        read.source_rating_periods(**args)
        read.source_rating_periods(**args)
        assert len(calls) == 1
        read.source_rating_periods(**{**args, "rating_type": "rko"})
        read.source_rating_periods(**{**args, "countries": ("RS",)})
        assert len(calls) == 3
    read.source_rating_periods(**args)
    assert len(calls) == 4
