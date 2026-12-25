"""Reset callback preserves the seed's service scope and existing demo credentials."""

import runpy
from types import SimpleNamespace

import pytest

from src.db import web_access
from src.db.space import SYSTEM_SPACE, current_space
from src.domain.demo import DEMO_ROLES


@pytest.mark.parametrize("existing", [True, False])
def test_seed_scope_accounts_and_memo_callback(monkeypatch, existing):
    roles = {r.login: r for r in DEMO_ROLES}
    created, calls = [], []
    monkeypatch.setattr(
        web_access,
        "find_by_login",
        lambda login: (
            SimpleNamespace(tenant=roles[login].tenant, role=roles[login].role)
            if existing
            else None
        ),
    )
    monkeypatch.setattr(web_access, "create_account", lambda login, **kwargs: created.append(login))
    scope = {"current_space": current_space, "SYSTEM_SPACE": SYSTEM_SPACE, "calls": calls}
    exec(  # noqa: S102 — fixed synthetic test function, no external input
        "def seed():\n assert current_space()==SYSTEM_SPACE\n _accounts()\n"
        " calls.append('seed')\n return 0",
        scope,
    )

    def memo(apply, reset):
        assert apply and reset and current_space() is None
        calls.append("memo")

    original = runpy.run_path
    monkeypatch.setattr(
        runpy,
        "run_path",
        lambda path, **kwargs: (
            {"seed": scope["seed"]} if path.endswith("seed_open_demo.py") else {"prepare": memo}
        ),
    )
    original("deploy/demo/seed_with_memo.py")
    assert calls == ["seed", "memo"]
    assert len(created) == (0 if existing else len(DEMO_ROLES))
