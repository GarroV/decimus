"""Validate and install a separate checklist bundle without changing the production default.

Run as ``python -m tools.import_checklist_bundle --help``. Dry-run is the default.
Only the canonical registry/edit/publish operations write the selected checklist.
``--install --draft-only`` stores a reviewed draft without publishing or enabling it.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import stat
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from src.domain.checklist_store import (
    ACTIVE,
    CURRENT_LINK,
    DEFAULT_CODE,
    DRAFT,
    VERSIONS_DIR,
    Store,
    applied,
    published_edition,
    read_meta,
)
from src.domain.config import DATA_FILES, REQUIRED_DATA_FILES
from src.domain.errors import DomainError
from src.domain.technical import manifest as technical_manifest
from src.domain.version import VERSION_FILE, compose, fingerprint, published
from src.mcp import checklist, checklists
from src.mcp.checklist_layout import check_slug
from src.mcp.errors import ChecklistError

BUNDLE_FILES = (*DATA_FILES, VERSION_FILE)


class BundleError(ValueError):
    """A bundle or registry is unsafe to import; no private source text is exposed."""


@dataclass(frozen=True)
class DefaultSnapshot:
    """Production pointers and exact methodology content protected by the import."""

    applied: tuple[str, str] | None
    root_link: str | None
    default_link: str | None
    live_target: str
    live_bytes: Mapping[str, bytes]
    default_bytes: Mapping[str, bytes]
    fingerprint: str


def _bytes(directory: Path) -> dict[str, bytes]:
    return {
        name: (directory / name).read_bytes()
        for name in BUNDLE_FILES
        if (directory / name).is_file()
    }


def default_snapshot(store: Store) -> DefaultSnapshot:
    """Read only: never bootstrap or migrate a store while checking its default."""
    pair = applied(store.root)
    root_link = store.root / CURRENT_LINK
    target = store.root / pair[0] / pair[1] / CURRENT_LINK if pair else root_link
    return DefaultSnapshot(
        applied=pair,
        root_link=os.readlink(root_link) if root_link.is_symlink() else None,
        default_link=os.readlink(target) if target.is_symlink() else None,
        live_target=str(store.live.resolve()),
        live_bytes=_bytes(store.live),
        default_bytes=_bytes(target),
        fingerprint=fingerprint(target, DATA_FILES) if target.is_dir() else "",
    )


def _read_bundle(source: Path) -> dict[str, bytes]:
    if source.is_symlink() or not source.is_dir():
        raise BundleError("Bundle must be a real directory, not a symlink")
    unexpected = {path.name for path in source.iterdir()} - set(BUNDLE_FILES)
    if unexpected:
        raise BundleError("Bundle contains files outside the edition contract")
    content = {}
    for name in BUNDLE_FILES:
        path = source / name
        if not path.exists() and not path.is_symlink():
            continue
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise BundleError("Bundle entries must be regular files")
                content[name] = stream.read()
        except OSError as exc:
            raise BundleError("Bundle contains an unreadable file or symlink") from exc
    if not set(REQUIRED_DATA_FILES) <= set(content):
        raise BundleError("Bundle is missing required edition files")
    return content


def _copy(content: Mapping[str, bytes], candidate: Path) -> None:
    for name in BUNDLE_FILES:
        path = candidate / name
        if name in content:
            path.write_bytes(content[name])
        elif path.exists():
            path.unlink()


def import_bundle(
    source: Path,
    store: Store,
    *,
    name_ru: str,
    name_en: str,
    tenant: str,
    install: bool = False,
    draft_only: bool = False,
    replace_existing: bool = False,
    version_name: str | None = None,
    day: date | None = None,
) -> dict[str, object]:
    """Prevalidate immutable bytes, then install under a non-default registry code.

    Draft-only imports may target only a new or already inactive draft checklist.
    If an operation fails after create, its draft remains visible for recovery.
    Neither failure nor success may move or rewrite the applied methodology.
    """
    check_slug(store.space, что="Код пространства")
    check_slug(store.code, что="Код чек-листа")
    if not name_ru.strip() or not name_en.strip() or not tenant.strip():
        raise BundleError("Both display names and an actor are required")
    if store.code == DEFAULT_CODE or applied(store.root) == (store.space, store.code):
        raise BundleError("The default/applied checklist cannot be an import target")
    if (store.root / store.space).is_symlink() or store.home.is_symlink():
        raise BundleError("Registry target cannot be a symlink")
    content = _read_bundle(source)
    with tempfile.TemporaryDirectory(prefix="checklist-bundle-") as temporary:
        candidate = Path(temporary)
        _copy(content, candidate)
        original = published(candidate)
        name = version_name or (original[0] if original else None)
        when = day or (date.fromisoformat(original[1]) if original else None)
        if name is None or when is None:
            raise BundleError("Supply version name and day, or include version metadata")
        name = checklist._check_name(name)
        (candidate / VERSION_FILE).write_text(f"{name} {when.isoformat()}\n", encoding="utf-8")
        if checklist._engine_accepts(candidate, when) is not None:
            raise BundleError("Bundle rejected by engine validation/init/score")
        technical_manifest(candidate)
        with (candidate / "checklist.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        scored = sum(
            bool(set(row.get("levels", "").replace(",", ";").split(";")) & {"D1", "D2", "D3"})
            and row.get("kind", "violation") == "violation"
            for row in rows
        )
        if not scored:
            raise BundleError("Bundle has no scored violation items")
        version = compose(candidate, DATA_FILES)
        frozen = _bytes(candidate)
    result: dict[str, object] = {
        "status": "validated",
        "space": store.space,
        "code": store.code,
        "version": version,
        "items": len(rows),
        "scored_items": scored,
        "installed": False,
        "draft_only": draft_only,
        "published": False,
        "production_default_changed": False,
    }
    # Reading existing state must never invoke bootstrap for a new code.
    existing = read_meta(store)
    if draft_only and existing and (existing.state != DRAFT or existing.in_bot is True):
        raise BundleError("Draft-only import requires a new or inactive draft checklist")
    current = (
        (checklist.tip_version(store) if draft_only else published_edition(store))
        if existing
        else None
    )
    identical = bool(current and _bytes(store.home / VERSIONS_DIR / current) == frozen)
    if existing and not identical and not replace_existing:
        raise BundleError("Existing checklist differs; explicit --replace-existing is required")
    if store.home.exists() and existing is None:
        raise BundleError("Target exists without registry metadata; inspect it before retrying")
    if not install:
        return {**result, "status": "unchanged" if identical else "validated"}
    before = default_snapshot(store)
    if before.applied is None or not before.default_bytes:
        raise BundleError("Initialize the default registry separately before importing a new set")
    configured = os.environ.get("MCP_CHECKLIST_STORE")
    if configured and Path(configured).expanduser().resolve() != store.root.resolve():
        raise BundleError("The configured checklist store differs from the requested store")
    try:
        if not identical:
            if existing is None:
                checklists.create(
                    store, tenant=tenant, name_ru=name_ru, name_en=name_en, today=when
                )
            base = checklist.tip_version(store)

            def mutate(directory: Path, _holder: Path) -> tuple[None, str]:
                _copy(frozen, directory)
                return None, "Validated bundle copied"

            outcome = checklist.apply_edit(
                store,
                tenant=tenant,
                tool="import_checklist_bundle",
                mutate=mutate,
                base=base,
                expected_version=base,
                version_name=name,
                today=when,
            )
            if not outcome.accepted or outcome.version is None:
                raise BundleError("Import rejected after create; inspect the retained draft")
            if outcome.version != version:
                raise BundleError("Imported edition differs from the validated bundle")
            if not draft_only:
                checklist.publish(
                    store,
                    tenant=tenant,
                    version=outcome.version,
                    expected_current=published_edition(store),
                )
        if not draft_only:
            meta = read_meta(store)
            if meta is None or meta.state != ACTIVE:
                checklists.set_state(store, tenant=tenant, state=ACTIVE)
            meta = read_meta(store)
            if meta is None or meta.in_bot is not True:
                checklists.set_bot_access(store, tenant=tenant, on=True)
    except Exception:
        if not draft_only and existing is None and read_meta(store) is not None:
            # A new failed import is visible but cannot be selected for inspections.
            checklists.set_state(store, tenant=tenant, state=DRAFT)
        raise
    finally:
        if default_snapshot(store) != before:
            raise BundleError("Production default changed during import; inspect concurrent writes")
    return {
        **result,
        "status": "unchanged" if identical else ("staged" if draft_only else "installed"),
        "installed": True,
        "published": not draft_only,
        "default_fingerprint": before.fingerprint,
        "bundle_sha256": hashlib.sha256(b"".join(frozen.values())).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--live", type=Path, required=True)
    parser.add_argument("--space", default="hq")
    parser.add_argument("--code", required=True)
    parser.add_argument("--name-ru", required=True)
    parser.add_argument("--name-en", required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--version-name")
    parser.add_argument("--day", type=date.fromisoformat)
    parser.add_argument("--install", action="store_true")
    parser.add_argument(
        "--draft-only",
        action="store_true",
        help="With --install, retain an unpublished draft; never enable it for inspections",
    )
    parser.add_argument("--replace-existing", action="store_true")
    args = parser.parse_args()
    try:
        result = import_bundle(
            args.bundle,
            Store(args.store, args.live, args.space, args.code),
            name_ru=args.name_ru,
            name_en=args.name_en,
            tenant=args.actor,
            install=args.install,
            draft_only=args.draft_only,
            replace_existing=args.replace_existing,
            version_name=args.version_name,
            day=args.day,
        )
    except (BundleError, ChecklistError, DomainError, ValueError, OSError):
        print(
            json.dumps(
                {
                    "status": "refused",
                    "installed": False,
                    "next_step": "Inspect validation or retained draft; default is protected",
                }
            )
        )
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
