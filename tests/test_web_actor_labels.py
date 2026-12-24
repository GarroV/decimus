"""Acceptance labels resolve names without changing stored actor identifiers."""

import pytest

from src.db.errors import DbError
from src.web import actor_labels


@pytest.mark.parametrize(
    "name,expected", [("Иван Петров", "Иван Петров"), ("", "ivan"), ("  ", "ivan")]
)
def test_web_actor_uses_display_name(monkeypatch, name, expected):
    monkeypatch.setattr(
        actor_labels.auditor_card, "display_name_by_login", lambda login: name.strip() or None
    )
    assert actor_labels.actor_label("web:ivan") == expected


def test_other_actors_and_missing_account_keep_their_identifiers(monkeypatch):
    monkeypatch.setattr(actor_labels.auditor_card, "display_name_by_login", lambda login: None)
    assert actor_labels.actor_label("web:former") == "former"
    assert actor_labels.actor_label("mcp:auditor") == "mcp:auditor"
    assert actor_labels.actor_label("tg:123") == "tg:123"


def test_database_failure_preserves_card(monkeypatch):
    def unavailable(login):
        raise DbError("offline")

    monkeypatch.setattr(actor_labels.auditor_card, "display_name_by_login", unavailable)
    assert actor_labels.actor_label("web:ivan") == "ivan"
