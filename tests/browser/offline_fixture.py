"""Private stand: real application/domain and synthetic identity/model, no production services."""

# ruff: noqa: E402, S104
# Environment precedes product imports; container port is published only on host loopback.

import hashlib
import hmac
import json
import os
import threading
import time
from datetime import UTC, datetime
from urllib.parse import urlencode, urlsplit

import psycopg
from flask import Response, request
from waitress import serve

os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TEST-token"
os.environ["AUDIT_DATA_DIR"] = "/app/tests/methodology"
os.environ["STATE_DIR"] = "/fixture/state"
os.environ.pop("MCP_CHECKLIST_STORE", None)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://dodo_audit_app:synthetic-app-only@decimus-offline-db-1231/decimus_offline",
)
database = urlsplit(os.environ["DATABASE_URL"])
if database.hostname != "decimus-offline-db-1231" or database.path != "/decimus_offline":
    raise RuntimeError("Isolated synthetic database required")
from src.db import bot_links
from src.db.bot_links import NEVER_BOUND, Binding, Standing
from src.domain import get_state, start_inspection
from src.web import walk, walk_access, walk_finish, walk_settings
from src.web.auditor import live
from src.web.config import Settings
from src.web.walk_app import create_walk_app
from src.web.walk_auth import WalkSettings

WHO = 4242
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]


def standing(who):
    return (
        Standing.live(
            Binding(
                who, "synthetic-user", "synthetic@example.invalid", "HQ", datetime.now(UTC), "admin"
            )
        )
        if who == WHO
        else NEVER_BOUND
    )


bot_links.standing = standing
bot_links.resolve = lambda who: standing(who).binding
walk_access._roster = lambda: None
walk.queries.previous_findings = lambda **_: None
live.langs_for_unit = lambda *_: list(live.REPORT_LANG_LABELS)
walk_settings.chosen_lang = lambda who: "en"
walk_settings.finish_mode_of = lambda who: "report"
walk_settings.translate_mode_of = lambda who: "button"
from src.web import model_availability

model_availability.for_walk = lambda *a, **k: {
    "available": CONTROL["ai_mode"] != "no_key",
    "voice": False,
    "photo": False,
    "label": "",
    "help": "",
}
from offline_transport import SENT
from offline_transport import install as install_transport

from src.db.directory import upsert_unit
from src.db.space import acting_space
from src.recognize.errors import SpaceModelUnavailable
from src.web import walk_oversight_host

REPORT_FINISHED = threading.Event()
_original_free = walk_finish._free


def observed_free(chat_id):
    try:
        _original_free(chat_id)
    finally:
        if chat_id == WHO:
            REPORT_FINISHED.set()


walk_finish._free = observed_free


CONTROL = {
    "expired": False,
    "lose_ack": False,
    "lost": 0,
    "ai_mode": "no_key",
    "ai_calls": 0,
    "ai_active": 0,
    "shell_revision": 0,
}
RELEASE = threading.Event()


def synthetic_infer(actor, snapshot, deadline):
    CONTROL["ai_calls"] += 1
    CONTROL["ai_active"] += 1
    try:
        mode = CONTROL["ai_mode"]
        if mode == "hang":
            RELEASE.clear()
            if not RELEASE.wait(120):
                raise SpaceModelUnavailable("Synthetic stalled provider")
        if mode == "no_key":
            raise SpaceModelUnavailable("Synthetic missing key")
        return {
            "coverage": "checked",
            "suggestions": [
                {"code": next(iter(snapshot.catalogue)), "wording": "Synthetic reviewed wording"}
            ],
        }
    finally:
        CONTROL["ai_active"] -= 1


walk_oversight_host.infer = synthetic_infer
install_transport()
with acting_space("HQ"):
    upsert_unit("Synthetic inspection", code="OFFLINE-1231", tenant="HQ")
if get_state(WHO) is None:
    start_inspection(
        WHO,
        unit="Synthetic inspection",
        kind="planned",
        report_lang="en",
        ui_lang="en",
        speech_lang="en",
        tenant="HQ",
    )
app = create_walk_app(
    Settings(
        host="0.0.0.0",
        port=8268,
        tenant="HQ",
        ui_lang="ru",
        secret_key="synthetic-stand-only-not-production",
    ),
    walk_settings=WalkSettings(bot_token=TOKEN, preview_chat=None),
)


@app.get("/fixture-sdk.js")
def sdk():
    fields = {
        "auth_date": str(int(time.time())),
        "query_id": "SYNTHETIC",
        "user": json.dumps({"id": WHO, "first_name": "Synthetic"}),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    js = (
        "window.DecimusWalk={tg:{initData:"
        + json.dumps(urlencode(fields))
        + '},state:{data:{lang:"en",app:{me:4242}}},'
        + "app:{returnFromPreview:()=>{},setUiLanguage:async()=>{}}};"
    )
    return Response(js, mimetype="application/javascript")


@app.get("/fixture.css")
def css():
    return Response(
        "html,body{margin:0;height:100%;overflow:hidden}iframe{border:0;width:100%;height:100dvh;display:block}",
        mimetype="text/css",
    )


@app.get("/")
def root():
    return (
        '<!doctype html><meta charset="utf-8"><script src="/fixture-sdk.js"></script>'
        '<iframe src="/tg/walk/visual/app/current/capture?lang=en"></iframe>'
    )


def synthetic_shell():
    from pathlib import Path

    source = Path("/app/apps/auditor/dist-mini/service-worker.js").read_text()
    source += "\n// Synthetic update receipt: " + str(CONTROL["shell_revision"]) + "\n"
    response = Response(source, mimetype="application/javascript")
    response.headers["Cache-Control"] = "no-cache"
    return response


app.add_url_rule(
    "/tg/walk/visual/app/service-worker.js", view_func=synthetic_shell, methods=["GET"]
)


@app.get("/fixture-health")
def health():
    return {"ok": True, "synthetic": True, "run": get_state(WHO).run_id}


def fixture_permissions(response):
    if request.endpoint == "root":
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    return response


app.after_request_funcs[None].insert(0, fixture_permissions)


@app.post("/fixture-control")
def control():
    CONTROL.update(
        {
            k: v
            for k, v in request.get_json().items()
            if k in ("expired", "lose_ack", "ai_mode", "shell_revision")
        }
    )
    if request.get_json().get("arm_finalize"):
        REPORT_FINISHED.clear()
    if request.get_json().get("release"):
        RELEASE.set()
    return {"ok": True}


def synthetic_expiry():
    if request.path == "/tg/walk/data" and CONTROL["expired"]:
        return {"error": "expired"}, 401


def synthetic_lost_ack(response):
    if (
        request.path == "/tg/walk/finding"
        and response.status_code == 200
        and CONTROL["lose_ack"]
        and (request.get_json(silent=True) or {}).get("op") == "add"
    ):
        CONTROL["lose_ack"] = False
        CONTROL["lost"] += 1
        return Response('{"error":"synthetic_lost_ack"}', status=503, mimetype="application/json")
    return response


app.before_request(synthetic_expiry)
app.after_request(synthetic_lost_ack)


def next_run():
    from src.domain.handover import holding_notes, reset_notes

    with holding_notes(WHO):
        reset_notes(WHO)
    state = start_inspection(
        WHO,
        unit="Synthetic inspection",
        kind="planned",
        report_lang="en",
        ui_lang="en",
        speech_lang="en",
        tenant="HQ",
    )
    return {"run": state.run_id}


app.add_url_rule("/fixture-next", view_func=next_run, methods=["POST"])


def await_report():
    return {"ready": REPORT_FINISHED.wait(45), "run": get_state(WHO).run_id}


app.add_url_rule("/fixture-await-report", view_func=await_report, methods=["GET"])


@app.get("/fixture-proof")
def proof():
    state = get_state(WHO)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        role = connection.execute("select current_user").fetchone()[0]
    return {
        "dbrole": role,
        "findings": len(state.findings),
        "photos": sum(len(f.photos) for f in state.findings),
        "lost": CONTROL["lost"],
        "ai_calls": CONTROL["ai_calls"],
        "ai_active": CONTROL["ai_active"],
        "sent": [item for item in SENT if item["run"] == state.run_id],
        "finished": state.finished_at is not None,
        "building": WHO in walk_finish._building,
    }


serve(app, host="0.0.0.0", port=8268, threads=4)
