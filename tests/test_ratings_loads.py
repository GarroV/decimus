"""Заменённые выгрузки не выглядят упавшими в «когда обновлялось» (backlog#2332)."""

from datetime import UTC, datetime

from src.ratings.loads import current_loads

D = lambda day: datetime(2026, 11, day, tzinfo=UTC)  # noqa: E731


def test_superseded_exports_dropped_when_table_is_newer():
    loaded = {"rko-violations": D(1), "sheet-scores": D(1), "base-scores": D(5), "snapshot": D(2)}
    assert set(current_loads(loaded)) == {"base-scores", "snapshot"}


def test_manual_export_after_table_still_counts():
    loaded = {"rs-checkups": D(8), "base-scores": D(5)}
    assert set(current_loads(loaded)) == {"rs-checkups", "base-scores"}


def test_without_table_loads_nothing_is_hidden():
    loaded = {"rko-evaluations": D(1)}
    assert current_loads(loaded) == loaded
