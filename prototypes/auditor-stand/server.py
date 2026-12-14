"""Isolated, authenticated comparison stand; no production credentials or mail.

Runs the real domain/engine and mounts the unchanged legacy walk application
against the same per-visitor inspection. Methodology files are private mounts.
"""

from __future__ import annotations

import base64
import csv
import fcntl
import hashlib
import html
import io
import json
import os
import re
import secrets
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
    session,
)
from werkzeug.security import safe_join
from werkzeug.wrappers import Request

from src.domain import start_inspection
from src.domain.config import check_environment
from src.domain.criteria import criteria_section
from src.domain.edition import keep, pin
from src.domain.engine import run_audit, state_file
from src.domain.errors import DomainError
from src.domain.state import patch_domain_block, state_lock
from src.domain.uploads import save_upload, upload_file
from src.web.auditor_preview_entry import install as install_preview_entry
from src.web.config import Settings as WebSettings
from src.web.walk_app import create_walk_app
from src.web.walk_auth import APP_ENDPOINT, DATA_PATH, WalkSettings

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
METHODS = {
    "current": Path(os.environ["AUDIT_DATA_DIR"]),
    "processes": Path(os.environ["STAND_PROCESS_DATA_DIR"]),
}
# Собранный React-интерфейс аудитора (apps/auditor): раздаётся по /app/.
APP_DIST = Path(os.environ.get("STAND_APP_DIST") or ROOT / "apps/auditor/dist")
NAMES = {"current": "Текущая методология", "processes": "Проект оценки по процессам"}
app = Flask(__name__, static_folder=None)
app.secret_key = os.environ["STAND_SESSION_SECRET"]
app.config.update(
    MAX_CONTENT_LENGTH=40 * 1024 * 1024,
    SESSION_COOKIE_NAME="decimus_auditor_stand",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("STAND_SECURE_COOKIE", "1") == "1",
)
ACCESS_HASH = os.environ["STAND_ACCESS_HASH"]
STATE = Path(os.environ["STATE_DIR"])
META = STATE / "stand-visitors"
META.mkdir(parents=True, exist_ok=True)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False)
        tmp = f.name
    os.replace(tmp, path)


@contextmanager
def visitor_lock(sid):
    with (META / (sid + ".lock")).open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read_meta(sid):
    path = META / (sid + ".json")
    return json.loads(path.read_text()) if path.exists() else {"active": {}, "history": []}


def put_meta(sid, meta):
    write_json(META / (sid + ".json"), meta)


def authorized():
    return session.get("authorized") is True and re.fullmatch(
        r"[a-f0-9]{32}", session.get("sid", "")
    )


@app.before_request
def access():
    if request.path in (
        "/healthz", "/unlock", "/preview", "/preview/enter", "/preview/launch.js",
        "/", "/current", "/processes", "/app",
    ) or (
        request.path.startswith(("/app/", "/mini-app/"))
    ):
        return None
    if not authorized():
        return jsonify(error="Войдите на тестовый стенд."), 401
    if request.method == "POST" and request.headers.get("X-Stand-Request") != "1":
        return jsonify(error="Обновите страницу стенда."), 403
    return None


@app.after_request
def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    )
    return response


@app.errorhandler(ValueError)
@app.errorhandler(DomainError)
def bad_value(error):
    return jsonify(error=str(error)), 400


@app.get("/healthz")
def health():
    try:
        check_environment()
    except DomainError:
        return jsonify(status="unavailable", stand=True), 503
    return jsonify(status="ok", stand=True)


@app.post("/unlock")
def unlock():
    body = request.get_json(silent=True) or {}
    candidate = hashlib.sha256(str(body.get("access", "")).encode()).hexdigest()
    if not secrets.compare_digest(candidate, ACCESS_HASH):
        return jsonify(error="Неверный доступ к стенду."), 403
    session.clear()
    session.update(authorized=True, sid=secrets.token_hex(16))
    return jsonify(ok=True)


LOGIN = (HERE / "login.html").read_text()


@lru_cache(maxsize=2)
def catalogue(method):
    where = METHODS[method]
    rows = list(csv.DictReader((where / "checklist.csv").open(encoding="utf-8")))
    zones = {
        z["code"]: z["name_ru"]
        for z in csv.DictReader((where / "zones.csv").open(encoding="utf-8"))
    }
    important_file = where / "technical_checks.json"
    important = set()
    if important_file.exists():
        for check in json.loads(important_file.read_text()).get("checks", []):
            if check.get("enabled", True):
                important.update(check.get("item_codes", []))
    points, information = [], []
    for row in rows:
        levels = [v.strip() for v in row["levels"].split(";") if v.strip()]
        code = row["id"]
        if not set(levels) & {"D1", "D2", "D3"}:
            if row["kind"] == "info" or "D0" in levels:
                information.append({"code": code, "title": row["question_ru"]})
            continue
        criteria = criteria_section(where, code)
        places = re.split(r"[;,]", row["zones"]) if row["zones"] not in ("", "*") else list(zones)
        for zone in places:
            if zone not in zones:
                continue
            points.append(
                {
                    "id": code + "__" + zone,
                    "code": code,
                    "zone": zone,
                    "title": row["question_ru"],
                    "process": row["process_ru"],
                    "process_code": row["process_code"],
                    "levels": levels,
                    "criteria": criteria,
                    "criteria_hash": hashlib.sha256(criteria.encode()).hexdigest(),
                    "guidance": "",
                    "required": code in important,
                }
            )
    return {
        "points": points,
        "zones": zones,
        "information": information,
        "requirements": len({p["code"] for p in points}),
        "rows": len(rows),
        "scoring": json.loads((where / "scoring.json").read_text()),
        "method": method,
        "name": NAMES[method],
    }


@app.get("/")
@app.get("/current")
@app.get("/processes")
def index():
    if not authorized():
        return Response(LOGIN, mimetype="text/html")
    method = "processes" if request.path == "/processes" else "current"
    cat = catalogue(method)
    source = (ROOT / "prototypes/inspection-modes/index.html").read_text()
    # A top-level `open` declaration shadows the browser's window.open API.
    source = re.sub(r"(?<![\w.])open\(", "openOverlay(", source)

    def serial(value):
        return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")

    source = re.sub(
        r"^const ZONES=.*$",
        lambda _: "const ZONES=" + serial(cat["zones"]) + ";",
        source,
        flags=re.M,
    )
    source = re.sub(
        r"^const POINTS=.*$",
        lambda _: "const POINTS=" + serial([p for p in cat["points"] if p["required"]]) + ";",
        source,
        flags=re.M,
    )
    source = re.sub(
        r"^const REGULAR=.*$",
        lambda _: "const REGULAR=" + serial([p for p in cat["points"] if not p["required"]]) + ";",
        source,
        flags=re.M,
    )
    source = source.replace(
        "decimus-two-modes-ai-20261208-v2", "decimus-functional-" + method + "-v1"
    )
    source = source.replace(
        "https://decimus-demo.vasiliy-garro.workers.dev/demo/app?lang=ru",
        "/legacy/" + method + "/tg/walk",
    )
    source = source.replace('target="_blank"', 'target="_blank" data-legacy')
    config = serial(
        {"method": method, "catalogue": {k: v for k, v in cat.items() if k != "points"}}
    )
    source = source.replace("</head>", "<style>body{visibility:hidden}</style></head>")
    source = source.replace(
        "</body>",
        "<script>window.STAND="
        + config
        + ';</script><script src="/stand-assets/stand.js"></script></body>',
    )
    return Response(source, mimetype="text/html")


@app.get("/app")
def app_root():
    return redirect("/app/")


@app.get("/app/")
@app.get("/app/<path:name>")
def app_bundle(name=""):
    """Новый интерфейс: файлы бандла отдаются как есть, остальные адреса — оболочка SPA.

    Без входа оболочка заменяется формой доступа; сами файлы бандла секретов не содержат.
    """
    candidate = safe_join(str(APP_DIST), name) if name else None
    if candidate and os.path.isfile(candidate):
        return send_from_directory(APP_DIST, name)
    if "." in name.rsplit("/", 1)[-1]:
        return "", 404
    if not authorized():
        return Response(LOGIN, mimetype="text/html")
    if not (APP_DIST / "index.html").is_file():
        return Response(
            "Интерфейс не собран: выполните `npm ci && npm run build` в apps/auditor.", status=503
        )
    return send_from_directory(APP_DIST, "index.html", mimetype="text/html")


@app.get("/mini-app/<path:name>")
def mini_bundle(name):
    """Public code-only embedded shell; every API call has independent HQ authorization."""
    directory = ROOT / "apps/auditor/dist-mini"
    candidate = safe_join(str(directory), name)
    if candidate and os.path.isfile(candidate):
        return send_from_directory(directory, name)
    if "." in name.rsplit("/", 1)[-1]:
        return "", 404
    if not (directory / "index.html").is_file():
        return "", 503
    return send_from_directory(directory, "index.html", mimetype="text/html")


@app.get("/stand-assets/<name>")
def asset(name):
    if name != "stand.js":
        return "", 404
    return send_file(HERE / "stand.js", mimetype="application/javascript")


def current(sid, method, body=None):
    meta = read_meta(sid)
    active = meta["active"].get(method)
    if not active:
        raise ValueError("Сначала начните тестовую проверку.")
    if body is not None and body.get("run_id") != active["run_id"]:
        raise ValueError("Эта вкладка относится к другой проверке. Черновик оставлен в браузере.")
    return meta, active


def digest(chat):
    raw = json.loads(state_file(chat, check_environment()).read_text())
    return hashlib.sha256(
        json.dumps(
            {"meta": raw["meta"], "findings": raw["findings"], "info": raw.get("info", {})},
            sort_keys=True,
        ).encode()
    ).hexdigest()


def reconcile_legacy(active, method):
    """Refresh committed observations without discarding unclassified drafts."""
    raw = json.loads(state_file(active["chat"], check_environment()).read_text())
    points = {(p["code"], p["zone"]): p for p in catalogue(method)["points"]}
    old = active["draft"]["run"].get("records", [])
    active["draft"]["run"]["information"] = {
        code: value.get("text", "") if isinstance(value, dict) else str(value)
        for code, value in raw.get("info", {}).items()
        if code in {f["code"] for f in catalogue(method)["information"]}
    }
    pending = [r for r in old if not (r.get("analysis") or {}).get("confirmed")]
    by_number = {r.get("server_n"): r for r in old if r.get("server_n") and r not in pending}
    updated = []
    for finding in raw["findings"]:
        point = points.get((finding["qid"], finding["zone"]))
        if not point or finding["level"] not in ("D1", "D2", "D3"):
            continue
        previous = by_number.get(finding["n"], {})
        revision = int(previous.get("revision", 0)) + 1
        photos = []
        for ref in finding.get("photos", []):
            if ref not in active["uploads"]:
                active["uploads"].append(ref)
            original = next(
                (key for key, value in active.get("originals", {}).items() if value["ref"] == ref),
                None,
            )
            photos.append(
                {
                    "id": hashlib.sha256(ref.encode()).hexdigest()[:20],
                    "ref": ref,
                    "data": f"/api/{method}/photo/{original or ref}",
                    **({"original": original} if original else {}),
                }
            )
        updated.append(
            {
                "id": previous.get("id", secrets.token_hex(10)),
                "server_n": finding["n"],
                "text": finding.get("evidence", ""),
                "zone": point["zone"],
                "context": point["id"],
                "revision": revision,
                "photos": photos,
                "analysis": {
                    "item": point["id"],
                    "zone": point["zone"],
                    "level": finding["level"],
                    "repeat": bool(finding.get("repeat")),
                    "confirmed": True,
                    "revision": revision,
                    "criteria_hash": point["criteria_hash"],
                },
            }
        )
    active["draft"]["run"]["records"] = updated + pending
    if active["draft"]["run"]["mode"] == "true":
        answers = active["draft"]["run"]["answers"]
        live_ids = {r["id"] for r in updated + pending}
        for point_id, answer in list(answers.items()):
            if answer.get("type") == "issue" and answer.get("recordId") not in live_ids:
                del answers[point_id]
        for record in updated:
            answers[record["context"]] = {"type": "issue", "recordId": record["id"]}
    active["digest"] = digest(active["chat"])
    active["revision"] += 1
    active.pop("score", None)


@app.get("/api/<method>/catalogue")
def catalogue_get(method):
    """Каталог методики одним JSON: новый интерфейс получает его отдельно от HTML."""
    if method not in METHODS:
        return "", 404
    return jsonify(catalogue(method))


@app.get("/api/<method>/state")
def state_get(method):
    if method not in METHODS:
        return "", 404
    sid = session["sid"]
    with visitor_lock(sid):
        meta = read_meta(sid)
        active = meta["active"].get(method)
        if not active:
            return jsonify(state=None, history=meta["history"][-12:])
        result = dict(active)
        actual = digest(active["chat"])
        changed = actual != active.get("digest")
        if changed:
            reconcile_legacy(active, method)
            put_meta(sid, meta)
            result = dict(active)
        result["legacy_changed"] = changed
        result["actual_digest"] = active["digest"]
        return jsonify(**result, history=meta["history"][-12:])


@app.post("/api/<method>/start")
def start_run(method):
    if method not in METHODS:
        return "", 404
    body = request.get_json()
    if body.get("mode") not in ("normal", "true"):
        raise ValueError("Выберите режим обхода.")
    unit = str(body.get("unit", "")).strip()
    if not unit or len(unit) > 150:
        raise ValueError("Укажите название тестовой пиццерии.")
    sid = session["sid"]
    with visitor_lock(sid):
        meta = read_meta(sid)
        chat = 999_100_000_000 + secrets.randbelow(799_000_000)
        while state_file(chat, check_environment()).exists():
            chat += 1
        ins = start_inspection(
            chat,
            unit=unit,
            kind="planned",
            report_lang="ru",
            ui_lang="ru",
            speech_lang="ru",
            date=str(body.get("date") or "") or None,
            auditor=str(body.get("auditor", "Тестовый аудитор"))[:150],
        )
        version = keep(check_environment(), "bizdev", METHODS[method])
        patch_domain_block(
            state_file(chat, check_environment()),
            {"checklist_version": version, "auditor_stand_method": method},
        )
        draft = {
            "version": 1,
            "preferred": body["mode"],
            "key": "none",
            "logs": [],
            "draft": None,
            "run": {
                "id": ins.run_id,
                "mode": body["mode"],
                "screen": "walk",
                "tab": "walk",
                "zone": None,
                "answers": {},
                "records": [],
                "saved": False,
                "meta": {
                    "unit": unit,
                    "date": str(ins.date),
                    "auditor": str(body.get("auditor", "")),
                },
            },
        }
        active = {
            "chat": chat,
            "run_id": ins.run_id,
            "revision": 1,
            "draft": draft,
            "uploads": [],
            "digest": digest(chat),
            "finished": False,
            "method": method,
        }
        if method in meta["active"]:
            previous = meta["active"][method]
            meta["history"].append(
                {
                    "method": method,
                    "unit": previous["draft"]["run"]["meta"]["unit"],
                    "run_id": previous["run_id"],
                    "chat": previous["chat"],
                    "finished": previous["finished"],
                }
            )
        meta["active"][method] = active
        put_meta(sid, meta)
        return jsonify(**active)


def check_revision(active, body):
    if active["finished"]:
        raise ValueError(
            "Проверка уже завершена. Начните новую; сохранённый отчёт остаётся на стенде."
        )
    if body.get("revision") != active["revision"] or body.get("digest") != digest(active["chat"]):
        return False
    return True


@app.post("/api/<method>/draft")
def save_draft(method):
    body = request.get_json()
    sid = session["sid"]
    with visitor_lock(sid):
        meta, active = current(sid, method, body)
        if not check_revision(active, body):
            return jsonify(
                error="Проверка изменена в другой вкладке или в старой версии. "
                "Ваш ввод оставлен в браузере; перечитайте серверную версию."
            ), 409
        draft = body.get("state")
        if (
            not isinstance(draft, dict)
            or not isinstance(draft.get("run"), dict)
            or draft["run"].get("id") != active["run_id"]
        ):
            raise ValueError("Некорректный черновик проверки.")
        if len(draft["run"].get("records", [])) > 500:
            raise ValueError("Превышен предел 500 наблюдений одной тестовой проверки.")
        previous = {r["id"]: r for r in active["draft"]["run"].get("records", [])}
        for record in draft["run"].get("records", []):
            old = previous.get(record.get("id"), {})
            if old.get("server_n"):
                record["server_n"] = old["server_n"]
        draft["_pending"] = False
        active["draft"] = draft
        active["revision"] += 1
        put_meta(sid, meta)
        return jsonify(revision=active["revision"], digest=active["digest"])


@app.post("/api/<method>/photo")
def photo_upload(method):
    sid = session["sid"]
    with visitor_lock(sid):
        meta, active = current(sid, method)
        if active["finished"]:
            raise ValueError("Проверка завершена.")
        raw = request.get_data()
        if not raw or len(raw) > 25 * 1024 * 1024:
            raise ValueError("Допускается изображение до 25 МБ.")
        from PIL import Image

        try:
            image = Image.open(io.BytesIO(raw))
            if (
                image.format not in ("JPEG", "PNG", "WEBP")
                or image.width * image.height > 40_000_000
            ):
                raise ValueError()
            image.load()
        except Exception:
            raise ValueError("Выберите исправный JPEG, PNG или WebP до 40 мегапикселей.") from None
        original = hashlib.sha256(raw).hexdigest()
        original_path = STATE / "stand-originals" / str(active["chat"]) / original
        original_path.parent.mkdir(parents=True, exist_ok=True)
        original_path.write_bytes(raw)
        mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}[image.format]
        preview = image.convert("RGB")
        preview.thumbnail((1900, 1900))
        encoded = io.BytesIO()
        preview.save(encoded, format="JPEG", quality=90)
        ref = save_upload(encoded.getvalue(), check_environment(), owner=active["chat"])
        active.setdefault("originals", {})[original] = {"ref": ref, "mime": mime}
        if ref not in active["uploads"]:
            active["uploads"].append(ref)
        put_meta(sid, meta)
        return jsonify(
            ref=ref,
            original=original,
            data=f"/api/{method}/photo/{original}",
            id=secrets.token_hex(10),
        )


@app.get("/api/<method>/photo/<path:ref>")
def photo_view(method, ref):
    _, active = current(session["sid"], method)
    if ref in active.get("originals", {}):
        return send_file(
            STATE / "stand-originals" / str(active["chat"]) / ref,
            mimetype=active["originals"][ref]["mime"],
        )
    raw = json.loads(state_file(active["chat"], check_environment()).read_text())
    attached = {p for f in raw["findings"] for p in f.get("photos", [])}
    if ref not in active["uploads"] and ref not in attached:
        return "", 404
    return send_file(upload_file(ref, check_environment()))


def engine_score(chat):
    settings = pin(chat, check_environment())
    result = run_audit(["score", "--json"], chat_id=chat, settings=settings)
    return json.loads(result)


def commit_records(active, method, partial=False):
    settings = check_environment()
    path = state_file(active["chat"], settings)
    source = json.loads(path.read_text())
    draft = active["draft"]["run"]
    points = {p["id"]: p for p in catalogue(method)["points"]}
    all_records = draft.get("records", [])
    records = (
        [r for r in all_records if (r.get("analysis") or {}).get("confirmed")]
        if partial
        else all_records
    )
    if (
        not partial
        and draft["mode"] == "true"
        and any(p not in draft.get("answers", {}) for p in points)
    ):
        raise ValueError("В чек-листе остались пункты без ответа.")
    selected = []
    levels_by_code = {}
    for record in records:
        answer = record.get("analysis") or {}
        point = points.get(answer.get("item"))
        if (
            not point
            or not answer.get("confirmed")
            or answer.get("revision") != record.get("revision")
        ):
            raise ValueError("Проверьте пункт, класс и подтверждение каждого наблюдения.")
        if (
            answer.get("level") not in point["levels"]
            or answer.get("zone") not in catalogue(method)["zones"]
        ):
            raise ValueError("Класс или зона не соответствует выбранному пункту.")
        if answer.get("criteria_hash") != point["criteria_hash"]:
            raise ValueError("Критерии пункта изменились; прочитайте и подтвердите их заново.")
        if answer.get("zone") != point["zone"]:
            raise ValueError("Выберите пункт в фактической зоне наблюдения.")
        if not str(record.get("text", "")).strip() or not record.get("photos"):
            raise ValueError("Для нарушения нужны описание и фотография.")
        refs = [photo.get("ref") for photo in record["photos"]]
        if any(ref not in active["uploads"] for ref in refs):
            raise ValueError("Фотография не принадлежит этой тестовой проверке.")
        levels_by_code.setdefault(point["code"], set()).add(answer["level"])
        selected.append((record, answer, point, refs))
    if method == "processes" and any(len(v) > 1 for v in levels_by_code.values()):
        raise ValueError(
            "В процессной методике подтвердите единый класс пункта по всем его наблюдениям."
        )
    if not partial and draft["mode"] == "true":
        for point_id in points:
            answer = draft["answers"][point_id]
            matching = [r for r, _, p, _ in selected if p["id"] == point_id]
            if answer.get("type") == "good" and not matching:
                continue
            if answer.get("type") == "issue" and any(
                r["id"] == answer.get("recordId") for r in matching
            ):
                continue
            raise ValueError(
                "Ответ чек-листа не совпадает с внесённым наблюдением. Проверьте пункт заново."
            )
    grouped = {}
    for record, answer, point, refs in selected:
        key = (point["code"], point["zone"])
        if key in grouped and grouped[key][1]["level"] != answer["level"]:
            raise ValueError(
                "У одного пункта в одной зоне должен быть единый подтверждённый класс."
            )
        if key not in grouped:
            grouped[key] = ([], answer, point, [])
        grouped[key][0].append(record["text"])
        grouped[key][3].extend(ref for ref in refs if ref not in grouped[key][3])
    with tempfile.TemporaryDirectory(prefix=".stand-score-", dir=STATE) as temp:
        pinned = pin(active["chat"], settings)
        sandbox = replace(pinned, state_dir=Path(temp))
        target = state_file(active["chat"], sandbox)
        target.parent.mkdir(parents=True)
        originals = {(f["qid"], f["zone"]): f["n"] for f in source["findings"]}
        original_rows = {(f["qid"], f["zone"]): f for f in source["findings"]}
        next_number = max((f["n"] for f in source["findings"]), default=0) + 1
        pending_numbers = {r.get("server_n") for r in all_records if r not in records}
        source["findings"] = [
            f
            for f in source["findings"]
            if f["level"] not in ("D1", "D2", "D3") or (partial and f["n"] in pending_numbers)
        ]
        for code, text in draft.get("information", {}).items():
            if code not in {f["code"] for f in catalogue(method)["information"]}:
                raise ValueError("Неизвестное информационное поле.")
            previous_info = source.setdefault("info", {}).get(code, {})
            source["info"][code] = {
                **(previous_info if isinstance(previous_info, dict) else {}),
                "text": str(text),
            }
        write_json(target, source)
        for words, answer, point, refs in grouped.values():
            previous = original_rows.get((point["code"], point["zone"]), {})
            args = [
                "add",
                "--qid",
                point["code"],
                "--zone",
                point["zone"],
                "--level",
                answer["level"],
                "--evidence",
                "\n".join(words),
                "--comment",
                previous.get("comment", ""),
            ]
            for ref in refs:
                args += ["--photo", ref]
            if answer.get("repeat"):
                args += ["--repeat"]
            run_audit(args, chat_id=active["chat"], settings=sandbox)
        completed = json.loads(target.read_text())
        for finding in completed["findings"]:
            if finding["level"] not in ("D1", "D2", "D3"):
                continue
            number = originals.get((finding["qid"], finding["zone"]))
            if number is None:
                number = next_number
                next_number += 1
            finding["n"] = number
        write_json(target, completed)
        with state_lock(path):
            if digest(active["chat"]) != active["digest"]:
                raise ValueError("Старая версия изменила проверку. Перечитайте её перед расчётом.")
            os.replace(target, path)
    canonical = json.loads(path.read_text())["findings"]
    numbers = {(f["qid"], f["zone"]): f["n"] for f in canonical}
    for record, _, point, _ in selected:
        record["server_n"] = numbers[(point["code"], point["zone"])]
    active["digest"] = digest(active["chat"])
    return engine_score(active["chat"])


@app.post("/api/<method>/legacy-sync")
def legacy_sync(method):
    body = request.get_json()
    sid = session["sid"]
    with visitor_lock(sid):
        meta, active = current(sid, method, body)
        if not check_revision(active, body):
            return jsonify(
                error="Проверка изменилась в другой вкладке. Обновите её перед переходом."
            ), 409
        commit_records(active, method, partial=True)
        active["revision"] += 1
        put_meta(sid, meta)
        return jsonify(revision=active["revision"], digest=active["digest"])


def report_html(active, score):
    esc = html.escape
    method = active["method"]
    meta = active["draft"]["run"]["meta"]
    rows = score["by_process"].values() if method == "processes" else score["zones"].values()
    table = "".join(
        "<tr><td>"
        + esc(str(r.get("name_ru", "")))
        + "</td><td>"
        + str(r.get("weight", r.get("share", "—")))
        + "</td><td>"
        + str(r["loss"])
        + "</td></tr>"
        for r in rows
        if r.get("scored", True)
    )
    findings = []
    for finding in score["findings"]:
        images = ""
        for ref in finding.get("photos", []):
            raw = upload_file(ref, check_environment()).read_bytes()
            images += '<img src="data:image/jpeg;base64,' + base64.b64encode(raw).decode() + '">'
        findings.append(
            "<article><h3>"
            + esc(finding["level"] + " · " + finding.get("question_ru", finding["qid"]))
            + "</h3><p>"
            + esc(finding.get("evidence", ""))
            + "</p><p>"
            + esc(finding.get("comment", ""))
            + "</p><p>"
            + esc(finding.get("zone_name_ru", finding["zone"]))
            + "</p>"
            + images
            + "</article>"
        )
    information = []
    titles = {field["code"]: field["title"] for field in catalogue(method)["information"]}
    for code, value in score.get("info", {}).items():
        text = value.get("text", "") if isinstance(value, dict) else str(value)
        photos = value.get("photos", []) if isinstance(value, dict) else []
        if not text and not photos:
            continue
        pictures = "".join(
            '<img src="data:image/jpeg;base64,'
            + base64.b64encode(upload_file(ref, check_environment()).read_bytes()).decode()
            + '">'
            for ref in photos
        )
        information.append(
            "<article><h3>"
            + esc(titles.get(code, code))
            + "</h3><p>"
            + esc(text)
            + "</p>"
            + pictures
            + "</article>"
        )
    return (
        '<!doctype html><html lang="ru"><meta charset="utf-8"><style>@page{size:A4;margin:18mm;@bottom-center{content:"Тестовый стенд DECIMUS · " counter(page)}}body{font:12px Arial,sans-serif;color:#202838}h1{font-size:24px}table{width:100%;border-collapse:collapse}td,th{border:1px solid #dce3ed;padding:8px;text-align:left}article{border-top:1px solid #dce3ed;margin-top:16px;padding-top:10px;break-inside:avoid}img{max-width:230px;max-height:200px;margin:5px}.notice{background:#fff6df;padding:12px;line-height:1.5}</style><h1>'  # noqa: E501 — static HTML
        + esc(meta["unit"])
        + "</h1><p>"
        + esc(str(meta["date"]))
        + " · "
        + esc(NAMES[method])
        + '</p><p class="notice">Тестовый расчёт. Не является официальной проверкой. '
        + ("Процессные ставки и веса — проект на согласование. " if method == "processes" else "")
        + "Исправления не пересчитывают этот визит; писем и сообщений стенд не отправляет.</p><h2>"
        + str(score["pct"])
        + "% · "
        + esc(score["grade"])
        + "</h2><p>"
        + esc(score.get("grade_label_ru", ""))
        + "</p><table><tr><th>"
        + ("Процесс" if method == "processes" else "Зона")
        + "</th><th>Вес</th><th>Потеря</th></tr>"
        + table
        + "</table>"
        + "".join(findings)
        + "".join(information)
        + "</html>"
    )


def finish(active):
    score = engine_score(active["chat"])
    where = STATE / "stand-reports" / active["run_id"]
    where.mkdir(parents=True, exist_ok=True)
    markup = report_html(active, score)
    (where / "report.html").write_text(markup)
    from weasyprint import HTML

    HTML(string=markup).write_pdf(where / "report.pdf")
    active["finished"] = True
    active["draft"]["run"]["saved"] = True
    active["draft"]["_pending"] = False
    active["score"] = score
    active["revision"] += 1
    return score


@app.post("/api/<method>/score")
@app.post("/api/<method>/finish")
def calculate(method):
    body = request.get_json()
    sid = session["sid"]
    with visitor_lock(sid):
        meta, active = current(sid, method, body)
        if not check_revision(active, body):
            return jsonify(
                error="Проверка изменилась. Черновик сохранён в браузере; перечитайте сервер."
            ), 409
        score = commit_records(active, method)
        if request.path.endswith("/finish"):
            score = finish(active)
        active["score"] = score
        active["revision"] += 1
        put_meta(sid, meta)
        return jsonify(
            score=score,
            revision=active["revision"],
            digest=active["digest"],
            finished=active["finished"],
        )


@app.get("/api/<method>/report.<kind>")
def report(method, kind):
    _, active = current(session["sid"], method)
    if not active["finished"] or kind not in ("pdf", "html"):
        return "", 404
    return send_file(
        STATE / "stand-reports" / active["run_id"] / ("report." + kind),
        as_attachment=True,
        download_name="DECIMUS test " + method + "." + kind,
    )


@app.get("/api/<method>/history/<run_id>/report.pdf")
def history_report(method, run_id):
    meta = read_meta(session["sid"])
    if not any(
        h["method"] == method and h["run_id"] == run_id and h["finished"] for h in meta["history"]
    ):
        return "", 404
    return send_file(
        STATE / "stand-reports" / run_id / "report.pdf",
        as_attachment=True,
        download_name="DECIMUS test " + method + ".pdf",
    )


@lru_cache(maxsize=64)
def legacy_app(chat, method):
    legacy = create_walk_app(
        WebSettings(
            host="127.0.0.1", port=8278, tenant="HQ", ui_lang="ru", secret_key=app.secret_key
        ),
        walk_settings=WalkSettings(bot_token=None, preview_chat=chat),
    )
    original = legacy.view_functions[APP_ENDPOINT]

    @legacy.before_request
    def freeze_finished():
        if request.method == "POST" and request.path not in (
            DATA_PATH,
            "/tg/walk/photo/view",
            "/tg/walk/app",
        ):
            meta = read_meta(request.environ["stand.sid"])
            active = meta["active"][method]
            if active["finished"]:
                return jsonify(
                    error="refused", message="Тестовая проверка завершена; начните новую."
                ), 409
        return None

    def native_finish():
        body = request.get_json(silent=True) or {}
        if body.get("op") not in (
            "finish_review",
            "finish_prepare",
            "finish_submit",
            "finish_status",
        ):
            return original()
        sid = request.environ["stand.sid"]
        meta, active = current(sid, method)
        if active["draft"]["run"].get("records") and active["digest"] != digest(chat):
            reconcile_legacy(active, method)
            put_meta(sid, meta)
        if any(
            not (r.get("analysis") or {}).get("confirmed")
            for r in active["draft"]["run"].get("records", [])
        ):
            return jsonify(
                error="refused",
                message="В новой версии есть невычитанные наблюдения. Завершите их вычитку.",
            ), 409
        if active["draft"]["run"]["mode"] == "true" and any(
            p["id"] not in active["draft"]["run"]["answers"] for p in catalogue(method)["points"]
        ):
            return jsonify(
                error="refused",
                message="В режиме чек-листа остались ответы. Заполните их в новой версии.",
            ), 409
        score = engine_score(chat)
        if body["op"] in ("finish_review", "finish_prepare"):
            return jsonify(
                status="ready",
                run_id=active["run_id"],
                revision=digest(chat),
                summary={
                    "pct": score["pct"],
                    "grade": score["grade"],
                    "label": score.get("grade_label_ru", ""),
                    "total": len(score["findings"]),
                    "counts": score["counts"],
                },
                report_langs=[{"code": "ru", "label": "Русский"}],
                data=legacy.test_client()
                .post(DATA_PATH, data="", environ_overrides={"stand.sid": sid})
                .get_json(),
            )
        if body["op"] == "finish_submit":
            if (
                not body.get("confirmed")
                or body.get("run_id") != active["run_id"]
                or body.get("revision") != digest(chat)
            ):
                return jsonify(
                    error="refused", message="Проверьте актуальный итог и подтвердите его."
                ), 409
            active["digest"] = digest(chat)
            finish(active)
            put_meta(sid, meta)
        return jsonify(
            status="completed" if active["finished"] else "ready",
            data=legacy.test_client()
            .post(DATA_PATH, data="", environ_overrides={"stand.sid": sid})
            .get_json(),
        )

    legacy.view_functions[APP_ENDPOINT] = native_finish

    @legacy.after_request
    def return_link(response):
        if response.is_json:
            payload = response.get_json()
            data = payload.get("data", payload) if isinstance(payload, dict) else None
            if isinstance(data, dict) and "texts" in data:
                data["texts"]["walk.finish.native.completed"] = (
                    "Проверка завершена. PDF доступен в новой версии стенда."
                )
                if read_meta(request.environ["stand.sid"])["active"][method]["finished"]:
                    data["sealed"] = True
                response.set_data(app.json.dumps(payload))
        if request.path == "/static/walk-core.js":
            response.direct_passthrough = False
            response.set_data(
                response.get_data(as_text=True).replace(
                    'credentials: "omit"', 'credentials: "same-origin"'
                )
            )
            response.headers["Cache-Control"] = "no-store"
        if response.mimetype == "text/html":
            data = response.get_data(as_text=True)
            banner = (
                '<nav style="position:fixed;top:0;left:0;right:0;z-index:1000;background:#e8eff9;text-align:center;padding:12px;font:13px Arial"><a href="/'  # noqa: E501 — static HTML
                + method
                + '">Вернуться в новую версию</a> · '
                + NAMES[method]
                + "</nav><style>body.walk{padding-top:44px}#walk{height:calc(100svh - 44px)}"
                + ".walk-finish__body>.walk-link:last-child{display:none}</style>"
            )
            response.set_data(
                re.sub(r"(<body[^>]*>)", lambda match: match[0] + banner, data, count=1)
            )
        return response

    return legacy


install_preview_entry(app, state_dir=STATE)


def application(environ, start_response):
    req = Request(environ)
    match = re.match(r"^/legacy/(current|processes)(/.*)?$", req.path)
    if match:
        with app.request_context(environ):
            refusal = app.extensions["auditor_preview_guard"]()
            if refusal is not None:
                return app.make_response(refusal)(environ, start_response)
            if not authorized():
                return Response("Войдите на тестовый стенд.", status=401)(environ, start_response)
            sid, method = session["sid"], match[1]
        with visitor_lock(sid):
            try:
                _, active = current(sid, method)
            except ValueError:
                return Response("Сначала начните проверку в новой версии.", status=409)(
                    environ, start_response
                )
            environ["stand.sid"] = sid
            environ["SCRIPT_NAME"] = "/legacy/" + method
            environ["PATH_INFO"] = match[2] or "/tg/walk"
            return list(legacy_app(active["chat"], method)(environ, start_response))
    return app(environ, start_response)
