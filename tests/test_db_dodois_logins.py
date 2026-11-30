"""Входы Dodo IS в настоящей базе (D640b): шифрованное хранение, атомарная замена пары ключей,
одноразовая ссылка, закрытый список имён в хранилище, права роли приложения.
"""

from __future__ import annotations

import base64
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from conftest import requires_db

psycopg = pytest.importorskip("psycopg")

from src.db import dodois_logins as store  # noqa: E402
from src.db import secret_crypto, service_keys, web_throttle  # noqa: E402
from src.db.errors import AccessError  # noqa: E402
from src.domain import dodois as rules  # noqa: E402

pytestmark = requires_db

НОВАЯ = datetime(2026, 10, 25, 12, 0, tzinfo=UTC)
ДОСТУП = "ДОСТУП-1111-значение"
ПРОДЛЕНИЕ = "ПРОДЛЕНИЕ-2222-значение"
ХЕШ_ПАРОЛЯ = "scrypt$16384$8$1$c29sdA$aGFzaA"


def test_invite_retry_reuses_link_and_later_issue_revokes_it(автор: str) -> None:
    fields = dict(
        country="SI",
        issued_by="director",
        issued_by_id=автор,
        issued_by_role="superadmin",
        issued_by_tenant="HQ",
        expires_at=НОВАЯ + rules.INVITE_TTL,
    )
    first = store.issue_invite_link(**fields, now=НОВАЯ)
    retry = store.issue_invite_link(**fields, now=НОВАЯ + timedelta(seconds=1))
    assert first.id == retry.id and first.token == retry.token and retry.reused
    assert first.token not in repr(first)
    later = store.issue_invite_link(**fields, now=НОВАЯ + timedelta(seconds=31))
    assert later.id != first.id and later.revoked_previous
    with ThreadPoolExecutor(max_workers=4) as pool:
        retries = list(
            pool.map(
                lambda _: store.issue_invite_link(**fields, now=НОВАЯ + timedelta(seconds=32)),
                range(4),
            )
        )
    assert all(invite.id == later.id and invite.token == later.token for invite in retries)
    prior = store.find_invite(rules.hash_token(first.token))
    assert prior is not None and prior.revoked_at is not None


@pytest.fixture
def база(pg_dsn: str, db_env: str, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DATABASE_ADMIN_URL", pg_dsn)
    monkeypatch.setenv(secret_crypto.SECRETS_KEY_VAR, base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setattr(service_keys, "_cache", {})
    return pg_dsn


@pytest.fixture
def автор(база: str) -> str:
    with psycopg.connect(база) as conn:
        conn.execute("insert into tenants (code) values ('HQ') on conflict do nothing")
        строка = conn.execute(
            "insert into web_users (tenant_code, login, password_hash, role) "
            "values ('HQ', 'owner', %s, 'superadmin') returning id::text",
            (ХЕШ_ПАРОЛЯ,),
        ).fetchone()
        conn.commit()
    assert строка is not None
    return str(строка[0])


def _вход(страна: str = "SI", ключи: store.Tokens | None = None, invite_id: int | None = None):
    return store.save_login(
        country=страна,
        contour="intl",
        source="invite",
        issued_by="owner",
        account_name="Иван",
        account_email="i@example.com",
        scope="openid sales",
        tokens=ключи or store.Tokens(ДОСТУП, ПРОДЛЕНИЕ),
        access_expires_at=НОВАЯ + timedelta(days=1),
        now=НОВАЯ,
        invite_id=invite_id,
    )


def _ссылка(база: str, автор: str, страна: str = "SI", хеш: str = "a" * 64) -> int:
    return store.create_invite(
        country=страна,
        token_hash=хеш,
        issued_by="owner",
        issued_by_id=автор,
        issued_by_role="superadmin",
        issued_by_tenant="HQ",
        now=НОВАЯ,
        expires_at=НОВАЯ + timedelta(hours=24),
    )


def test_контур_ссылки_сохраняется_и_по_умолчанию_международный(база: str, автор: str) -> None:
    # Сломанная копия: убрать `contour` из `insert` в `create_invite` — СНГ вернётся как intl.
    обычная = _ссылка(база, автор, "SI", "4" * 64)
    снг = store.create_invite(
        country="KG",
        token_hash="5" * 64,
        issued_by="owner",
        issued_by_id=автор,
        issued_by_role="superadmin",
        issued_by_tenant="HQ",
        now=НОВАЯ,
        expires_at=НОВАЯ + timedelta(hours=24),
        contour=rules.CIS,
    )
    assert store.get_invite(обычная).contour == rules.INTL  # type: ignore[union-attr]
    assert store.get_invite(снг).contour == rules.CIS  # type: ignore[union-attr]


def test_ключи_в_базе_только_шифртекстом(база: str) -> None:
    # Сломанная копия: `_put_tokens` кладёт value.encode() вместо шифртекста — тест падает.
    _вход()
    with psycopg.connect(база) as conn:
        строки = conn.execute(
            "select name, row(s.*)::text from vault.secrets s where name like 'dodois.%'"
        ).fetchall()
    assert {r[0] for r in строки} == {"dodois.access.si", "dodois.refresh.si"}
    for _, текст in строки:
        assert ДОСТУП not in текст and ПРОДЛЕНИЕ not in текст
    assert store.read_tokens("SI") == store.Tokens(ДОСТУП, ПРОДЛЕНИЕ)


def test_вход_читается_без_ключей_в_строке(база: str) -> None:
    вход = _вход()
    assert (вход.country, вход.state, вход.source) == ("SI", "ok", "invite")
    for поле in vars(вход).values():
        assert ДОСТУП not in str(поле) and ПРОДЛЕНИЕ not in str(поле)
    assert [x.country for x in store.list_logins()] == ["SI"]


def test_ссылка_гасится_один_раз(база: str, автор: str) -> None:
    # Сломанная копия: в `save_login` убрать `and used_at is null` — второй вход проходит.
    номер = _ссылка(база, автор)
    _вход(invite_id=номер)
    with pytest.raises(store.InviteUnusable):
        _вход(ключи=store.Tokens("другой-доступ", "другое-продление"), invite_id=номер)
    assert store.read_tokens("SI") == store.Tokens(ДОСТУП, ПРОДЛЕНИЕ), "второй вход затёр первый"


def test_ссылка_другой_страны_не_гасится(база: str, автор: str) -> None:
    номер = _ссылка(база, автор, "SI")
    with pytest.raises(store.InviteUnusable):
        _вход("BG", invite_id=номер)
    assert store.get_login("BG") is None and store.read_tokens("BG") is None


def test_новая_ссылка_страны_отзывает_прежние_живые_и_только_её_страны(
    база: str, автор: str
) -> None:
    # Сломанная копия: убрать `update` отзыва в `create_invite` — первая ссылка остаётся живой.
    первая = _ссылка(база, автор, "SI", "1" * 64)
    чужая = _ссылка(база, автор, "BG", "2" * 64)
    вторая = _ссылка(база, автор, "SI", "3" * 64)
    now = НОВАЯ
    статусы = {n: store.get_invite(n).status(now) for n in (первая, вторая, чужая)}  # type: ignore[union-attr]
    assert статусы[первая] == rules.INVITE_REVOKED, "прежняя живая ссылка осталась неотзываемой"
    assert статусы[вторая] == rules.INVITE_ACTIVE
    assert статусы[чужая] == rules.INVITE_ACTIVE, "отозвана ссылка другой страны"


def test_отозванная_ссылка_не_гасится_и_отзыв_один_раз(база: str, автор: str) -> None:
    номер = _ссылка(база, автор)
    assert store.revoke_invite(номер, НОВАЯ) is True
    assert store.revoke_invite(номер, НОВАЯ) is False
    отозванная = store.get_invite(номер)
    assert отозванная is not None and отозванная.revoked_at == НОВАЯ
    with pytest.raises(store.InviteUnusable):
        _вход(invite_id=номер)
    assert store.get_login("SI") is None, "отказ оставил половину записи"


def test_ссылка_находится_по_хэшу_и_не_хранит_токен(база: str, автор: str) -> None:
    номер = _ссылка(база, автор, хеш="b" * 64)
    найдена = store.find_invite("b" * 64)
    assert найдена is not None and найдена.id == номер
    assert store.find_invite("c" * 64) is None


def test_замена_пары_атомарна(база: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # Сломанная копия: писать логин отдельной транзакцией до ключей — сбой оставит пару наполовину.
    вход = _вход()
    новые = store.Tokens("НОВЫЙ-доступ", "НОВОЕ-продление")
    original = secret_crypto.encrypt
    вызовов = {"n": 0}

    def падает_на_второй(name: str, value: str) -> bytes:
        вызовов["n"] += 1
        if вызовов["n"] == 2:
            raise AccessError("сбой записи")
        return original(name, value)

    monkeypatch.setattr(secret_crypto, "encrypt", падает_на_второй)
    with pytest.raises(AccessError):
        store.replace_tokens(
            country="SI",
            tokens=новые,
            access_expires_at=НОВАЯ + timedelta(days=2),
            scope=None,
            now=НОВАЯ + timedelta(hours=1),
            expect_linked_at=вход.linked_at,
        )
    monkeypatch.setattr(secret_crypto, "encrypt", original)
    assert store.read_tokens("SI") == store.Tokens(ДОСТУП, ПРОДЛЕНИЕ), "пара заменилась наполовину"
    assert store.get_login("SI").refreshed_at == вход.refreshed_at  # type: ignore[union-attr]


def test_замена_пары_успех_и_устаревший_вход(база: str) -> None:
    вход = _вход()
    новые = store.Tokens("НОВЫЙ-доступ", "НОВОЕ-продление")
    store.replace_tokens(
        country="SI",
        tokens=новые,
        access_expires_at=НОВАЯ + timedelta(days=2),
        scope=None,
        now=НОВАЯ + timedelta(hours=1),
        expect_linked_at=вход.linked_at,
    )
    assert store.read_tokens("SI") == новые
    with pytest.raises(store.LoginSuperseded):
        store.replace_tokens(
            country="SI",
            tokens=store.Tokens("x", "y"),
            access_expires_at=НОВАЯ,
            scope=None,
            now=НОВАЯ,
            expect_linked_at=НОВАЯ - timedelta(days=1),
        )
    assert store.read_tokens("SI") == новые


def test_состояние_пишется_и_счёт_не_затирается(база: str) -> None:
    _вход()
    store.record_state("SI", "ok", None, now=НОВАЯ, units_total=12, units_open=11)
    store.record_state("SI", "expired", "refresh_rejected", now=НОВАЯ)
    вход = store.get_login("SI")
    assert вход is not None
    assert (вход.state, вход.units_total, вход.units_open) == ("expired", 12, 11)


def test_в_хранилище_нельзя_положить_чужое_имя(база: str) -> None:
    with psycopg.connect(база) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "insert into vault.secrets (name, provider, ciphertext, last4, set_by) "
            "values ('dodois.access.russia', 'dodois', '\\x00', '****', 'x')"
        )


def test_роль_приложения_только_читает_входы(база: str, db_env: str) -> None:
    _вход()
    with psycopg.connect(db_env) as conn:
        assert conn.execute("select count(*) from dodois.logins").fetchone() == (1,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update dodois.logins set state = 'failed'")


def test_имена_ключей_стран_строчные() -> None:
    assert rules.vault_names("SI") == ("dodois.access.si", "dodois.refresh.si")


def test_пробное_шифрование_отказывает_без_ключа_и_save_login_ничего_не_пишет(
    база: str, автор: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Сломанная копия: убрать `check_secrets_key()` из `save_login` — ссылка гасится до отказа.
    номер = _ссылка(база, автор)
    monkeypatch.delenv(secret_crypto.SECRETS_KEY_VAR)
    with pytest.raises(secret_crypto.SecretCryptoError):
        store.check_secrets_key()
    with pytest.raises(secret_crypto.SecretCryptoError):
        _вход(invite_id=номер)
    assert store.get_invite(номер).used_at is None  # type: ignore[union-attr]
    assert store.get_login("SI") is None


def test_вход_не_применён_ссылка_погашена_ключи_прежние(база: str, автор: str) -> None:
    # Сломанная копия: `reject_invite` не ставит `used_at` — ссылку можно пускать по кругу.
    _вход()
    номер = _ссылка(база, автор)
    store.reject_invite(номер, "SI", "Ana Novak", НОВАЯ)
    ссылка = store.get_invite(номер)
    assert ссылка is not None and ссылка.used_at == НОВАЯ
    assert (ссылка.result, ссылка.result_account) == ("not_applied", "Ana Novak")
    assert store.read_tokens("SI") == store.Tokens(ДОСТУП, ПРОДЛЕНИЕ), "прежняя пара тронута"
    with pytest.raises(store.InviteUnusable):
        store.reject_invite(номер, "SI", "Ana Novak", НОВАЯ)
    with pytest.raises(store.InviteUnusable):
        _вход(invite_id=номер)


def test_счёт_попыток_ссылок_свой_и_не_запирает_пароль_и_наоборот(база: str, автор: str) -> None:
    # Сломанная копия: `_link_key` возвращает `_address_key` — счёт общий, обе половины краснеют.
    for _n in range(25):
        web_throttle.note_link_failure(tenant="HQ", address="203.0.113.5")
        web_throttle.note_address_failure(tenant="HQ", address="198.51.100.9")
    assert web_throttle.link_address_verdict(tenant="HQ", address="203.0.113.5").locked
    assert not web_throttle.address_verdict(tenant="HQ", address="203.0.113.5").locked
    assert web_throttle.address_verdict(tenant="HQ", address="198.51.100.9").locked
    assert not web_throttle.link_address_verdict(tenant="HQ", address="198.51.100.9").locked


def test_отключение_удаляет_вход_и_оба_ключа_отзывает_живые_ссылки_данные_целы(
    база: str, автор: str
) -> None:
    _вход("SI")
    _вход("BG")
    живая = _ссылка(база, автор, "SI", "b" * 64)
    чужая_страны = _ссылка(база, автор, "BG", "c" * 64)
    with psycopg.connect(база) as conn:
        conn.execute(
            "insert into dodois.metric_loads (country, kind, ok, rows) "
            "values ('SI', 'sales', true, 5)"
        )
        conn.commit()

    assert store.delete_login("SI", "owner", НОВАЯ) is True

    assert store.get_login("SI") is None
    assert store.read_tokens("SI") is None
    assert store.get_login("BG") is not None and store.read_tokens("BG") is not None
    with psycopg.connect(база) as conn:
        имена = conn.execute("select name from vault.secrets where name like '%%si%%'").fetchall()
        assert имена == []
        assert conn.execute("select count(*) from dodois.metric_loads").fetchone() == (1,)
    assert store.get_invite(живая).revoked_at is not None  # type: ignore[union-attr]
    assert store.get_invite(чужая_страны).revoked_at is None  # type: ignore[union-attr]


def test_отключение_не_трогает_погашенные_ссылки(база: str, автор: str) -> None:
    _вход("SI")
    погашенная = _ссылка(база, автор, "SI", "d" * 64)
    _вход("SI", invite_id=погашенная)  # гасит ссылку, вход перезаписан

    assert store.delete_login("SI", "owner", НОВАЯ) is True

    assert store.get_invite(погашенная).revoked_at is None  # type: ignore[union-attr]


def test_вход_начатый_до_отключения_вход_не_воскрешает(база: str, автор: str) -> None:
    _вход("SI")
    идущая = _ссылка(база, автор, "SI", "9" * 64)  # ссылка открыта, вход по ней ещё идёт
    store.delete_login("SI", "owner", НОВАЯ)

    with pytest.raises(store.InviteUnusable):
        _вход("SI", store.Tokens("ДОСТУП-ПОЗЖЕ", "ПРОДЛЕНИЕ-ПОЗЖЕ"), invite_id=идущая)

    assert store.get_login("SI") is None
    assert store.read_tokens("SI") is None


def test_отключение_отзывает_и_истёкшие_непогашенные_ссылки(база: str, автор: str) -> None:
    _вход("SI")
    истёкшая = _ссылка(база, автор, "SI", "8" * 64)
    with psycopg.connect(база) as conn:
        conn.execute(
            "update dodois.invites set issued_at = %s, expires_at = %s where id = %s",
            (НОВАЯ - timedelta(hours=25), НОВАЯ - timedelta(hours=1), истёкшая),
        )
        conn.commit()

    store.delete_login("SI", "owner", НОВАЯ)

    assert store.get_invite(истёкшая).revoked_at is not None  # type: ignore[union-attr]


def test_истёкшая_ссылка_вход_не_записывает(база: str, автор: str) -> None:
    ссылка = _ссылка(база, автор, "SI", "7" * 64)  # живёт сутки от НОВАЯ

    with pytest.raises(store.InviteUnusable):
        store.save_login(
            country="SI",
            contour="intl",
            source="invite",
            issued_by="owner",
            account_name=None,
            account_email=None,
            scope="openid",
            tokens=store.Tokens(ДОСТУП, ПРОДЛЕНИЕ),
            access_expires_at=НОВАЯ + timedelta(days=2),
            now=НОВАЯ + timedelta(hours=25),
            invite_id=ссылка,
        )

    assert store.get_login("SI") is None


def test_отключение_без_входа_ничего_не_пишет(база: str, автор: str) -> None:
    живая = _ссылка(база, автор, "SI", "f" * 64)

    assert store.delete_login("SI", "owner", НОВАЯ) is False

    assert store.get_invite(живая).revoked_at is None  # type: ignore[union-attr]


def test_после_отключения_продление_и_проверка_вход_не_воскрешают(база: str) -> None:
    вход = _вход("SI")
    store.delete_login("SI", "owner", НОВАЯ)

    with pytest.raises(store.LoginSuperseded):
        store.replace_tokens(
            country="SI",
            tokens=store.Tokens("НОВЫЙ-ДОСТУП", "НОВОЕ-ПРОДЛЕНИЕ"),
            access_expires_at=НОВАЯ + timedelta(days=2),
            scope=None,
            now=НОВАЯ,
            expect_linked_at=вход.linked_at,
        )
    store.record_state("SI", rules.OK, None, now=НОВАЯ, units_total=3, units_open=3)

    assert store.get_login("SI") is None
    assert store.read_tokens("SI") is None


def test_после_отключения_страну_можно_привязать_заново(база: str) -> None:
    _вход("SI")
    store.delete_login("SI", "owner", НОВАЯ)

    новая = _вход("SI", store.Tokens("ДОСТУП-НОВЫЙ", "ПРОДЛЕНИЕ-НОВОЕ"))

    assert новая.state == rules.OK
    ключи = store.read_tokens("SI")
    assert ключи is not None and ключи.access == "ДОСТУП-НОВЫЙ"


def test_у_роли_администратора_есть_право_удалять_входы(база: str) -> None:
    with psycopg.connect(база) as conn:
        право = conn.execute(
            "select has_table_privilege('dodo_audit_admin', 'dodois.logins', 'DELETE'), "
            "has_table_privilege('dodo_audit_app', 'dodois.logins', 'DELETE')"
        ).fetchone()
    assert право == (True, False)


def test_late_state_and_account_results_do_not_change_relinked_login(база: str) -> None:
    old = _вход()
    linked = НОВАЯ + timedelta(minutes=1)
    with psycopg.connect(база) as conn:
        conn.execute(
            "update dodois.logins set linked_at = %s, account_name = null, account_email = null "
            "where country = 'SI'",
            (linked,),
        )
    before = store.get_login("SI")
    store.record_state(
        "SI",
        rules.EXPIRED,
        "refresh_rejected",
        now=linked,
        units_total=9,
        units_open=0,
        expect_linked_at=old.linked_at,
    )
    store.set_account("SI", "Stale account", "stale@example.com", expect_linked_at=old.linked_at)
    assert store.get_login("SI") == before
    store.record_state(
        "SI",
        rules.FAILED,
        "network",
        now=linked,
        units_total=9,
        expect_linked_at=linked,
    )
    after = store.get_login("SI")
    assert after.state == rules.FAILED and after.units_total == 9
