"""Мини-апп как приложение аудитора (D373): настройки и завершение проверки.

`POST /tg/walk/app` — одно действие за запрос (`op`):

- `lang` — язык интерфейса человека (D303). Тот же выбор, что `/lang` бота:
  хранится за Telegram ID (`db.bot_langs`), бот подхватывает его сам;
- `finish_mode` — режим «Завершить» человека (D449): `summary` или `report`,
  хранится за Telegram ID (`db.finish_modes`);
- `translate_mode` — перевод комментариев на язык отчёта (D443): `button` или
  `auto`, хранится за Telegram ID (`db.translate_modes`); перевод идёт при
  сборке отчёта (`bot.finish_translate`);
- `finish_review` — актуальная предвычитка в приложении, без отправок;
- `finish_submit` — явная сдача просмотренного run/revision; optional info
  пропускается только по явному выбору;
- `finish_status` — сборка идёт или подтверждена frozen finished_at;
- `finish` — запасной путь через чат (D422, D449): в режиме `summary` итог в чат,
  как `/finish`; в `report` — отчёт сразу (`walk_finish.py`).

Правила те же, что у бота: мини-апп — второй вход в одно и то же, а не вторая
реализация. Подключения Claude (MCP) здесь нет (D626): оно только в вебе,
«Настройки» → «Нейросети» (`users_mcp.py`); мини-апп ведёт туда строкой
«Все настройки на сайте».
"""

from __future__ import annotations

import logging
import os
from typing import Any

from flask import Flask, Response, jsonify, request

from src.bot.config import BotSettings, load_bot_settings
from src.bot.errors import BotConfigError
from src.bot.texts import t
from src.bot.version import build_version
from src.db import bot_langs, finish_modes, translate_modes
from src.db.errors import DbError
from src.domain.errors import DomainError
from src.domain.log_ids import log_id
from src.domain.public_urls import ADMIN_PUBLIC_URL_VAR, parse_public_url

from . import walk_finish, walk_preview
from .texts import UI_LANGS
from .texts_walk import WALK_TEXTS
from .walk_auth import (
    APP_ENDPOINT,
    APP_PATH,
    WalkSettings,
)
from .walk_write import Identify, Respond

logger = logging.getLogger(__name__)


class Refused(Exception):
    """Отказ словами экрана: ключ каталога и код ответа."""

    def __init__(self, key: str, status: int = 422, **extra: Any) -> None:
        """`extra` — число для текста (`{count}`) и поля ответа рядом с `message`."""
        super().__init__(key)
        self.key = key
        self.status = status
        self.extra = extra


def bot_settings() -> BotSettings | None:
    """Настройки бота из того же окружения. Нет или битые — `None`."""
    try:
        return load_bot_settings(os.environ)
    except BotConfigError:
        logger.warning("Мини-апп: настройки бота не прочитались")
        return None


def chosen_lang(chat_id: int) -> str | None:
    """Выбор языка человека (D303). База молчит — как без выбора."""
    try:
        lang = bot_langs.chosen_lang(chat_id)
    except DbError:
        logger.warning("Мини-апп: выбор языка %s не прочитался", log_id(chat_id), exc_info=True)
        return None
    return lang if lang in UI_LANGS else None


def finish_mode_of(chat_id: int) -> str:
    """Режим «Завершить» человека (D449). Не выбирал или база молчит — сначала сводка."""
    try:
        mode = finish_modes.chosen_finish_mode(chat_id)
    except DbError:
        logger.warning(
            "Мини-апп: режим завершения %s не прочитался", log_id(chat_id), exc_info=True
        )
        return finish_modes.DEFAULT_MODE
    return mode if mode in finish_modes.MODES else finish_modes.DEFAULT_MODE


def translate_mode_of(chat_id: int) -> str:
    """Перевод комментариев человека (D443). Не выбирал или база молчит — по кнопке."""
    try:
        mode = translate_modes.chosen_translate_mode(chat_id)
    except DbError:
        logger.warning("Мини-апп: режим перевода %s не прочитался", log_id(chat_id), exc_info=True)
        return translate_modes.DEFAULT_MODE
    return mode if mode in translate_modes.MODES else translate_modes.DEFAULT_MODE


def web_settings_url() -> str | None:
    """Адрес «Настроек» на сайте (D447) — из внешнего адреса админки; не задан — `None`.

    Мини-апп не повторяет настройки сайта, а ведёт в них: пароль, Google и
    остальное подключение живут там одним набором. Кривой адрес — тоже «не
    задан»: ссылка в никуда хуже отсутствующей.
    """
    try:
        base = parse_public_url(
            os.environ.get(ADMIN_PUBLIC_URL_VAR) or "", var=ADMIN_PUBLIC_URL_VAR
        )
    except ValueError:
        return None
    return f"{base}/settings" if base else None


def app_block(chat_id: int, lang: str) -> dict[str, Any]:
    """Что знает о человеке главная и настройки."""
    return {
        "me": chat_id,
        "lang": lang,
        "langs": [{"code": code, "label": t("lang.self_name", code)} for code in UI_LANGS],
        "finish_mode": finish_mode_of(chat_id),
        "translate_mode": translate_mode_of(chat_id),
        "version": build_version(),
        "settings_url": web_settings_url(),
        "sections": ["audit"],
        "preview": walk_preview.visible(chat_id),
        "preview_default": walk_preview.enabled() and walk_preview.visible(chat_id),
    }


def _finish(who: int, conf: WalkSettings, body: dict[str, Any], lang: str) -> tuple[Response, int]:
    """«Завершить проверку» (D422, D449). Сообщение уходит только в чат подписавшего."""
    if conf.bot_token is None:
        raise Refused("walk.finish.err.failed", 503)
    mode = finish_mode_of(who)
    if mode == finish_modes.REPORT:
        return _finish_report(who, conf.bot_token, body, lang)
    outcome = walk_finish.send_summary(conf.bot_token, who)
    if outcome == walk_finish.NO_INSPECTION:
        raise Refused("walk.finish.err.none", 409)
    if outcome == walk_finish.SEALED:
        raise Refused("walk.sealed", 409)
    if outcome == walk_finish.TECHNICAL_MISSING:
        raise Refused("walk.technical.err.pending", 409, reason="technical")
    if outcome == walk_finish.OFFLINE_PENDING:
        raise Refused("walk.finish.err.offline", 409)
    if outcome == walk_finish.FAILED:
        raise Refused("walk.finish.err.failed", 503)
    return jsonify({"sent": True, "mode": mode}), 200


_REPORT_REFUSALS = {
    walk_finish.OFFLINE_PENDING: ("walk.finish.err.offline", 409),
    walk_finish.TECHNICAL_MISSING: ("walk.technical.err.pending", 409),
    walk_finish.NO_INSPECTION: ("walk.finish.err.none", 409),
    walk_finish.LANG_GONE: ("walk.finish.err.lang", 409),
    walk_finish.INFO_MISSING: ("walk.finish.err.info", 409),
    walk_finish.BUSY: ("walk.finish.err.busy", 409),
    walk_finish.SEALED: ("walk.sealed", 409),
    walk_finish.FAILED: ("walk.finish.err.failed", 503),
}


def _finish_report(who: int, token: str, body: dict[str, Any], lang: str) -> tuple[Response, int]:
    """Отчёт сразу: язык из перечня страны, сведения заполнены, сборка в фоне."""
    report_lang = body.get("report_lang")
    if report_lang is not None and not isinstance(report_lang, str):
        raise Refused("walk.finish.err.lang", 409)
    started = walk_finish.start_report(token, who, report_lang, lang)
    if started.status != walk_finish.STARTED:
        key, status = _REPORT_REFUSALS[started.status]
        if started.status == walk_finish.INFO_MISSING:
            raise Refused(key, status, count=started.missing, reason="info")
        if started.status == walk_finish.TECHNICAL_MISSING:
            raise Refused(key, status, reason="technical")
        raise Refused(key, status)
    return jsonify({"sent": True, "mode": finish_modes.REPORT}), 200


def _native_finish(
    who: int, conf: WalkSettings, body: dict[str, Any], lang: str
) -> tuple[Response, int]:
    """Review is read-only; report delivery requires explicit run-bound confirmation."""
    from src.bot.keyboards import REPORT_LANG_LABELS
    from src.domain import get_state
    from src.domain.revision import revision

    from .walk import walk_payload
    from .walk_finish_review import review

    def payload() -> dict[str, Any]:
        return walk_payload(who, fallback_lang=lang, bot=bot_settings())

    if body["op"] == "finish_review":
        result = review(who, lang)
        if result is None:
            raise Refused("walk.finish.err.none", 409)
        data = payload()
        current = get_state(who)
        if current is None or revision(current) != result["revision"]:
            raise Refused("walk.finish.err.stale", 409)
        result["data"] = data
        result["report_langs"] = [
            {"code": code, "label": REPORT_LANG_LABELS.get(code, code)}
            for code in walk_finish.offered_report_langs(who)
        ]
        return jsonify(result), 200
    run = body.get("run_id")
    if not isinstance(run, str):
        raise Refused("walk.err.bad_request", 400)
    if body["op"] == "finish_status":
        status = walk_finish.report_status(who, run)
    elif body["op"] == "finish_prepare":
        language = body.get("report_lang")
        if not isinstance(language, str):
            raise Refused("walk.finish.err.lang", 409)
        prepared = walk_finish.prepare_report(who, language, run)
        status = prepared.status
        if status == walk_finish.READY:
            return jsonify({"status": status, "data": payload()}), 200
    else:
        if body.get("confirmed") is not True or not isinstance(body.get("revision"), str):
            raise Refused("walk.err.bad_request", 400)
        if conf.bot_token is None:
            raise Refused("walk.finish.err.failed", 503)
        language = body.get("report_lang")
        if language is not None and not isinstance(language, str):
            raise Refused("walk.finish.err.lang", 409)
        skip = body.get("skip_missing_info", False)
        if not isinstance(skip, bool):
            raise Refused("walk.err.bad_request", 400)
        started = walk_finish.start_report(
            conf.bot_token,
            who,
            language,
            lang,
            allow_missing_info=skip,
            expected_run_id=run,
            expected_revision=body["revision"],
        )
        status = started.status
        if status == walk_finish.INFO_MISSING:
            raise Refused("walk.finish.err.info", 409, count=started.missing, reason="info")
    if status in (walk_finish.NO_INSPECTION, walk_finish.STALE):
        raise Refused("walk.finish.err.stale", 409, reason="stale")
    if status not in (
        walk_finish.STARTED,
        walk_finish.BUSY,
        walk_finish.COMPLETED,
        walk_finish.READY,
    ):
        key, code = _REPORT_REFUSALS[status]
        if status == walk_finish.TECHNICAL_MISSING:
            raise Refused(key, code, reason="technical")
        raise Refused(key, code)
    return jsonify(
        {"status": status, **({"data": payload()} if status == walk_finish.COMPLETED else {})}
    ), 200


def install(
    app: Flask,
    *,
    conf: WalkSettings,
    ui_lang: str,
    identify: Identify,
    respond: Respond,
) -> None:
    """Повесить `POST /tg/walk/app`. Опознание — то же, что у записи."""

    def refused(
        key: str, lang: str, status: int, extra: dict[str, Any] | None = None
    ) -> tuple[Response, int]:
        entry = WALK_TEXTS[key]
        text = entry.get(lang) or entry[ui_lang]
        fields = extra or {}
        if "count" in fields:
            text = text.format(count=fields["count"])
        return jsonify({"error": "refused", "message": text, **fields}), status

    @app.after_request
    def no_store(response: Response) -> Response:
        # Ответ — данные одного человека.
        if request.endpoint == APP_ENDPOINT:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.post(APP_PATH, endpoint=APP_ENDPOINT)
    def walk_app() -> tuple[Response, int]:
        launch_body = request.get_json(silent=True)
        if isinstance(launch_body, dict) and launch_body.get("op") == "preview":
            lang = launch_body.get("lang")
            return walk_preview.launch(conf, lang if lang in UI_LANGS else ui_lang)
        who = identify(conf, ui_lang, header_only=True)
        if not isinstance(who, int):
            return who
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return refused("walk.err.bad_request", ui_lang, 400)
        lang = chosen_lang(who) or ui_lang
        op = body.get("op")
        try:
            if op == "lang":
                code = body.get("lang")
                if code not in UI_LANGS:
                    raise Refused("walk.app.err.lang")
                bot_langs.choose_lang(who, str(code))
                return respond(who, ui_lang)
            if op == "finish_mode":
                mode = body.get("mode")
                if mode not in finish_modes.MODES:
                    raise Refused("walk.app.err.finish_mode")
                finish_modes.choose_finish_mode(who, str(mode))
                return respond(who, ui_lang)
            if op == "translate_mode":
                mode = body.get("mode")
                if mode not in translate_modes.MODES:
                    raise Refused("walk.app.err.translate_mode")
                translate_modes.choose_translate_mode(who, str(mode))
                return respond(who, ui_lang)
            if op == "finish":
                return _finish(who, conf, body, lang)
            if op in ("finish_review", "finish_prepare", "finish_submit", "finish_status"):
                return _native_finish(who, conf, body, lang)
            raise Refused("walk.err.bad_request", 400)
        except Refused as exc:
            return refused(exc.key, lang, exc.status, exc.extra)
        except DomainError:
            logger.exception("Мини-апп: завершение чата %s — состояние недоступно", log_id(who))
            return refused("walk.finish.err.failed", lang, 503)
        except DbError:
            logger.exception("Мини-апп: действие %s чата %s — база не ответила", op, log_id(who))
            return refused("walk.app.err.unavailable", lang, 503)
