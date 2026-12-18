"""Review age and queue order follow submission, not the date of the visit."""

from datetime import date

from test_web_app import шапка

from src.web.registry_view import review_queued_at, review_wait_days


def test_backdated_visit_waits_from_submission():
    late = шапка(inspection_date=date(2026, 12, 2), pushed_at="2026-12-16T12:39:42+01:00")
    earlier = шапка(inspection_date=date(2026, 12, 10), pushed_at="2026-12-10T12:00:00+01:00")
    assert review_wait_days(late, date(2026, 12, 18)) == 2
    assert sorted([late, earlier], key=review_queued_at) == [earlier, late]
    assert review_wait_days(late, date(2026, 12, 15)) == 0
