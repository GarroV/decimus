"""Входы в Dodo IS по странам и ссылки-приглашения в базе (D640b, миграция `0096`).

Ключи входа (доступ и продление) лежат в `vault.secrets` зашифрованными (`secret_crypto`:
AES-256-GCM, имя записи в AAD), имена — `src/domain/dodois.vault_names`. Состояние входа —
в `dodois.logins`, ссылки — в `dodois.invites` (там только хэш токена).

**Пара ключей меняется одной транзакцией.** Продление Dodo IS одноразовое: прежний ключ
продления после него мёртв, поэтому новая пара пишется вместе с отметкой продления, и либо
легло всё, либо ничего (`replace_tokens`). Упавшая запись оставляет прежнюю пару на месте.
Вход, заменённый другим за время продления, не затирается (`LoginSuperseded`).

**Чтение — ролью приложения, запись — ролью администратора истории** (как у ключей
сервисов). Значения ключей нигде не пишутся: ни в журнал процесса, ни в тексты исключений.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from src.domain.dodois import (
    CONTOURS,
    INTL,
    REASONS,
    RESULT_NOT_APPLIED,
    STATES,
    Invite,
    Login,
    hashes_equal,
    vault_names,
)

from . import secret_crypto
from .config import check_environment
from .database_target import managing_dsn
from .errors import AccessError, DbError
from .pool import connection
from .timeouts import timed_connect

logger = logging.getLogger(__name__)

PROVIDER = "dodois"
#: В `vault.secrets.last4` у ключей входа стоит заглушка: хвост настоящего ключа не хранится.
LAST4_STUB = "****"
SYSTEM_ACTOR = "system"
#: Предел длины имени и почты учётки (ограничение колонок `dodois.logins`).
ACCOUNT_MAX = 200

_LOGIN_COLUMNS = (
    "country, contour, source, issued_by, account_name, account_email, linked_at, scope, "
    "units_total, units_open, refreshed_at, access_expires_at, checked_at, state, reason"
)
_INVITE_COLUMNS = (
    "id, country, issued_by, issued_at, expires_at, used_at, revoked_at, token_hash, "
    "issued_by_id::text, issued_by_role, issued_by_tenant, result, result_account, contour"
)

_VAULT_UPSERT = """
insert into vault.secrets (name, provider, ciphertext, last4, set_by, set_at)
values (%s, %s, %s, %s, %s, now())
on conflict (name) do update
set provider = excluded.provider, ciphertext = excluded.ciphertext, last4 = excluded.last4,
    set_by = excluded.set_by, set_at = excluded.set_at
"""


class LoginSuperseded(DbError):
    """Вход страны заменён другим, пока шло продление: старая пара больше не нужна."""


class InviteUnusable(DbError):
    """Ссылка погашена, отозвана или её уже нет: вход по ней не записывается."""


@dataclass(frozen=True)
class Tokens:
    """Ключи входа страны. Ни в журнал, ни в текст исключения не попадают."""

    access: str
    refresh: str

    def __repr__(self) -> str:  # значения не светятся даже в отладочном выводе
        return "Tokens(<скрыто>)"


def _login(row: Any) -> Login:
    return Login(*row)


def _invite(row: Any) -> Invite:
    return Invite(*row)


def _fail(what: str, exc: psycopg.Error) -> DbError:
    return AccessError(f"{what}: база отказала ({exc.__class__.__name__})")


def _managing() -> Any:
    _, dsn = managing_dsn("поменять вход Dodo IS")
    return timed_connect(dsn)


def _read(sql: str, params: tuple[Any, ...], what: str) -> list[Any]:
    try:
        with connection(check_environment().dsn) as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())
    except psycopg.Error as exc:
        raise _fail(what, exc) from exc


# --- входы ----------------------------------------------------------------------------


def list_logins() -> tuple[Login, ...]:
    rows = _read(
        f"select {_LOGIN_COLUMNS} from dodois.logins order by country",  # noqa: S608
        (),
        "Входы Dodo IS не прочитались",
    )
    return tuple(_login(r) for r in rows)


def get_login(country: str) -> Login | None:
    vault_names(country)
    rows = _read(
        f"select {_LOGIN_COLUMNS} from dodois.logins where country = %s",  # noqa: S608
        (country,),
        "Вход Dodo IS не прочитался",
    )
    return _login(rows[0]) if rows else None


def read_tokens(country: str) -> Tokens | None:
    """Ключи входа страны, расшифрованные; `None` — их в базе нет. Нет `SECRETS_KEY` — отказ."""
    access_name, refresh_name = vault_names(country)
    rows = _read(
        "select name, ciphertext from vault.secrets where name in (%s, %s)",
        (access_name, refresh_name),
        "Ключи входа Dodo IS не прочитались",
    )
    found = {str(r[0]): bytes(r[1]) for r in rows}
    if access_name not in found or refresh_name not in found:
        return None
    return Tokens(
        access=secret_crypto.decrypt(access_name, found[access_name]),
        refresh=secret_crypto.decrypt(refresh_name, found[refresh_name]),
    )


def _put_tokens(cur: Any, country: str, tokens: Tokens, by: str) -> None:
    access_name, refresh_name = vault_names(country)
    for name, value in ((access_name, tokens.access), (refresh_name, tokens.refresh)):
        cur.execute(
            _VAULT_UPSERT,
            (name, PROVIDER, secret_crypto.encrypt(name, value), LAST4_STUB, by),
        )


def check_secrets_key() -> None:
    """Пробное шифрование: есть ли рабочий `SECRETS_KEY`. Нет — `SecretCryptoError`, база цела."""
    secret_crypto.encrypt(vault_names("SI")[0], "probe")


def reject_invite(invite_id: int, country: str, account: str | None, now: datetime) -> None:
    """Погасить ссылку как «вход не применён»: прежний вход страны и его ключи не тронуты.

    Ссылка гасится атомарно и только живая (не погашена, не отозвана, не истекла); иначе
    `InviteUnusable`.
    """
    vault_names(country)
    try:
        with _managing() as conn, conn.cursor() as cur:
            cur.execute(
                "update dodois.invites set used_at = %s, result = %s, result_account = %s "
                "where id = %s and country = %s and used_at is null and revoked_at is null "
                "and expires_at > %s",
                (now, RESULT_NOT_APPLIED, account, invite_id, country, now),
            )
            if cur.rowcount != 1:
                raise InviteUnusable("Ссылка уже использована или отозвана")
    except psycopg.Error as exc:
        raise _fail("Исход ссылки не записался", exc) from exc


def save_login(
    *,
    country: str,
    contour: str,
    source: str,
    issued_by: str,
    account_name: str | None,
    account_email: str | None,
    scope: str,
    tokens: Tokens,
    access_expires_at: datetime,
    now: datetime,
    invite_id: int | None = None,
) -> Login:
    """Записать вход страны (заменяет прежний) вместе с ключами и погашением ссылки.

    Одна транзакция: ссылка погашается, только если она ещё жива (не погашена, не отозвана,
    не истекла); иначе `InviteUnusable` и
    не записано ничего.
    """
    # Пробное шифрование до соединения: нет `SECRETS_KEY` — отказ до любой записи, ссылка цела.
    check_secrets_key()
    vault_names(country)
    if contour not in CONTOURS:
        raise ValueError("Контур не из списка")
    try:
        with _managing() as conn, conn.cursor() as cur:
            if invite_id is not None:
                cur.execute(
                    "update dodois.invites set used_at = %s where id = %s and country = %s "
                    "and used_at is null and revoked_at is null and expires_at > %s",
                    (now, invite_id, country, now),
                )
                if cur.rowcount != 1:
                    raise InviteUnusable("Ссылка уже использована или отозвана")
            _put_tokens(cur, country, tokens, issued_by)
            cur.execute(
                """
                insert into dodois.logins (country, contour, source, issued_by, account_name,
                    account_email, linked_at, scope, refreshed_at, access_expires_at, state)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ok')
                on conflict (country) do update set contour = excluded.contour,
                    source = excluded.source, issued_by = excluded.issued_by,
                    account_name = excluded.account_name, account_email = excluded.account_email,
                    linked_at = excluded.linked_at, scope = excluded.scope,
                    units_total = null, units_open = null, checked_at = null,
                    refreshed_at = excluded.refreshed_at,
                    access_expires_at = excluded.access_expires_at,
                    state = 'ok', reason = null
                """,
                (
                    country,
                    contour,
                    source,
                    issued_by,
                    account_name,
                    account_email,
                    now,
                    scope,
                    now,
                    access_expires_at,
                ),
            )
    except psycopg.Error as exc:
        raise _fail("Вход Dodo IS не записался", exc) from exc
    login = get_login(country)
    if login is None:  # записали и не видим: разные базы у ролей
        raise AccessError("Вход Dodo IS записан, но не читается")
    return login


def replace_tokens(
    *,
    country: str,
    tokens: Tokens,
    access_expires_at: datetime,
    scope: str | None,
    now: datetime,
    expect_linked_at: datetime,
) -> None:
    """Новая пара ключей после продления — одной транзакцией с отметкой продления.

    Любой сбой откатывает всё: прежняя пара остаётся. Вход заменён другим (`linked_at`
    не тот) — `LoginSuperseded`, ничего не записано.
    """
    vault_names(country)
    try:
        with _managing() as conn, conn.cursor() as cur:
            cur.execute(
                "update dodois.logins set refreshed_at = %s, access_expires_at = %s, "
                "scope = coalesce(%s, scope) where country = %s and linked_at = %s",
                (now, access_expires_at, scope, country, expect_linked_at),
            )
            if cur.rowcount != 1:
                raise LoginSuperseded("Вход страны заменён, пока шло продление")
            _put_tokens(cur, country, tokens, SYSTEM_ACTOR)
    except psycopg.Error as exc:
        raise _fail("Новая пара ключей Dodo IS не записалась", exc) from exc


def delete_login(country: str, by: str, now: datetime) -> bool:
    """Отключить страну: удалить вход и оба ключа одной транзакцией (#1551).

    Все непогашенные и неотозванные ссылки страны отзываются там же (как в `create_invite`,
    истёкшие тоже) — иначе по ним, в том числе по уже начатому входу, страну можно было бы тут
    же привязать заново: `save_login` и `reject_invite` берут только живую ссылку. Данные
    показателей не трогаются.
    `False` — входа у страны не было, не записано ничего. Продление и проверка после удаления
    строку не воскрешают: `replace_tokens` и `record_state` только обновляют существующую.
    """
    access_name, refresh_name = vault_names(country)
    try:
        with _managing() as conn, conn.cursor() as cur:
            cur.execute("delete from dodois.logins where country = %s", (country,))
            if cur.rowcount != 1:
                return False
            cur.execute(
                "delete from vault.secrets where name in (%s, %s)", (access_name, refresh_name)
            )
            cur.execute(
                "update dodois.invites set revoked_at = %s where country = %s "
                "and used_at is null and revoked_at is null",
                (now, country),
            )
    except psycopg.Error as exc:
        raise _fail("Вход Dodo IS не отключился", exc) from exc
    logger.info("Dodo IS %s: вход отключён (%s)", country, by)
    return True


def record_state(
    country: str,
    state: str,
    reason: str | None,
    *,
    now: datetime,
    units_total: int | None = None,
    units_open: int | None = None,
    expect_linked_at: datetime | None = None,
) -> None:
    """Состояние входа после проверки или отказа; счёт пиццерий не затирается, если не передан."""
    vault_names(country)
    if state not in STATES or (reason is not None and reason not in REASONS):
        raise ValueError("Состояние или причина входа не из списка")
    try:
        with _managing() as conn, conn.cursor() as cur:
            cur.execute(
                "update dodois.logins set state = %s, reason = %s, checked_at = %s, "
                "units_total = coalesce(%s, units_total), units_open = coalesce(%s, units_open) "
                "where country = %s and (%s::timestamptz is null or linked_at = %s)",
                (
                    state,
                    reason,
                    now,
                    units_total,
                    units_open,
                    country,
                    expect_linked_at,
                    expect_linked_at,
                ),
            )
    except psycopg.Error as exc:
        raise _fail("Состояние входа Dodo IS не записалось", exc) from exc


def set_account(
    country: str,
    name: str | None,
    email: str | None,
    *,
    expect_linked_at: datetime | None = None,
) -> None:
    """Дописать имя и почту учётки Dodo IS входу, у которого их нет (перенесённый вход).

    Трогает только эти два поля; значения длиннее колонки (200) отбрасываются, как у `userinfo`.
    """
    vault_names(country)
    name = name if name and len(name) <= ACCOUNT_MAX else None
    email = email if email and len(email) <= ACCOUNT_MAX else None
    if name is None and email is None:
        return
    try:
        with _managing() as conn, conn.cursor() as cur:
            cur.execute(
                "update dodois.logins set account_name = %s, account_email = %s "
                "where country = %s and account_name is null and account_email is null "
                "and (%s::timestamptz is null or linked_at = %s)",
                (name, email, country, expect_linked_at, expect_linked_at),
            )
    except psycopg.Error as exc:
        raise _fail("Учётка входа Dodo IS не записалась", exc) from exc


# --- приглашения ----------------------------------------------------------------------


def _invite_lock(cur: Any, country: str) -> None:
    cur.execute(
        "select pg_advisory_xact_lock(hashtextextended('dodois-invite:' || %s, 0))", (country,)
    )


def _insert_invite(
    cur: Any,
    *,
    country: str,
    token_hash: str,
    issued_by: str,
    issued_by_id: str,
    issued_by_role: str,
    issued_by_tenant: str,
    now: datetime,
    expires_at: datetime,
    contour: str,
) -> tuple[int, bool]:
    cur.execute(
        "update dodois.invites set revoked_at = %s where country = %s "
        "and used_at is null and revoked_at is null",
        (now, country),
    )
    revoked = cur.rowcount > 0
    cur.execute(
        "insert into dodois.invites (country, token_hash, issued_by, issued_by_id, "
        "issued_by_role, issued_by_tenant, issued_at, expires_at, contour) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
        (
            country,
            token_hash,
            issued_by,
            issued_by_id,
            issued_by_role,
            issued_by_tenant,
            now,
            expires_at,
            contour,
        ),
    )
    row = cur.fetchone()
    return int(row[0]), revoked


def create_invite(
    *,
    country: str,
    token_hash: str,
    issued_by: str,
    issued_by_id: str,
    issued_by_role: str,
    issued_by_tenant: str,
    now: datetime,
    expires_at: datetime,
    contour: str = INTL,
) -> int:
    """Записать ссылку (хэш токена); номер приглашения.

    Прежние живые ссылки этой страны в той же транзакции отзываются: на экране видна только
    последняя, и невидимая живая ссылка была бы неотзываемой (D651).
    """
    vault_names(country)
    if contour not in CONTOURS:
        raise ValueError("Неизвестный контур Dodo IS")
    try:
        with _managing() as conn, conn.cursor() as cur:
            _invite_lock(cur, country)
            ident, _ = _insert_invite(
                cur,
                country=country,
                token_hash=token_hash,
                issued_by=issued_by,
                issued_by_id=issued_by_id,
                issued_by_role=issued_by_role,
                issued_by_tenant=issued_by_tenant,
                now=now,
                expires_at=expires_at,
                contour=contour,
            )
    except psycopg.Error as exc:
        raise _fail("Ссылка не записалась", exc) from exc
    return ident


def find_invite(token_hash: str) -> Invite | None:
    """Приглашение по хэшу токена; сверка хэшей — за постоянное время."""
    rows = _read(
        f"select {_INVITE_COLUMNS} from dodois.invites where token_hash = %s",  # noqa: S608
        (token_hash,),
        "Ссылка не прочиталась",
    )
    for row in rows:
        invite = _invite(row)
        if hashes_equal(invite.token_hash, token_hash):
            return invite
    return None


def get_invite(invite_id: int) -> Invite | None:
    rows = _read(
        f"select {_INVITE_COLUMNS} from dodois.invites where id = %s",  # noqa: S608
        (invite_id,),
        "Ссылка не прочиталась",
    )
    return _invite(rows[0]) if rows else None


def list_invites(limit: int = 30) -> tuple[Invite, ...]:
    """Последние приглашения, свежие первыми, — для статуса в админке (без токенов)."""
    rows = _read(
        f"select {_INVITE_COLUMNS} from dodois.invites "  # noqa: S608
        "order by issued_at desc, id desc limit %s",
        (limit,),
        "Ссылки не прочитались",
    )
    return tuple(_invite(r) for r in rows)


def revoke_invite(invite_id: int, now: datetime) -> bool:
    """Отозвать живую ссылку; `False` — отзывать было нечего (погашена, отозвана)."""
    try:
        with _managing() as conn, conn.cursor() as cur:
            cur.execute(
                "update dodois.invites set revoked_at = %s where id = %s "
                "and used_at is null and revoked_at is null",
                (now, invite_id),
            )
            return bool(cur.rowcount == 1)
    except psycopg.Error as exc:
        raise _fail("Ссылка не отозвалась", exc) from exc


INVITE_REUSE_WINDOW = timedelta(seconds=30)


@dataclass(frozen=True)
class IssuedInvite:
    id: int
    token: str = field(repr=False)
    expires_at: datetime
    reused: bool
    revoked_previous: bool


def _invite_token(
    country: str, issuer: str, role: str, tenant: str, contour: str, issued_at: datetime
) -> str:
    context = json.dumps(
        (
            country,
            issuer,
            role,
            tenant,
            contour,
            issued_at.astimezone(UTC).isoformat(timespec="microseconds"),
        ),
        separators=(",", ":"),
    )
    return secret_crypto.keyed_token("dodois-invite", context)


def issue_invite_link(
    *,
    country: str,
    issued_by: str,
    issued_by_id: str,
    issued_by_role: str,
    issued_by_tenant: str,
    now: datetime,
    expires_at: datetime,
    contour: str = INTL,
) -> IssuedInvite:
    """Serialize issuance per country and return the same live link for a 30-second retry."""
    from src.domain.dodois import hash_token

    vault_names(country)
    if contour not in CONTOURS:
        raise ValueError("Неизвестный контур Dodo IS")
    try:
        with _managing() as conn, conn.cursor() as cur:
            _invite_lock(cur, country)
            cur.execute(
                f"select {_INVITE_COLUMNS} from dodois.invites "  # noqa: S608 — static columns
                "where country=%s and used_at is null and revoked_at is null "
                "and expires_at>%s order by issued_at desc limit 1",
                (country, now),
            )
            row = cur.fetchone()
            if row:
                prior = _invite(row)
                same = (
                    prior.issued_by_id == issued_by_id
                    and prior.contour == contour
                    and prior.issued_by_role == issued_by_role
                    and prior.issued_by_tenant == issued_by_tenant
                )
                if same and timedelta(0) <= now - prior.issued_at <= INVITE_REUSE_WINDOW:
                    token = _invite_token(
                        country,
                        issued_by_id,
                        issued_by_role,
                        issued_by_tenant,
                        contour,
                        prior.issued_at,
                    )
                    if hashes_equal(hash_token(token), prior.token_hash):
                        return IssuedInvite(prior.id, token, prior.expires_at, True, False)
            token = _invite_token(
                country, issued_by_id, issued_by_role, issued_by_tenant, contour, now
            )
            ident, revoked = _insert_invite(
                cur,
                country=country,
                token_hash=hash_token(token),
                issued_by=issued_by,
                issued_by_id=issued_by_id,
                issued_by_role=issued_by_role,
                issued_by_tenant=issued_by_tenant,
                now=now,
                expires_at=expires_at,
                contour=contour,
            )
            return IssuedInvite(ident, token, expires_at, False, revoked)
    except psycopg.Error as exc:
        raise _fail("Ссылка не записалась", exc) from exc
