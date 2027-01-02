"""Task-owned synthetic stand, no real identities or model requests. Not installed."""

import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, "/app")

from flask import Flask, request, send_from_directory

from src.db.oversight import PostgresStore
from src.domain.oversight import Actor, Refused, Snapshot, Source
from src.web.walk_oversight import Ports, install

app = Flask(__name__)
snapshot = Snapshot(
    Source("HQ", "run-160", "record-1", "rev-1", "edition-1", "synthetic-text-1"),
    "Synthetic persisted observation",
    frozenset({"CLN01"}),
)
queue = []


@contextmanager
def guard(who, run, record):
    if who != 1 or run != "run-160" or record != "record-1":
        raise Refused("forbidden", 403)
    yield Actor("HQ", "synthetic-task-reviewer", True, True), snapshot


def identify(*args, **kwargs):
    return 1 if request.headers.get("X-Synthetic-Actor") == "oversight-task-only" else ("", 401)


ports = Ports(
    PostgresStore("postgresql://oversight_actor@decimus-oversight-1231-pg/oversight"),
    guard,
    lambda work: queue.append(work) is None,
    lambda *args: {
        "coverage": "checked",
        "suggestions": [{"code": "CLN01", "wording": "Synthetic observation for human review"}],
    },
    policy=lambda *args: True,
    dictionary_version=lambda _: "dictionary-1",
)
service = install(app, None, "en", identify, None, ports=ports)
service.after_save(1, "run-160", "record-1")
for job in queue:
    job()


def static_file(path="index.html"):
    return send_from_directory(Path("/fixture/dist"), path)


app.add_url_rule("/", view_func=static_file, defaults={"path": "index.html"})
app.add_url_rule("/<path:path>", endpoint="fixture_static_path", view_func=static_file)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8268)  # noqa: S104 — isolated task container
