"""Real SQL ownership, isolation and archived bytes for condition photographs."""

from __future__ import annotations

import io

import psycopg
import pytest
from conftest import app_role_dsn, requires_db
from db_harness import accept_pushed
from PIL import Image

from src.db.photos import upload_photos
from src.db.previews import preview_bytes, report_photos, technical_previews
from src.db.push import push_inspection
from src.db.reach import own_reach
from src.domain import start_inspection

pytestmark = requires_db
KEY = "condition:hot_kitchen"


def archive(monkeypatch, chat_id):
    frozen = {
        "enabled": True,
        "checks": [
            {
                "id": "condition",
                "zone": "hot_kitchen",
                "item_codes": ["CLN05"],
                "kind": "info",
                "requires_photo": True,
                "required": True,
                "status": "recorded",
                "photos": ["walk:" + "b" * 32],
                "finding_numbers": [],
                "title_ru": "Состояние печи",
                "title_en": "Oven condition",
            }
        ],
        "required_pending": 0,
    }
    monkeypatch.setattr("src.domain.technical.snapshot", lambda *args, **kwargs: frozen)
    start_inspection(chat_id, unit="Synthetic condition", kind="planned", report_lang="ru")
    return push_inspection(chat_id)


def test_technical_photo_requires_exactly_one_owner(domain_env, db_env, monkeypatch):
    ident = archive(monkeypatch, 136061)
    with psycopg.connect(db_env, autocommit=True) as conn:
        shot = conn.execute("select id from photos where inspection_id=%s", (ident,)).fetchone()[0]
        finding = conn.execute(
            "insert into findings (inspection_id,n,code,level,zone) "
            "values (%s,1,'CLN05','D1','hot_kitchen') returning id",
            (ident,),
        ).fetchone()[0]
        for value in (None, ""):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                conn.execute("update photos set technical_key=%s where id=%s", (value, shot))
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute("update photos set finding_id=%s where id=%s", (finding, shot))
        assert conn.execute(
            "select finding_id,info_id,technical_key from photos where id=%s", (shot,)
        ).fetchone() == (None, None, KEY)


def test_technical_photo_obeys_space_and_frozen_photo_policies(
    domain_env, db_env, pg_dsn, monkeypatch
):
    ident = archive(monkeypatch, 136062)
    with psycopg.connect(app_role_dsn(pg_dsn, space="OTHER")) as foreign:
        assert (
            foreign.execute("select id from photos where inspection_id=%s", (ident,)).fetchall()
            == []
        )
        assert foreign.execute("delete from photos where inspection_id=%s", (ident,)).rowcount == 0
    with psycopg.connect(db_env) as conn:
        conn.execute(
            "update photos set storage_path='s3://bucket/frozen',uploaded_at=now() "
            "where inspection_id=%s",
            (ident,),
        )
    accept_pushed(ident, dsn=db_env)
    with psycopg.connect(db_env, autocommit=True) as conn:
        assert (
            conn.execute(
                "update photos set technical_key='other:hot_kitchen' where inspection_id=%s",
                (ident,),
            ).rowcount
            == 0
        )
        assert conn.execute("delete from photos where inspection_id=%s", (ident,)).rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute(
                "insert into photos (inspection_id,technical_key,telegram_file_id) "
                "values (%s,%s,'late-condition-photo')",
                (ident, KEY),
            )
        assert conn.execute(
            "select technical_key,storage_path from photos where inspection_id=%s", (ident,)
        ).fetchone() == (KEY, "s3://bucket/frozen")


def test_archived_condition_bytes_resolve_without_a_finding(domain_env, db_env, monkeypatch):
    class Storage:
        def __init__(self):
            self.objects = {}

        def put(self, key, data, *, content_type):
            self.objects[key] = data
            return f"s3://bucket/{key}"

        def get(self, key):
            return self.objects[key]

    ident = archive(monkeypatch, 136063)
    frame = io.BytesIO()
    Image.new("RGB", (80, 60), (180, 90, 40)).save(frame, format="JPEG")
    store = Storage()
    assert upload_photos(ident, fetch=lambda _: frame.getvalue(), storage=store) == 1
    (shot,) = report_photos(ident, reach=own_reach("HQ"))
    assert shot.finding_n is None and shot.info_code is None and shot.technical_key == KEY
    expected = store.objects[shot.preview_path.split("/", 3)[3]]
    assert preview_bytes(ident, shot.id, reach=own_reach("HQ"), storage=store) == expected
    assert expected.startswith(b"\xff\xd8")
    assert technical_previews(ident, reach=own_reach("HQ"))[KEY].shown == (shot.id,)
    assert preview_bytes(ident, shot.id, reach=own_reach("OTHER"), storage=store) is None
    assert report_photos(ident, reach=own_reach("OTHER")) == ()
