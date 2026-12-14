"""A per-visit opt-in uses the actual acceptance transaction and freezes the result."""

from datetime import UTC, datetime

import psycopg
import pytest
from conftest import requires_db
from db_harness import set_retraction_env, точка_справочника

from src.bot.auto_accept import complete
from src.db import bot_links
from src.db.push import push_inspection
from src.db.web_access import create_account
from src.domain import add_finding, start_inspection
from src.domain.config import check_environment
from src.domain.run_options import set_auto_accept
from src.domain.state import finish_inspection


@requires_db
def test_only_opted_in_visit_is_accepted_and_retry_does_not_duplicate_plan(
    pg_dsn, db_env, domain_env, monkeypatch
):
    monkeypatch.setenv("DATABASE_ADMIN_URL", pg_dsn)
    set_retraction_env(db_env, monkeypatch)
    точка_справочника("Белград-1", country="RS")
    user = create_account(
        "run-auto-auditor", tenant="HQ", password="synthetic-only-password", role="developer"
    )
    who = 846188
    assert bot_links.bind_by_login(user.login, telegram_id=who)
    env = check_environment()

    def visit(enabled, text):
        run = start_inspection(who, unit="Белград-1", kind="planned", report_lang="ru", tenant="HQ")
        set_auto_accept(who, enabled)
        add_finding(who, code="CLN05", level="D1", zone="hot_kitchen", text=text)
        finish_inspection(who, run.run_id, datetime.now(UTC))
        return push_inspection(who)

    old = visit(False, "Синтетический первый факт")
    assert complete(old, who, env) is False
    new = visit(True, "Синтетический второй факт")
    assert complete(new, who, env) is True
    assert complete(new, who, env) is False
    with psycopg.connect(pg_dsn) as conn:
        assert conn.execute("select status from inspections where id=%s", (old,)).fetchone() == (
            "draft",
        )
        assert conn.execute(
            "select status,accepted_by from inspections where id=%s", (new,)
        ).fetchone() == ("finalized", "auto:run-auto-auditor")
        assert conn.execute(
            "select count(*) from action_plan_requests where inspection_id=%s", (new,)
        ).fetchone() == (1,)
        finding = conn.execute(
            "select id from findings where inspection_id=%s limit 1", (new,)
        ).fetchone()[0]
    with psycopg.connect(db_env) as conn:
        assert conn.execute("update findings set level='D2' where id=%s", (finding,)).rowcount == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [False, True])
async def test_retry_accepts_after_materials_and_keeps_failed_acceptance_pending(
    tmp_path, monkeypatch, failure
):
    from src import db
    from src.bot import auto_accept, finish_archive
    from src.db.errors import AcceptError
    from src.domain import completion
    from src.report import snapshot_text

    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"synthetic PDF")
    steps = []
    monkeypatch.setattr(completion, "prune_archived", lambda: None)
    monkeypatch.setattr(completion, "pending", lambda: [(146, "snapshot", {})])
    monkeypatch.setattr(completion, "report_path", lambda *a: pdf)
    monkeypatch.setattr(completion, "mark", lambda *a: steps.append("archived"))
    monkeypatch.setattr(db, "push_inspection", lambda *a, **kw: "inspection")
    monkeypatch.setattr(db, "upload_photos", lambda *a, **kw: steps.append("photos"))
    monkeypatch.setattr(db, "upload_report", lambda *a, **kw: steps.append("report"))
    monkeypatch.setattr(snapshot_text, "archive", lambda *a: steps.append("translations"))

    def accept(ident, who, env):
        assert (ident, who, env) == ("inspection", 146, "snapshot")
        steps.append("accept")
        if failure:
            raise AcceptError("synthetic temporary failure")
        return True

    monkeypatch.setattr(auto_accept, "complete", accept)
    await finish_archive.retry_once()
    assert steps == ["photos", "report", "translations", "accept"] + (
        [] if failure else ["archived"]
    )
