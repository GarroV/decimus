"""Synthetic effects only; optional dedicated task PostgreSQL proves the SQL seam."""

from __future__ import annotations

import copy
import os
import unittest
from contextlib import contextmanager
from dataclasses import asdict, replace

from flask import Flask

from src.domain.oversight import Actor, Refused, Snapshot, Source
from src.web.walk_oversight import Oversight, Ports, install


class Memory:
    def __init__(self):
        self.data = {}

    @contextmanager
    def edit(self, tenant, run):
        key = tenant, run
        data = copy.deepcopy(self.data.get(key, {"sources": {}, "operations": {}, "proposals": {}}))
        yield data
        self.data[key] = data


class OversightTests(unittest.TestCase):
    def setUp(self):
        self.actor = Actor("HQ", "synthetic-reviewer", True, True)
        self.snapshot = Snapshot(
            Source("HQ", "run-160", "record-1", "rev-1", "edition-1", "text-hash-1"),
            "Synthetic observation",
            frozenset({"CLN01"}),
        )
        self.queue = []
        self.answer = {
            "coverage": "checked",
            "suggestions": [{"code": "CLN01", "wording": "Synthetic finding"}],
        }
        self.calls = 0
        self.version = "dictionary-1"
        self.store = Memory()
        self.service = self.make_service()

    @contextmanager
    def guard(self, who, run, record):
        if (
            who != 1
            or run != self.snapshot.source.run_id
            or record != self.snapshot.source.record_id
        ):
            raise Refused("forbidden", 403)
        yield self.actor, self.snapshot

    def infer(self, actor, snapshot, deadline):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def make_service(self):
        return Oversight(
            Ports(
                self.store,
                self.guard,
                lambda work: self.queue.append(work) is None,
                self.infer,
                policy=lambda actor, snapshot: True,
                dictionary_version=lambda _: self.version,
            )
        )

    def read(self):
        return self.service.read(1, "run-160", "record-1")

    def start(self):
        self.assertTrue(self.service.after_save(1, "run-160", "record-1"))

    def checked(self):
        self.start()
        self.assertEqual(self.calls, 0)  # Durable save/enqueue doesn't wait for model.
        self.queue.pop()()

    def review(self, **fields):
        body = {
            "operation_id": "operation-0001",
            "source": asdict(self.snapshot.source),
            "kind": "suggestion",
            "index": 0,
            "cas": 0,
            "accept": True,
            **fields,
        }
        return self.service.review(1, "run-160", "record-1", body)

    def test_parallel_persisted_and_new_request(self):
        self.start()
        self.assertEqual(self.read()["state"]["coverage"], "pending")
        self.queue.pop()()
        new_request = self.make_service()
        self.assertEqual(new_request.read(1, "run-160", "record-1")["state"]["coverage"], "checked")
        self.assertEqual(len(self.read()["state"]["suggestions"]), 1)

    def test_revision_mismatch_drops_inflight_response(self):
        self.start()

        def changed(actor, snapshot, deadline):
            self.snapshot = replace(
                self.snapshot, source=replace(snapshot.source, revision="rev-2")
            )
            return self.answer

        self.service.ports = replace(self.service.ports, infer=changed)
        self.queue.pop()()
        self.assertEqual(self.read()["state"]["suggestions"], [])
        self.assertNotEqual(self.read()["state"]["coverage"], "checked")

    def test_no_key_and_quota_are_degraded(self):
        from src.recognize.errors import ModelLimitReached, SpaceModelUnavailable

        for error, code in [
            (SpaceModelUnavailable("synthetic secret must not escape"), "no_key"),
            (ModelLimitReached(), "quota"),
        ]:
            with self.subTest(code=code):
                self.setUp()
                self.answer = error
                self.checked()
                state = self.read()["state"]
                self.assertEqual((state["coverage"], state["error"]), ("unavailable", code))

    def test_malformed_output_has_no_suggestion(self):
        for raw in [
            None,
            {"coverage": "checked", "suggestions": [{"code": "SQL", "wording": "x"}]},
            {"coverage": "checked", "suggestions": [], "overwrite_score": 100},
        ]:
            self.setUp()
            self.answer = raw
            self.checked()
            self.assertEqual(self.read()["state"]["error"], "malformed_output")
            self.assertEqual(self.read()["state"]["suggestions"], [])

    def test_actor_tenant_and_access_denial(self):
        with self.assertRaises(Refused):
            self.service.read(2, "run-160", "record-1")
        self.actor = replace(self.actor, tenant="OTHER")
        with self.assertRaises(Refused):
            self.read()

    def test_accept_repeat_cas_and_no_fake_apply(self):
        self.checked()
        accepted = self.review()
        self.assertEqual(accepted["status"], "accepted_pending")
        self.assertEqual(self.review(), accepted)
        with self.assertRaisesRegex(Refused, "decision_conflict"):
            self.review(operation_id="operation-0002")
        with self.assertRaisesRegex(Refused, "unavailable"):
            self.review(operation_id="operation-0003", kind="finding_apply", cas=1)
        self.assertEqual(self.read()["state"]["suggestions"][0]["status"], "accepted_pending")

    def test_reject_repeat_and_idempotency_reuse_denied(self):
        self.checked()
        self.assertEqual(self.review(accept=False)["status"], "rejected")
        self.assertEqual(self.review(accept=False)["status"], "rejected")
        with self.assertRaisesRegex(Refused, "idempotency_conflict"):
            self.review(accept=True)

    def test_finalized_report_never_changed(self):
        self.checked()
        self.snapshot = replace(self.snapshot, finalized=True)
        with self.assertRaisesRegex(Refused, "report_finalized"):
            self.review()

    def test_stale_human_review_denied(self):
        self.checked()
        old = asdict(self.snapshot.source)
        self.snapshot = replace(
            self.snapshot, source=replace(self.snapshot.source, revision="rev-2")
        )
        with self.assertRaisesRegex(Refused, "stale_source"):
            self.review(source=old)

    def test_missing_policy_never_calls_provider(self):
        self.service.ports = replace(self.service.ports, policy=None)
        self.assertFalse(self.service.after_save(1, "run-160", "record-1"))
        self.assertEqual(self.calls, 0)
        self.assertEqual(self.queue, [])
        self.assertEqual(self.read()["state"]["coverage"], "unavailable")

    def test_existing_resolver_client_seam_is_tenant_scoped(self):
        import time
        from dataclasses import make_dataclass
        from types import SimpleNamespace
        from unittest.mock import patch

        from src.domain.model_usage import current_scope
        from src.web.walk_oversight import existing_inference

        settings = make_dataclass("SyntheticSettings", ["timeout"])(60.0)
        snapshot = replace(self.snapshot, catalogue_context="Synthetic pinned catalogue CLN01")
        seen = []

        def ask(**kwargs):
            seen.append((current_scope().tenant, kwargs))
            return SimpleNamespace(payload=self.answer)

        with patch(
            "src.recognize.config.load_recognize_settings", return_value=settings
        ) as resolver:
            with patch("src.recognize.client.ask_model", side_effect=ask):
                result = existing_inference(self.actor, snapshot, time.monotonic() + 5)
        self.assertEqual(result, self.answer)
        resolver.assert_called_once_with()
        self.assertEqual(seen[0][0], self.actor.tenant)
        self.assertLessEqual(seen[0][1]["settings"].timeout, 5)
        self.assertIn("Synthetic pinned catalogue", seen[0][1]["question"])

    def test_admin_proposal_approval_publish_and_version_conflict(self):
        proposal = dict(
            kind="proposal", candidate="synthetic synonym", code="CLN01", category="synonym"
        )
        self.review(**proposal)
        self.actor = replace(self.actor, admin=False)
        with self.assertRaisesRegex(Refused, "forbidden"):
            self.review(
                operation_id="proposal-review", kind="proposal_decision", id="operation-0001"
            )
        self.actor = replace(self.actor, admin=True)
        approved = self.review(
            operation_id="proposal-review", kind="proposal_decision", id="operation-0001"
        )
        self.assertEqual(approved["status"], "accepted_pending")
        self.version = "dictionary-2"

        def apply(effect):
            if effect.base_version != self.version:
                raise Refused("version_conflict")
            return "dictionary-2"

        self.service.ports = replace(self.service.ports, apply_dictionary=apply)
        with self.assertRaisesRegex(Refused, "version_conflict"):
            self.review(
                operation_id="proposal-apply", kind="proposal_apply", id="operation-0001", cas=1
            )
        self.version = "dictionary-1"
        calls = []
        self.service.ports = replace(
            self.service.ports,
            apply_dictionary=lambda effect: calls.append(effect) or "dictionary-2",
        )
        published = self.review(
            operation_id="proposal-apply", kind="proposal_apply", id="operation-0001", cas=1
        )
        self.assertEqual(published["status"], "published")
        self.assertEqual(
            self.review(
                operation_id="proposal-apply", kind="proposal_apply", id="operation-0001", cas=1
            ),
            published,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.snapshot.source.checklist_version, "edition-1")

    def test_apply_effect_is_typed_and_idempotent(self):
        self.checked()
        self.review()
        calls = []
        self.service.ports = replace(
            self.service.ports, apply_finding=lambda effect: calls.append(effect) or True
        )
        args = dict(operation_id="apply-0001", kind="finding_apply", cas=1)
        self.assertEqual(self.review(**args)["status"], "applied")
        self.review(**args)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].source, self.snapshot.source)

    def test_http_safe_unavailable_and_authenticated_denial(self):
        app = Flask(__name__)
        install(app, None, "en", lambda *a, **kw: 1, None)
        response = app.test_client().post("/tg/walk/oversight", json={})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json, {"error": "unavailable"})
        app2 = Flask("denied")
        install(app2, None, "en", lambda *a, **kw: ("denied", 401), None, ports=self.service.ports)
        self.assertEqual(app2.test_client().post("/tg/walk/oversight", json={}).status_code, 401)

    def test_bounded_attempts_and_unsupported(self):
        self.service.ports = replace(self.service.ports, submit=lambda _: False)
        for _ in range(3):
            self.assertFalse(self.service.after_save(1, "run-160", "record-1"))
        self.assertEqual(self.read()["state"]["attempts"], 2)
        self.snapshot = replace(
            self.snapshot, source=replace(self.snapshot.source, revision="rev-3"), supported=False
        )
        self.start()
        self.assertEqual(self.read()["state"]["coverage"], "no_support")


@unittest.skipUnless(os.getenv("OVERSIGHT_TEST_DSN"), "dedicated task database required")
class PostgresOversightTests(OversightTests):
    def setUp(self):
        super().setUp()
        import psycopg

        from src.db.oversight import PostgresStore
        from src.db.space import acting_space

        self.store = PostgresStore(os.environ["OVERSIGHT_TEST_DSN"])
        with acting_space("HQ"), psycopg.connect(os.environ["OVERSIGHT_TEST_DSN"]) as conn:
            conn.execute("select set_config('decimus.space','HQ',true)")
            conn.execute("DELETE FROM oversight_runs")
        self.service = self.make_service()

    def test_rls_exact_tenant_and_fail_closed(self):
        import psycopg

        self.checked()
        with psycopg.connect(os.environ["OVERSIGHT_TEST_DSN"]) as conn:
            self.assertEqual(conn.execute("select count(*) from oversight_runs").fetchone()[0], 0)
            conn.execute("select set_config('decimus.space','OTHER',true)")
            self.assertEqual(conn.execute("select count(*) from oversight_runs").fetchone()[0], 0)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                conn.execute("insert into oversight_runs(tenant_code,run_id) values('HQ','forged')")

    def test_parallel_reviews_only_one_cas_wins(self):
        from concurrent.futures import ThreadPoolExecutor

        self.checked()

        def attempt(number):
            try:
                return self.review(operation_id=f"parallel-{number}")["status"]
            except Refused as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, [1, 2]))
        self.assertEqual(sorted(results), ["accepted_pending", "decision_conflict"])


if __name__ == "__main__":
    unittest.main()
