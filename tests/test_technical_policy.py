"""Two reviewed checklist policies coexist without enabling older unreviewed visits."""

from __future__ import annotations

import pytest

from src.domain.technical_policy import policy_allowed


def test_allowlist_preserves_both_reviewed_policies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TECHNICAL_COMPLETION_POLICY", "important-v1, process-2026")
    assert policy_allowed("important-v1")
    assert policy_allowed("process-2026")
    assert not policy_allowed("old-unreviewed")
    assert not policy_allowed(None)


def test_empty_restriction_and_empty_names_are_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TECHNICAL_COMPLETION_POLICY", raising=False)
    assert policy_allowed(None)
    monkeypatch.setenv("TECHNICAL_COMPLETION_POLICY", ", ,")
    assert not policy_allowed(None)
    assert not policy_allowed("important-v1")
