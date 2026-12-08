"""Public demo remains navigable after reseeding, including across year boundaries."""

from datetime import date, timedelta
from itertools import pairwise

import pytest

from tools.open_demo_ratings import actual_periods


@pytest.mark.parametrize("today", [date(2026, 12, 8), date(2027, 1, 1)])
def test_demo_has_unique_weekly_windows_through_current_week(today: date) -> None:
    rows = actual_periods((("Northgate-1", "RS"), ("Hillcrest-1", "GE")), today)
    keys = [(r.dodo_id, r.kind, r.period_from) for r in rows]
    assert len(keys) == len(set(keys))
    assert all(r.dodo_id.startswith("de00") and r.period_from <= today for r in rows)
    for unit in {r.dodo_id for r in rows}:
        weeks = [r for r in rows if r.dodo_id == unit and r.kind == "rko"]
        assert len(weeks) >= 10
        assert all(r.period_from.weekday() == 0 for r in weeks)
        assert all(r.period_to - r.period_from == timedelta(days=6) for r in weeks)
        assert weeks[-1].period_from <= today <= weeks[-1].period_to
        assert all(
            a.period_to + timedelta(days=1) == b.period_from for a, b in pairwise(weeks)
        )
        assert len([r for r in rows if r.dodo_id == unit and r.kind == "rs"]) == 6
