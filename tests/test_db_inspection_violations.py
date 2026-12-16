"""Real PostgreSQL: accepted audits, D1–D3, dates, RLS and country/tenant scope."""

from datetime import date

import psycopg
from conftest import requires_db

from src.db.inspection_violations import load
from src.db.reach import Reach

pytestmark = requires_db


def test_audit_facts_respect_acceptance_scope_and_retractions(pg_dsn, db_env):
    with psycopg.connect(pg_dsn) as conn:
        conn.execute("insert into tenants(code,name) values ('AUDIT_PARTNER','Synthetic')")
        conn.execute(
            "insert into space_countries(tenant_code,country) values ('AUDIT_PARTNER','AZ')"
        )
        ids = {}
        for country in ("AZ", "RS"):
            ids[country] = conn.execute(
                "insert into units(tenant_code,name,name_normalized,country) "
                "values('HQ',%s,%s,%s) returning id",
                (country, country.lower(), country),
            ).fetchone()[0]
        for n, tenant, country, day, status, retracted in (
            (1, "HQ", "AZ", "2026-10-06", "finalized", False),
            (2, "HQ", "RS", "2026-10-06", "finalized", False),
            (3, "HQ", "AZ", "2026-10-06", "draft", False),
            (4, "HQ", "AZ", "2026-10-06", "finalized", True),
            (5, "HQ", "AZ", "2026-09-30", "finalized", False),
            (6, "AUDIT_PARTNER", "AZ", "2026-10-06", "finalized", False),
        ):
            ident = conn.execute(
                "insert into inspections(tenant_code,unit_id,chat_id,kind,inspection_date,"
                "report_lang,ui_lang,speech_lang,checklist_version,pct,grade,"
                "source_fingerprint,status) values(%s,%s,1,'planned',%s,'en','en','en',"
                "'synthetic',90,'A',%s,'draft') returning id",
                (tenant, ids[country], day, "audit-findings-" + str(n)),
            ).fetchone()[0]
            conn.execute(
                "insert into findings(inspection_id,n,code,level,zone,words) "
                "select %s,g,'SYN'||g,'D'||g,'synthetic','Synthetic finding' "
                "from generate_series(0,3) g",
                (ident,),
            )
            if status == "finalized":
                conn.execute(
                    "update inspections set status='finalized', accepted_at=now(), "
                    "accepted_by='synthetic' where id=%s",
                    (ident,),
                )
            if retracted:
                conn.execute(
                    "update inspections set retracted_at=now(), retraction_reason='synthetic' "
                    "where id=%s",
                    (ident,),
                )

    def read(reach, countries=("AZ",)):
        return load(
            reach=reach,
            countries=countries,
            begin=date(2026, 10, 1),
            end=date(2026, 10, 31),
            lang="en",
        )

    rows, coverage = read(Reach("HQ", None, None))
    assert len(rows) == 3 and {r.code for r in rows} == {"SYN1", "SYN2", "SYN3"}
    assert coverage.checks == 1 and coverage.countries == 1
    assert all(r.country == "AZ" and r.day == date(2026, 10, 6) for r in rows)
    assert read(Reach("HQ", None, ("RS",)))[0] == ()
    assert read(Reach("HQ", (), None))[0] == ()
    assert read(Reach("HQ", None, None), ())[0] == ()
    rows, coverage = read(Reach("AUDIT_PARTNER", None, ("AZ",)))
    assert len(rows) == 6 and coverage.checks == 2
