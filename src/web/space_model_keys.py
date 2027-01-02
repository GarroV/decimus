"""Ключ OpenAI пространства: собственный счёт партнёра и явный допуск к ключу УК."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from flask import Flask, abort, g, redirect, request, url_for

from src.db import model_connections, model_key, service_keys, spaces, web_throttle
from src.db.errors import DbError
from src.domain import service_keys as registry
from src.domain.tenants import HQ_TENANT, canonical_tenant
from src.recognize.client import verify_key
from src.recognize.errors import ModelKeyRejected, ModelUnavailable
from src.recognize.providers import PROVIDERS, verify

from . import access_policy, administration, auth, guard, reauth, users_page
from .journal import TARGET_OVERRIDE
from .origin import refuse_foreign_origin
from .users_view import TAB_SPACES


@dataclass(frozen=True)
class View:
    tenant: str
    own: service_keys.KeyStatus | None
    access: model_key.Access
    known: bool
    may_fund: bool
    notice: str = ""
    env_masked: str | None = None
    connections: tuple[Any, ...] = ()

    @property
    def providers(self) -> tuple[Any, ...]:
        return tuple(PROVIDERS.values())

    @property
    def provider_notes(self) -> dict[str, str]:
        return {code: provider.note_key for code, provider in PROVIDERS.items()}

    @property
    def keys_url(self) -> str:
        return PROVIDERS[self.own.provider if self.own else "openai"].keys_url

    @property
    def probe(self) -> str:
        if self.own and self.access.checked_key_version == self.own.set_at:
            return self.access.probe_state or "none"
        return "none"


def _scope() -> access_policy.Scope | None:
    account = auth.current_account()
    return access_policy.scope_of(getattr(account, "role", None), getattr(account, "tenant", None))


def _may_manage(tenant: str) -> bool:
    scope = _scope()
    return scope is not None and (
        scope.kind == access_policy.SUPER
        or (scope.kind == access_policy.PARTNER_ADMIN and scope.tenant == tenant)
    )


def context(tenant: str | None) -> dict[str, Any]:
    if tenant is None or not _may_manage(tenant):
        return {"space_model_key": None}
    own = None
    policy = model_key.Access()
    known = True
    connections: tuple[model_connections.Connection, ...] = ()
    try:
        own = service_keys.status(model_key.secret_name(tenant))
        policy = model_key.access(tenant)
        connections = model_connections.rows(tenant) or ()
    except DbError:
        known = False
    scope = _scope()
    return {
        "space_model_key": View(
            tenant,
            own,
            policy,
            known,
            bool(scope and scope.kind == access_policy.SUPER and tenant != HQ_TENANT),
            getattr(g, "model_key_notice", ""),
            ("••••" + os.environ["OPENAI_API_KEY"][-4:])
            if tenant == HQ_TENANT and os.environ.get("OPENAI_API_KEY") and not own
            else None,
            connections,
        )
    }


@dataclass(frozen=True)
class Summary:
    tenant: str
    own: bool
    key_state: str
    policy: model_key.Access
    cost: float | None
    cap: object


def summary(spaces_rows: tuple[Any, ...] = ()) -> tuple[Summary, ...]:
    scope = _scope()
    if scope is None or scope.kind != access_policy.SUPER:
        return ()
    from src.db import model_usage

    from . import space_limits_view, usage_view

    try:
        statuses = service_keys.statuses()
        start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        rows = []
        for space in spaces_rows:
            if space.code == HQ_TENANT:
                continue
            own = statuses.get(model_key.secret_name(space.code))
            policy = model_key.access(space.code)
            probe = policy.probe_state if own and policy.checked_key_version == own.set_at else None
            connections = model_connections.rows(space.code)
            if connections is not None:
                active = [row for row in connections if row.enabled]
                state = active[0].state if active else "network"
                probe = {
                    "models_ok": "ok",
                    "generation_ok": "ok",
                    "auth": "rejected",
                    "unchecked": "none",
                }.get(state, "unavailable")
            usage = usage_view.totals(
                model_usage.read(auth.current_session_token(), start=start, tenant=space.code)
            )
            limits = space_limits_view.build(space.code)
            rows.append(
                Summary(
                    space.code,
                    bool(connections) if connections is not None else bool(own),
                    probe or "none",
                    policy,
                    usage.cost,
                    limits.limits.monthly_spend_usd if limits is not None else None,
                )
            )
        return tuple(rows)
    except DbError:
        return ()


def _answer(tenant: str, key: str, status: int = 200) -> Any:
    g.model_key_notice = key
    return users_page.render(users_page.Show(tab=TAB_SPACES, space=tenant), code=status)


def install(app: Flask) -> None:
    @app.post("/users/spaces/model-key/<action>")
    @guard.action("space.model_key.manage", object_in_route=True, hidden=True)
    def space_model_key(action: str) -> Any:
        if action not in {
            "save",
            "delete",
            "check",
            "funding",
            "connection-save",
            "connection-check",
            "connection-delete",
        }:
            abort(404)
        scope = _scope()
        if scope is None or scope.kind not in {access_policy.SUPER, access_policy.PARTNER_ADMIN}:
            abort(404)
        tenant = canonical_tenant(request.form.get("code") or scope.tenant)
        if not _may_manage(tenant):
            abort(403)
        refused = guard.permit("space.model_key.manage", tenant)
        if refused is not None:
            return refused
        if not spaces.space_exists(tenant):
            abort(404)
        if action == "funding" and (scope.kind != access_policy.SUPER or tenant == HQ_TENANT):
            abort(403)
        refuse_foreign_origin()
        account = auth.current_account()
        assert account is not None  # noqa: S101 — authenticated route
        setattr(g, TARGET_OVERRIDE, f"space={tenant};model-key={action}")
        if not account.has_second_factor:
            return _answer(tenant, "space_key.factor", 403)
        back = administration.url(TAB_SPACES, space_code=tenant)
        if not account.passed_second_step:
            return redirect(url_for("security_page", next=back))
        recheck = reauth.require_fresh(back, max_age=timedelta(minutes=registry.STEP_UP_MINUTES))
        if recheck is not None:
            return recheck
        admitted = web_throttle.admit_service_key_action(tenant=scope.tenant, login=account.login)
        if not admitted.admitted:
            return _answer(tenant, "space_key.rate", 429)
        try:
            if action.startswith("connection-"):
                identity = request.form.get("connection_id") or None
                if action == "connection-save":
                    provider = request.form.get("provider", "")
                    value = (request.form.get("secret_api_key") or "").strip()
                    if value and not registry.is_acceptable(value):
                        return _answer(tenant, "space_key.invalid", 400)
                    model_connections.save(
                        tenant,
                        identity=identity,
                        provider=provider,
                        label=(request.form.get("label") or "").strip(),
                        priority=int(request.form.get("priority", "100")),
                        enabled=request.form.get("enabled") == "1",
                        value=value,
                        by=account.login,
                    )
                    notice = "space_key.saved"
                elif not identity:
                    return _answer(tenant, "space_key.invalid", 400)
                elif action == "connection-delete":
                    model_connections.remove(tenant, identity)
                    notice = "space_key.removed"
                else:
                    value, row = model_connections.credential(tenant, identity, allow_disabled=True)
                    try:
                        verify(row.provider, value)
                    except (ModelKeyRejected, ModelUnavailable) as exc:
                        from src.recognize.failover import failure

                        state, seconds = failure(exc)
                        model_connections.note(tenant, row, state, seconds)
                        raise
                    model_connections.note(tenant, row, "models_ok")
                    notice = "connections.models_ok"
            elif action != "funding" and model_connections.rows(tenant) is not None:
                return _answer(tenant, "space_key.invalid", 409)
            elif action == "save":
                value = (request.form.get("secret_api_key") or "").strip()
                if not registry.is_acceptable(value):
                    return _answer(tenant, "space_key.invalid", 400)
                provider = request.form.get("provider", "")
                if provider not in PROVIDERS or (tenant == HQ_TENANT and provider != "openai"):
                    return _answer(tenant, "space_key.invalid", 400)
                if provider == "openai":
                    verify_key(value)
                else:
                    verify(provider, value)
                model_key.save(tenant, value, by=account.login, provider=provider)
                notice = "space_key.saved"
            elif action == "check":
                from src.health.space_model_keys import check_one

                state = check_one(tenant)
                return _answer(tenant, f"space_key.probe.{state}", 200 if state == "ok" else 400)
            elif action == "delete":
                model_key.remove(tenant, by=account.login)
                notice = "space_key.removed"
            else:
                raw_until = (request.form.get("until") or "").strip()
                try:
                    until = date.fromisoformat(raw_until) if raw_until else None
                except ValueError:
                    return _answer(tenant, "space_key.until_invalid", 400)
                change = model_key.allow_hq(
                    tenant, request.form.get("allowed") == "1", by=account.login, until=until
                )
                if change is not None:
                    setattr(
                        g,
                        TARGET_OVERRIDE,
                        f"space={tenant};model-key=funding;"
                        f"before={change.before},{change.before_until};"
                        f"after={change.after},{change.after_until}",
                    )
                notice = "space_key.funding_saved"
        except (ValueError, TypeError):
            return _answer(tenant, "space_key.invalid", 400)
        except ModelKeyRejected:
            return _answer(tenant, "space_key.rejected", 400)
        except ModelUnavailable:
            return _answer(tenant, "space_key.probe.unavailable", 503)
        except DbError:
            return _answer(tenant, "space_key.unavailable", 503)
        web_throttle.note_service_key_ok(tenant=scope.tenant, login=account.login)
        return _answer(tenant, notice)
