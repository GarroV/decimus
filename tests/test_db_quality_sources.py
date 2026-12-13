"""Новые источники здоровья на настоящей БД: история оценки и подтверждённые исправления."""

from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import psycopg
import pytest
from conftest import requires_db
from db_harness import set_retraction_env, точка_справочника

from src.db import inspection_followup as evidence
from src.db import inspection_remediation as repair
from src.db import quality_manual, quality_read
from src.db.accept import accept_inspection
from src.db.push import push_inspection
from src.db.reach import Reach
from src.domain import add_finding, start_inspection
from src.domain.quality_manual import observation

pytestmark = requires_db
UNIT = "a" * 32
SCOPE = Reach("HQ", None, None)


def test_manual_revision_history_withdrawal_and_scope(pg_dsn, db_env, monkeypatch):
    set_retraction_env(db_env, monkeypatch)
    with psycopg.connect(pg_dsn) as conn:
        conn.execute(
            "insert into ratings.countries(code,name_ru,name_en) "
            "values ('PL','Польша','Poland') on conflict do nothing"
        )
        conn.execute(
            "insert into ratings.units(dodo_id,name,name_normalized,country_code) "
            "values (%s,'Warsaw-Q','warsaw-q','PL')",
            (UNIT,),
        )
    data = {
        "unit": UNIT,
        "country": "PL",
        "aggregator": "uber_eats",
        "month": "2026-11-01",
        "observed_on": "2026-11-30",
        "score": "4.5",
        "scale": "5",
        "revision": "0",
    }
    value = observation(data, date(2026, 12, 10))
    quality_manual.save(value, reach=SCOPE, actor="quality-test")
    assert quality_read.unit_names(("PL",)) == ((UNIT, "Warsaw-Q", "PL"),)
    assert quality_read.months_before(("PL",), date(2026, 12, 1)) == (value.month,)
    first = quality_manual.monthly(("PL",), value.month)[0]
    assert first.score == D("4.5")
    assert not quality_manual.monthly(("BG",), value.month)
    assert not quality_manual.monthly(("PL",), date(2026, 12, 1))
    with pytest.raises(ValueError, match="conflict"):
        quality_manual.save(value, reach=SCOPE, actor="other-editor")
    with pytest.raises(ValueError, match="forbidden"):
        quality_manual.save(value, reach=Reach("PL", None, ("PL",)), actor="partner")
    cleared = observation(
        {**data, "score": "", "revision": str(first.revision)}, date(2026, 12, 10)
    )
    quality_manual.save(cleared, reach=SCOPE, actor="quality-test")
    assert quality_manual.monthly(("PL",), value.month)[0].score is None
    with psycopg.connect(db_env) as conn:
        assert conn.execute("select count(*) from agg.manual_ratings").fetchone()[0] == 2
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("delete from agg.manual_ratings")


def test_developer_audit_carries_until_reviewed_and_reopen_restores_original(
    pg_dsn: str,
    db_env: str,
    domain_env: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    set_retraction_env(db_env, monkeypatch)
    monkeypatch.setenv("ACTION_PLANS_ENABLED", "0")
    unit_id = точка_справочника("Warsaw-Q", country="PL", city="Warsaw")
    with psycopg.connect(pg_dsn) as conn:
        conn.execute("update units set code=%s where id=%s", (UNIT, unit_id))
    start_inspection(9241210, unit="Warsaw-Q", kind="planned", report_lang="ru", tenant="HQ")
    for code in ("PRD01", "PRD02"):
        add_finding(9241210, code=code, level="D2", zone="cold_kitchen", text="Образец нарушения")
    inspection = push_inspection(9241210)
    accept_inspection(inspection, tenant="HQ", actor="reviewer")
    with psycopg.connect(pg_dsn) as conn:
        original = conn.execute(
            "select pct from inspections where id=%s", (inspection,)
        ).fetchone()[0]
        findings = [
            str(r[0])
            for r in conn.execute(
                "select id from findings where inspection_id=%s order by n", (inspection,)
            )
        ]
    month = date.today().replace(day=1)
    next_month = quality_read.next_month(month)
    later = quality_read.next_month(next_month)

    def score(at):
        return quality_read.audit_pcts(SCOPE, ("PL",), at)[UNIT]

    assert score(month) == score(next_month) == original
    for finding in findings:
        evidence.append(
            inspection,
            reach=SCOPE,
            author="partner",
            body="Исправлено",
            max_bytes=10000,
            finding_id=finding,
        )
        repair.transition(
            inspection, finding, reach=SCOPE, actor="partner", action="submit", revision=1
        )
    assert score(month) == original  # самоотчёт не повышает рейтинг
    repair.transition(
        inspection, findings[0], reach=SCOPE, actor="reviewer", action="confirm", revision=2
    )
    assert score(month) == original  # частичное подтверждение не сбрасывает все нарушения
    repair.transition(
        inspection, findings[1], reach=SCOPE, actor="reviewer", action="confirm", revision=2
    )
    with psycopg.connect(pg_dsn) as conn:
        conn.execute(
            "update inspection_remediation_events set created_at=%s where kind='confirmed'",
            (datetime.combine(next_month, datetime.min.time(), UTC),),
        )
    assert score(month) == original and score(next_month) == 100
    repair.transition(
        inspection,
        findings[1],
        reach=SCOPE,
        actor="reviewer",
        action="reopen",
        revision=3,
        reason="Нужна повторная проверка",
    )
    with psycopg.connect(pg_dsn) as conn:
        conn.execute(
            "update inspection_remediation_events set created_at=%s where kind='reopened'",
            (datetime.combine(later, datetime.min.time(), UTC),),
        )
        assert (
            conn.execute("select pct from inspections where id=%s", (inspection,)).fetchone()[0]
            == original
        )
    assert score(next_month) == 100 and score(later) == original
    assert quality_read.audit_pcts(Reach("HQ", None, ("BG",)), ("PL",), later) == {}
    # Исторический снимок завершённого электронного плана: подтверждения строк
    # связаны с теми же находками. Принятие плана без row_confirmed не учитывается.
    plan_month = quality_read.next_month(later)
    with psycopg.connect(pg_dsn) as conn:
        conn.execute("set local session_replication_role=replica")
        request_id = conn.execute(
            "insert into action_plan_requests(inspection_id,due_on,status,origin,"
            "requested_by,due_set_by,electronic) values (%s,%s,'closed','manual',"
            "'reviewer','reviewer',true) returning id",
            (inspection, plan_month),
        ).fetchone()[0]
        for position, finding in enumerate(findings, 1):
            row_id = conn.execute(
                "insert into action_plan_rows(request_id,finding_id,position,item_code,"
                "level,zone,days,due_on,status) values (%s,%s,%s,'PRD01','D2',"
                "'cold_kitchen',10,%s,'confirmed') returning id",
                (request_id, finding, position, plan_month),
            ).fetchone()[0]
            conn.execute(
                "insert into action_plan_events(request_id,row_id,action,actor,at) "
                "values (%s,%s,'row_confirmed','reviewer',%s)",
                (request_id, row_id, datetime.combine(plan_month, datetime.min.time(), UTC)),
            )
    assert score(later) == original and score(plan_month) == 100
