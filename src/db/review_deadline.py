"""Bounded discovery of completed field inspections whose review time elapsed."""

from .config import check_environment
from .pool import connection


def due(*, limit: int = 50) -> list[tuple[str, str]]:
    with connection(check_environment().dsn) as conn:
        rows = conn.execute(
            "select id::text, tenant_code from inspections "
            "where origin='field' and status='draft' and retracted_at is null "
            "and revision_deadline_at <= clock_timestamp() "
            "order by revision_deadline_at, id limit %s",
            (min(max(limit, 1), 100),),
        ).fetchall()
    return [(str(row[0]), str(row[1])) for row in rows]
