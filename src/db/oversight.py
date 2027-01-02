"""One tenant/run JSON aggregate, serialized with a PostgreSQL row lock.

Schema and grants: migrations/0164_walk_oversight.sql.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from psycopg.types.json import Jsonb

from src.db.pool import connection
from src.db.space import acting_space


class PostgresStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    @contextmanager
    def edit(self, tenant: str, run_id: str) -> Iterator[dict[str, Any]]:
        with acting_space(tenant), connection(self.dsn, timeout=0.5) as conn:
            with conn.transaction():
                conn.execute("SET LOCAL statement_timeout = '1000ms'")
                conn.execute("SET LOCAL lock_timeout = '250ms'")
                conn.execute(
                    "INSERT INTO oversight_runs(tenant_code,run_id) VALUES (%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (tenant, run_id),
                )
                row = conn.execute(
                    "SELECT payload FROM oversight_runs WHERE tenant_code=%s "
                    "AND run_id=%s FOR UPDATE",
                    (tenant, run_id),
                ).fetchone()
                if row is None:
                    raise RuntimeError("oversight_store_unavailable")
                payload = row[0]
                yield payload
                conn.execute(
                    "UPDATE oversight_runs SET payload=%s WHERE tenant_code=%s AND run_id=%s",
                    (Jsonb(payload), tenant, run_id),
                )
