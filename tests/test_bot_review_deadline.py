"""The recurring deadline pass is bounded, serialized and isolates individual failures."""

from contextlib import contextmanager

from src.bot import review_deadline as job
from src.db.errors import AcceptError


def test_deadline_pass_uses_normal_acceptance_and_continues(monkeypatch):
    @contextmanager
    def lock(*args, **kwargs):
        yield True

    monkeypatch.setattr(job, "job_lock", lock)
    monkeypatch.setattr(job.review_deadline, "due", lambda: [("broken", "HQ"), ("due", "HQ")])
    monkeypatch.setattr(job.letters, "sources", lambda: None)
    monkeypatch.setattr(job.plan_terms, "provider", lambda *a, **kw: None)
    calls = []

    def accept(ident, **kwargs):
        calls.append((ident, kwargs))
        if ident == "broken":
            raise AcceptError("Synthetic failure", code="accept_plan_failed")

    monkeypatch.setattr(job.accept, "accept_inspection", accept)
    assert job.run_once() == 1
    assert [key for key, _ in calls] == ["broken", "due"]
    assert all(args["require_review_deadline"] for _, args in calls)
    assert all(args["actor"] == "system:review-deadline" for _, args in calls)
