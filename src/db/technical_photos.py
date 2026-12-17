"""Append-only photo versions, scoped through their original inspection."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .inspection_edits import Editor, record_edit
from .reach import Reach, require_reach
from .reading import reading


class PhotoEditRefused(ValueError):
    """A stale version or closed original window cannot be overwritten."""


_SCOPE = """
 from technical_photo_edits e
 join inspections i on i.id = e.inspection_id
 join units u on u.id = i.unit_id
 where i.id = %(inspection)s and i.retracted_at is null
   and (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
   and (%(countries)s::text[] is null or u.country = any(%(countries)s))
"""


def latest(inspection_id: str, *, reach: Reach) -> dict[str, dict[str, Any]]:
    params = {**require_reach(reach).params(), "inspection": str(uuid.UUID(inspection_id))}
    with reading("версии технических фотографий") as conn:
        rows = conn.execute(
            "select distinct on (e.check_id, e.zone) e.check_id, e.zone, e.version, "
            "e.photos, e.created_at, e.author"
            + _SCOPE
            + " order by e.check_id, e.zone, e.version desc",
            params,
        ).fetchall()
    return {
        f"{row[0]}:{row[1]}": dict(version=row[2], photos=row[3], created_at=row[4], author=row[5])
        for row in rows
    }


def history(inspection_id: str, check_id: str, zone: str, *, reach: Reach) -> list[dict[str, Any]]:
    params = {
        **require_reach(reach).params(),
        "inspection": str(uuid.UUID(inspection_id)),
        "check": check_id,
        "zone": zone,
    }
    with reading("история технических фотографий") as conn:
        rows = conn.execute(
            "select e.version, e.photos, e.created_at, e.author"
            + _SCOPE
            + " and e.check_id = %(check)s and e.zone = %(zone)s order by e.version desc limit 20",
            params,
        ).fetchall()
    return [dict(version=r[0], photos=r[1], created_at=r[2], author=r[3]) for r in rows]


def photo_path(inspection_id: str, photo_id: str, *, reach: Reach) -> str | None:
    params = {
        **require_reach(reach).params(),
        "inspection": str(uuid.UUID(inspection_id)),
        "photo": str(uuid.UUID(photo_id)),
    }
    with reading("техническая фотография") as conn:
        row = conn.execute(
            "select (select p->>'storage_path' from jsonb_array_elements(e.photos) p "  # noqa: S608 -- constant SQL fragments; values are bound below
            "where p->>'id' = %(photo)s and p->>'source' = 'edit' limit 1)"
            + _SCOPE
            + " and exists (select 1 from jsonb_array_elements(e.photos) p "
            "where p->>'id' = %(photo)s and p->>'source' = 'edit') limit 1",
            params,
        ).fetchone()
    return str(row[0]) if row and row[0] else None


def append(
    inspection_id: str,
    *,
    check_id: str,
    zone: str,
    expected_version: int,
    photos: list[dict[str, str]],
    before: list[dict[str, str]],
    tenant: str,
    editor: Editor,
) -> None:
    if not 0 <= expected_version < 1000 or not 1 <= len(photos) <= 100:
        raise PhotoEditRefused("invalid")
    with reading("сохранение технических фотографий") as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "insert into technical_photo_edits "
                    "(inspection_id, check_id, zone, version, photos, author_tenant, author) "
                    "values (%s, %s, %s, %s, %s, %s, %s)",
                    (
                        str(uuid.UUID(inspection_id)),
                        check_id,
                        zone,
                        expected_version + 1,
                        Jsonb(photos),
                        tenant,
                        editor.login,
                    ),
                )
                record_edit(
                    cur,
                    inspection_id=inspection_id,
                    finding_id=None,
                    tenant=tenant,
                    editor=editor,
                    kind="technical",
                    changes={
                        "technical_photos": {
                            "checkpoint": f"{check_id}:{zone}",
                            "old": [p["id"] for p in before],
                            "new": [p["id"] for p in photos],
                        }
                    },
                )
            conn.commit()
        except psycopg.errors.SerializationFailure as exc:
            raise PhotoEditRefused("conflict") from exc
        except (psycopg.errors.CheckViolation, psycopg.errors.InsufficientPrivilege) as exc:
            raise PhotoEditRefused("closed") from exc
