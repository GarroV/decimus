"""Экран «Обучение»: обученность пиццерий по данным iSpring (D574, D575, D578, #906).

Каркас — общий шаблон `templates/_pick_page.html` без левого столбца:
страна и пиццерия выбираются фильтрами над плитками, списком и курсами.
Счётчики и строки страны используют один набор сопоставленных пиццерий;
несопоставленные подразделения показываются отдельно.
Вопрос экрана: «насколько обучены люди в пиццерии, стране, сети — и где хуже всего».

Состояние живёт в адресе: `/training` — сеть, `/training/<код страны>` — страна,
`?unit=<подразделение iSpring>` — пиццерия. Период: v1 показывает одно состояние — снимок
последней загрузки («данные на <дата>»); календарь «с — по» не нужен, пока в базе нет
истории (`docs/20-training.md`).

Ничего не считает сам: счётчики складываются, проценты берутся у суммы
(`src/domain/training_metrics.py`); читает `src/db/training_read.py`. Партнёр видит только
страны своего охвата: чужая страна в адресе — тот же 404, что у несуществующей.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import date
from typing import Any

from flask import Flask, abort, render_template, request, url_for

from src.db import training_read
from src.db.errors import LearningError
from src.domain import training_metrics as tm
from src.domain import training_roles as troles
from src.domain.training_metrics import Counters
from src.ratings.countries import country_names

from . import auth, guard, ui_lang
from . import training_roles_view as rv
from .config import Settings
from .geo_names import country_title as geo_title
from .sections import section
from .texts import t

log = logging.getLogger(__name__)

#: Курсов в списке: у сети их сотни, длинный хвост экрану не нужен.
COURSE_LIMIT = 50


def country_title(code: str, lang: str) -> str:
    """Название страны: справочник сети, затем справочник рейтингов, затем код."""
    title = geo_title(code, lang)
    if title and title != code:
        return title
    ru, en = country_names(code)
    return ru if lang == "ru" else en


def percent_text(value: float | None) -> str:
    """Процент одной цифрой после запятой; нет данных — прочерк, а не ноль."""
    return "—" if value is None else f"{value:.1f}%"


def duration_text(seconds: float | None, lang: str) -> str:
    """Время словами человека: «12 мин», «1 ч 05 мин»; нет данных — прочерк."""
    if seconds is None:
        return "—"
    minutes = max(1, round(seconds / 60))
    hours, rest = divmod(minutes, 60)
    if not hours:
        return t("training.dur.min", lang, n=minutes)
    return t("training.dur.hour", lang, h=hours, m=f"{rest:02d}")


def _total(counters: Iterable[Counters]) -> Counters:
    return sum(counters, Counters())


def _role_title(title: str, lang: str) -> str:
    role = troles.role_of(title)
    return t(f"training.role.{role}", lang) if role else ""


def _course_rows(
    courses: Iterable[training_read.CourseTotals], lang: str
) -> tuple[tuple[dict[str, Any], ...], int]:
    """Курсы по числу назначений, не больше `COURSE_LIMIT`, и сколько их всего."""
    ordered = sorted(courses, key=lambda k: (-k.counters.assigned, k.title))
    rows = tuple(
        {
            "title": k.title,
            "role": _role_title(k.title, lang),
            "assigned": k.counters.assigned,
            "pct": tm.trained_pct(k.counters),
            "pct_text": percent_text(tm.trained_pct(k.counters)),
            "overdue": k.counters.overdue,
            "time_text": duration_text(tm.avg_time(k.counters), lang),
        }
        for k in ordered[:COURSE_LIMIT]
    )
    return rows, len(ordered)


def _empty(*, failed: bool) -> str:
    """Загрузки ещё не было (или база не ответила): честное пустое состояние.

    Ключи iSpring задаются только в администрировании (D689), без ссылки на рабочем экране.
    """
    return render_template(
        "training/index.html",
        pick_norail=True,
        view=None,
        failed=failed,
        may_configure=guard.may("keys.manage"),
    )


def render(*, code: str | None, lang: str) -> str:
    """Экран «Обучение»; `code` — страна из адреса, `None` — вся сеть."""
    reach = auth.current_reach()
    scope = reach.countries
    code = code.strip().upper()[:2] if code else None
    if code and scope is not None and code not in scope:
        abort(404)
    try:
        on_date = training_read.snapshot_date()
        if on_date is None:
            return _empty(failed=False)
        units = training_read.unit_totals(on_date, scope)
    except LearningError:
        log.exception("Обучение: снимок не прочитался")
        return _empty(failed=True)
    if code and not any(u.country_code == code for u in units):
        abort(404)
    return _screen(code, lang, scope, on_date, units)


def _screen(
    code: str | None,
    lang: str,
    scope: tuple[str, ...] | None,
    on_date: date,
    units: tuple[training_read.UnitTotals, ...],
) -> str:
    unit_key = request.args.get("unit", "").strip()[:64]
    picked = next(
        (u for u in units if u.department_id == unit_key and (not code or u.country_code == code)),
        None,
    )
    code = code or (picked.country_code if picked else None)
    matched = tuple(u for u in units if u.matched)
    unmatched = tuple(u for u in units if not u.matched)

    def link(country: str | None, unit: str = "") -> str:
        params: dict[str, Any] = {
            k: v for k, v in (("unit", unit), ("lang", request.args.get("lang", ""))) if v
        }
        if country:
            return url_for("training", code=country, **params)
        return url_for("training_index", **params)

    by_country: dict[str, list[training_read.UnitTotals]] = {}
    for u in units:
        by_country.setdefault(u.country_code, []).append(u)
    country_options = (
        {
            "title": f"{t('training.network', lang)} · "
            f"{percent_text(tm.trained_pct(_total(u.counters for u in matched)))}",
            "href": link(None),
            "on": code is None and picked is None,
        },
        *(
            {
                "title": f"{country_title(c, lang)} · "
                f"{percent_text(tm.trained_pct(_total(u.counters for u in us if u.matched)))}",
                "href": link(c),
                "on": c == code,
            }
            for c, us in sorted(
                by_country.items(), key=lambda kv: country_title(kv[0], lang).casefold()
            )
        ),
    )
    unit_options = (
        (
            {
                "title": t("training.filter.all_units", lang),
                "href": link(code),
                "on": picked is None,
            },
            *(
                {
                    "title": f"{u.title} · {percent_text(tm.trained_pct(u.counters))}",
                    "href": link(code, u.department_id),
                    "on": picked is not None and u.department_id == picked.department_id,
                }
                for u in sorted(by_country.get(code, ()), key=lambda x: x.title.casefold())
                if u.matched
            ),
        )
        if code
        else ()
    )

    roles_of = rv.by_unit(training_read.unit_courses(on_date, scope))
    funnel: tuple[dict[str, Any], ...] = ()
    place: tuple[int, int] | None = None
    below: tuple[int, int] | None = None
    if picked is not None:
        counters = picked.counters
        courses = training_read.course_totals(on_date, scope, department=picked.department_id)
        groups: list[dict[str, Counters]] = [roles_of.get(picked.department_id, {})]
        funnel = rv.funnel(groups[0], lang)
        peers = sorted(
            (u for u in matched if u.country_code == picked.country_code),
            key=lambda u: -(tm.trained_pct(u.counters) or -1.0),
        )
        rank = next(
            (i for i, u in enumerate(peers, 1) if u.department_id == picked.department_id), 0
        )
        place = (rank, len(peers)) if rank else None
        below = None if rank else (0, 0)
        cols = rv.columns(groups, lang)
        rows: tuple[dict[str, Any], ...] = ()
        total_row = None
        rows_title = ""
        lost: tuple[training_read.UnitTotals, ...] = ()
    else:
        if code:
            in_country = [u for u in matched if u.country_code == code]
            counters = _total(u.counters for u in in_country)
            courses = training_read.course_totals(on_date, scope, country=code)
            parts = [
                (
                    u.title,
                    link(code, u.department_id),
                    u.counters,
                    roles_of.get(u.department_id, {}),
                    "",
                )
                for u in in_country
            ]
            rows_title = t("training.block.units", lang)
            total_title = country_title(code, lang)
            lost = tuple(u for u in unmatched if u.country_code == code)
        else:
            counters = _total(u.counters for u in matched)
            courses = training_read.course_totals(on_date, scope)
            parts = [
                (
                    country_title(c, lang),
                    link(c),
                    _total(u.counters for u in us if u.matched),
                    rv.add(roles_of.get(u.department_id, {}) for u in us if u.matched),
                    t("training.rail.units", lang, n=sum(1 for u in us if u.matched)),
                )
                for c, us in by_country.items()
            ]
            rows_title = t("training.block.countries", lang)
            total_title = t("training.network", lang)
            lost = unmatched
        cols = rv.columns((p[3] for p in parts), lang)
        rows = rv.worst_first(rv.line(*p[:4], cols, note=p[4]) for p in parts)
        total_row = rv.line(total_title, "", counters, rv.add(p[3] for p in parts), cols)
        with_data = [r for r in rows if r["sort"] is not None]
        n_below = len([r for r in with_data if r["sort"] < troles.NORM_BAD])
        below = (n_below, len(with_data))

    course_rows, course_total = _course_rows(courses, lang)
    return render_template(
        "training/index.html",
        pick_norail=True,
        view=True,
        failed=False,
        country_options=country_options,
        unit_options=unit_options,
        on_date=on_date,
        tiles=rv.tiles(counters, lang, below=below, place=place),
        empty_counters=counters.assigned == 0,
        rows_title=rows_title,
        rows=rows,
        total_row=total_row,
        cols=cols,
        funnel=funnel,
        articles=rv.articles(lang),
        courses=course_rows,
        course_total=course_total,
        course_limit=COURSE_LIMIT,
        lost=tuple(
            {
                "title": u.title,
                "country": country_title(u.country_code, lang),
                "href": link(u.country_code, u.department_id),
                "pct": percent_text(tm.trained_pct(u.counters)),
                "assigned": u.counters.assigned,
            }
            for u in sorted(lost, key=lambda x: (x.country_code, x.title))
        ),
        section_path=section("training").path,
    )


def install(app: Flask, conf: Settings) -> None:
    """Повесить экран «Обучение»: сеть, страна. Заслон раздела — общий (`view.training`)."""
    path = section("training").path

    @app.get(path, endpoint="training_index")
    def training_index() -> str:
        return render(code=None, lang=ui_lang.request_lang(conf.ui_lang))

    @app.get(path + "/<code>", endpoint="training")
    def training(code: str) -> str:
        return render(code=code, lang=ui_lang.request_lang(conf.ui_lang))
