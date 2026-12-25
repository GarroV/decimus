"Explicit PostgreSQL/vault effect adapter. No network, file moves or paid probes."

import hashlib
import os
import re
from pathlib import Path
from typing import Any, cast

from psycopg.types.json import Jsonb

from src.domain.space_limits import DEFAULTS
from src.domain.space_merge import Policy, Preview, conflicts

from . import secret_crypto, service_keys
from .errors import AccessError
from .web_access import _managing


def artifacts(target: str, source: str) -> dict[str, Any]:
    """Keep namespaces intact; custom source methodologies require explicit resolution.

    Historical files are never moved or rewritten. The first supported operation
    consolidates spaces that use the shared HQ methodology. A custom source
    namespace (even with disjoint codes) blocks rather than losing addressability.
    """
    for code in (target, source):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,31}", code) or code.upper() in {"HQ", "TEST"}:
            raise AccessError("invalid_spaces")
    if target == source:
        raise AccessError("invalid_spaces")
    root = os.environ.get("MCP_CHECKLIST_STORE", "")
    manifest: list[tuple[str, str]] = []
    problems: list[str] = []
    if root:
        base = Path(root)
        source_home = base / source.lower()
        if source_home.is_symlink() or (source_home.exists() and any(source_home.iterdir())):
            problems.append("source_methodology")
        for code in (target, source, "HQ"):
            home = base / code.lower()
            if home.is_symlink():
                problems.append("source_methodology")
                continue
            if home.exists():
                for path in sorted(home.rglob("*")):
                    if path.is_symlink():
                        manifest.append((str(path.relative_to(base)), os.readlink(path)))
                    elif path.is_file():
                        manifest.append(
                            (
                                str(path.relative_to(base)),
                                hashlib.sha256(path.read_bytes()).hexdigest(),
                            )
                        )
    return {"spaces": [target, source], "manifest": manifest, "conflicts": problems}


def preview(token: str, target: str, source: str, policy: Policy) -> Preview:
    files = artifacts(target, source)
    with _managing("preview space merge") as conn:
        conn.execute("set local statement_timeout='30s'")
        row = conn.execute(
            "select space_merge_preview(%s,%s,%s,%s,%s)",
            (token, target, source, Jsonb(policy.data()), Jsonb(files)),
        ).fetchone()
    if row is None:
        raise AccessError("preview_unavailable")
    state = cast(Preview, row[0])
    for limit in state["limits"]:
        if not limit["stored"]:
            limit["inspections_per_unit"] = DEFAULTS.inspections_per_unit
            limit["monthly_spend_usd"] = str(DEFAULTS.monthly_spend_usd)
    state["conflicts"] = conflicts(state, files)
    return state


def confirm(token: str, ticket: str, target: str, source: str) -> str:
    files = artifacts(target, source)
    changed: list[str] = []
    with _managing("consolidate spaces") as conn:
        conn.execute("set local lock_timeout='5s'")
        conn.execute("set local statement_timeout='30s'")
        row = conn.execute(
            "select space_merge_lock(%s,%s,%s)", (token, ticket, Jsonb(files))
        ).fetchone()
        if row is None:
            raise AccessError("preview_unavailable")
        state = row[0]
        if state.get("done"):
            return str(state["target"])
        if conflicts(state, files):
            raise AccessError("merge_conflicts")
        target, source = state["target"], state["source"]
        selected = state["policy"]["key"]
        destination = "model_key." + target
        old_name = "model_key." + source
        if selected == "none":
            conn.execute("delete from vault.secrets where name=%s", (destination,))
        elif selected == "source":
            secret = conn.execute(
                "select ciphertext,provider from vault.secrets where name=%s", (old_name,)
            ).fetchone()
            if secret is None:
                raise AccessError("missing_key")
            value = secret_crypto.decrypt(old_name, bytes(secret[0]))
            service_keys.write_in(conn, {destination: value}, provider=secret[1], by="space-merge")
        conn.execute("delete from vault.secrets where name=%s", (old_name,))
        row = conn.execute("select space_merge_finish_locked(%s,%s)", (token, ticket)).fetchone()
        if row is None:
            raise AccessError("merge_failed")
        result = str(row[0])
        changed.extend((destination, old_name))
    for name in changed:
        service_keys._forget(name)
    return result
