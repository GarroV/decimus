"""Ratings country selection: a shareable subset, seeded from the saved preference."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from werkzeug.datastructures import MultiDict

from src.db.ratings_read import CountryRow
from src.ratings import report

from . import country_filter


@dataclass(frozen=True)
class Scope:
    selection: report.Selection
    choices: report.Choices
    available: tuple[CountryRow, ...]
    saved: tuple[str, ...]
    mode: str
    selected: tuple[str, ...] = ()

    @property
    def query(self) -> str | None:
        return ",".join(self.selected) if self.mode == "custom" else None


def resolve(args: Mapping[str, str], *, today: date) -> Scope:
    """Country filters narrow presentation; they never grant inspection access."""
    selection, found = report.select(args, today=today)
    saved = country_filter.saved()
    available = found.countries
    all_codes = tuple(row.code for row in available)
    mode = args.get("scope")
    if mode not in ("mine", "all"):
        mode = "mine" if saved else "all"
    if "countries" in args:
        values = args.getlist("countries") if isinstance(args, MultiDict) else [args["countries"]]
        wanted = {code.strip().upper() for value in values for code in value.split(",")}
        codes = tuple(code for code in all_codes if code in wanted)
        mode = "all" if codes == all_codes else "custom"
    elif mode == "mine" and saved:
        codes = country_filter.narrow(all_codes, saved)
    else:
        codes = all_codes
    countries = tuple(row for row in available if row.code in codes)
    scoped = report.Choices(
        tuple(sorted({row.developer for row in countries if row.developer})),
        countries,
        found.rs_periods,
    )
    group, value = selection.group, selection.value
    if group == report.GROUP_COUNTRY and value not in codes:
        group, value = report.GROUP_IMF, None
    elif group == report.GROUP_DEVELOPER and value not in scoped.developers:
        group, value = report.GROUP_IMF, None
    selection = report.Selection(group, value, selection.period)
    selected = (value,) if group == report.GROUP_COUNTRY and value else codes
    return Scope(selection, scoped, available, saved, mode, selected)
