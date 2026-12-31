"""Private stand: real application/domain and synthetic identity/model, no production services."""

# ruff: noqa: E402, S104
# Environment precedes product imports; container port is published only on host loopback.

import hashlib
import hmac
import json
import os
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
from src.web import walk, walk_access, walk_settings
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
    "available": False,
    "voice": False,
    "photo": False,
    "label": "",
    "help": "",
}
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


@app.get("/fixture-health")
def health():
    return {"ok": True, "synthetic": True, "run": get_state(WHO).run_id}


def fixture_permissions(response):
    if request.endpoint == "root":
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    return response


app.after_request_funcs[None].insert(0, fixture_permissions)
CONTROL = {"expired": False, "lose_ack": False, "lost": 0}


@app.post("/fixture-control")
def control():
    CONTROL.update({k: v for k, v in request.get_json().items() if k in ("expired", "lose_ack")})
    return {"ok": True}


def synthetic_expiry():
    if request.path == "/tg/walk/data" and CONTROL["expired"]:
        return {"error": "expired"}, 401


def synthetic_lost_ack(response):
    if request.path == "/tg/walk/finding" and response.status_code == 200 and CONTROL["lose_ack"]:
        CONTROL["lose_ack"] = False
        CONTROL["lost"] += 1
        return Response('{"error":"synthetic_lost_ack"}', status=503, mimetype="application/json")
    return response


app.before_request(synthetic_expiry)
app.after_request(synthetic_lost_ack)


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
    }


serve(app, host="0.0.0.0", port=8268, threads=4)
