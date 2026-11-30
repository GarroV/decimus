"""Human-readable actor names for inspection cards; stored audit actors stay unchanged."""

import logging

from src.db import auditor_card
from src.db.errors import DbError

log = logging.getLogger(__name__)


def actor_label(actor: str) -> str:
    """Web account display name, login fallback, or the original non-web actor."""
    if not actor.startswith("web:"):
        return actor
    login = actor.removeprefix("web:")
    try:
        name = auditor_card.display_name_by_login(login)
    except DbError:
        log.warning("Inspection actor name unavailable; displaying login")
        return login
    return name or login
