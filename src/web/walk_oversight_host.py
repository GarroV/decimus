"""Product ports: trusted pinned snapshots, short core locks and bounded parallel effects."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import cache
from typing import Any

from src.db import bot_links
from src.db.config import check_environment as database_settings
from src.db.dictionary_publication import dictionary_version, publish
from src.db.oversight import PostgresStore
from src.db.space import acting_space
from src.domain.checklist import list_items
from src.domain.criteria import criteria_section
from src.domain.engine import state_file
from src.domain.findings import edit_finding
from src.domain.handover import handed_over, holding_notes
from src.domain.oversight import Actor, FindingEffect, Refused, Snapshot, Source
from src.domain.revisions import digest, finding_revision
from src.domain.state import (
    _read_raw,
    assert_checklist_version,
    get_state,
    settings_for,
    state_lock,
)
from src.domain.tenants import canonical_tenant

from . import walk_access
from .server_limits import SlowGate, walk_model_gate, walk_model_slots
from .walk_oversight import Oversight, Ports, existing_inference

logger = logging.getLogger(__name__)


class Background:
    """Same bounded executor pattern as walk_log; model slots share the existing gate."""

    def __init__(self) -> None:
        slots = walk_model_slots()
        self.pool = ThreadPoolExecutor(max_workers=slots, thread_name_prefix="walk-oversight")
        self.pending = SlowGate(slots * 2)

    def submit(self, job: Callable[[], None]) -> bool:
        if not self.pending.try_enter():
            return False

        def run() -> None:
            try:
                job()
            except Exception:
                # Optional review cannot change a committed core response.
                logger.warning("Optional oversight job unavailable")
            finally:
                self.pending.leave()

        try:
            self.pool.submit(run)
        except RuntimeError:
            self.pending.leave()
            return False
        return True


@cache
def background() -> Background:
    return Background()


def actor_for(who: object) -> Actor:
    if type(who) is not int or walk_access.role_is_closed(who):
        raise Refused("forbidden", 403)
    tenant = walk_access.space_of(who)
    if not tenant:
        raise Refused("forbidden", 403)
    binding = bot_links.resolve(who)
    return Actor(
        canonical_tenant(tenant),
        str(who),
        reviewer=True,
        admin=bool(binding and binding.role in {"admin", "superadmin"}),
    )


@contextmanager
def guard(who: object, run: str, record: str) -> Iterator[tuple[Actor, Snapshot]]:
    actor = actor_for(who)
    chat = int(actor.subject)
    with acting_space(actor.tenant), holding_notes(chat):
        settings = settings_for(chat)
        with state_lock(state_file(chat, settings)):
            state = get_state(chat)
            if (
                state is None
                or state.run_id != run
                or canonical_tenant(state.tenant) != actor.tenant
            ):
                raise Refused("forbidden", 403)
            assert_checklist_version(chat, settings)
            finding = next((row for row in state.findings if str(row.n) == record), None)
            if finding is None:
                raise Refused("stale_source")
            items = [
                item
                for item in list_items(kind="violation", chat_id=chat)
                if item.code == finding.code
            ]
            source = Source(
                actor.tenant,
                run,
                record,
                finding_revision(finding),
                state.checklist_version,
                digest({"words": finding.words, "photos": finding.photos}),
            )
            context = json.dumps(
                [
                    {
                        "code": item.code,
                        "title": item.question(state.ui_lang),
                        "criteria": criteria_section(settings.data_dir, item.code, state.ui_lang),
                    }
                    for item in items
                ],
                ensure_ascii=False,
            )
            snapshot = Snapshot(
                source,
                finding.text,
                frozenset(item.code for item in items),
                finalized=handed_over(chat),
                supported=bool(finding.text.strip() and items),
                catalogue_context=context,
                language=state.speech_lang,
            )
            yield actor, snapshot


def infer(actor: Actor, snapshot: Snapshot, deadline: float) -> Any:
    gate = walk_model_gate()
    if not gate.try_enter():
        raise Refused("overloaded", 503)
    try:
        with acting_space(actor.tenant):
            return existing_inference(actor, snapshot, deadline)
    finally:
        gate.leave()


def apply_finding(effect: FindingEffect) -> bool:
    """Called under guard's notes+state locks; severity/code remain a separate manual choice."""
    chat = int(effect.actor.subject)
    settings = settings_for(chat)
    state = get_state(chat)
    finding = state.finding(int(effect.source.record_id)) if state else None
    if finding is None or effect.code != finding.code:
        # A proposed different code needs the normal item/class confirmation flow.
        raise Refused("stale_source")
    edit_finding(
        chat,
        finding.n,
        text=effect.wording,
        source_revision=effect.source.revision,
        expected_run_id=effect.source.run_id,
        source_settings=settings,
        request_id=hashlib.sha256(effect.operation_id.encode()).hexdigest()[:32],
        state_lock_held=True,
    )
    return True


def coverage_sources(actor: Actor, run: str) -> tuple[Source, ...]:
    # Invoked only inside guard's run locks; use current revisions, not historical AI rows.
    state = get_state(int(actor.subject))
    if state is None or state.run_id != run:
        raise Refused("stale_source")
    return tuple(
        Source(
            actor.tenant,
            run,
            str(row.n),
            finding_revision(row),
            state.checklist_version,
            digest({"words": row.words, "photos": row.photos}),
        )
        for row in state.findings
    )


def ports() -> Ports:
    return Ports(
        PostgresStore(database_settings().dsn),
        guard,
        background().submit,
        infer,
        # Tenant funding, key revocation and cap are enforced by the existing resolver
        # immediately before inference; no alternative provider/credential is selected.
        policy=lambda actor, snapshot: actor.tenant == snapshot.source.tenant,
        coverage_sources=coverage_sources,
        apply_finding=apply_finding,
        dictionary_version=dictionary_version,
        apply_dictionary=publish,
    )


def after_core_save(service: Oversight, who: int, body: dict[str, Any]) -> None:
    """Queue metadata work too: a slow oversight database cannot delay core save acknowledgement."""
    if body.get("op") not in {"add", "edit", "resolve", "attach", "detach"}:
        return
    run, request_id, number = body.get("run_id"), body.get("request_id"), body.get("n")

    def enqueue() -> None:
        actor = actor_for(who)
        with acting_space(actor.tenant), holding_notes(who):
            settings = settings_for(who)
            with state_lock(state_file(who, settings)):
                state = get_state(who)
                if state is None or (run is not None and state.run_id != run):
                    return
                raw = _read_raw(state_file(who, settings))
                receipt = (raw.get("domain") or {}).get("finding_requests", {}).get(request_id, {})
                n = number if type(number) is int else receipt.get("n")
                actual_run = state.run_id
        if n is not None:
            service.after_save(who, actual_run, str(n))

    background().submit(enqueue)
