"""Действия экрана «Люди» (`/users/*`): один экран доступа, охват по роли (#585).

С D640 экран читается в «Администрировании» (`/administration?tab=people|spaces`), а `GET /users`
только перенаправляет туда; формы действий остались на прежних путях.

Вынесен из `app.py` вместе с расширением D362/D364: главный админ, админ УК,
контроль и админ партнёра ведут людей на одном экране, каждый — в своём
охвате. Кто кого видит и трогает — правило `access_policy.py`; здесь —
маршруты, которые его сверяют на КАЖДОЙ отправке, и страница.

Заслон стоит на маршруте, а не в разметке: адрес известен, и POST набирается
руками. Цель правки сверяется с базой (перечень учёток), а не с формой:
поддельное пространство, роль или логин вне охвата — 403 до двери записи, а
сама дверь ещё раз держит охват условием на роль цели (`only_roles`).

Перечень фильтруется на сервере: чужой логин и чужая почта на страницу вне
охвата не попадают вовсе.

Людям ничего не отправляется: пароль новой учётки показывается один раз на
странице ответа, писем и уведомлений нет.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from flask import Flask, redirect, render_template, request
from flask import Response as FlaskResponse
from werkzeug.wrappers import Response as WerkzeugResponse

from src.db import bot_links, partner_events, second_factor, space_limits
from src.db.errors import DbError, EmailTakenError
from src.domain.log_ids import log_id
from src.domain.tenants import HQ_TENANT, canonical_tenant
from src.recognize import spend_cap

from . import (
    access_policy,
    accounts,
    administration,
    auth,
    connections_screen,
    dodois_screen,
    guard,
    journal_screen,
    partner_spaces,
    people,
    space_limits_view,
)
from .access_policy import Scope
from .config import Settings
from .db_refusal import note_target_mismatch
from .origin import refuse_foreign_origin
from .sections import section
from .security_screen import may_remove as may_remove_factor
from .users_page import (
    ME,
    SEES_BINDINGS,
    Flash,
    Show,
    people_scope,
    render,
    source,
)
from .users_view import TAB_PEOPLE, TAB_SPACES

logger = logging.getLogger(__name__)


def forbidden() -> FlaskResponse:
    """Отказ 403 на экране людей."""
    return render_template("users/forbidden.html"), 403  # type: ignore[return-value]


def _target(scope: Scope, login: str, tenant: str) -> accounts.AccountRow | None:
    """Учётка из формы — если она есть в базе И в охвате; иначе `None` (отказ 403).

    «Нет такой» и «не ваша» снаружи неразличимы: оба — 403.
    """
    имя = login.strip().lower()
    где = canonical_tenant(tenant)
    if not _selected_space_allows(scope, где):
        return None
    for строка in access_policy.visible(scope, source(scope)):
        if строка.login.strip().lower() == имя and canonical_tenant(строка.tenant) == где:
            return строка
    return None


def _selected_space_allows(scope: Scope, tenant: str) -> bool:
    """The context of an inline space form cannot silently switch its target."""
    if request.args.get("tab") != TAB_SPACES:
        return True
    selected = canonical_tenant(request.args.get("space_code", ""))
    return bool(
        selected
        and selected == tenant
        and (access_policy.manages_spaces(scope) or selected == scope.tenant)
    )


def _touchable_roles(scope: Scope, tenant: str) -> tuple[str, ...]:
    """Роли цели, которые охват может трогать в этом пространстве — для `only_roles`."""
    return access_policy.grantable_roles(scope, tenant)


def _settings_url() -> str:
    """«Настройки» с языком из запроса — туда ведёт `/users` тем, у кого нет вкладок."""
    lang = request.args.get("lang") or ""
    return f"{request.script_root}{section('settings').path}" + (f"?lang={lang}" if lang else "")


def _space_is_frozen(space: str) -> bool:
    """Заморожено ли пространство целиком (D759). Не прочиталось — `False`: заведение всё равно
    не пройдёт сторожа в базе (`0140`), здесь только внятный отказ вместо «не вышло»."""
    try:
        return canonical_tenant(space) in partner_spaces.frozen_spaces()
    except DbError:
        return False


def _flash(key: str, *, ok: bool, **params: object) -> Flash:
    return Flash(key, ok, dict(params))


def install(app: Flask, conf: Settings) -> None:
    """Маршруты экрана «Пользователи»: люди, своя карточка, пространства партнёров."""
    users_path = section("users").path

    @app.get(users_path)
    def users() -> WerkzeugResponse:
        """Старый адрес экрана: всё переехало в «Администрирование» (D639, D640)."""
        account = auth.current_account()
        if not administration.tabs_for(account):
            # Людьми не управляет: своя карточка — в «Настройках».
            return redirect(_settings_url())
        # Адрес со всем запросом (фильтры, выбор, период): ссылки в письмах и закладках живут.
        rest = {k: v for k, v in request.args.items() if k != "tab"}
        legacy_person_link = any(
            key in request.args for key in ("person", "q", "off", "role", "space", "add")
        )
        tab = request.args.get("tab") or (
            TAB_SPACES
            if administration._sees_spaces(account) and not legacy_person_link
            else TAB_PEOPLE
        )
        return redirect(administration.url(tab, **rest))

    @app.post(f"{users_path}/bot-unlink")
    @guard.action("people.manage")
    def bot_unlink() -> FlaskResponse | tuple[str, int]:
        """Снять привязку бота ЧУЖОЙ учётки: главный админ и админ УК, только в своём охвате.

        Свою привязку человек снимает в «Настройках» (`settings_screen.py`, D447):
        здесь свой `user_id` — отказ, второй двери для того же дела нет.
        """
        refuse_foreign_origin()
        вошедший = auth.current_account()
        if вошедший is None:
            raise RuntimeError("отвязка бота без вошедшего: маршрут прошёл мимо заслона")
        чей = (request.form.get("user_id") or "").strip()
        круг = people_scope()
        if not чей or чей == вошедший.id or круг is None or круг.kind not in SEES_BINDINGS:
            return forbidden()
        try:
            if not any(r.id == чей for r in access_policy.visible(круг, source(круг))):
                return forbidden()
            отвязано = bot_links.unbind(чей)
        except DbError:
            return render(Show(person=чей, flash=_flash("users.bot.unlink_failed", ok=False)), 503)
        исход = "users.bot.unlinked" if отвязано else "users.bot.unlink_missing"
        return render(Show(person=чей, flash=_flash(исход, ok=отвязано)))

    _install_edits(app, users_path)
    _install_add_freeze(app, users_path)
    from .users_deletion_screen import install as install_deletion

    install_deletion(app, users_path)
    _install_spaces(app, users_path)
    _install_space_limits(app, users_path)
    connections_screen.install(app)
    connections_screen.install_service_keys(app)
    connections_screen.install_health(app)
    dodois_screen.install(app)
    administration.install(app, conf)
    journal_screen.install(app, conf)


def _install_edits(app: Flask, users_path: str) -> None:
    """Смена роли и почты в карточке человека."""

    def _правка(
        действие: Callable[[str, str, tuple[str, ...]], people.Outcome],
        *,
        роль_меняется: bool = False,
    ) -> FlaskResponse | tuple[str, int]:
        """Общее у правки роли и почты: охват, происхождение, цель по базе.

        Смена роли — отдельная клетка матрицы (`people.role`): контролю её нет (D360).
        """
        круг = people_scope()
        if круг is None or (роль_меняется and not guard.may("people.role")):
            return forbidden()
        refuse_foreign_origin()
        логин = (request.form.get("login") or "").strip()
        пространство = canonical_tenant((request.form.get("tenant") or "").strip())
        if not логин or not пространство:
            return render(Show(flash=_flash("users.edit.space", ok=False)), 400)
        вошедший = auth.current_account()
        if (
            роль_меняется
            and вошедший is not None
            and people.is_self(
                login=логин,
                tenant=пространство,
                actor_login=вошедший.login,
                actor_tenant=вошедший.tenant,
            )
        ):
            # Свою роль не меняет никто: снять с себя админа — закрыть себе экран.
            return render(Show(person=ME, flash=_flash("users.role.self", ok=False)), 400)
        try:
            цель = _target(круг, логин, пространство)
        except DbError:
            return render(Show(flash=_flash("users.edit.failed", ok=False)), 503)
        if цель is None:
            return forbidden()
        with accounts.acting_as(вошедший.id if вошедший else None):
            исход = действие(цель.login, цель.tenant, _touchable_roles(круг, цель.tenant))
        удача = исход.status == 200 and исход.key != "edit.missing"
        return render(
            Show(person=цель.id, flash=_flash(f"users.{исход.key}", ok=удача)), исход.status
        )

    @app.post(f"{users_path}/role")
    @guard.action("people.role")
    def user_role() -> FlaskResponse | tuple[str, int]:
        """Назначить роль человеку в охвате; выдать можно только роль из охвата. Свою — нельзя."""
        вошедший = auth.current_account()
        роль = (request.form.get("role") or "").strip()
        круг = people_scope()

        def сменить(логин: str, пространство: str, охват: tuple[str, ...]) -> people.Outcome:
            # Незаведённая для пространства роль — 400 «нет такой роли» (её
            # отсекает `change_role`); заведённая, но вне охвата — 403.
            if (
                круг is not None
                and роль in accounts.roles_for(пространство)
                and not access_policy.may_grant(круг, tenant=пространство, role=роль)
            ):
                return people.Outcome("role.forbidden", 403)
            return people.change_role(
                login=логин,
                tenant=пространство,
                role=роль,
                actor_login=вошедший.login if вошедший else "",
                actor_tenant=вошедший.tenant if вошедший else "",
                only_roles=охват,
            )

        return _правка(сменить, роль_меняется=True)

    @app.post(f"{users_path}/email")
    @guard.action("people.manage")
    def user_email() -> FlaskResponse | tuple[str, int]:
        """Почта входа через Google (#399): задать или снять (пустое поле). Цель — в охвате."""
        вошедший = auth.current_account()
        почта = request.form.get("email") or ""
        return _правка(
            lambda логин, пространство, охват: people.change_email(
                login=логин,
                tenant=пространство,
                email=почта,
                actor_login=вошедший.login if вошедший else "",
                actor_tenant=вошедший.tenant if вошедший else "",
                only_roles=охват,
            )
        )

    @app.post(f"{users_path}/name-latin")
    @guard.action("people.manage")
    def user_name_latin() -> FlaskResponse | tuple[str, int]:
        """Имя латиницей для отчёта (D644): задать или снять (пустое поле). Цель — в охвате."""
        вошедший = auth.current_account()
        имя = request.form.get("name_latin") or ""
        return _правка(
            lambda логин, пространство, охват: people.change_name_latin(
                login=логин,
                tenant=пространство,
                name=имя,
                actor_login=вошедший.login if вошедший else "",
                actor_tenant=вошедший.tenant if вошедший else "",
                only_roles=охват,
            )
        )


def _install_add_freeze(app: Flask, users_path: str) -> None:
    """Добавить человека, заморозить и разморозить."""

    @app.post(f"{users_path}/add")
    @guard.action("people.manage")
    def add_user() -> FlaskResponse | tuple[str, int]:
        """Добавить человека. Пароль показывается ОДИН раз — на этой же странице.

        Страница, а не перенаправление: пароль в адресе остался бы в истории
        браузера и в журнале обратного прокси. Пространство или роль вне охвата
        — подделка, отказ 403 до базы. Почта и пароль создаются атомарно.
        """
        круг = people_scope()
        if круг is None:
            return forbidden()
        refuse_foreign_origin()
        роль = request.form.get("role") or accounts.ROLE_AUDITOR
        пространство = canonical_tenant((request.form.get("tenant") or "").strip())
        почта = (request.form.get("email") or "").strip()
        if not _selected_space_allows(круг, пространство):
            return forbidden()
        if not access_policy.grantable_roles(круг, пространство):
            return forbidden()
        try:
            if пространство not in accounts.spaces():
                return render(
                    Show(add=True, flash=_flash("users.add.space_unknown", ok=False)), 400
                )
            if роль not in accounts.roles_for(пространство):
                return render(Show(add=True, flash=_flash("users.add.role_space", ok=False)), 400)
            if not access_policy.may_grant(круг, tenant=пространство, role=роль):
                return forbidden()
            if not people.EMAIL_SHAPE.match(почта):
                return render(Show(add=True, flash=_flash("users.email.shape", ok=False)), 400)
            # Existing login keys are internal; all newly created web accounts need an email.
            логин = (request.form.get("login") or "").strip() or "email-account"
            if _space_is_frozen(пространство):
                return render(Show(add=True, flash=_flash("users.add.space_frozen", ok=False)), 409)
            вошедший = auth.current_account()
            with accounts.acting_as(вошедший.id if вошедший else None):
                заведённый = accounts.add(логин, tenant=пространство, role=роль, email=почта)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(Show(add=True, flash=_flash("users.add.failed", ok=False)), 400)
        return render(Show(add=True, added=заведённый))

    def _цель_заморозки() -> tuple[Scope, str, str] | FlaskResponse:
        """Общее у заморозки и разморозки: охват, происхождение, логин и пространство из формы."""
        круг = people_scope()
        if круг is None:
            return forbidden()
        refuse_foreign_origin()
        логин = (request.form.get("login") or "").strip()
        пространство = canonical_tenant((request.form.get("tenant") or "").strip())
        if not _selected_space_allows(круг, пространство):
            return forbidden()
        return круг, логин, пространство

    @app.post(f"{users_path}/freeze")
    @guard.action("people.manage")
    def freeze_user() -> FlaskResponse | tuple[str, int]:
        """Заморозить учётку в охвате (D462): всё, чем человек входил, закрывается разом.

        Сессии, подключения Claude, токены MCP, бот — одной транзакцией базы
        (`0063`). Себя — нельзя; последнего главного админа — тоже. Главного
        админа замораживает только главный: он не в охвате админа УК.
        """
        решено = _цель_заморозки()
        if not isinstance(решено, tuple):
            return решено
        круг, логин, пространство = решено
        вошедший = auth.current_account()
        if вошедший is not None and логин.lower() == вошедший.login.strip().lower():
            # Заморозить себя — это выйти и не вернуться. Логин единый на всю
            # систему (D282), поэтому сверка по нему одному, без пространства.
            return render(Show(person=ME, flash=_flash("users.freeze.self", ok=False)), 400)
        try:
            цель = _target(круг, логин, пространство)
            if цель is None:
                return forbidden()
            заморожено = accounts.freeze(
                цель.login,
                tenant=цель.tenant,
                only_roles=_touchable_roles(круг, цель.tenant),
                by=вошедший.id if вошедший else None,
            )
        except accounts.LastSuperadminError:
            return render(Show(flash=_flash("users.freeze.last_super", ok=False)), 409)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(Show(flash=_flash("users.freeze.failed", ok=False)), 400)
        if заморожено:
            logger.info(
                "Веб: учётка %s заморозила учётку %s",
                log_id(вошедший.id if вошедший else ""),
                log_id(цель.id),
            )
        исход = "users.freeze.ok" if заморожено else "users.freeze.missing"
        return render(Show(person=цель.id, show_off=True, flash=_flash(исход, ok=заморожено)))

    @app.post(f"{users_path}/unfreeze")
    @guard.action("people.manage")
    def unfreeze_user() -> FlaskResponse | tuple[str, int]:
        """Разморозить учётку (D462): только главный админ. Снимает одну отметку.

        Сессии, подключения Claude, токены и бот остаются закрытыми: человек
        входит заново, привязывает бота и подключает Claude сам.
        """
        решено = _цель_заморозки()
        if not isinstance(решено, tuple):
            return решено
        круг, логин, пространство = решено
        if not access_policy.may_unfreeze(круг):
            return forbidden()
        try:
            цель = _target(круг, логин, пространство)
            if цель is None:
                return forbidden()
            разморожено = accounts.unfreeze(
                цель.login, tenant=цель.tenant, only_roles=_touchable_roles(круг, цель.tenant)
            )
        except EmailTakenError:
            # Почту замороженной за это время отдали живой учётке (F-031):
            # отказ по существу, а не «база не ответила».
            return render(Show(flash=_flash("users.unfreeze.email_taken", ok=False)), 409)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(Show(flash=_flash("users.unfreeze.failed", ok=False)), 400)
        if разморожено:
            вошедший = auth.current_account()
            logger.info(
                "Веб: учётка %s разморозила учётку %s",
                log_id(вошедший.id if вошедший else ""),
                log_id(цель.id),
            )
        исход = "users.unfreeze.ok" if разморожено else "users.unfreeze.missing"
        return render(Show(person=цель.id, show_off=True, flash=_flash(исход, ok=разморожено)))

    @app.post(f"{users_path}/reset-second-factor")
    @guard.action("people.manage")
    def reset_second_factor() -> FlaskResponse | tuple[str, int]:
        """Сбросить вторую ступень входа человека (D463): только главный админ, только чужую.

        Ключи, приложение, резервные коды и начатые входы снимаются, открытые сессии
        человека закрываются: он войдёт Google или паролем и подключит способы заново
        (админу заслон не даст ничего другого). Свою ступень главный админ сбрасывает
        командой с сервера (`tools/web_user.py reset-second-factor`).
        """
        решено = _цель_заморозки()
        if not isinstance(решено, tuple):
            return решено
        круг, логин, пространство = решено
        if not access_policy.may_reset_second_factor(круг):
            return forbidden()
        вошедший = auth.current_account()
        if вошедший is None or not may_remove_factor(вошедший):
            # Сброс — снятие чужого способа: сессия обязана пройти вторую ступень и быть свежей.
            return render(Show(flash=_flash("sf.sec.stale_refused", ok=False)), 403)
        if логин.lower() == вошедший.login.strip().lower():
            return render(Show(person=ME, flash=_flash("sf.reset.self", ok=False)), 400)
        try:
            цель = _target(круг, логин, пространство)
            if цель is None:
                return forbidden()
            снято = second_factor.reset_all(цель.id)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(Show(flash=_flash("users.freeze.failed", ok=False)), 400)
        logger.info(
            "Веб: учётка %s сбросила вторую ступень учётки %s (снято способов: %d)",
            log_id(вошедший.id if вошедший else ""),
            log_id(цель.id),
            снято,
        )
        ключ = "sf.reset.done" if снято else "sf.reset.none"
        return render(
            Show(
                person=цель.id, show_off=True, flash=_flash(ключ, ok=bool(снято), login=цель.login)
            )
        )


def _install_spaces(app: Flask, users_path: str) -> None:
    """Пространства партнёров и их страны (D364): главный админ и админ УК."""

    def _ведёт_пространства() -> FlaskResponse | None:
        круг = people_scope()
        if круг is None or not access_policy.manages_spaces(круг):
            return forbidden()
        refuse_foreign_origin()
        return None

    def _исход(код: str, ключ: str, *, ok: bool, add_space: bool = False) -> Show:
        return Show(tab=TAB_SPACES, space=код, add_space=add_space, flash=_flash(ключ, ok=ok))

    @app.post(f"{users_path}/spaces/add")
    @guard.action("space.manage")
    def add_space() -> FlaskResponse | tuple[str, int]:
        """Завести пространство партнёра вместе со странами (D364)."""
        отказ = _ведёт_пространства()
        if отказ is not None:
            return отказ
        from src.db import space_creation

        код = request.form.get("countries") or ""
        try:
            if len(request.form.getlist("countries")) != 1:
                raise space_creation.CountrySpaceError("country_invalid")
            created = space_creation.create(код)
            код = created.code
        except space_creation.CountrySpaceError as exc:
            return render(_исход("", "spaces." + exc.reason, ok=False, add_space=True), 409)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(_исход("", "users.spaces.space_failed", ok=False, add_space=True), 400)
        return render(_исход(код, "users.spaces.space_added", ok=True))

    @app.post(f"{users_path}/spaces/countries")
    @guard.action("space.manage")
    def space_countries() -> FlaskResponse | tuple[str, int]:
        """Добавить страны пространству партнёра."""
        scope = people_scope()
        if scope is None or scope.kind != access_policy.SUPER:
            return forbidden()
        отказ = _ведёт_пространства()
        if отказ is not None:
            return отказ
        код = (request.form.get("code") or "").strip()
        try:
            partner_spaces.add_countries(
                код, partner_spaces.parse_countries(request.form.get("countries") or "")
            )
        except DbError as exc:
            note_target_mismatch(exc)
            return render(_исход(код, "users.spaces.countries_failed", ok=False), 400)
        return render(_исход(код, "users.spaces.countries_added", ok=True))

    def _пространство_из_формы() -> str:
        return (request.form.get("code") or "").strip()

    @app.post(f"{users_path}/spaces/freeze")
    @guard.action("space.manage")
    def freeze_space() -> FlaskResponse | tuple[str, int]:
        """Заморозить всё пространство партнёра (D759): учётки замораживаются тем же механизмом,
        что по одной, и пространство получает отметку. УК не замораживается."""
        отказ = _ведёт_пространства()
        if отказ is not None:
            return отказ
        код = canonical_tenant(_пространство_из_формы())
        вошедший = auth.current_account()
        if not _is_partner_space(код):
            return forbidden()
        try:
            число = partner_spaces.freeze_space(код, by=вошедший.id if вошедший else None)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(_исход(код, "users.spaces.freeze_failed", ok=False), 400)
        logger.info(
            "Веб: учётка %s заморозила пространство %s (учёток: %d)",
            log_id(вошедший.id if вошедший else ""),
            log_id(код),
            число,
        )
        if not число:
            return render(_исход(код, "users.spaces.already_frozen", ok=False))
        return render(_исход(код, "users.spaces.frozen", ok=True))

    @app.post(f"{users_path}/spaces/unfreeze")
    @guard.action("space.manage")
    def unfreeze_space() -> FlaskResponse | tuple[str, int]:
        """Разморозить пространство (D759): возвращаются только учётки, замороженные его кнопкой."""
        отказ = _ведёт_пространства()
        if отказ is not None:
            return отказ
        код = canonical_tenant(_пространство_из_формы())
        if not _is_partner_space(код):
            return forbidden()
        try:
            число = partner_spaces.unfreeze_space(код)
        except EmailTakenError:
            return render(_исход(код, "users.spaces.unfreeze_email_taken", ok=False), 409)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(_исход(код, "users.spaces.unfreeze_failed", ok=False), 400)
        вошедший = auth.current_account()
        logger.info(
            "Веб: учётка %s разморозила пространство %s (учёток: %d)",
            log_id(вошедший.id if вошедший else ""),
            log_id(код),
            число,
        )
        return render(_исход(код, "users.spaces.unfrozen", ok=True))

    @app.post(f"{users_path}/events/seen")
    @guard.action("space.manage")
    def partner_event_seen() -> FlaskResponse | tuple[str, int]:
        """Отметить «Видел» у события пространства партнёра (D759): своя отметка у каждого."""
        отказ = _ведёт_пространства()
        if отказ is not None:
            return отказ
        вошедший = auth.current_account()
        try:
            событие = int(request.form.get("event") or "")
        except ValueError:
            return render(Show(flash=_flash("users.events.failed", ok=False)), 400)
        try:
            partner_events.mark_seen(вошедший.id if вошедший else "", событие)
        except DbError as exc:
            note_target_mismatch(exc)
            return render(Show(flash=_flash("users.events.failed", ok=False)), 503)
        return render(Show())


def _is_partner_space(код: str) -> bool:
    """Заведено ли пространство партнёра с таким кодом (по базе, а не по форме)."""
    try:
        return any(s.code == код and s.code != HQ_TENANT for s in partner_spaces.overview())
    except DbError:
        return False


def _install_space_limits(app: Flask, users_path: str) -> None:
    """Лимиты пространства партнёра (D759): правят главный админ и админ УК."""

    @app.post(f"{users_path}/spaces/limits")
    @guard.action("space.manage")
    def space_limits_save() -> FlaskResponse | tuple[str, int]:
        круг = people_scope()
        if круг is None or not access_policy.manages_spaces(круг):
            return forbidden()
        refuse_foreign_origin()
        код = (request.form.get("code") or "").strip()
        вошедший = auth.current_account()
        try:
            space_limits.set_limits(
                код,
                inspections_per_unit=space_limits_view.parse_inspections(
                    request.form.get("inspections") or ""
                ),
                monthly_spend_usd=space_limits_view.parse_spend(request.form.get("spend") or ""),
                by=вошедший.login if вошедший else "",
            )
        except (DbError, ValueError) as exc:
            if isinstance(exc, DbError):
                note_target_mismatch(exc)
            return render(
                Show(tab=TAB_SPACES, space=код, flash=_flash("users.limits.failed", ok=False)),
                400,
            )
        spend_cap.forget()
        logger.info(
            "Веб: лимиты пространства %s изменены учёткой %s",
            код,
            log_id(вошедший.id if вошедший else ""),
        )
        return render(Show(tab=TAB_SPACES, space=код, flash=_flash("users.limits.saved", ok=True)))
