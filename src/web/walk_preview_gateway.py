"""Serve the working UI locally and adapt its requests to the shared inspection domain."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from flask import Flask, Response, request, send_from_directory

from src.domain.uploads import MAX_UPLOAD_BYTES

from .auditor.live import install as install_live
from .walk_auth import PREVIEW_API_ENDPOINT, PREVIEW_UI_ENDPOINT, WalkSettings
from .walk_write import Identify

PREFIX = "/tg/walk/visual"


def ui_directory() -> Path:
    return Path(
        os.environ.get("AUDITOR_UI_DIST")
        or Path(__file__).resolve().parents[2] / "apps/auditor/dist-mini"
    )


def install(app: Flask, *, conf: WalkSettings, ui_lang: str, identify: Identify, bot: Any) -> None:
    handler = install_live(app, conf=conf, ui_lang=ui_lang, identify=identify, bot=bot)

    @app.get(PREFIX + "/app/<path:name>", endpoint=PREVIEW_UI_ENDPOINT)
    def preview_ui(name: str) -> Response | tuple[Response, int]:
        if any(part in (".", "..") for part in name.split("/")) or "\\" in name:
            return Response(status=404)
        directory = ui_directory()
        if not (directory / "index.html").is_file():
            return Response(status=503)
        leaf = name.rsplit("/", 1)[-1]
        return send_from_directory(directory, name if "." in leaf else "index.html")

    @app.route(PREFIX + "/api/<path:name>", methods=["GET", "POST"], endpoint=PREVIEW_API_ENDPOINT)
    def preview_api(name: str) -> Any:
        request.max_content_length = MAX_UPLOAD_BYTES
        return handler(name)
