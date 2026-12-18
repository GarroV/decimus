"""Authenticated UI adapter for existing inspections; no separate state or scoring model."""

from __future__ import annotations

import io
import json
from dataclasses import replace
from typing import Any

from flask import Flask, Response, g, jsonify, request, send_file

from src.bot.auditor import auditor_name
from src.bot.keyboards import REPORT_LANG_LABELS
from src.bot.report_lang import langs_for_unit
from src.db import bot_links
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
    set_report_lang,
    technical,
    upload_file,
    while_open,
)
from src.domain.bot_checklists import DEFAULT_CODE
from src.domain.checklist_store import applied
from src.domain.edition import pin
from src.domain.engine import run_audit
from src.domain.errors import DomainError
from src.domain.inspection_notes import NoteRefused
from src.domain.run_options import set_auto_accept
from src.web import walk_access, walk_preview, walk_settings, walk_start, walk_write
from src.web.texts_walk import WALK_TEXTS
from src.web.walk_auth import INIT_DATA_HEADER, WalkSettings, full_name_of
from src.web.walk_write import Identify

from .catalogue import catalogue
from .state import Refused, payload, photo, save, save_note, store, verify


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
                (c for c in choices if c.code == request.args.get("checklist", preferred(choices))),
                choices[0],
            )
            directory, name = choice.source, choice.name(lang)
        return catalogue(directory, inspection.speech_lang if inspection else lang, name=name)

    def preferred(choices: list[Any]) -> str:
        settings = check_environment()
        current = applied(settings.checklist_store) if settings.checklist_store else None
        return str(
            next(
                (c.code for c in choices if current == (c.space, c.code)),
                next((c.code for c in choices if c.code == DEFAULT_CODE), choices[0].code),
            )
        )

    def can_auto_accept(who: int) -> bool:
        try:
            return bot_links.resolve(who) is not None
        except DbError:
            return False

    def report_languages(unit: str, space: str) -> list[dict[str, str]]:
        return [
            {"code": code, "label": REPORT_LANG_LABELS[code]}
            for code in langs_for_unit(unit, space)
        ]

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

    def focus(who: int, lang: str) -> dict[str, Any]:
        inspection = get_state(who)
        if inspection is None:
            raise Refused("walk.none.title", 409)
        result = technical.public_payload(who, lang)
        from src.domain.revision import revision

        result.update(run_id=inspection.run_id, revision=revision(inspection))
        for check in result["checks"]:
            check["photos"] = [photo(ref) for ref in check.get("photos", [])]
            check["candidate_findings"] = [
                {"n": number, "text": finding.text}
                for number in check.get("candidate_finding_numbers", [])
                if (finding := inspection.finding(number)) is not None
            ]
        return result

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
        if not walk_preview.visible(who):
            return message("walk.closed", ui_lang, 403)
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
                    default_checklist=preferred(form.checklists()),
                    report_langs=report_languages("", form.space),
                    can_auto_accept=can_auto_accept(who),
                )
                return jsonify(options)
            if action == "report-langs" and read_only:
                return jsonify(
                    langs=report_languages(request.args.get("unit", "")[:150], form.space)
                )
            if action == "suggest" and request.method == "POST":
                return jsonify(form.suggest(body))
            if action == "start" and request.method == "POST":
                mode = body.get("mode")
                if mode not in ("normal", "true"):
                    raise Refused()
                auto_accept = body.get("auto_accept", False)
                if not isinstance(auto_accept, bool) or (auto_accept and not can_auto_accept(who)):
                    raise Refused("walk.closed", 403)
                report_lang = body.get("report_lang", body.get("speech_lang"))
                if report_lang not in langs_for_unit(str(body.get("unit", "")), form.space):
                    raise Refused("walk.err.bad_request", 400)
                full_name = full_name_of(request.headers.get(INIT_DATA_HEADER, ""), conf)
                form.start(body, full_name)
                with while_open(who):
                    set_report_lang(who, report_lang)
                    set_auto_accept(who, auto_accept)
                    cat = selected(who, lang)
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
            if action == "focus":
                if request.method == "POST":
                    for field in ("run_id", "revision", "check_id", "zone", "status"):
                        if not isinstance(body.get(field), str):
                            raise Refused()
                    technical.confirm(
                        who,
                        run_id=body["run_id"],
                        expected_revision=body["revision"],
                        check_id=body["check_id"],
                        zone=body["zone"],
                        status=body["status"],
                        photos=body.get("photos"),
                        finding_numbers=body.get("finding_numbers"),
                        reason=body.get("reason", ""),
                    )
                with holding_notes(who):
                    return jsonify(focus(who, lang))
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
                    inspection = get_state(who)
                    if inspection is None:
                        raise Refused("walk.none.title", 409)
                    technical.register_photo(who, inspection.run_id, ref)
                    return jsonify(photo(ref)), 201
                if action == "draft":
                    return jsonify(save(who, body, cat))
                if action == "notes":
                    return jsonify(save_note(who, body, cat))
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
        except NoteRefused as error:
            from src.web.texts_inspection_notes import NOTE_TEXTS

            key = f"visit_notes.error.{error}"
            entry = NOTE_TEXTS.get(key) or WALK_TEXTS["walk.err.bad_request"]
            return jsonify(
                error=str(error), message=(entry.get(lang) or entry["en"]).replace("{max}", "1000")
            ), (409 if str(error) == "conflict" else 422)
        except technical.TechnicalRefused as error:
            from src.web.texts_technical_errors import TECHNICAL_ERROR_TEXTS

            entry = TECHNICAL_ERROR_TEXTS[str(error)]
            return jsonify(error=str(error), message=entry.get(lang) or entry["en"]), (
                409 if isinstance(error, technical.TechnicalConflict) else 422
            )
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
