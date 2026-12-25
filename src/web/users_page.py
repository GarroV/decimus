"""Сборка страницы «Пользователи»: список слева, карточка выбранного справа.

Маршруты (`users_screen.py`) решают, что сделать; здесь — что показать после.
Решений о правах здесь нет: перечень приходит уже суженным правилом
`access_policy.py`, а что вошедший может сделать с человеком в карточке,
спрашивается у того же правила (`role_choices`) — кнопка, которой нет в
правиле, не рисуется.

Карточка бывает четырёх видов: своя (`me` — логин, роль и ссылка на
«Настройки»), чужая (человек из перечня), форма «Добавить человека» и пустая
подсказка. Своя открыта каждому вошедшему, даже тому, кто людьми не управляет.
Пароль, бот и Claude — в «Настройках» (`settings_screen.py`, D447): там они
одним набором, а не копией на каждой карточке.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import urlencode

from flask import abort, current_app, redirect, render_template, request

from src.db import bot_links, partner_events
from src.db.errors import DbError
from src.domain.geo import COUNTRIES
from src.domain.tenants import canonical_tenant

from . import (
    access_policy,
    accounts,
    administration,
    auth,
    onboarding,
    onboarding_facts,
    partner_spaces,
    people,
    space_limits_view,
)
from .access_policy import Scope
from .db_refusal import note_target_mismatch
from .geo_names import country_title
from .sections import section
from .users_view import (
    TAB_PEOPLE,
    TAB_SPACES,
    Filters,
    apply_filters,
    read_filters,
    role_options,
    screen_url,
    selected,
)

#: Охваты, которым видны привязки бота чужих людей и их отвязка.
SEES_BINDINGS = frozenset({access_policy.SUPER, access_policy.HQ_ADMIN})

#: Ключ своей карточки в адресе: `?person=me`.
ME = "me"


@dataclass(frozen=True)
class Flash:
    """Исход действия: ключ текста, тон и параметры подстановки."""

    key: str
    ok: bool
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Show:
    """Что открыть после действия: поверх того, что просит адрес."""

    person: str | None = None
    add: bool = False
    tab: str | None = None
    space: str | None = None
    flash: Flash | None = None
    added: accounts.Added | None = None
    added_email_failed: bool = False
    add_space: bool = False
    #: Показать замороженных: после заморозки человек не пропадает из виду.
    show_off: bool = False


def people_scope() -> Scope | None:
    """Охват вошедшего на экране людей; `None` — людьми не управляет, видит себя."""
    вошедший = auth.current_account()
    if вошедший is None:
        return None
    return access_policy.scope_of(вошедший.role, вошедший.tenant)


def source(scope: Scope) -> tuple[accounts.AccountRow, ...]:
    """Перечень из базы — уже суженный запросом, где охват это позволяет."""
    if scope.kind in (access_policy.PARTNER_ADMIN, access_policy.CONTROL):
        return accounts.everyone(tenant=scope.tenant)
    return accounts.everyone(tenant=None)


def _people(круг: Scope | None) -> tuple[tuple[accounts.AccountRow, ...], bool]:
    """Видимые люди и признак «перечень известен». Отказ базы — не «никого нет»."""
    if круг is None:
        return (), True
    try:
        return access_policy.visible(круг, source(круг)), True
    except DbError as exc:
        note_target_mismatch(exc)
        return (), False


def _bindings(круг: Scope | None, люди: tuple[accounts.AccountRow, ...]) -> dict[str, Any]:
    if круг is None or круг.kind not in SEES_BINDINGS:
        return {}
    свои = {r.id for r in люди}
    try:
        return {k: v for k, v in bot_links.live_bindings().items() if k in свои}
    except DbError as exc:
        note_target_mismatch(exc)
        return {}


def _spaces(круг: Scope | None) -> tuple[tuple[Any, ...], bool, bool]:
    """Пространства партнёров для вкладки: (строки, известны ли, есть ли вкладка)."""
    if круг is None:
        return (), True, False
    ведёт = access_policy.manages_spaces(круг)
    if not ведёт and круг.kind != access_policy.PARTNER_ADMIN:
        return (), True, False
    try:
        строки = tuple(s for s in partner_spaces.overview() if ведёт or s.code == круг.tenant)
    except DbError as exc:
        note_target_mismatch(exc)
        return (), False, True
    return строки, True, True


def role_choices(круг: Scope | None, строка: Any) -> tuple[str, ...]:
    """Роли для смены у человека; пусто — роль показывается текстом."""
    вошедший = auth.current_account()
    if (
        круг is None
        or круг.kind == access_policy.CONTROL
        or строка.disabled_at is not None
        or вошедший is None
        or people.is_self(
            login=строка.login,
            tenant=строка.tenant,
            actor_login=вошедший.login,
            actor_tenant=вошедший.tenant,
        )
    ):
        return ()
    return access_policy.grantable_roles(круг, строка.tenant)


def _pick(
    show: Show, люди: tuple[Any, ...], список: tuple[Any, ...], manage: bool
) -> tuple[str, Any, bool]:
    """Что в панели справа: (вид, строка, выбрано ли явно).

    Явный выбор — из адреса или после действия; только он открывает панель.
    Без него вид — первый человек списка, но панель закрыта.
    """
    вошедший = auth.current_account()
    if show.add or (request.args.get("add") == "1" and manage):
        return "add", None, True
    ключ = show.person or (request.args.get("person") or "").strip()
    if not manage or ключ == ME or (вошедший is not None and ключ == вошедший.id):
        своя = selected(люди, вошедший.id) if вошедший else None
        return "me", своя, bool(ключ) or not manage
    строка = selected(люди, ключ)
    if строка is not None:
        return "person", строка, True
    if список:
        первый = список[0]
        вид = "me" if вошедший is not None and первый.id == вошедший.id else "person"
        return вид, первый, False
    return "none", None, False


def render(show: Show | None = None, code: int = 200) -> tuple[str, int]:
    """Страница целиком — для GET и для ответа на любую отправку экрана."""
    show = show or Show()
    круг = people_scope()
    f = read_filters(request.args)
    if show.show_off:
        f = replace(f, off=True)
    люди, известны = _people(круг)
    список = apply_filters(люди, f)
    manage = круг is not None
    пространства, пр_известны, есть_вкладка = _spaces(круг)
    вкладка = show.tab or request.args.get("tab") or TAB_PEOPLE
    if вкладка != TAB_SPACES or not есть_вкладка:
        вкладка = TAB_PEOPLE
    вид, строка, явно = _pick(show, люди, список, manage)
    привязки = _bindings(круг, люди)
    # POST-формы остаются на `/users/*` (D640); экран и его ссылки живут в разделе.
    адрес = f"{request.script_root}{section('users').path}"
    экран = f"{request.script_root}{section('administration').path}"
    from .ui_lang import request_lang

    язык = request_lang(current_app.config["SPACE_MANAGEMENT_UI_LANG"])

    if вкладка == TAB_SPACES:
        if круг is None:
            abort(403)
        return _render_partner_people(
            show, code, круг, люди, известны, пространства, пр_известны, адрес, экран, язык
        )

    def link(**extra: str) -> str:
        return screen_url(экран, lang=язык, f=f, **{"tab": TAB_PEOPLE, **extra})

    выбрано_пространство = bool(
        show.space
        or show.add_space
        or request.args.get("space_code")
        or request.args.get("add_space")
    )
    return (
        render_template(
            "users/index.html",
            **_people_context(круг, люди, список, f, известны, привязки),
            **_space_context(круг, show, пространства, пр_известны, вкладка),
            card=вид,
            card_row=строка,
            role_choices=lambda r: role_choices(круг, r),
            add_spaces=access_policy.spaces_for_add(круг, _all_spaces()) if круг else (),
            grantable=lambda s: access_policy.grantable_roles(круг, s) if круг else (),
            show=show,
            me=auth.current_account(),
            manage=manage,
            link=link,
            link_reset=screen_url(экран, lang=язык, f=Filters(), tab=TAB_PEOPLE),
            users_url=адрес,
            screen_url=экран,
            **administration.nav(вкладка),
            # Панель справа — только по явному выбору; без права вести людей
            # своя карточка стоит на странице, а не в панели (закрывать некуда).
            split_open=выбрано_пространство if вкладка == TAB_SPACES else явно and manage,
            split_back=link(tab=вкладка),
        ),
        code,
    )


def _render_partner_people(
    show: Show,
    status: int,
    scope: Scope,
    rows: tuple[Any, ...],
    known: bool,
    spaces: tuple[Any, ...],
    spaces_known: bool,
    users_url: str,
    screen: str,
    lang: str,
) -> tuple[Any, int]:
    """A selected partner space and its people, without a drawer or a second list."""
    key = canonical_tenant(show.space or request.args.get("space_code", ""))
    picked = next((s for s in spaces if s.code == key), None)
    adding = show.add_space or request.args.get("add_space") == "1"
    if key and picked is None and spaces_known and not adding and not show.space:
        from src.db.spaces import merged_target

        destination = merged_target(key)
        if destination and any(s.code == destination for s in spaces):
            return redirect(
                administration.url(TAB_SPACES, space_code=destination, merged_from=key)
            ), 302
        abort(404)
    picked = picked or (spaces[0] if spaces else None)
    members = tuple(r for r in rows if picked and canonical_tenant(r.tenant) == picked.code)

    def label(space: Any) -> str:
        if len(space.countries) == 1:
            country = space.countries[0]
            defaults = {
                space.code.casefold(),
                *(name.casefold() for name in COUNTRIES.get(country, {}).values()),
            }
            if not space.name or space.name.casefold() in defaults:
                return country_title(country, lang)
        return str(space.name or space.code)

    def link(**extra: str) -> str:
        args = {
            "tab": TAB_SPACES,
            "lang": lang,
            "space_code": picked.code if picked else "",
            **extra,
        }
        return screen + "?" + urlencode({k: v for k, v in args.items() if v})

    def action(name: str) -> str:
        return (
            users_url
            + "/"
            + name
            + "?"
            + urlencode(
                {"tab": TAB_SPACES, "space_code": picked.code if picked else "", "lang": lang}
            )
        )

    return render_template(
        "users/spaces.html",
        **administration.nav(TAB_SPACES),
        **_people_context(scope, members, members, Filters(off=True), known, {}),
        **_space_context(
            scope,
            replace(show, space=picked.code if picked else ""),
            spaces,
            spaces_known,
            TAB_SPACES,
        ),
        space_label=label,
        role_choices=lambda row: role_choices(scope, row),
        grantable=lambda space: access_policy.grantable_roles(scope, space),
        show=show,
        me=auth.current_account(),
        link=link,
        action=action,
        users_url=users_url,
        new_email=request.form.get("email", "") if request.endpoint == "add_user" else "",
        new_role=request.form.get("role", "auditor")
        if request.endpoint == "add_user"
        else "auditor",
    ), status


def _people_context(
    круг: Scope | None,
    люди: tuple[accounts.AccountRow, ...],
    список: tuple[accounts.AccountRow, ...],
    f: Filters,
    известны: bool,
    привязки: dict[str, Any],
) -> dict[str, Any]:
    return {
        "scope_kind": None if круг is None else круг.kind,
        "show_bindings": круг is not None and круг.kind in SEES_BINDINGS,
        "filters": f,
        "people": список,
        "people_total": sum(1 for r in люди if r.disabled_at is None),
        "people_off": sum(1 for r in люди if r.disabled_at is not None),
        "people_known": известны,
        "role_filter": role_options(люди),
        "space_filter": sorted({canonical_tenant(r.tenant) for r in люди}),
        "bindings": привязки,
        "may_unfreeze": круг is not None and access_policy.may_unfreeze(круг),
        "may_delete": круг is not None and круг.kind == access_policy.SUPER,
        "may_reset_factor": круг is not None and access_policy.may_reset_second_factor(круг),
    }


def _frozen(круг: Scope | None, вкладка: str) -> tuple[dict[str, Any], bool]:
    """Замороженные пространства для вкладки «Пространства» и признак «прочиталось».

    Не прочиталось — кнопки заморозки не рисуются: «не заморожено» по умолчанию было бы враньём.
    """
    if круг is None or вкладка != TAB_SPACES or not access_policy.manages_spaces(круг):
        return {}, True
    try:
        return dict(partner_spaces.frozen_spaces()), True
    except DbError as exc:
        note_target_mismatch(exc)
        return {}, False


def _partner_events(круг: Scope | None, вкладка: str) -> tuple[tuple[Any, ...], int, bool]:
    """Непросмотренные события пространств партнёров: (строки, всего, прочиталось ли).

    Только тем, кто ведёт пространства (D759): остальным блок не строится вовсе.
    """
    вошедший = auth.current_account()
    if круг is None or вкладка != TAB_PEOPLE or вошедший is None:
        return (), 0, True
    if not access_policy.manages_spaces(круг):
        return (), 0, True
    try:
        строки, всего = partner_events.unseen(вошедший.id)
    except DbError as exc:
        note_target_mismatch(exc)
        return (), 0, False
    return строки, всего, True


def _limits_context(
    круг: Scope | None, пространства: tuple[Any, ...], pick: Any, вкладка: str
) -> dict[str, Any]:
    """Лимиты и расход (D759): выбранного пространства и, у админа партнёра, своего.

    Только для тех, кто пространство видит (перечень уже сужен). База молчит — `None`
    в виде, экран говорит об этом словами, а не рисует нули.
    """
    свой = None
    own_key = False
    if круг is not None and круг.kind == access_policy.PARTNER_ADMIN and круг.tenant:
        свой = space_limits_view.build(canonical_tenant(круг.tenant))
        from src.db import model_key, service_keys

        try:
            own_key = service_keys.status(model_key.secret_name(круг.tenant)) is not None
        except DbError:
            pass
    выбранное = None
    if вкладка == TAB_SPACES and pick is not None:
        выбранное = space_limits_view.build(pick.code)
    return {
        "limits_view": выбранное,
        "limits_asked": вкладка == TAB_SPACES and pick is not None,
        "own_limits": свой,
        "own_model_key": own_key,
    }


def _space_context(
    круг: Scope | None,
    show: Show,
    пространства: tuple[Any, ...],
    известны: bool,
    вкладка: str,
) -> dict[str, Any]:
    from . import space_merge_screen, space_model_keys

    pick = _space_pick(show, пространства)
    замороженные, заморозка_известна = _frozen(круг, вкладка)
    события, события_всего, события_известны = _partner_events(круг, вкладка)
    return {
        **space_merge_screen.context(круг, pick, пространства),
        **space_model_keys.context(
            pick.code if pick is not None and вкладка == TAB_SPACES else None
        ),
        "space_model_problems": space_model_keys.summary(пространства)
        if вкладка == TAB_SPACES
        else (),
        "space_frozen": замороженные,
        "space_frozen_known": заморозка_известна,
        "partner_events": события,
        "partner_events_total": события_всего,
        "partner_events_known": события_известны,
        **_limits_context(круг, пространства, pick, вкладка),
        "tab": вкладка,
        "partner_spaces": пространства,
        "partner_spaces_known": известны,
        "manages_spaces": круг is not None and access_policy.manages_spaces(круг),
        "space_pick": pick,
        "space_add": вкладка == TAB_SPACES
        and (show.add_space or request.args.get("add_space") == "1"),
        "country_options": country_options(пространства),
        "space_readiness": (
            _space_readiness(вкладка, _space_pick(show, пространства))
            if круг is not None and access_policy.manages_spaces(круг)
            else ()
        ),
    }


def _space_readiness(вкладка: str, выбрано: Any) -> tuple[onboarding.Step, ...]:
    """Готовность выбранного пространства (D756): страны, пиццерии, чек-лист.

    Те же три строки, по которым партнёр видит «ждёт управляющую компанию»: одна функция
    `onboarding.space_rows`. Показывается управляющей компании (партнёру в своей карточке
    она ни к чему). Читаем только на вкладке «Пространства», чтобы остальные вкладки не
    платили за три запроса.
    """
    if вкладка != TAB_SPACES or выбрано is None:
        return ()
    return onboarding.space_rows(onboarding_facts.space_facts(выбрано.code))


def country_options(
    пространства: tuple[Any, ...],
) -> tuple[tuple[str, dict[str, str], str], ...]:
    """Страны сети для выпадающего списка: (код, названия, у кого уже).

    Код уходит в форму, на экране — название на языке страницы (выбирает
    шаблон); занятая страна видна, но выбрать её нельзя: одна страна — один
    партнёр (D284).
    """
    занята = {c: s.code for s in пространства for c in s.countries}
    return tuple((код, имена, занята.get(код, "")) for код, имена in COUNTRIES.items())


def _all_spaces() -> tuple[str, ...]:
    try:
        return accounts.spaces()
    except DbError as exc:
        note_target_mismatch(exc)
        return ()


def _space_pick(show: Show, пространства: tuple[Any, ...]) -> Any:
    ключ = show.space or (request.args.get("space_code") or "").strip()
    найдено = next((s for s in пространства if s.code == ключ), None)
    if найдено is not None:
        return найдено
    return пространства[0] if пространства else None
