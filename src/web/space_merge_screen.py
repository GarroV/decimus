"""One superadmin workflow; no automatic action on opening a page."""

import hashlib
import hmac
from datetime import timedelta
from typing import Any

from flask import Flask, abort, current_app, redirect, render_template, request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from src.db import space_merge
from src.db.errors import DbError
from src.domain.space_merge import Preview, policy_from

from . import access_policy, administration, auth, guard, reauth
from .origin import refuse_foreign_origin


def reason_key(code: str) -> str:
    return {
        "source_methodology": "merge.reason.methodology",
        "source_custom_checklist": "merge.reason.methodology",
        "open_inspections": "merge.reason.open",
        "missing_key": "merge.reason.key",
        "units": "merge.reason.directory",
        "unit_aliases": "merge.reason.directory",
        "phrase_aliases": "merge.reason.phrases",
        "trips": "merge.reason.trips",
        "batch_letters": "merge.reason.letters",
        "action_plans": "merge.reason.plans",
        "prescriptions": "merge.reason.plans",
    }.get(code, "merge.reason.related")


def _csrf() -> str:
    signer = current_app.extensions["space_merge_signer"]
    return str(signer.dumps(hashlib.sha256(auth.current_session_token().encode()).hexdigest()))


def context(scope: Any, picked: Any, spaces: tuple[Any, ...]) -> dict[str, Any]:
    enabled = scope is not None and scope.kind == access_policy.SUPER and picked is not None
    return {
        "merge_form": bool(enabled and request.args.get("merge") == "1"),
        "merge_sources": tuple(
            s for s in spaces if picked and s.code not in {"HQ", "TEST", picked.code}
        ),
        "merge_csrf": _csrf() if enabled else "",
    }


def _boss() -> Any:
    account = auth.current_account()
    scope = access_policy.scope_of(getattr(account, "role", None), getattr(account, "tenant", None))
    if scope is None or scope.kind != access_policy.SUPER:
        abort(403)
    refuse_foreign_origin()
    supplied = request.form.get("csrf", "")
    try:
        binding = current_app.extensions["space_merge_signer"].loads(supplied, max_age=600)
    except BadSignature:
        abort(403)
    expected = hashlib.sha256(auth.current_session_token().encode()).hexdigest()
    if not isinstance(binding, str) or not hmac.compare_digest(binding, expected):
        abort(403)
    return account


def install(app: Flask, secret_key: str) -> None:
    app.extensions["space_merge_signer"] = URLSafeTimedSerializer(
        secret_key, salt="space-merge-csrf", signer_kwargs={"digest_method": hashlib.sha256}
    )

    def show(plan: Preview | None = None, *, failed: bool = False, status: int = 200) -> Any:
        return render_template(
            "users/merge.html",
            **administration.nav("spaces"),
            plan=plan,
            merge_reason=reason_key,
            merge_failed=failed,
            merge_csrf=_csrf(),
        ), status

    @app.post("/users/spaces/merge/preview")
    @guard.action("space.manage")
    def space_merge_preview() -> Any:
        _boss()
        try:
            values = request.form.to_dict()
            for key in ("inspections", "spend"):
                if request.form.get(key + "_unlimited") == "yes":
                    values[key] = "none"
            policy = policy_from(values)
            plan = space_merge.preview(
                auth.current_session_token(),
                request.form.get("target", ""),
                request.form.get("source", ""),
                policy,
            )
        except (ValueError, DbError, OSError):
            return show(failed=True, status=409)
        return show(plan)

    @app.post("/users/spaces/merge/confirm")
    @guard.action("space.manage")
    def space_merge_confirm() -> Any:
        account = _boss()
        target, source = request.form.get("target", ""), request.form.get("source", "")
        if (
            request.form.get("direction") != source + " → " + target
            or request.form.get("accept") != "yes"
        ):
            abort(400)
        back = administration.url("spaces", space_code=target, merge="1")
        if not account.has_second_factor or not account.passed_second_step:
            return show(failed=True, status=403)
        if not reauth.is_fresh(account, max_age=timedelta(minutes=5)):
            return reauth.require_fresh(back, max_age=timedelta(minutes=5))
        try:
            result = space_merge.confirm(
                auth.current_session_token(), request.form.get("ticket", ""), target, source
            )
        except (DbError, OSError, ValueError):
            return show(failed=True, status=409)
        return redirect(administration.url("spaces", space_code=result, merged="1"), code=303)
