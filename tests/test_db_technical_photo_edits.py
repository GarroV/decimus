"""Real accepted-parent RLS, immutable versions and the server-side 72-hour gate."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from conftest import app_role_dsn, requires_db
from psycopg.types.json import Jsonb
from test_db_calendar_store import _проверка

from src.db import technical_photos as store
from src.db.inspection_edits import Editor
from src.db.reach import own_reach

pytestmark = requires_db


def test_accepted_photo_versions_deadline_scope_and_atomic_history(pg_dsn, db_env):
    initial = datetime.now(UTC) - timedelta(hours=1)
    originals = [{"id": str(uuid4()), "source": "original"}]
    photo_id = str(uuid4())
    changed = [
        {
            "id": photo_id,
            "source": "edit",
            "storage_path": "s3://synthetic/technical-edits/synthetic.jpg",
        }
    ]
    with psycopg.connect(pg_dsn) as admin:
        ident = _проверка(admin, chat=159272, name="Photo edit synthetic")
        expired = _проверка(admin, chat=159273, name="Photo edit expired")
        unknown = _проверка(admin, chat=159274, name="Photo edit unknown")
        original = {
            "enabled": True,
            "checks": [
                {
                    "id": "TC01",
                    "zone": "dining",
                    "status": "recorded",
                    "recorded_at": initial.isoformat(),
                    "photos": ["original-ref"],
                }
            ],
        }
        for key, stamp in (
            (ident, initial),
            (expired, initial - timedelta(days=3)),
            (unknown, None),
        ):
            state = {
                **original,
                "checks": [
                    {**original["checks"][0], "recorded_at": stamp.isoformat() if stamp else None}
                ],
            }
            admin.execute(
                "update inspections set technical_snapshot=%s, status='finalized', "
                "accepted_at=now(), accepted_by='synthetic' where id=%s",
                (Jsonb(state), key),
            )
    editor = Editor(user_id=str(uuid4()), login="synthetic", role="developer")

    def save(key, version=0, photos=changed):
        store.append(
            key,
            check_id="TC01",
            zone="dining",
            expected_version=version,
            photos=photos,
            before=originals,
            tenant="HQ",
            editor=editor,
        )

    save(ident)
    assert store.latest(ident, reach=own_reach("HQ"))["TC01:dining"]["photos"] == changed
    assert store.photo_path(ident, photo_id, reach=own_reach("HQ")) == changed[0]["storage_path"]
    assert store.latest(ident, reach=own_reach("OTHER")) == {}
    assert store.photo_path(ident, photo_id, reach=own_reach("OTHER")) is None
    assert store.photo_path(expired, photo_id, reach=own_reach("HQ")) is None
    with pytest.raises(store.PhotoEditRefused, match="conflict"):
        save(ident)
    save(ident, version=1, photos=originals + changed)
    assert [
        row["version"] for row in store.history(ident, "TC01", "dining", reach=own_reach("HQ"))
    ] == [2, 1]
    for key in (expired, unknown):
        with pytest.raises(store.PhotoEditRefused, match="closed"):
            save(key)
    with psycopg.connect(app_role_dsn(pg_dsn, space="OTHER")) as foreign:
        with pytest.raises(psycopg.errors.CheckViolation), foreign.transaction():
            foreign.execute(
                "insert into technical_photo_edits "
                "(inspection_id,check_id,zone,version,photos,author_tenant,author) "
                "values (%s,'TC01','dining',3,%s,'HQ','synthetic')",
                (ident, Jsonb(changed)),
            )
    with psycopg.connect(db_env) as conn:
        for verb in (
            "update technical_photo_edits set author='changed'",
            "delete from technical_photo_edits",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(verb)
    with psycopg.connect(pg_dsn) as admin:
        assert (
            admin.execute(
                "select technical_snapshot from inspections where id=%s", (ident,)
            ).fetchone()[0]
            == original
        )
        assert (
            admin.execute(
                "select count(*) from inspection_edits where inspection_id=%s and kind='technical'",
                (ident,),
            ).fetchone()[0]
            == 2
        )
    # Forging a new version's timestamp cannot reopen an expired original record.
    with psycopg.connect(db_env) as conn:
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute(
                "insert into technical_photo_edits "
                "(inspection_id,check_id,zone,version,photos,author_tenant,author,created_at) "
                "values (%s,'TC01','dining',1,%s,'HQ','synthetic',now())",
                (expired, Jsonb(changed)),
            )
