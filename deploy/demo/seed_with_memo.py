"""Existing demo reset only: keep original seed behavior and append selected RU memo."""

import runpy
import secrets
import sys

from src.db.space import SYSTEM_SPACE, acting_space
from src.db.web_access import create_account, find_by_login
from src.domain.demo import DEMO_ROLES

sys.path.insert(0, "/app/tools")
seed = runpy.run_path("/app/tools/seed_open_demo.py", run_name="decimus_original_demo_seed")


def ensure_accounts():
    """Allow recovery of an interrupted seed without replacing existing credentials."""
    for role in DEMO_ROLES:
        current = find_by_login(role.login)
        if current is None:
            create_account(
                role.login, tenant=role.tenant, password=secrets.token_urlsafe(24), role=role.role
            )
        elif current.tenant != role.tenant or current.role != role.role:
            raise RuntimeError("Existing demo account scope differs; refusing replacement")


# The original seed is unchanged; only its account-creation callback is resumable.
seed["seed"].__globals__["_accounts"] = ensure_accounts

with acting_space(SYSTEM_SPACE):
    result = seed["seed"]()
if result != 0:
    raise RuntimeError("Demo seed failed")
memo = runpy.run_path("/app/approved-demo-memo.py", run_name="approved_demo_memo")
memo["prepare"](True, reset=True)
