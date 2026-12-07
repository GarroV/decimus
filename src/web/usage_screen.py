"""Экран «Расход модели» (D537): сколько токенов и денег ушло на модель.

Вкладка раздела «Администрирование» (`/administration?tab=usage`), как «Журнал»: один
вопрос — «сколько мы тратим на модель и на что». Период один на экран (календарь «с — по»,
стрелки ← →, по умолчанию текущий месяц). Сверху итоги с изменением к прошлому периоду, ниже срезы:
по дням, по видам вызова, по людям, самые дорогие проверки.

Главный администратор и администратор УК видят общий расход. Администратор
партнёра видит только своё пространство. Заслон дублирует `model_usage_read`,
проверяющая настоящую сессию; переданный фильтр не расширяет её охват. Деньги — оценка
по `recognize/model_prices.json`, подпись «оценка» стоит у каждой суммы.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import urlencode

from flask import Response as FlaskResponse
from flask import abort, render_template, request

from src.db import model_usage
from src.db.errors import DbError
from src.domain.model_usage import KINDS

from . import (
    access_policy,
    administration,
    auth,
    registry_period,
    registry_view,
    ui_lang,
    usage_view,
)
from .config import Settings
from .db_refusal import note_target_mismatch
from .sections import section
from .texts import TEXTS, t
from .users_view import TAB_USAGE

_log = logging.getLogger(__name__)

#: Кто видит расход: охваты главного админа и админа УК.
VIEWER_KINDS = frozenset({access_policy.SUPER, access_policy.HQ_ADMIN, access_policy.PARTNER_ADMIN})


def may_see(role: str | None, tenant: str | None) -> bool:
    """Может ли эта роль в этом пространстве открыть расход модели."""
    охват = access_policy.scope_of(role, tenant)
    return охват is not None and охват.kind in VIEWER_KINDS


def _bounds(period: registry_period.Period) -> tuple[datetime | None, datetime | None]:
    """Границы периода в UTC: начало включительно, конец — начало следующего дня."""
    начало = None if period.start is None else datetime.combine(period.start, time.min, UTC)
    конец = (
        None
        if period.end is None
        else datetime.combine(period.end + timedelta(days=1), time.min, UTC)
    )
    return начало, конец


def _read(token: str, period: registry_period.Period) -> tuple[model_usage.UsageRow, ...]:
    начало, конец = _bounds(period)
    tenant = auth.current_tenant()
    return model_usage.read(
        token, start=начало, end=конец, tenant=None if tenant == "HQ" else tenant
    )


def _render(conf: Settings) -> tuple[str, int]:
    lang = ui_lang.request_lang(conf.ui_lang)
    period = registry_period.read(request.args, today=date.today())
    previous = registry_period.shift(period, -1)
    token = auth.current_session_token()
    failed = False
    now_rows: tuple[model_usage.UsageRow, ...] = ()
    before_rows: tuple[model_usage.UsageRow, ...] | None = None
    try:
        now_rows = _read(token, period)
        before_rows = None if previous is None else _read(token, previous)
    except DbError as exc:
        note_target_mismatch(exc)
        _log.warning("usage: расход модели не прочитан (%s)", type(exc).__name__)
        failed = True

    total = usage_view.totals(now_rows)
    people = usage_view.by_person(now_rows)
    days = usage_view.by_day(now_rows, start=period.start, end=period.end)
    before = None if before_rows is None else usage_view.totals(before_rows)
    base = f"{request.script_root}{section('administration').path}"

    def select(**изменения: str) -> str:
        параметры = {"tab": TAB_USAGE, **period.params(), "lang": lang, **изменения}
        return f"{base}?{urlencode({к: з for к, з in параметры.items() if з})}"

    hidden = {"tab": TAB_USAGE, "lang": lang}
    return (
        render_template(
            "usage/page.html",
            failed=failed,
            period=period,
            period_title=registry_view.period_title(period, lang),
            period_prev=registry_view.period_link(period, -1, select),
            period_next=registry_view.period_link(period, 1, select),
            period_quick=registry_view.period_quick(period, date.today(), lang, select),
            period_hidden=hidden,
            period_action=base,
            total=total,
            delta=usage_view.delta(total, before),
            has_previous=before is not None,
            days=days,
            kinds=usage_view.by_kind(now_rows),
            key_owners=usage_view.by_key_owner(now_rows),
            known_kinds=KINDS,
            people=people,
            inspections=usage_view.by_inspection(now_rows),
            kind_label=lambda line: (
                t(f"usage.kind.{line.key}", lang) if f"usage.kind.{line.key}" in TEXTS else line.key
            ),
            person_label=lambda line: line.label or t("usage.person.unknown", lang),
            inspection_label=lambda line: line.label or t("usage.inspection.unsent", lang),
            inspection_href=lambda line: _inspection_href(line.key, lang),
            has_system_calls=any(line.key == "" for line in people),
            axis_max=_axis_max(days, lang),
            day_label=lambda day: _day_label(day, lang),
            money=usage_view.money,
            number=usage_view.number,
            percent=usage_view.percent,
            **administration.nav(TAB_USAGE),
        ),
        503 if failed else 200,
    )


def _day_label(day: str, lang: str) -> str:
    """День словами для подсказки столбика: «21 окт» / «Oct 21»."""
    one = date.fromisoformat(day)
    return t("usage.day.fmt", lang, day=one.day, month=t(f"usage.month.{one.month}", lang))


def _axis_max(days: list[usage_view.DayBar], lang: str) -> str:
    """Подпись верха шкалы: «3,1 млн токенов» — наибольший день периода."""
    mantissa, unit = usage_view.compact(max((d.sum.tokens for d in days), default=0))
    text = f"{mantissa:g}" if unit == "" else f"{mantissa:.1f}".rstrip("0").rstrip(".")
    if lang == "ru":
        text = text.replace(".", ",")
    suffix = t(f"usage.unit.{unit}", lang) if unit else ""
    return t("usage.axis.max", lang, value=f"{text} {suffix}".strip())


def _inspection_href(key: str, lang: str) -> str | None:
    """Ссылка на карточку проверки в вебе; у проверки бота до сдачи (`run_id`) её нет."""
    try:
        number = str(uuid.UUID(key))
    except ValueError:
        return None
    return f"{request.script_root}{section('registry').path}/{number}?lang={lang}"


def show(conf: Settings) -> FlaskResponse | tuple[str, int]:
    """GET `/administration?tab=usage[&from=&to=]`. Не админу УК — 404."""
    вошедший = auth.current_account()
    if вошедший is None or not may_see(вошедший.role, вошедший.tenant):
        abort(404)
    return _render(conf)
