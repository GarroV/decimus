"""Authenticated UI adapter for existing inspections; no separate state or scoring model."""

from __future__ import annotations

import io
import json
from dataclasses import replace
from typing import Any

from flask import Flask, Response, g, jsonify, request, send_file

from src.bot.auditor import auditor_name
from src.db.auditor_card import name_by_telegram_or_none
from src.db.errors import DbError
from src.domain import (
    assessment_scope,
    check_environment,
    completion,
    get_state,
    handed_over,
    holding_notes,
    save_upload,
    upload_file,
    while_open,
)
from src.domain.edition import pin
from src.domain.engine import run_audit
from src.domain.errors import DomainError
from src.web import walk_access, walk_preview, walk_settings, walk_start, walk_write
from src.web.texts_walk import WALK_TEXTS
from src.web.walk_auth import INIT_DATA_HEADER, WalkSettings, full_name_of
from src.web.walk_write import Identify

from .catalogue import catalogue
from .state import Refused, payload, photo, save, store, verify


def install(app: Flask, *, conf: WalkSettings, ui_lang: str, identify: Identify, bot: Any) -> Any:
    """Return the existing gateway endpoint's production handler."""

    def message(key: str, lang: str, status: int) -> tuple[Response, int]:
        entry = WALK_TEXTS.get(key) or WALK_TEXTS["walk.error"]
        return jsonify(error=key, message=entry.get(lang) or entry["en"]), status

    def wizard(who: int, lang: str) -> walk_start._Wizard:
        space = walk_access.space_of(who) if conf.bot_token else "HQ"
        if space is None and g.get("walk_preview_only"):
            access = walk_preview.access_for(who)
            space = access.tenant if access else None
        if space is None:
            raise Refused("walk.closed", 403)
        return walk_start._Wizard(who, lang, ui_lang, space, conf, bot)

    def selected(who: int, lang: str) -> dict[str, Any]:
        inspection = None if g.get("walk_preview_only") else get_state(who)
        if inspection:
            directory = pin(who, check_environment()).data_dir
            name = inspection.checklist_code
        else:
            choices = wizard(who, lang).checklists()
            choice = next(
                (c for c in choices if c.code == request.args.get("checklist")), choices[0]
            )
            directory, name = choice.source, choice.name(lang)
        return catalogue(directory, lang, name=name)

    def score(who: int) -> dict[str, Any]:
        from src.domain.state import assert_checklist_version

        settings = check_environment()
        assert_checklist_version(who, settings)
        value = json.loads(run_audit(["score", "--json"], chat_id=who, settings=pin(who, settings)))
        if not isinstance(value, dict):
            raise Refused()
        value["breakdown_dimension"] = (
            "process"
            if assessment_scope.uses_processes(assessment_scope.scoring_model(who))
            else "zone"
        )
        return value

    def handle(name: str) -> Response | tuple[Response, int]:
        if not name.startswith("current/") or any(part in (".", "..") for part in name.split("/")):
            return message("walk.closed", ui_lang, 403)
        action = name.removeprefix("current/")
        read_only = request.method == "GET"
        who = identify(
            conf,
            ui_lang,
            header_only=True,
            new_inspection=action in {"options", "start", "suggest"},
            allow_preview=read_only,
        )
        if not isinstance(who, int):
            return who
        lang = walk_settings.chosen_lang(who) or ui_lang
        if request.args.get("lang") in WALK_TEXTS["walk.error"]:
            lang = request.args["lang"]
        body = (
            request.get_json(silent=True) if request.method == "POST" and action != "photo" else {}
        )
        if not isinstance(body, dict):
            return message("walk.err.bad_request", lang, 400)
        try:
            # Read-only app roles see their access state, and never receive field write access.
            if g.get("walk_preview_only"):
                if action == "state":
                    return jsonify(state=None, history=[], live=True, can_start=False)
                if action == "options":
                    return jsonify(
                        can_start=False, checklists=[], kinds=[], langs=[], units=[], auditor=""
                    )
                if action != "catalogue":
                    return message("walk.closed", lang, 403)
            form = wizard(who, lang)
            if action == "options" and read_only:
                options = form.options()
                full_name = full_name_of(request.headers.get(INIT_DATA_HEADER, ""), conf)
                actual_name = auditor_name(
                    who, full_name, bot.auditor_names if bot else {}, name_by_telegram_or_none(who)
                )
                options.update(
                    live=True,
                    can_start=True,
                    auditor=actual_name,
                    units=[unit["name"] for unit in options.get("suggest", {}).get("units", [])],
                )
                return jsonify(options)
            if action == "suggest" and request.method == "POST":
                return jsonify(form.suggest(body))
            if action == "start" and request.method == "POST":
                mode = body.get("mode")
                if mode not in ("normal", "true"):
                    raise Refused()
                full_name = full_name_of(request.headers.get(INIT_DATA_HEADER, ""), conf)
                form.start(body, full_name)
                cat = selected(who, lang)
                with while_open(who):
                    current = payload(who, cat)
                    state = current["draft"]
                    state["run"]["mode"] = mode
                    state["preferred"] = mode
                    store(who, state, 1)
                    return jsonify(payload(who, cat))
            if action == "drop" and request.method == "POST":
                if not isinstance(body.get("run_id"), str):
                    raise Refused()
                form.drop(body["run_id"])
                return jsonify(state=None)
            if action == "catalogue" and read_only:
                with holding_notes(who):
                    return jsonify(selected(who, lang))
            if action == "state" and read_only:
                with holding_notes(who):
                    current = payload(who, selected(who, lang))
                    if current.get("run_id") and current["finished"]:
                        current["score"] = score(who)
                    return jsonify(current)
            if action.startswith("photo/") and read_only:
                ref = action.removeprefix("photo/")
                inspection = get_state(who)
                if inspection is None:
                    raise Refused("walk.none.title", 409)
                walk_write._refs([ref], who, inspection)
                path = upload_file(ref, check_environment())
                if path is None:
                    return Response(status=404)
                return send_file(path)
            if action == "report.pdf" and read_only:
                inspection = get_state(who)
                if inspection is None or not handed_over(who):
                    raise Refused("walk.err.run_changed", 409)
                settings = check_environment()
                completed = replace(
                    settings, state_dir=settings.state_dir / completion.JOBS_DIR / inspection.run_id
                )
                report = completion.report_path(who, completed)
                if not report.is_file() or not report.resolve().is_relative_to(
                    completed.state_dir.resolve()
                ):
                    return Response(status=404)
                return send_file(report, as_attachment=True)
            if request.method != "POST":
                return Response(status=404)
            with while_open(who):
                cat = selected(who, lang)
                if action == "photo":
                    # Same validation, ownership and quota as the original mini-app.
                    raw = request.get_data(cache=False)
                    from PIL import Image, ImageOps

                    image = Image.open(io.BytesIO(raw))
                    if image.width * image.height > 40_000_000:
                        raise Refused("walk.err.photo_bad")
                    image.load()
                    image_rgb = ImageOps.exif_transpose(image).convert("RGB")
                    image_rgb.thumbnail((1900, 1900))
                    converted = io.BytesIO()
                    image_rgb.save(converted, format="JPEG", quality=90)
                    ref = save_upload(converted.getvalue(), check_environment(), owner=who)
                    return jsonify(photo(ref)), 201
                if action == "draft":
                    return jsonify(save(who, body, cat))
                current = verify(who, body, cat)
                if action == "legacy-sync":
                    return jsonify(revision=current["revision"], digest=current["actual_digest"])
                if action == "score":
                    # Readiness of the review is owned by the UI, scoring by the existing engine.
                    return jsonify(
                        score=score(who),
                        revision=current["revision"],
                        digest=current["actual_digest"],
                        finished=False,
                    )
                # Completion uses the existing review and delivery component.
                return Response(status=404)
        except walk_start.Refused as error:
            return jsonify(
                error="refused",
                message=error.message,
                need=error.need,
                field=error.field,
                **error.extra,
            ), error.status
        except Refused as error:
            return message(error.key, lang, error.status)
        except walk_write.WalkRefused as error:
            return message(str(error), lang, 422)
        except DbError:
            return message("walk.app.err.unavailable", lang, 503)
        except (DomainError, OSError, ValueError):
            app.logger.exception("Working auditor request failed: %s", action)
            return message("walk.error", lang, 422)

    return handle
