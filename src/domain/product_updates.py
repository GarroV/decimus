"""Published product releases: stable ids and translated content, no build-SHA releases.

The deployment publishes an explicit allowlist only after the corresponding data
is available. Content is safe for any signed-in account; methodology details are
selected separately by its existing access contract.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

PUBLISHED_VAR = "PRODUCT_UPDATES_PUBLISHED"
CATALOG = Path(__file__).with_name("product_updates.json")


@dataclass(frozen=True)
class Release:
    id: str
    date: str
    texts: dict[str, dict[str, str]]
    checklist: str | None = None

    def text(self, key: str, lang: str) -> str:
        return self.texts.get(lang, self.texts["en"]).get(key, self.texts["en"][key])


def catalog() -> tuple[Release, ...]:
    """Newest releases first; translations fall back to English."""
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    return tuple(Release(**row) for row in rows)


def published() -> tuple[Release, ...]:
    ids = {part.strip() for part in os.environ.get(PUBLISHED_VAR, "").split(",") if part.strip()}
    return tuple(row for row in catalog() if row.id in ids)
