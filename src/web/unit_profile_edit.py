"""Edit existing pizzeria fields from the country card: contacts, name and synonyms (#2065).

HQ, scoped to the country reach. Contact edits never change identity; renaming and
synonyms are separate forms and keep the old name as a synonym (`directory.rename_unit`).
"""

from __future__ import annotations

from collections.abc import Mapping

from flask import Flask, abort, redirect, request
from werkzeug.wrappers import Response

from src.db import directory, unit_profiles
from src.db.errors import DbError, MailingCcError, UnitExistsError
from src.db.mailing_cc import clean_email
from src.domain.tenants import HQ_TENANT
from src.ratings.svod import normalize

from . import administration, auth, country_units, guard, unit_add
from .config import Settings
from .origin import refuse_foreign_origin
from .users_view import TAB_COUNTRIES

#: Предел названия и синонима: как у поля имени при заведении точки.
NAME_MAX = 120


def _valid(text: str) -> bool:
    return 0 < len(text) <= NAME_MAX and not any(ord(c) < 32 for c in text)


def contacts(form: Mapping[str, str]) -> tuple[str, str, str]:
    values = form
    out = []
    for key, limit in (("address", 200), ("partner", 120)):
        value = str(values.get(key) or "").strip()
        if len(value) > limit or any(ord(c) < 32 for c in value):
            raise ValueError("Invalid contact field")
        out.append(value)
    raw = str(values.get("partner_email") or "").strip()
    return out[0], out[1], clean_email(raw) if raw else ""


def install(app: Flask, conf: Settings) -> None:
    @app.post("/country/<code>/unit-profile", endpoint="unit_profile_save")
    @guard.action("space.manage")
    def save(code: str) -> Response:
        country = unit_add._gate(code)
        refuse_foreign_origin()
        key = request.form.get("unit_key", "")
        try:
            rows = country_units.settings_rows(reach=auth.current_reach(), code=country)
        except DbError:
            return redirect(administration.url(TAB_COUNTRIES, country=country, saved="failed"))
        row = rows.find(key)
        if row is None:
            abort(404)
        try:
            address, partner, email = contacts(request.form)
            unit_profiles.update_contacts(
                country,
                row.profile_key or normalize(row.name),
                name=row.name,
                dodo_id=row.code or None,
                address=address,
                partner=partner,
                partner_email=email,
            )
        except (ValueError, MailingCcError):
            return redirect(
                administration.url(TAB_COUNTRIES, country=country, saved="contacts_invalid")
            )
        except DbError:
            return redirect(administration.url(TAB_COUNTRIES, country=country, saved="failed"))
        return redirect(administration.url(TAB_COUNTRIES, country=country, saved="ok"))

    def _unit_row(code: str) -> tuple[str, country_units.UnitRow] | Response:
        """Страна и строка справочника из формы; чужая или без точки справочника — 404."""
        country = unit_add._gate(code)
        refuse_foreign_origin()
        try:
            rows = country_units.settings_rows(reach=auth.current_reach(), code=country)
        except DbError:
            return redirect(administration.url(TAB_COUNTRIES, country=country, saved="failed"))
        row = rows.find(request.form.get("unit_key", ""))
        if row is None or not row.unit_id:
            abort(404)
        return country, row

    def _done(country: str, outcome: str) -> Response:
        return redirect(administration.url(TAB_COUNTRIES, country=country, saved=outcome))

    def _spelling() -> str:
        return " ".join(request.form.get("name", request.form.get("alias", "")).split())

    @app.post("/country/<code>/unit-rename", endpoint="unit_rename")
    @guard.action("space.manage")
    def rename(code: str) -> Response:
        found = _unit_row(code)
        if isinstance(found, Response):
            return found
        country, row = found
        name = _spelling()
        if not _valid(name):
            return _done(country, "unit_name_invalid")
        try:
            directory.rename_unit(row.unit_id, name, tenant=HQ_TENANT)
        except UnitExistsError:
            return _done(country, "unit_name_taken")
        except DbError:
            return _done(country, "failed")
        return _done(country, "ok")

    @app.post("/country/<code>/unit-alias", endpoint="unit_alias_add")
    @guard.action("space.manage")
    def add_alias(code: str) -> Response:
        found = _unit_row(code)
        if isinstance(found, Response):
            return found
        country, row = found
        alias = _spelling()
        if not _valid(alias):
            return _done(country, "unit_name_invalid")
        try:
            directory.add_unit_alias(row.unit_id, alias, tenant=HQ_TENANT)
        except UnitExistsError:
            return _done(country, "unit_name_taken")
        except DbError:
            return _done(country, "failed")
        return _done(country, "ok")
