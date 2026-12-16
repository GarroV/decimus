"""Наши аудиты на экране нарушений: версии методики, охват и ссылки на проверки."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, time, timezone
from uuid import UUID

from src.db import inspection_violations as store
from src.db.errors import DbError
from src.db.ratings_violations import Occurrence
from src.db.reach import Reach
from src.domain import item_label
from src.ratings.periods import ReportPeriod
from src.ratings.violations_view import AUDIT, ViolationView, assemble
from src.report import info_titles
from src.report.letters import sources

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuditViolations:
    view: ViolationView | None = None
    checks: int = 0
    countries: int = 0
    failed: bool = False


def facts(rows: tuple[store.Finding, ...], lang: str) -> tuple[Occurrence, ...]:
    """Один случай — одна запись D1–D3; код объединяется только внутри своей версии."""
    if not rows:
        return ()
    papers = sources()
    titles = {
        version: info_titles.item_texts(version, papers=papers)[0]
        for version in {row.version for row in rows}
    }
    result = []
    for row in rows:
        known = titles[row.version]
        text = item_label.full(row.code, known, lang) if row.code in known else row.text
        # Старый отчёт без кода не связывает разные замечания одним словом LEGACY.
        key = (row.version, row.code, row.id if row.code in ("LEGACY", "NOTE", "") else "")
        criterion = hashlib.sha256("\0".join(key).encode()).hexdigest()
        result.append(
            Occurrence(
                UUID(row.id).int,
                AUDIT,
                row.unit,
                row.unit_name,
                row.country,
                text,
                None,
                "violation",
                criterion,
                1,
                row.inspection,
                datetime.combine(row.day, time(), timezone.utc),
                None,
                row.loaded_at,
            )
        )
    return tuple(result)


def load(
    *,
    reach: Reach,
    countries: tuple[str, ...],
    period: ReportPeriod,
    previous: ReportPeriod | None,
    criterion: str | None,
    lang: str,
    root: str = "",
) -> AuditViolations:
    """Ошибку чтения не подменяем отсутствием проверок; оценки не пересчитываем."""
    try:
        rows, coverage = store.load(
            reach=reach, countries=countries, begin=period.begin, end=period.end, lang=lang
        )
        past, _ = (
            store.load(
                reach=reach, countries=countries, begin=previous.begin, end=previous.end, lang=lang
            )
            if previous
            else ((), store.Coverage())
        )
        current, before = facts(rows, lang), facts(past, lang)
        view = assemble(
            AUDIT,
            countries,
            period,
            current,
            previous=previous,
            before=before,
            criterion=criterion,
            observed_checkups=coverage.checks,
            links=lambda fact: (
                f"{root}/inspections/{fact.checkup_id}",
                f"{root}/units/{fact.unit}",
            ),
        )
        return AuditViolations(view, coverage.checks, coverage.countries)
    except DbError:
        log.warning("Audit violations unavailable", exc_info=True)
        return AuditViolations(failed=True)
