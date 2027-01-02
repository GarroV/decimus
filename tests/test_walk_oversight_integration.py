"""New product seams: durable core save starts parallel review and human apply uses core CAS."""

# ruff: noqa: F401, F811
import copy
import threading
from collections import deque
from contextlib import contextmanager
from dataclasses import replace

import pytest
from test_web_walk_write import АУДИТОР, _нарушение, клиент

from src.domain import get_state
from src.domain.oversight import Actor, Refused
from src.domain.revisions import finding_revision
from src.web import walk_oversight_host as host
from src.web.walk_oversight import Oversight, Ports


class Store:
    def __init__(self):
        self.payload = {"sources": {}, "operations": {}, "proposals": {}}

    @contextmanager
    def edit(self, tenant, run):
        value = copy.deepcopy(self.payload)
        yield value
        self.payload = value


@pytest.fixture
def oversight(клиент, monkeypatch):
    jobs = deque()

    class Queue:
        def submit(self, job):
            jobs.append(job)
            return True

    monkeypatch.setattr(host, "background", lambda: Queue())
    monkeypatch.setattr(host, "actor_for", lambda who: Actor("HQ", str(who), True, True))
    ports = Ports(
        Store(),
        host.guard,
        Queue().submit,
        lambda *args: {
            "coverage": "checked",
            "suggestions": [{"code": "CLN05", "wording": "Reviewed wording"}],
        },
        policy=lambda *args: True,
        apply_finding=host.apply_finding,
    )
    service = Oversight(ports)
    клиент.c.application.extensions["walk_oversight"] = service
    return service, jobs


def test_save_ack_precedes_optional_metadata_and_stale_inference_never_changes_edit(
    клиент, oversight
):
    service, jobs = oversight
    assert (
        клиент.запись(
            **_нарушение(
                клиент.ссылка(),
                request_id="parallel-A",
                run_id=get_state(АУДИТОР).run_id,
                checklist_version=get_state(АУДИТОР).checklist_version,
            )
        ).status_code
        == 200
    )
    assert len(get_state(АУДИТОР).findings) == 1
    assert (
        service.ports.store.payload["sources"] == {}
    )  # not even optional DB work on saving thread
    jobs.popleft()()
    started, release = threading.Event(), threading.Event()

    def slow(*args):
        started.set()
        assert release.wait(10)
        return {"coverage": "checked", "suggestions": [{"code": "CLN05", "wording": "Obsolete"}]}

    service.ports = replace(service.ports, infer=slow)
    worker = threading.Thread(target=jobs.popleft())
    worker.start()
    assert started.wait(3)
    try:
        assert клиент.запись(op="edit", n=1, text="New human revision").status_code == 200
    finally:
        release.set()
        worker.join(3)
    assert not worker.is_alive()
    state = get_state(АУДИТОР)
    assert state.findings[0].text == "New human revision"
    assert service.read(АУДИТОР, state.run_id, "1")["state"]["suggestions"] == []


def test_human_apply_uses_real_finding_history_and_retries_once(клиент, oversight):
    service, jobs = oversight
    assert (
        клиент.запись(
            **_нарушение(
                клиент.ссылка(),
                request_id="apply-A",
                run_id=get_state(АУДИТОР).run_id,
                checklist_version=get_state(АУДИТОР).checklist_version,
            )
        ).status_code
        == 200
    )
    jobs.popleft()()
    jobs.popleft()()
    state = get_state(АУДИТОР)
    read = service.read(АУДИТОР, state.run_id, "1")
    body = {
        "kind": "suggestion",
        "index": 0,
        "cas": 0,
        "accept": True,
        "source": read["source"],
        "operation_id": "accept-review-A",
    }
    service.review(АУДИТОР, state.run_id, "1", body)
    apply = {**body, "kind": "finding_apply", "cas": 1, "operation_id": "apply-review-A"}
    assert service.review(АУДИТОР, state.run_id, "1", apply)["status"] == "applied"
    assert service.review(АУДИТОР, state.run_id, "1", apply)["status"] == "applied"
    current = get_state(АУДИТОР)
    assert current.findings[0].text == "Reviewed wording"
    assert len(current.finding_history) == 1
    assert finding_revision(current.findings[0]) != read["source"]["revision"]
    with pytest.raises(Refused, match="stale_source"):
        service.review(АУДИТОР, state.run_id, "1", {**body, "operation_id": "obsolete-accept"})


def test_optional_metadata_storage_wait_holds_no_core_write_lock(клиент, oversight):
    service, jobs = oversight
    state = get_state(АУДИТОР)
    assert (
        клиент.запись(
            **_нарушение(
                клиент.ссылка(),
                request_id="db-wait-A",
                run_id=state.run_id,
                checklist_version=state.checklist_version,
            )
        ).status_code
        == 200
    )
    original = service.ports.store
    started, release = threading.Event(), threading.Event()

    class SlowStore:
        @contextmanager
        def edit(self, tenant, run):
            started.set()
            assert release.wait(10)
            with original.edit(tenant, run) as data:
                yield data

    service.ports = replace(service.ports, store=SlowStore())
    worker = threading.Thread(target=jobs.popleft())
    worker.start()
    assert started.wait(3)
    written = threading.Event()
    responses = []

    def write():
        responses.append(клиент.запись(op="edit", n=1, text="Save while optional DB waits"))
        written.set()

    writer = threading.Thread(target=write)
    writer.start()
    try:
        assert written.wait(3), "Core save waited for optional oversight storage"
        assert responses[0].status_code == 200
    finally:
        release.set()
        worker.join(3)
        writer.join(3)
    assert not worker.is_alive()
    assert get_state(АУДИТОР).findings[0].text == "Save while optional DB waits"
