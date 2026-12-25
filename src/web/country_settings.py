"""Карточка страны для чтения и административные формы (D539, D640, D690).

В администрировании карточка открывается inline: контакты партнёра и адресаты проверок
из country_contacts, девелопер и языки отчёта. Контакты правит space.manage
через country_contacts_actions. Пространства доступа не являются контактами; прежний API
привязки страны к пространству сохранён, управление им находится в «Пространствах».

На экране страны карточка settings=1 сохранена для чтения без ссылки редактирования.
Отдельные справки «Партнёр» и «Почты для рассылки» собирает country_page. Частные почты
доступны только УК; партнёру показываются юридические имена из справочника пиццерий.
Строки пиццерий уже прочитаны country_units; математика проверок здесь не меняется.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from flask import Flask, abort, redirect, request
from werkzeug.wrappers import Response

from src.db import (
    agg_store,
    country_contacts,
    country_report_langs,
    ratings_read,
)
from src.db.errors import DbError
from src.db.models import InspectionRow
from src.domain.errors import ConfigError
from src.domain.models import REPORT_LANGS
from src.domain.tenants import HQ_TENANT

from . import administration, auth, guard, partner_spaces
from . import country as country_data
from .country_units import UnitRow, UnitsData
from .origin import refuse_foreign_origin
from .sections import section
from .users_view import TAB_COUNTRIES

log = logging.getLogger(__name__)

#: Исходы сохранения — коды в адресе возврата (`?saved=`); текст подбирает экран.
SAVED = "ok"
FAILED = "failed"
#: Языки отчёта: пусто или язык не из методики — отказ, ничего не записано.
LANGS_INVALID = "langs_invalid"
_OUTCOMES = frozenset(
    {SAVED, FAILED, LANGS_INVALID, "contacts_invalid", "unit_name_invalid", "unit_name_taken"}
)

#: Длина имени девелопера — как у поля справочника (`country_page.DEVELOPER_MAX`).
DEVELOPER_MAX = 120


@dataclass(frozen=True)
class SpaceOption:
    """Пространство партнёра для выбора: код и название."""

    code: str
    name: str


#: Порядок стадий в сводке и таблице карточки; закрытые — в конце.
STAGES = ("open", "paused", "pipeline", "closed")


@dataclass(frozen=True)
class LegalPartner:
    """Юридический партнёр из свода: имя, сколько у него пиццерий страны, почта (только УК)."""

    name: str
    units: int
    email: str = ""


@dataclass(frozen=True)
class AggScore:
    """Оценка пиццерии на площадке доставки: код площадки, оценка, шкала."""

    aggregator: str
    score: float
    scale: int


@dataclass(frozen=True)
class Auditor:
    """Кто проверял страну за период экрана и сколько раз."""

    name: str
    inspections: int


@dataclass(frozen=True)
class Panel:
    """Что показывает панель: девелопер, чья страна, кому её можно отдать, исход."""

    code: str
    developer: str
    #: Пространство, за которым закреплена страна; пусто — ни за кем.
    owner: str = ""
    owner_name: str = ""
    #: Пространства партнёров, которым страну можно закрепить (пока она ничья).
    spaces: tuple[SpaceOption, ...] = ()
    #: Пространства не прочитались — форма партнёра не рисуется.
    failed: bool = False
    #: Исход прошлого сохранения (`ok` / `failed`) или пусто.
    saved: str = ""
    #: Формы правки — только у `space.manage`; остальным те же сведения текстом.
    can_edit: bool = False
    #: Пиццерии страны в порядке таблицы и сводка «стадия → сколько».
    rows: tuple[UnitRow, ...] = ()
    stages: tuple[tuple[str, int], ...] = ()
    partners: tuple[LegalPartner, ...] = ()
    #: Свод пиццерий не прочитался — адресов и дат нет, и панель об этом говорит.
    profiles_failed: bool = False
    #: Площадки доставки: код Dodo → оценки (D543); не прочитались — отметка.
    aggregators: Mapping[str, tuple[AggScore, ...]] = field(default_factory=dict)
    aggregators_failed: bool = False
    #: Аудиторы страны за период экрана, по числу проверок.
    auditors: tuple[Auditor, ...] = ()
    #: Языки отчёта страны — их предлагает бот и они же язык письма по умолчанию:
    #: из базы (D640), иначе из методики (`report_langs.json`, D415).
    report_langs: tuple[str, ...] = ()
    #: Перечень задан в базе (иначе — по умолчанию из методики).
    langs_custom: bool = False
    #: Форма языков — только во вкладке «Страны» и только у `space.manage`.
    can_langs: bool = False
    #: Какие языки можно отметить: языки методики.
    lang_options: tuple[str, ...] = REPORT_LANGS
    #: Панель во вкладке «Страны»: без пиццерий, аудиторов и оценок площадок — это чтение.
    settings_only: bool = False
    #: Адрес вкладки «Страны» для ссылки «Изменить» на экране страны; пусто — вкладки нет.
    can_units: bool = False
    contacts: tuple[country_contacts.Contact, ...] = ()
    contacts_known: bool = True


def _ordered(rows: Sequence[UnitRow]) -> tuple[UnitRow, ...]:
    """Открытые сверху, закрытые в конце; внутри стадии — по названию."""
    порядок = {stage: i for i, stage in enumerate(STAGES)}
    return tuple(sorted(rows, key=lambda r: (порядок.get(r.stage, 0), r.name.casefold())))


def _stages(rows: Sequence[UnitRow]) -> tuple[tuple[str, int], ...]:
    счёт = Counter(r.stage for r in rows)
    return tuple((stage, счёт[stage]) for stage in STAGES if счёт[stage])


def _partners(rows: Sequence[UnitRow], *, show_email: bool) -> tuple[LegalPartner, ...]:
    """Партнёры из свода по числу пиццерий; почта — только если её вправе видеть (D375)."""
    счёт = Counter(r.partner for r in rows if r.partner)
    почта = {r.partner: r.partner_email for r in rows if r.partner and r.partner_email}
    return tuple(
        LegalPartner(name, n, почта.get(name, "") if show_email else "")
        for name, n in sorted(счёт.items(), key=lambda kv: (-kv[1], kv[0].casefold()))
    )


def _aggregators(code: str) -> tuple[dict[str, tuple[AggScore, ...]], bool]:
    """Последние оценки площадок доставки по пиццериям страны — только когда карточка открыта."""
    try:
        rows = agg_store.latest((code,))
    except DbError:  # RatingsError — тоже DbError
        log.warning("Оценки агрегаторов для карточки страны не прочитались", exc_info=True)
        return {}, True
    out: dict[str, list[AggScore]] = {}
    for r in sorted(rows, key=lambda r: r.aggregator):
        out.setdefault(r.dodo_id, []).append(AggScore(r.aggregator, r.score, r.scale))
    return {k: tuple(v) for k, v in out.items()}, False


def _auditors(inspections: Sequence[InspectionRow]) -> tuple[Auditor, ...]:
    счёт = Counter(i.auditor for i in inspections if i.auditor)
    return tuple(
        Auditor(name, n) for name, n in sorted(счёт.items(), key=lambda kv: (-kv[1], kv[0]))
    )


def _report_langs(code: str) -> tuple[tuple[str, ...], bool]:
    """Языки отчёта страны и признак «заданы в базе»; методика не настроена — пусто."""
    try:
        langs, custom = country_report_langs.resolve(code)
    except ConfigError:
        log.warning("Языки отчёта страны не прочитались: методика не настроена", exc_info=True)
        return (), False
    return tuple(langs), custom


def load(
    code: str,
    developer: str,
    saved: str,
    *,
    units: UnitsData,
    can_edit: bool,
    show_email: bool,
    inspections: Sequence[InspectionRow] = (),
    settings_only: bool = False,
) -> Panel:
    """Карточка страны `code`: партнёр и девелопер, партнёры свода, пиццерии.

    `settings_only` — панель вкладки «Страны»: контактные строки пиццерий передаёт
    вызывающий, без чтения оценок; формы контактов имеют собственные права.
    """
    сведения: dict[str, Any] = {
        "code": code,
        "developer": developer,
        "saved": saved if saved in _OUTCOMES else "",
        "can_edit": can_edit,
        "rows": _ordered(units.rows),
        "stages": _stages(units.rows),
        "partners": _partners(units.rows, show_email=show_email),
        "profiles_failed": units.profiles_failed,
        "auditors": _auditors(inspections),
        "settings_only": settings_only,
        "can_langs": can_edit and settings_only,
    }
    if settings_only and show_email:
        сведения["can_units"] = can_edit and guard.may("unit.create")
        try:
            сведения["contacts"] = country_contacts.for_country(code)
        except DbError:
            сведения["contacts_known"] = False
            log.warning("Country contact directory is unavailable")
    сведения["report_langs"], сведения["langs_custom"] = _report_langs(code)
    if not settings_only:
        сведения["aggregators"], сведения["aggregators_failed"] = _aggregators(code)
    try:
        spaces = partner_spaces.overview()
    except DbError:
        log.warning("Пространства партнёров для карточки страны не прочитались", exc_info=True)
        return Panel(**сведения, failed=True)
    owner = next((s for s in spaces if code in s.countries), None)
    free = tuple(
        SpaceOption(s.code, s.name or s.code) for s in spaces if s.code not in {HQ_TENANT, "TEST"}
    )
    return Panel(
        **сведения,
        owner=owner.code if owner else "",
        owner_name=(owner.name or owner.code) if owner else "",
        spaces=()
        if owner or not can_edit or not administration._is_super(auth.current_account())
        else free,
    )


def _back(code: str, outcome: str) -> Response:
    """Возврат во вкладку «Страны» с исходом; язык — из адреса действия."""
    return redirect(administration.url(TAB_COUNTRIES, country=code, saved=outcome))


def install(app: Flask) -> None:
    """Маршруты настроек страны: девелопер, партнёр, языки отчёта (`space.manage`)."""
    base = section("country").path + "/<code>/settings"

    def _checked(raw: str) -> str:
        """Код страны из адреса в охвате вошедшего — иначе 404, как у несуществующей."""
        code = country_data.normalize_code(raw)
        reach = auth.current_reach().countries
        if not code or (reach is not None and code not in reach):
            abort(404)
        return code

    @app.post(base + "/developer", endpoint="country_set_developer")
    @guard.action("space.manage")
    def set_developer(code: str) -> Response:
        страна = _checked(code)
        refuse_foreign_origin()
        вошедший = auth.current_account()
        имя = (request.form.get("developer") or "").strip()[:DEVELOPER_MAX]
        try:
            changed = ratings_read.set_developer(
                страна, имя, actor=вошедший.login if вошедший else ""
            )
        except (DbError, ratings_read.RatingsEditError):
            log.warning("Девелопер страны %s не сохранён", страна, exc_info=True)
            changed = False
        return _back(страна, SAVED if changed else FAILED)

    @app.post(base + "/space", endpoint="country_set_space")
    @guard.action("space.manage")
    def set_space(code: str) -> Response:
        if not administration._is_super(auth.current_account()):
            abort(403)
        страна = _checked(code)
        refuse_foreign_origin()
        пространство = (request.form.get("space") or "").strip()
        try:
            partner_spaces.add_countries(пространство, (страна,))
            outcome = SAVED
        except DbError:
            log.warning("Страна %s не закреплена за %s", страна, пространство, exc_info=True)
            outcome = FAILED
        return _back(страна, outcome)

    @app.post(base + "/report-langs", endpoint="country_set_report_langs")
    @guard.action("space.manage")
    def set_report_langs(code: str) -> Response:
        """Языки отчёта страны: галочки из языков методики или «Как по умолчанию»."""
        страна = _checked(code)
        refuse_foreign_origin()
        вошедший = auth.current_account()
        try:
            if request.form.get("reset"):
                country_report_langs.reset(страна)
                return _back(страна, SAVED)
            выбрано = request.form.getlist("langs")
            if not выбрано or any(язык not in REPORT_LANGS for язык in выбрано):
                return _back(страна, LANGS_INVALID)
            country_report_langs.save(
                страна,
                tuple(язык for язык in REPORT_LANGS if язык in выбрано),
                actor=вошедший.login if вошедший else "",
            )
        except DbError:
            log.warning("Языки отчёта страны %s не сохранены", страна, exc_info=True)
            return _back(страна, FAILED)
        return _back(страна, SAVED)
