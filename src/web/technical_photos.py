"""Technical photo editor: existing inspection permissions, bounded uploads and history."""

from __future__ import annotations

import io
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from flask import Flask, abort, redirect, render_template, request, send_file, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from src.db import queries
from src.db import technical_photos as store
from src.db.config import load_storage_settings
from src.db.errors import DbError, StorageError
from src.db.inspection_edits import Editor
from src.db.previews import make_preview, technical_previews
from src.db.storage import S3PhotoStorage, key_of_uri
from src.domain.technical_photos import EDIT_WINDOW, editable, recorded_at

from . import auth, guard, ui_lang
from .config import Settings
from .photo_upload import MAX_FILE_BYTES, MAX_REQUEST_BYTES
from .texts import t

log = logging.getLogger(__name__)
PATH = "/inspections/<inspection_id>/technical-photos/<check_id>/<zone>"


def photo_url(inspection_id: str, photo: dict[str, str]) -> str:
    endpoint = "technical_photo_file" if photo["source"] == "edit" else "photo"
    return url_for(endpoint, inspection_id=inspection_id, photo_id=photo["id"])


def context(inspection_id: str, check_id: str, zone: str) -> dict[str, Any]:
    detail = queries.get_inspection(inspection_id, reach=auth.current_reach())
    if detail is None or detail.inspection.on_review or detail.inspection.retracted:
        abort(404)
    point = next(
        (
            p
            for p in (detail.inspection.technical_snapshot or {}).get("checks", [])
            if p.get("id") == check_id and p.get("zone") == zone
        ),
        None,
    )
    if point is None:
        abort(404)
    shots = technical_previews(inspection_id, reach=auth.current_reach()).get(f"{check_id}:{zone}")
    original = [{"id": ident, "source": "original"} for ident in shots.shown] if shots else []
    versions = store.history(inspection_id, check_id, zone, reach=auth.current_reach())
    current = versions[0] if versions else {"version": 0, "photos": original}
    initial = recorded_at(point)
    return dict(
        detail=detail,
        point=point,
        original=original,
        versions=versions,
        current=current,
        initial=initial,
        deadline=initial + EDIT_WINDOW if initial else None,
        within_window=editable(point, now=datetime.now(UTC)),
    )


def install(
    app: Flask,
    conf: Settings,
    *,
    may_edit: Callable[[Any], bool],
    permit: Callable[[str], Any],
    editor: Callable[[], Editor],
) -> None:
    @app.get(PATH)
    def technical_photo_editor(inspection_id: str, check_id: str, zone: str) -> Any:
        lang = ui_lang.request_lang(conf.ui_lang)
        try:
            view = context(inspection_id, check_id, zone)
        except ValueError:
            abort(404)
        except DbError:
            return t("technical.load_failed", lang), 503
        return render_template(
            "technical_photos.html",
            **view,
            photo_url=photo_url,
            may_edit=may_edit(view["detail"]),
            inspection_id=inspection_id,
            check_id=check_id,
            zone=zone,
        )

    @app.post(PATH)
    @guard.action("inspection.revise", object_in_route=True)
    def technical_photo_save(inspection_id: str, check_id: str, zone: str) -> Any:
        refusal = permit(inspection_id)
        if refusal is not None:
            return refusal
        lang = ui_lang.request_lang(conf.ui_lang)
        request.max_content_length = MAX_REQUEST_BYTES + 64 * 1024
        uploaded: list[str] = []
        storage = None
        saved = False
        try:
            view = context(inspection_id, check_id, zone)
            if not view["within_window"]:
                return t("technical.photos.closed", lang), 409
            version = int(request.form.get("version", "-1"))
            if version != view["current"]["version"]:
                return t("technical.photos.conflict", lang), 409
            retained = request.form.getlist("keep")
            available = {p["id"]: p for p in view["current"]["photos"]}
            if len(retained) != len(set(retained)) or not set(retained) <= available.keys():
                return t("technical.photos.invalid", lang), 400
            selected = [available[ident] for ident in retained]
            files = [f for f in request.files.getlist("photos") if f.filename]
            if len(files) > 12 or len(selected) + len(files) > 100 or not (selected or files):
                return t("technical.photos.invalid", lang), 400
            if request.form.get("confirmed") != "1":
                return t("technical.photos.invalid", lang), 400
            images = []
            total = 0
            for upload in files:
                data = upload.stream.read(MAX_FILE_BYTES + 1)
                total += len(data)
                if not data or len(data) > MAX_FILE_BYTES or total > MAX_REQUEST_BYTES:
                    raise RequestEntityTooLarge()
                try:
                    images.append(make_preview(data))
                except StorageError as exc:
                    raise ValueError("image") from exc
            if images:
                storage = S3PhotoStorage(load_storage_settings(), fail_fast=True)
                for data in images:
                    ident = str(uuid.uuid4())
                    key = f"technical-edits/{inspection_id}/{ident}.jpg"
                    uploaded.append(key)
                    path = storage.put(key, data, content_type="image/jpeg")
                    selected.append({"id": ident, "source": "edit", "storage_path": path})
            store.append(
                inspection_id,
                check_id=check_id,
                zone=zone,
                expected_version=version,
                photos=selected,
                before=view["current"]["photos"],
                tenant=view["detail"].inspection.tenant_code,
                editor=editor(),
            )
            saved = True
        except store.PhotoEditRefused as exc:
            key = "conflict" if str(exc) == "conflict" else "closed"
            return t(f"technical.photos.{key}", lang), 409
        except RequestEntityTooLarge:
            return t("technical.photos.size", lang), 413
        except ValueError:
            return t("technical.photos.invalid", lang), 400
        except (DbError, StorageError):
            log.warning("Technical photos not saved for inspection %s", inspection_id)
            return t("technical.photos.failed", lang), 503
        finally:
            if not saved and storage is not None:
                for key in uploaded:
                    try:
                        storage.delete(key)
                    except StorageError:
                        log.warning(
                            "Uncommitted technical photo cleanup failed for %s", inspection_id
                        )
        return redirect(
            url_for(
                "technical_photo_editor",
                inspection_id=inspection_id,
                check_id=check_id,
                zone=zone,
                lang=lang,
                saved="1",
                unit=request.args.get("unit"),
            ),
            code=303,
        )

    @app.get("/inspections/<inspection_id>/technical-photos/files/<photo_id>")
    def technical_photo_file(inspection_id: str, photo_id: str) -> Any:
        lang = ui_lang.request_lang(conf.ui_lang)
        try:
            path = store.photo_path(inspection_id, photo_id, reach=auth.current_reach())
            if path is None:
                abort(404)
            data = S3PhotoStorage(load_storage_settings(), fail_fast=True).get(key_of_uri(path))
        except ValueError:
            abort(404)
        except (DbError, StorageError):
            return t("technical.load_failed", lang), 503
        response = send_file(io.BytesIO(data), mimetype="image/jpeg", max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
