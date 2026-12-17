"""Actual application-role accepted edits, immutable evidence, expiry and auto-acceptance."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from conftest import app_role_dsn, requires_db
from psycopg.types.json import Jsonb
from test_db_calendar_store import _проверка

from src.db import accept, queries, review_deadline, revise, technical_photos
from src.db.errors import AcceptError, ReviseError
from src.db.inspection_edits import Editor
from src.db.reach import own_reach
from src.domain.models import LangTexts, Score

pytestmark = requires_db


def test_accepted_edit_window_and_automatic_publication(pg_dsn, db_env, monkeypatch):
    monkeypatch.setenv("DATABASE_RETRACTION_URL", pg_dsn)
    monkeypatch.setenv("ACTION_PLANS_ENABLED", "0")
    now = datetime.now(UTC)
    ids = []
    with psycopg.connect(pg_dsn) as admin:
        for n, age in enumerate((1, 73, 73)):
            # Set completion time on INSERT: no later edit may move the deadline.
            ident = _проверка(admin, chat=247200 + n, name=f"Review window {n}")
            admin.execute("alter table inspections disable trigger inspections_revision_head")
            admin.execute(
                "update inspections set revision_deadline_at=%s where id=%s",
                (now - timedelta(hours=age) + timedelta(hours=72), ident),
            )
            admin.execute("alter table inspections enable trigger inspections_revision_head")
            finding = str(uuid4())
            admin.execute(
                "insert into findings(id,inspection_id,n,code,level,zone,zone_unusual,source) "
                "values(%s,%s,1,'CLN05','D1','hot_kitchen',false,'speech')",
                (finding, ident),
            )
            admin.execute(
                "insert into translations(entity_type,entity_id,field,lang,text) "
                "values('finding',%s,'text','ru','Original')",
                (finding,),
            )
            state = {
                "checks": [
                    {
                        "id": "TC01",
                        "zone": "dining",
                        "status": "recorded",
                        "recorded_at": (now - timedelta(days=4)).isoformat(),
                    }
                ]
            }
            admin.execute(
                "update inspections set technical_snapshot=%s where id=%s", (Jsonb(state), ident)
            )
            if n < 2:
                admin.execute(
                    "update inspections set status='finalized',accepted_at=now(),"
                    "accepted_by='synthetic' where id=%s",
                    (ident,),
                )
            ids.append((ident, finding))
    ident, finding = ids[0]
    editor = Editor(user_id=str(uuid4()), login="synthetic", role="developer")
    score = Score(
        pct=90,
        grade="B",
        label_texts=LangTexts(ru="Good", en="Good"),
        counts={"D1": 0, "D2": 1, "D3": 0},
        deductions=10,
        by_zone={},
    )
    revision = revise.Revision(
        code="CLN05", level="D2", zone="dining", zone_unusual=False, text="Changed"
    )
    revise.revise_finding(
        ident, finding, tenant="HQ", revision=revision, editor=editor, score_of=lambda d: score
    )
    actual = queries.get_inspection(ident, reach=own_reach("HQ"))
    assert actual.findings[0].text == "Changed" and actual.inspection.pct == 90
    assert not actual.inspection.on_review
    original = psycopg.connect(pg_dsn)
    with original:
        saved = original.execute(
            "select snapshot from inspection_revision_originals where inspection_id=%s", (ident,)
        ).fetchone()[0]
        assert saved["findings"][0]["level"] == "D1"
        assert saved["translations"][0]["text"] == "Original"
    # Completion window applies even when the technical checkpoint was recorded earlier.
    technical_photos.append(
        ident,
        check_id="TC01",
        zone="dining",
        expected_version=0,
        photos=[{"id": str(uuid4()), "source": "original"}],
        before=[],
        tenant="HQ",
        editor=editor,
    )
    with pytest.raises(ReviseError):
        revise.revise_finding(
            ids[1][0],
            ids[1][1],
            tenant="HQ",
            revision=revision,
            editor=editor,
            score_of=lambda d: score,
        )
    with psycopg.connect(db_env) as conn:
        assert (
            conn.execute("update findings set level='D3' where id=%s", (ids[1][1],)).rowcount == 0
        )
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute(
                "update inspections set revision_deadline_at=now()+interval '72 hours' where id=%s",
                (ident,),
            )
    with psycopg.connect(app_role_dsn(pg_dsn, space="OTHER")) as conn:
        assert conn.execute("update findings set level='D3' where id=%s", (finding,)).rowcount == 0
    due = review_deadline.due()
    assert (ids[2][0], "HQ") in due and (ident, "HQ") not in due
    accept.accept_inspection(
        ids[2][0], tenant="HQ", actor="system:review-deadline", require_review_deadline=True
    )
    accepted = queries.get_inspection(ids[2][0], reach=own_reach("HQ"))
    assert accepted.inspection.accepted_by == "system:review-deadline"
    assert (ids[2][0], "HQ") not in review_deadline.due()
    with pytest.raises(AcceptError) as error:
        accept.accept_inspection(
            ids[2][0], tenant="HQ", actor="system:review-deadline", require_review_deadline=True
        )
    assert error.value.code == "accept_already"
