"""HQ questionnaire storage: row locks, optimistic revisions and frozen run snapshots."""

from __future__ import annotations

import os
import uuid
from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from src.domain import additional_checklists as rules

from .config import check_environment
from .pool import connection


def ident(value: Any) -> str:
    try:
        return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise rules.Refused("missing") from exc


def _refs(cur: Any, spec: dict[str, Any], template_id: str) -> None:
    for item in rules.items(spec):
        _assets(cur, item["references"], template_id=template_id, item_id=item["id"])


def _assets(cur: Any, ids: list[str], *, item_id: str, **parent: str) -> None:
    if not ids:
        return
    # Column name is selected by the caller, never from submitted data.
    key, value = next(iter(parent.items()))
    if key not in {"run_id", "template_id"}:
        raise ValueError("asset parent")
    from psycopg import sql

    cur.execute(
        sql.SQL(
            "select count(*) as n from additional_assets where id = any(%s::uuid[]) "
            "and {} = %s and item_id = %s"
        ).format(sql.Identifier(key)),
        (ids, value, item_id),
    )
    if cur.fetchone()["n"] != len(ids):
        raise rules.Refused("invalid")


def catalogue(*, editor: bool = False) -> list[dict[str, Any]]:
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select t.id::text, t.draft, t.revision, t.published_revision, t.archived, "
            "v.definition as published from additional_templates t left join "
            "additional_versions v on v.template_id=t.id and "
            "v.revision=t.published_revision order by t.updated_at desc limit 200"
        )
        result = []
        for row in cur.fetchall():
            spec = row["draft"] if editor else row.pop("published")
            if not editor and (row["archived"] or spec is None):
                continue
            result.append(
                {
                    "id": row["id"],
                    "definition": spec,
                    "revision": row["revision"],
                    "published_revision": row["published_revision"],
                    "archived": row["archived"],
                }
            )
        return result


def filter_templates() -> list[dict[str, Any]]:
    """Keep historical checklist kinds selectable after they leave the launch catalogue."""
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select t.id::text, v.definition->>'title' as title from additional_templates t "
            "join additional_versions v on v.template_id=t.id and v.revision=t.published_revision "
            "order by lower(v.definition->>'title'),t.id limit 200"
        )
        return list(cur.fetchall())


def edit_template(body: dict[str, Any], actor: str) -> str:
    spec = rules.definition(body.get("definition"))
    template_id = ident(body["id"]) if body.get("id") else str(uuid.uuid4())
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        if body.get("id"):
            cur.execute(
                "select revision from additional_templates where id=%s for update", (template_id,)
            )
            row = cur.fetchone()
            if row is None:
                raise rules.Refused("missing")
            if body.get("revision") != row["revision"]:
                raise rules.Refused("conflict")
            _refs(cur, spec, template_id)
            cur.execute(
                "update additional_templates set draft=%s, revision=revision+1, "
                "updated_at=now() where id=%s",
                (Jsonb(spec), template_id),
            )
        else:
            if any(i["references"] for i in rules.items(spec)):
                raise rules.Refused("invalid")
            cur.execute(
                "insert into additional_templates(id,draft,created_by) values(%s,%s,%s)",
                (template_id, Jsonb(spec), actor),
            )
    return template_id


def publish(template_id: str, revision: Any, actor: str) -> None:
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select * from additional_templates where id=%s for update", (ident(template_id),)
        )
        row = cur.fetchone()
        if row is None:
            raise rules.Refused("missing")
        if row["revision"] != revision:
            raise rules.Refused("conflict")
        spec = rules.snapshot(row["draft"])
        _refs(cur, spec, template_id)
        cur.execute(
            "insert into additional_versions(template_id,revision,definition,published_by) "
            "values(%s,%s,%s,%s) on conflict do nothing",
            (template_id, revision, Jsonb(spec), actor),
        )
        cur.execute(
            "update additional_templates set published_revision=%s, archived=false, "
            "updated_at=now() where id=%s",
            (revision, template_id),
        )


def archive(template_id: str, revision: Any) -> None:
    with connection(check_environment().dsn) as conn, conn.cursor() as cur:
        cur.execute(
            "update additional_templates set archived=true, updated_at=now() "
            "where id=%s and revision=%s",
            (ident(template_id), revision),
        )
        if cur.rowcount != 1:
            raise rules.Refused("conflict")


def start(body: dict[str, Any], actor: str, author: str) -> str:
    template_id = ident(body.get("template_id"))
    subject = rules.text(body.get("subject", ""), 300, required=True)
    context = rules.text(body.get("context", ""), 300)
    integration = rules.text(body.get("integration", ""), 300)
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select v.definition, v.revision from additional_templates t join "
            "additional_versions v on v.template_id=t.id and "
            "v.revision=t.published_revision where t.id=%s and not t.archived for share of t",
            (template_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise rules.Refused("missing")
        if row["definition"]["context_label"] and not context:
            raise rules.Refused("context")
        # Throttle creation under an actor lock across all workers.
        cur.execute(
            "select pg_advisory_xact_lock(hashtextextended(%s,0))", ("additional:" + actor,)
        )
        cur.execute(
            "select count(*) as n from additional_runs where author_id=%s and "
            "started_at > now()-interval '1 hour'",
            (actor,),
        )
        count = cur.fetchone()
        if count is None or count["n"] >= 30:
            raise rules.Refused("rate")
        run_id = str(uuid.uuid4())
        cur.execute(
            "insert into additional_runs(id,template_id,template_revision,definition,"
            "author_id,author_name,subject,context,integration) values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                run_id,
                template_id,
                row["revision"],
                Jsonb(row["definition"]),
                actor,
                author[:200],
                subject,
                context,
                integration,
            ),
        )
    return run_id


def runs(
    *,
    actor: str | None = None,
    template_id: str | None = None,
    status: str = "",
    q: str = "",
    offset: int = 0,
    date_from: str = "",
    date_to: str = "",
) -> list[dict[str, Any]]:
    first, until = rules.period_bounds(date_from, date_to, zone=os.environ.get("TZ") or "UTC")
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select id::text,template_id::text,definition->>'title' as title,subject,context,"
            "author_name,author_id,started_at,finished_at from additional_runs "
            "where (%(actor)s::text is null or author_id=%(actor)s) and "
            "(%(template)s::uuid is null or template_id=%(template)s::uuid) and "
            "(%(status)s='' or (%(status)s='finished')=(finished_at is not null)) and "
            "(%(first)s::timestamptz is null or started_at >= %(first)s) and "
            "(%(until)s::timestamptz is null or started_at < %(until)s) and "
            "(subject ilike %(q)s or context ilike %(q)s or author_name ilike %(q)s) "
            "order by started_at desc,id limit 50 offset %(offset)s",
            {
                "actor": actor,
                "template": ident(template_id) if template_id else None,
                "status": status,
                "q": "%" + rules.text(q, 100) + "%",
                "offset": min(max(offset, 0), 10000),
                "first": first,
                "until": until,
            },
        )
        return list(cur.fetchall())


def get_run(run_id: str) -> dict[str, Any]:
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select *,id::text as id,template_id::text as template_id "
            "from additional_runs where id=%s",
            (ident(run_id),),
        )
        row = cur.fetchone()
        if row is None:
            raise rules.Refused("missing")
        return dict(row)


def save_run(body: dict[str, Any], actor: str, *, finish: bool = False) -> None:
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "select * from additional_runs where id=%s for update", (ident(body.get("id")),)
        )
        row = cur.fetchone()
        if row is None or row["author_id"] != actor:
            raise rules.Refused("missing")
        if row["finished_at"] is not None:
            raise rules.Refused("frozen")
        if row["revision"] != body.get("revision"):
            raise rules.Refused("conflict")
        given = body.get("answers", {})
        if not isinstance(given, dict):
            raise rules.Refused("invalid")
        known = {i["id"]: i for i in rules.items(row["definition"])}
        if given.keys() - known.keys():
            raise rules.Refused("invalid")
        answers = {key: rules.answer(known[key], value) for key, value in given.items()}
        for key, value in answers.items():
            _assets(cur, value["photos"], run_id=str(row["id"]), item_id=key)
        if finish and rules.missing(row["definition"], answers):
            raise rules.Refused("incomplete")
        summary = rules.text(body.get("summary", ""), 4000)
        cur.execute(
            "update additional_runs set answers=%s,summary=%s,revision=revision+1,"
            "updated_at=now(),finished_at=case when %s then now() end where id=%s",
            (Jsonb(answers), summary, finish, row["id"]),
        )


def add_asset(
    *,
    data: bytes,
    item_id: str,
    actor: str,
    template_id: str | None = None,
    run_id: str | None = None,
) -> str:
    if not data or len(data) > 2 * 1024 * 1024 or bool(template_id) == bool(run_id):
        raise rules.Refused("invalid")
    with connection(check_environment().dsn) as conn, conn.cursor(row_factory=dict_row) as cur:
        if run_id:
            cur.execute(
                "select definition,author_id,finished_at from additional_runs "
                "where id=%s for update",
                (ident(run_id),),
            )
            row = cur.fetchone()
            if row is None or row["author_id"] != actor:
                raise rules.Refused("missing")
            if row["finished_at"]:
                raise rules.Refused("frozen")
            spec = row["definition"]
        else:
            cur.execute(
                "select draft from additional_templates where id=%s for update",
                (ident(template_id),),
            )
            row = cur.fetchone()
            if row is None:
                raise rules.Refused("missing")
            spec = row["draft"]
        if item_id not in {i["id"] for i in rules.items(spec)}:
            raise rules.Refused("invalid")
        cur.execute(
            "select count(*) as n from additional_assets where "
            "(run_id=%s or template_id=%s) and item_id=%s",
            (run_id, template_id, item_id),
        )
        count = cur.fetchone()
        if count is None or count["n"] >= 40:
            raise rules.Refused("rate")
        asset = str(uuid.uuid4())
        cur.execute(
            "insert into additional_assets(id,template_id,run_id,item_id,data) "
            "values(%s,%s,%s,%s,%s)",
            (asset, template_id, run_id, item_id, data),
        )
        return asset


def asset(asset_id: str) -> bytes:
    with connection(check_environment().dsn) as conn, conn.cursor() as cur:
        cur.execute("select data from additional_assets where id=%s", (ident(asset_id),))
        row = cur.fetchone()
        if row is None:
            raise rules.Refused("missing")
        return bytes(row[0])
