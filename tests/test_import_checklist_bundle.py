"""Separate registry imports validate real engine flows and preserve the applied edition."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from mcp_checklist_harness import build_edition, build_methodology

from src.domain.checklist_store import ACTIVE, DRAFT, Store, published_edition, read_meta
from src.mcp import checklist
from tools.import_checklist_bundle import BundleError, default_snapshot, import_bundle


@pytest.fixture
def store(tmp_path, monkeypatch):
    base = Store(tmp_path / "store", build_methodology(tmp_path / "live"))
    monkeypatch.setenv("MCP_CHECKLIST_STORE", str(base.root))
    checklist.current_version(base)
    return replace(base, code="new-set")


@pytest.fixture
def bundle(tmp_path):
    path = tmp_path / "bundle"
    build_edition(path, name="new-set", day="2026-12-14")
    return path


def run(bundle, store, **kwargs):
    return import_bundle(
        bundle, store, name_ru="Новый набор", name_en="New set", tenant="test-import", **kwargs
    )


def test_dry_run_leaves_registry_and_default_untouched(bundle, store):
    before = default_snapshot(store)
    result = run(bundle, store)
    assert result["status"] == "validated" and not result["installed"]
    assert not store.home.exists()
    assert default_snapshot(store) == before


def test_two_sets_and_idempotent_import_preserve_old_bytes(bundle, store):
    before = default_snapshot(store)
    first = run(bundle, store, install=True)
    assert first["installed"] and first["status"] == "installed"
    assert first["version"] == published_edition(store)
    meta = read_meta(store)
    assert meta and meta.state == ACTIVE and meta.in_bot is True
    versions = set((store.home / "versions").iterdir())
    again = run(bundle, store, install=True)
    assert again["status"] == "unchanged"
    assert set((store.home / "versions").iterdir()) == versions
    assert default_snapshot(store) == before


def test_draft_only_stores_idempotently_without_publication_or_activation(
    bundle, store, monkeypatch
):
    from src.mcp import checklists

    before = default_snapshot(store)

    def forbidden(*args, **kwargs):
        pytest.fail("Draft-only import attempted publication or activation")

    monkeypatch.setattr(checklist, "publish", forbidden)
    monkeypatch.setattr(checklists, "set_state", forbidden)
    monkeypatch.setattr(checklists, "set_bot_access", forbidden)
    first = run(bundle, store, install=True, draft_only=True)
    assert first["status"] == "staged" and first["installed"]
    assert first["draft_only"] is True and first["published"] is False
    assert checklist.tip_version(store) == first["version"]
    assert published_edition(store) != first["version"]
    meta = read_meta(store)
    assert meta and meta.state == DRAFT and meta.in_bot is not True
    published = published_edition(store)
    versions = set((store.home / "versions").iterdir())
    again = run(bundle, store, install=True, draft_only=True)
    assert again["status"] == "unchanged" and again["published"] is False
    assert set((store.home / "versions").iterdir()) == versions
    assert published_edition(store) == published
    assert default_snapshot(store) == before


def test_draft_only_refuses_active_checklist_without_demoting_it(bundle, store):
    first = run(bundle, store, install=True)
    before = default_snapshot(store)
    meta = read_meta(store)
    with pytest.raises(BundleError, match="inactive draft"):
        run(bundle, store, install=True, draft_only=True, replace_existing=True)
    assert read_meta(store) == meta
    assert published_edition(store) == first["version"]
    assert default_snapshot(store) == before


def test_invalid_bundle_does_not_create_registry_entry(bundle, store):
    before = default_snapshot(store)
    scoring = bundle / "scoring.json"
    cfg = json.loads(scoring.read_text())
    cfg["scoring_model"] = "process_proposal_20261201"
    cfg["process_weights"] = {"P": 5}
    scoring.write_text(json.dumps(cfg))
    with pytest.raises(BundleError, match="rejected by engine"):
        run(bundle, store, install=True)
    assert not store.home.exists()
    assert default_snapshot(store) == before


@pytest.mark.parametrize("code", ["../escape", "/absolute/escape", "new/set", "bizdev"])
def test_unsafe_or_default_codes_are_refused(bundle, store, code):
    before = default_snapshot(store)
    with pytest.raises((BundleError, checklist.ChecklistError)):
        run(bundle, replace(store, code=code), install=True)
    assert default_snapshot(store) == before


def test_symlink_file_and_symlink_target_are_refused(bundle, store, tmp_path):
    actual = tmp_path / "actual.json"
    actual.write_bytes((bundle / "scoring.json").read_bytes())
    (bundle / "scoring.json").unlink()
    (bundle / "scoring.json").symlink_to(actual)
    with pytest.raises(BundleError, match="symlink"):
        run(bundle, store, install=True)
    assert not store.home.exists()
    (bundle / "scoring.json").unlink()
    (bundle / "scoring.json").write_bytes(actual.read_bytes())
    store.home.symlink_to(store.live, target_is_directory=True)
    with pytest.raises(BundleError, match="symlink"):
        run(bundle, store, install=True)


def test_existing_code_requires_explicit_replacement(bundle, store):
    first = run(bundle, store, install=True)
    before = default_snapshot(store)
    path = bundle / "criteria.md"
    path.write_text(path.read_text().replace("слой грязи", "стойкий слой грязи"))
    with pytest.raises(BundleError, match="replace-existing"):
        run(bundle, store, install=True)
    assert published_edition(store) == first["version"]
    second = run(bundle, store, install=True, replace_existing=True)
    assert second["version"] != first["version"]
    assert default_snapshot(store) == before


def test_failure_after_create_keeps_visible_draft_and_default(bundle, store, monkeypatch):
    before = default_snapshot(store)

    def fail(*args, **kwargs):
        raise BundleError("simulated storage failure")

    monkeypatch.setattr(checklist, "apply_edit", fail)
    with pytest.raises(BundleError, match="storage failure"):
        run(bundle, store, install=True)
    meta = read_meta(store)
    assert meta and meta.state == DRAFT and meta.in_bot is not True
    assert default_snapshot(store) == before


def test_failure_after_activation_returns_new_set_to_draft(bundle, store, monkeypatch):
    before = default_snapshot(store)
    publish = checklist.publish

    def fail(*args, **kwargs):
        publish(*args, **kwargs)
        raise BundleError("simulated post-publication failure")

    monkeypatch.setattr(checklist, "publish", fail)
    with pytest.raises(BundleError, match="post-publication failure"):
        run(bundle, store, install=True)
    assert read_meta(store).state == DRAFT
    assert default_snapshot(store) == before
