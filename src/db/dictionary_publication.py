"""Moderated synonym publication into the existing dictionary, with atomic CAS and receipts."""

from __future__ import annotations

from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from src.domain.oversight import Actor, DictionaryEffect, Refused, require_actor
from src.domain.revisions import digest

from .config import check_environment
from .pool import connection
from .space import acting_space
from .synonyms import normalize_phrase


def _version(conn: Connection[Any], tenant: str) -> str:
    rows = conn.execute(
        "SELECT lang,phrase_normalized,item_code,origin,retracted_at::text,corrected_at::text "
        "FROM phrase_aliases WHERE tenant_code=%s ORDER BY lang,phrase_normalized",
        (tenant,),
    ).fetchall()
    return digest(rows)


def dictionary_version(actor: Actor) -> str:
    with acting_space(actor.tenant), connection(check_environment().dsn, timeout=0.5) as conn:
        return _version(conn, actor.tenant)


def publish(effect: DictionaryEffect) -> str:
    require_actor(effect.actor, effect.tenant, admin=True)
    fingerprint = {
        "actor": effect.actor.subject,
        "candidate": effect.candidate,
        "code": effect.code,
        "base_version": effect.base_version,
        "language": effect.language,
    }
    with acting_space(effect.tenant), connection(check_environment().dsn, timeout=0.5) as conn:
        with conn.transaction():
            conn.execute("SET LOCAL statement_timeout = '1000ms'")
            conn.execute("SET LOCAL lock_timeout = '250ms'")
            # Existing dictionary writers also acquire conflicting table locks on INSERT/UPDATE.
            # A short publication transaction serializes with them, including legacy curation.
            conn.execute("SELECT lock_synonym_publication()")
            prior = conn.execute(
                "SELECT fingerprint,version FROM dictionary_publications "
                "WHERE tenant_code=%s AND operation_id=%s",
                (effect.tenant, effect.operation_id),
            ).fetchone()
            if prior:
                if prior[0] != fingerprint:
                    raise Refused("idempotency_conflict")
                return str(prior[1])
            if _version(conn, effect.tenant) != effect.base_version:
                raise Refused("version_conflict")
            key = normalize_phrase(effect.candidate)
            if not key:
                raise Refused("bad_request", 400)
            result = conn.execute(
                "INSERT INTO phrase_aliases "
                "(tenant_code,lang,phrase_normalized,item_code,phrase,origin) "
                "VALUES (%s,%s,%s,%s,%s,'manual') ON CONFLICT DO NOTHING RETURNING item_code",
                (effect.tenant, effect.language, key, effect.code, effect.candidate),
            ).fetchone()
            if result is None:
                # Never overwrite a retracted or differently mapped synonym.
                raise Refused("version_conflict")
            version = _version(conn, effect.tenant)
            conn.execute(
                "INSERT INTO dictionary_publications(tenant_code,operation_id,fingerprint,version) "
                "VALUES (%s,%s,%s,%s)",
                (effect.tenant, effect.operation_id, Jsonb(fingerprint), version),
            )
            return version
