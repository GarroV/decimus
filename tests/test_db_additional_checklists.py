"""Actual application-role transactions: snapshots, conflicts, freeze and HQ RLS."""

from __future__ import annotations

import pytest
from conftest import NO_DB
from test_additional_checklists import spec

from src.db import additional_checklists as store
from src.db.pool import connection
from src.db.space import acting_space
from src.domain.additional_checklists import Refused
from src.domain.tenants import HQ_TENANT

pytestmark = pytest.mark.skipif(NO_DB, reason="Needs the isolated remote Postgres")


def test_open_demo_seed_is_synthetic_and_idempotent(db_env: str) -> None:
    import json

    from tools.open_demo_additional import seed

    seed()
    seed()
    with acting_space(HQ_TENANT):
        templates = store.catalogue()
        assert len(templates) == 1
        assert len(templates[0]["definition"]["groups"][0]["items"]) == 2
        runs = store.runs(template_id=templates[0]["id"])
        assert len(runs) == 1
        result = store.get_run(runs[0]["id"])
        assert result["finished_at"] is not None
        content = json.dumps(result["definition"], ensure_ascii=False)
        assert content.isascii()
        assert "Fictional" in content
        assert all(not item["references"] for item in result["definition"]["groups"][0]["items"])


def test_revision_snapshot_and_finished_result(db_env: str) -> None:
    import psycopg

    with acting_space(HQ_TENANT):
        value = spec()
        template = store.edit_template({"definition": value}, "test-author")
        store.publish(template, 1, "test-author")
        run = store.start(
            {"template_id": template, "subject": "Test site", "context": "Platform A"},
            "test-author",
            "Test Author",
        )
        image = store.add_asset(
            data=b"synthetic-jpeg", item_id="test_1", actor="test-author", run_id=run
        )
        value["title"] = "Changed after launch"
        store.edit_template({"id": template, "revision": 1, "definition": value}, "test-author")
        store.publish(template, 2, "test-author")
        assert store.get_run(run)["definition"]["title"] == "Test questionnaire"
        assert store.get_run(run)["template_revision"] == 1
        request = {
            "id": run,
            "revision": 1,
            "answers": {"test_1": {"status": "issue", "photos": [image]}},
        }
        store.save_run(request, "test-author")
        with pytest.raises(Refused, match="conflict"):
            store.save_run(request, "test-author")
        request["revision"] = 2
        with pytest.raises(Refused, match="incomplete"):
            store.save_run(request, "test-author", finish=True)
        request["answers"]["test_1"]["comment"] = "Observed test issue"
        store.save_run(request, "test-author", finish=True)
        assert store.get_run(run)["finished_at"] is not None
        with pytest.raises(Refused, match="frozen"):
            store.save_run({**request, "revision": 3}, "test-author")
        with (
            pytest.raises(psycopg.errors.RaiseException, match="immutable"),
            connection(db_env) as conn,
        ):
            conn.execute("update additional_runs set answers='{}' where id=%s", (run,))
        with pytest.raises(psycopg.errors.InsufficientPrivilege), connection(db_env) as conn:
            conn.execute(
                "update additional_versions set definition='{}' where template_id=%s", (template,)
            )
        store.archive(template, 2)
        assert store.catalogue() == []
        assert store.get_run(run)["answers"]["test_1"]["photos"] == [image]


def test_assets_belong_to_the_run_and_partner_cannot_read(db_env: str) -> None:
    import psycopg

    with acting_space(HQ_TENANT):
        template = store.edit_template({"definition": spec()}, "author")
        store.publish(template, 1, "author")
        body = {"template_id": template, "subject": "Test site", "context": "Platform A"}
        first = store.start(body, "author", "Author")
        second = store.start(body, "another", "Another")
        image = store.add_asset(
            data=b"synthetic-jpeg", item_id="test_1", actor="author", run_id=first
        )
        with pytest.raises(Refused, match="invalid"):
            store.save_run(
                {
                    "id": second,
                    "revision": 1,
                    "answers": {"test_1": {"status": "ok", "photos": [image]}},
                },
                "another",
            )
        with pytest.raises(Refused, match="missing"):
            store.save_run({"id": first, "revision": 1}, "another")
    with acting_space("partner-test"):
        assert store.catalogue(editor=True) == []
        assert store.runs() == []
        with pytest.raises(Refused, match="missing"):
            store.asset(image)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            store.edit_template({"definition": spec()}, "partner")


def test_registry_filters_template_and_inclusive_local_dates(
    db_env: str, pg_dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import psycopg

    monkeypatch.setenv("TZ", "Europe/Belgrade")
    with acting_space(HQ_TENANT):
        template = store.edit_template({"definition": spec()}, "author")
        other = store.edit_template(
            {"definition": {**spec(), "title": "Other checklist"}}, "author"
        )
        store.publish(template, 1, "author")
        store.publish(other, 1, "author")
        times = [
            "2026-12-09T22:59:59Z",
            "2026-12-09T23:00:00Z",
            "2026-12-10T22:59:59.999999Z",
            "2026-12-10T23:00:00Z",
        ]
        ids = []
        for i, stamp in enumerate(times):
            run = store.start(
                {"template_id": template, "subject": "Test " + str(i), "context": "A"},
                "author",
                "Author",
            )
            with psycopg.connect(pg_dsn) as conn:
                conn.execute("update additional_runs set started_at=%s where id=%s", (stamp, run))
            ids.append(run)
        elsewhere = store.start(
            {"template_id": other, "subject": "Other", "context": "A"}, "author", "Author"
        )
        with psycopg.connect(pg_dsn) as conn:
            conn.execute(
                "update additional_runs set started_at=%s where id=%s", (times[1], elsewhere)
            )
        got = store.runs(template_id=template, date_from="2026-12-10", date_to="2026-12-10")
        assert {r["id"] for r in got} == set(ids[1:3])
        assert store.runs(template_id=template, date_from="2030-01-01", date_to="2030-01-02") == []
        store.archive(template, 1)
        assert any(row["id"] == template for row in store.filter_templates())
    with acting_space("partner-test"):
        assert store.filter_templates() == []
