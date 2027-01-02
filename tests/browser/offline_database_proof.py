"""Opt-in publication integration against this task's disposable real PostgreSQL only."""

import json
import os
from dataclasses import replace
from urllib.parse import urlsplit
from uuid import uuid4

from src.db.dictionary_publication import dictionary_version, publish
from src.db.pool import connection
from src.db.space import acting_space
from src.domain.oversight import Actor, DictionaryEffect, Refused

target = urlsplit(os.environ["DATABASE_URL"])
assert target.hostname == "decimus-offline-db-1231" and target.path == "/decimus_offline"
actor = Actor("HQ", "4242", True, True)
base = dictionary_version(actor)
effect = DictionaryEffect(
    "HQ", "Synthetic moderated synonym " + uuid4().hex, "CLN05", base, actor, uuid4().hex, "en"
)
version = publish(effect)
assert version != base and publish(effect) == version
try:
    publish(replace(effect, candidate="Synthetic concurrent change", operation_id=uuid4().hex))
except Refused as error:
    assert error.code == "version_conflict"
else:
    raise AssertionError("Concurrent base version must fail")
try:
    publish(replace(effect, actor=replace(actor, admin=False), operation_id=uuid4().hex))
except Refused as error:
    assert error.code == "forbidden"
else:
    raise AssertionError("Reviewer must not publish")
with acting_space("HQ"), connection(os.environ["DATABASE_URL"]) as conn:
    role = conn.execute(
        "SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
    ).fetchone()
    assert role == ("dodo_audit_app", False, False)
    receipt = conn.execute(
        "SELECT count(*) FROM dictionary_publications WHERE operation_id=%s", (effect.operation_id,)
    ).fetchone()[0]
    assert receipt == 1
with acting_space("SYNTHETIC-OTHER"), connection(os.environ["DATABASE_URL"]) as conn:
    assert conn.execute("SELECT count(*) FROM dictionary_publications").fetchone()[0] == 0
print(
    json.dumps(
        {
            "role": role,
            "publication_receipts": receipt,
            "cas_conflict": True,
            "admin_guard": True,
            "exact_tenant_rls": True,
        }
    )
)
