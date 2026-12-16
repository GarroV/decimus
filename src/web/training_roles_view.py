"""Разрез экрана «Обучение» по должностям: ячейки матрицы, воронка пиццерии, материалы.

Ничего не считает сам: должность курса и нормы — `src/domain/training_roles.py`, проценты —
`src/domain/training_metrics.py`. Здесь только раскладка счётчиков по строкам экрана.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from src.db.training_read import UnitCourse
from src.domain import training_metrics as tm
from src.domain import training_roles as tr
from src.domain.training_metrics import Counters

from .texts import t

RoleCounters = Mapping[str, Counters]


def by_unit(courses: Iterable[UnitCourse]) -> dict[str, dict[str, Counters]]:
    """Подразделение → должность → счётчики; нераспознанные курсы в должности не идут."""
    out: dict[str, dict[str, Counters]] = {}
    roles: dict[str, str | None] = {}
    for c in courses:
        if c.title not in roles:
            roles[c.title] = tr.role_of(c.title)
        role = roles[c.title]
        if role is None:
            continue
        own = out.setdefault(c.department_id, {})
        own[role] = own.get(role, Counters()) + c.counters
    return out


def add(parts: Iterable[RoleCounters]) -> dict[str, Counters]:
    out: dict[str, Counters] = {}
    for part in parts:
        for role, c in part.items():
            out[role] = out.get(role, Counters()) + c
    return out


def pct_text(value: float | None) -> str:
    return "—" if value is None else f"{value:.0f}%"


def cell(c: Counters | None) -> dict[str, Any]:
    """Ячейка: обученность, полоса нормы, «завершили / назначено». Нет назначений — прочерк."""
    if c is None or c.assigned == 0:
        return {"pct": "—", "band": "none", "sub": ""}
    pct = tm.trained_pct(c)
    return {"pct": pct_text(pct), "band": tr.band(pct), "sub": f"{c.completed} / {c.assigned}"}


def columns(groups: Iterable[RoleCounters], lang: str) -> tuple[dict[str, str], ...]:
    """Должности, у которых в срезе есть назначения, в порядке отчёта."""
    present = {role for g in groups for role, c in g.items() if c.assigned}
    return tuple(
        {
            "key": r.key,
            "title": t(f"training.role.{r.key}", lang),
            "url": tr.article_url(r.article),
        }
        for r in tr.ROLES
        if r.key in present
    )


def line(
    title: str,
    href: str,
    total: Counters,
    roles: RoleCounters,
    cols: Iterable[dict[str, str]],
    note: str = "",
) -> dict[str, Any]:
    """Строка матрицы: все курсы, должности, не начали."""
    return {
        "title": title,
        "href": href,
        "note": note,
        "sort": tm.trained_pct(total),
        "all": cell(total),
        "cells": tuple(cell(roles.get(c["key"])) for c in cols),
        "not_started": total.not_started,
    }


def worst_first(rows: Iterable[dict[str, Any]]) -> tuple[dict[str, Any], ...]:
    return tuple(
        sorted(rows, key=lambda r: (r["sort"] is None, r["sort"] or 0.0, r["title"].casefold()))
    )


def funnel(roles: RoleCounters, lang: str) -> tuple[dict[str, Any], ...]:
    """Воронка пиццерии: по каждой должности назначено → начали → завершили и статья."""
    out = []
    for r in tr.ROLES:
        c = roles.get(r.key)
        if c is None or c.assigned == 0:
            continue
        begun = tr.started(c)
        out.append(
            {
                "title": t(f"training.role.{r.key}", lang),
                "assigned": c.assigned,
                "started": begun,
                "completed": c.completed,
                "started_w": round(begun / c.assigned * 100, 1),
                "done_w": round(c.completed / c.assigned * 100, 1),
                "cell": cell(c),
                "not_started": c.not_started,
                "url": tr.article_url(r.article),
                "article": t(f"training.kb.{r.key}", lang),
            }
        )
    return tuple(out)


def articles(lang: str) -> tuple[dict[str, str], ...]:
    return tuple(
        {
            "kicker": t(f"training.kb.kicker.{key}", lang),
            "title": t(f"training.kb.title.{key}", lang),
            "url": tr.article_url(article),
            "first": "1" if i == 0 else "",
        }
        for i, (key, article) in enumerate(tr.ARTICLES)
    )


def tiles(
    c: Counters, lang: str, *, below: tuple[int, int] | None, place: tuple[int, int] | None
) -> tuple[dict[str, str], ...]:
    """Пять плиток: обученность, активность, не начали, застряли, ниже нормы (или место)."""
    trained = tm.trained_pct(c)
    active = tr.activity_pct(c)
    begun = tr.started(c)
    last: dict[str, str]
    if place is not None:
        last = {
            "label": t("training.tile.place", lang),
            "value": f"{place[0]} / {place[1]}",
            "sub": t("training.tile.place_sub", lang),
            "hint": t("training.tile.place_hint", lang),
            "band": "",
        }
    else:
        n, total = below or (0, 0)
        last = {
            "label": t("training.tile.below", lang),
            "value": f"{n} / {total}",
            "sub": t("training.tile.below_sub", lang),
            "hint": t("training.tile.below_hint", lang),
            "band": "bad" if n else "good",
        }
    return (
        {
            "label": t("training.tile.trained", lang),
            "value": pct_text(trained),
            "sub": t("training.tile.trained_sub", lang, done=c.completed, total=c.assigned),
            "hint": t("training.tile.trained_hint", lang),
            "band": tr.band(trained),
        },
        {
            "label": t("training.tile.active", lang),
            "value": pct_text(active),
            "sub": t("training.tile.active_sub", lang, n=begun),
            "hint": t("training.tile.active_hint", lang),
            "band": tr.band(active),
        },
        {
            "label": t("training.tile.not_started", lang),
            "value": str(c.not_started),
            "sub": t("training.tile.not_started_sub", lang),
            "hint": t("training.tile.not_started_hint", lang),
            "band": "",
        },
        {
            "label": t("training.tile.stuck", lang),
            "value": str(max(0, begun - c.completed)),
            "sub": t("training.tile.stuck_sub", lang),
            "hint": t("training.tile.stuck_hint", lang),
            "band": "",
        },
        last,
    )
