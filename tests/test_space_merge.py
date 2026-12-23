"Focused pure policy checks and real transactional consolidation on disposable PG."

import base64
import hashlib
from pathlib import Path

import psycopg
import pytest
from conftest import requires_db
from db_harness import set_retraction_env

from src.db import model_key, service_keys, space_creation, space_merge
from src.db.errors import AccessError
from src.domain.space_merge import Policy, policy_from


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"key": "source", "inspections": "0", "spend": "1"},
        {"key": "none", "inspections": "none", "spend": "NaN"},
        {"key": "hq", "inspections": "1", "spend": "none"},
    ],
)
def test_policy_requires_explicit_valid_choices(values: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        policy_from(values)


@pytest.fixture
def mergedb(pg_dsn: str, db_env: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    set_retraction_env(db_env, monkeypatch)
    monkeypatch.setenv("SECRETS_KEY", base64.b64encode(b"1" * 32).decode())
    monkeypatch.setenv("MCP_CHECKLIST_STORE", str(tmp_path))
    # Stable archive namespace; no filesystem move is needed for shared HQ editions.
    (tmp_path / "hq" / "bizdev" / "versions" / "edition").mkdir(parents=True)
    (tmp_path / "hq" / "bizdev" / "versions" / "edition" / "data.txt").write_text(
        "immutable methodology"
    )
    tokens = {}
    with psycopg.connect(pg_dsn) as conn:
        for code in ("HQ", "GE", "AM", "RS", "TEST"):
            conn.execute("insert into tenants(code) values(%s) on conflict do nothing", (code,))
        for code in ("GE", "AM", "RS"):
            conn.execute(
                "insert into space_countries(country,tenant_code) values(%s,%s)", (code, code)
            )
        for login, tenant, role, disabled in (
            ("boss", "HQ", "superadmin", False),
            ("admin", "HQ", "admin", False),
            ("target", "GE", "admin", False),
            ("source", "AM", "admin", False),
            ("off", "AM", "auditor", True),
            ("other", "RS", "admin", False),
        ):
            uid = conn.execute(
                "insert into web_users(login,tenant_code,role,password_hash,disabled_at) "
                "values(%s,%s,%s,'scrypt$fixture',case when %s then now() end) returning id",
                (login, tenant, role, disabled),
            ).fetchone()[0]
            token = "token-" + login
            conn.execute(
                "insert into web_sessions(user_id,fingerprint,expires_at) "
                "values(%s,%s,now()+interval '1 day')",
                (uid, hashlib.sha256(token.encode()).hexdigest()),
            )
            tokens[login] = token
        unit = conn.execute(
            "insert into units(tenant_code,name,name_normalized,country) "
            "values('HQ','Fixture-1','fixture-1','AM') returning id"
        ).fetchone()[0]
        inspection = conn.execute(
            "insert into "
            "inspections(tenant_code,unit_id,chat_id,kind,inspection_date,report_lang,ui_lang,speech_lang,checklist_version,auditor,pct,grade,source_fingerprint)"
            " "
            "values('AM',%s,42,'audit',current_date,'en','en','en','edition','Original"
            " author',97,'A','merge-fixture') returning id",
            (unit,),
        ).fetchone()[0]
        finding = conn.execute(
            "insert into findings(inspection_id,n,code,level,zone) "
            "values(%s,1,'TEST','D1','kitchen') returning id",
            (inspection,),
        ).fetchone()[0]
        conn.execute(
            "insert into photos(finding_id,inspection_id,telegram_file_id,storage_path) "
            "values(%s,%s,'synthetic-photo','stable/object/path')",
            (finding, inspection),
        )
        for code in ("GE", "AM"):
            conn.execute(
                "insert into "
                "model_usage(kind,model,ok,tenant_code,input_tokens,key_owner,provider)"
                " "
                "values('recognize','test',true,%s,42,'hq','openai')",
                (code,),
            )
            conn.execute(
                "insert into model_key_access(tenant_code,hq_allowed,updated_by) "
                "values(%s,true,'fixture')",
                (code,),
            )
        # Distinct providers and credentials; no paid call is made.
    service_keys.save_many({"model_key.GE": "target-secret"}, provider="openai", by="fixture")
    service_keys.save_many({"model_key.AM": "source-secret"}, provider="anthropic", by="fixture")
    yield pg_dsn, tokens, inspection, tmp_path


@requires_db
def test_real_merge_preserves_identity_history_key_and_disabled_member(mergedb) -> None:
    dsn, tokens, inspection, root = mergedb
    plan = space_merge.preview(tokens["boss"], "GE", "AM", Policy("source", 7, "80"))
    assert not plan["conflicts"]
    assert plan["countries"] == ["AM", "GE"]
    assert len(plan["people"]) == 3
    assert space_merge.confirm(tokens["boss"], plan["ticket"], "GE", "AM") == "GE"
    # A retry returns the recorded result without repeating effects.
    assert space_merge.confirm(tokens["boss"], plan["ticket"], "GE", "AM") == "GE"
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "select tenant_code,merge_origin_tenant,auditor,pct,checklist_version "
            "from inspections where id=%s",
            (inspection,),
        ).fetchone() == ("GE", "AM", "Original author", 97, "edition")
        assert conn.execute(
            "select tenant_code,role,disabled_at is not null from web_users where login='off'"
        ).fetchone() == ("GE", "auditor", True)
        assert conn.execute("select merged_into from tenants where code='AM'").fetchone() == ("GE",)
        assert conn.execute(
            "select p.storage_path,f.code from photos p join findings f on "
            "f.id=p.finding_id where p.inspection_id=%s",
            (inspection,),
        ).fetchone() == ("stable/object/path", "TEST")
        assert (
            conn.execute("select count(*) from web_users where tenant_code='RS'").fetchone()[0] == 1
        )
        assert (
            conn.execute(
                "select count(*) from model_usage where tenant_code='AM' and key_owner='hq'"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "select count(*) from model_key_access where tenant_code in('AM','GE') "
                "and hq_allowed"
            ).fetchone()[0]
            == 0
        )
        assert (
            conn.execute(
                "select count(*) from web_sessions s join web_users u on u.id=s.user_id"
                " where u.merge_origin_tenant='AM' and s.closed_at is null"
            ).fetchone()[0]
            == 0
        )
        conn.execute("select set_config('decimus.space','GE',true)")
        assert conn.execute(
            "select input_tokens from model_usage_spend('GE',now()-interval '1 day')"
        ).fetchone() == (84,)
        history = conn.execute(
            "select input_tokens from model_usage_read(%s,null,null,'GE') where dim='key_owner'",
            (tokens["boss"],),
        ).fetchall()
        assert history == [(84,)]
    assert service_keys._read_decrypted("model_key.GE") == "source-secret"
    assert service_keys.status("model_key.GE").provider == "anthropic"
    assert service_keys.status("model_key.AM") is None
    assert model_key.snapshot("AM") is None and not model_key.access("AM").active_hq
    assert (root / "hq/bizdev/versions/edition/data.txt").read_text() == "immutable methodology"
    # A later merge must retain the first source's ledger and earliest origin.
    second = space_merge.preview(tokens["boss"], "RS", "GE", Policy("source", 7, "80"))
    assert not second["conflicts"]
    assert sum(row["input_tokens"] for row in second["usage"]) == 84
    assert space_merge.confirm(tokens["boss"], second["ticket"], "RS", "GE") == "RS"
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "select tenant_code,merge_origin_tenant from inspections where id=%s", (inspection,)
        ).fetchone() == ("RS", "AM")
        conn.execute("select set_config('decimus.space','RS',true)")
        assert conn.execute(
            "select input_tokens from model_usage_spend('RS',now()-interval '1 day')"
        ).fetchone() == (84,)


@requires_db
def test_stale_unauthorized_conflict_and_rollback(mergedb, monkeypatch) -> None:
    dsn, tokens, _, root = mergedb
    for actor in ("admin", "source", "other"):
        with pytest.raises(AccessError):
            space_merge.preview(tokens[actor], "GE", "AM", Policy("none", None, None))
    plan = space_merge.preview(tokens["boss"], "GE", "AM", Policy("none", None, None))
    with psycopg.connect(dsn) as conn:
        conn.execute("update web_users set role='auditor' where login='source'")
    with pytest.raises(AccessError):
        space_merge.confirm(tokens["boss"], plan["ticket"], "GE", "AM")
    (root / "am").mkdir()
    (root / "am/custom").write_text("own methodology")
    blocked = space_merge.preview(tokens["boss"], "GE", "AM", Policy("none", None, None))
    assert "source_methodology" in blocked["conflicts"]
    with pytest.raises(AccessError):
        space_merge.confirm(tokens["boss"], blocked["ticket"], "GE", "AM")
    (root / "am/custom").unlink()
    plan = space_merge.preview(tokens["boss"], "GE", "AM", Policy("source", 3, "1"))
    original = service_keys.write_in

    def fail_after_write(conn, values, **kw):
        original(conn, values, **kw)
        raise RuntimeError("injected vault failure")

    monkeypatch.setattr(service_keys, "write_in", fail_after_write)
    with pytest.raises(RuntimeError):
        space_merge.confirm(tokens["boss"], plan["ticket"], "GE", "AM")
    assert service_keys._read_decrypted("model_key.GE") == "target-secret"
    with psycopg.connect(dsn) as conn:
        assert conn.execute("select merged_into from tenants where code='AM'").fetchone() == (None,)
        assert conn.execute(
            "select tenant_code from web_users where login='source'"
        ).fetchone() == ("AM",)
    monkeypatch.setattr(service_keys, "write_in", original)
    # An error AFTER countries/inspections moved must also roll everything back.
    with psycopg.connect(dsn) as conn:
        conn.execute(
            "create function injected_merge_failure() returns trigger language "
            "plpgsql as $$ begin if new.merge_origin_tenant='AM' then raise "
            "exception 'injected row failure'; end if; return new; end $$"
        )
        conn.execute(
            "create trigger injected_merge_failure before update on web_users for "
            "each row execute function injected_merge_failure()"
        )
    with pytest.raises(AccessError):
        space_merge.confirm(tokens["boss"], plan["ticket"], "GE", "AM")
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "select tenant_code from space_countries where country='AM'"
        ).fetchone() == ("AM",)
        assert conn.execute(
            "select count(*) from inspections where tenant_code='AM'"
        ).fetchone() == (1,)
    assert service_keys._read_decrypted("model_key.GE") == "target-secret"


def test_invalid_space_cannot_escape_methodology_root(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_CHECKLIST_STORE", str(tmp_path))
    with pytest.raises(AccessError):
        space_merge.artifacts("GE", "../private")


@requires_db
def test_country_creation_duplicate_tampering_and_collision(pg_dsn, db_env, monkeypatch) -> None:
    set_retraction_env(db_env, monkeypatch)
    made = space_creation.create("GE")
    assert (made.code, made.name, made.countries) == ("GE", "Georgia", ("GE",))
    assert space_creation.create("GE").code == "GE"
    for country in ("HQ", "TEST", "XX", "GE AM", "ge", ""):
        with pytest.raises(space_creation.CountrySpaceError):
            space_creation.create(country)
    with psycopg.connect(pg_dsn) as conn:
        conn.execute("insert into tenants(code) values('AM')")
    with pytest.raises(space_creation.CountrySpaceError, match="country_collision"):
        space_creation.create("AM")
