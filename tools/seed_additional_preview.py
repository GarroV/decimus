"""Seed only the dedicated internal-checklist stand, never production."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_open_demo import _accounts, _bind_partner, _walk

from src.db.space import SYSTEM_SPACE, acting_space
from src.domain.tenants import HQ_TENANT


def main() -> None:
    from psycopg.conninfo import conninfo_to_dict

    params = conninfo_to_dict(os.environ["DATABASE_ADMIN_URL"])
    if (
        os.environ.get("WEB_DEMO") != "1"
        or params.get("dbname") != "additional"
        or params.get("host") != "db"
    ):
        raise RuntimeError("Dedicated additional preview only")
    with acting_space(SYSTEM_SPACE):
        _bind_partner(os.environ["DATABASE_ADMIN_URL"])
        _accounts()
    with acting_space(HQ_TENANT):
        _walk(None)
    print("Preview accounts and ordinary miniapp seeded")


if __name__ == "__main__":
    main()
