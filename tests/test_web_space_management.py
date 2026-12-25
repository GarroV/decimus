"""HTTP/render checks, including no-JS forms and the nearest refusal cases."""

import re

import pytest
from test_web_users_scope import база  # noqa: F401
from web_harness import СВОЙ, войти, подменить_двери, собрать

from src.db import space_creation, space_merge
from src.web import partner_spaces


@pytest.fixture
def management(monkeypatch, request):
    request.getfixturevalue("база")

    def login(tenant, role):
        подменить_двери(monkeypatch, tenant=tenant, role=role)
        client = собрать(tenant="HQ").test_client()
        assert войти(client).status_code == 302
        return client

    return login


@pytest.mark.parametrize(
    "tenant,role", [("HQ", "superadmin"), ("HQ", "admin"), ("GE", "admin"), ("HQ", "control")]
)
def test_unified_management_render_and_narrow_scope(management, tenant, role):
    client = management(tenant, role)
    response = client.get("/administration?lang=en")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    if role == "control":
        assert "tab=spaces" not in html
        assert "vika@mail.example" in html and "gia@mail.example" not in html
    elif tenant == "GE":
        assert "gia@mail.example" in html and "aramayis@mail.example" not in html
        assert "All people" not in html and "Merge with another" not in html
    else:
        assert "Spaces &amp; access" in html and "All people" in html
    if role == "admin":
        assert 'name="countries"' not in html


def test_country_form_no_js_tampered_post_and_server_name(management, monkeypatch):
    client = management("HQ", "admin")
    html = client.get("/administration?tab=spaces&add_space=1&lang=en").get_data(as_text=True)
    assert 'name="countries"' in html
    assert 'name="code"' not in html and 'name="name"' not in html
    calls = []

    def create(country):
        calls.append(country)
        if country != "RS":
            raise space_creation.CountrySpaceError("country_invalid")
        return partner_spaces.SpaceRow("RS", "Serbia", ("RS",), 0)

    monkeypatch.setattr(space_creation, "create", create)
    assert (
        client.post(
            "/users/spaces/add",
            data={"countries": "RS", "code": "HQ", "name": "tampered"},
            headers={"Origin": СВОЙ},
        ).status_code
        == 200
    )
    assert calls == ["RS"]
    assert (
        client.post(
            "/users/spaces/add", data={"countries": "HQ"}, headers={"Origin": СВОЙ}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/users/spaces/countries",
            data={"code": "GE", "countries": "RS"},
            headers={"Origin": СВОЙ},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/country/RS/settings/space", data={"space": "GE"}, headers={"Origin": СВОЙ}
        ).status_code
        == 403
    )
    unknown = client.get("/administration?tab=spaces&add_space=1&lang=unknown").get_data(
        as_text=True
    )
    assert '<html lang="en">' in unknown and "Choose a country" in unknown


def test_merge_preview_confirm_csrf_and_role(management, monkeypatch):
    client = management("HQ", "superadmin")
    response = client.get("/administration?tab=spaces&space_code=GE&merge=1&lang=en")
    assert response.status_code == 200
    csrf = re.search('name="csrf" value="([^"]+)"', response.get_data(as_text=True)).group(1)
    plan = {
        "ticket": "ticket",
        "target": "GE",
        "source": "AM",
        "countries": ["GE", "AM"],
        "people": [],
        "inspections": 1,
        "keys": [{"tenant": "AM", "last4": "1234", "provider": "anthropic"}],
        "limits": [],
        "unit_usage": [],
        "usage": [],
        "policy": {"key": "source", "inspections": 5, "spend": "50"},
        "conflicts": [],
    }
    monkeypatch.setattr(space_merge, "preview", lambda *args: plan)
    calls = []
    monkeypatch.setattr(space_merge, "confirm", lambda *args: calls.append(args) or "GE")
    data = {"target": "GE", "source": "AM", "key": "source", "inspections": "5", "spend": "50"}
    assert (
        client.post("/users/spaces/merge/preview", data=data, headers={"Origin": СВОЙ}).status_code
        == 403
    )
    data["csrf"] = csrf
    response = client.post(
        "/users/spaces/merge/preview?lang=en", data=data, headers={"Origin": СВОЙ}
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "entire combined team" in html and "anthropic" in html and "1234" in html
    confirm = {
        "target": "GE",
        "source": "AM",
        "ticket": "ticket",
        "csrf": csrf,
        "direction": "AM → GE",
        "accept": "yes",
    }
    assert (
        client.post(
            "/users/spaces/merge/confirm",
            data=confirm,
            headers={"Origin": "https://foreign.example"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/users/spaces/merge/confirm", data=confirm, headers={"Origin": СВОЙ}
        ).status_code
        == 303
    )
    assert len(calls) == 1
    client = management("HQ", "admin")
    assert (
        client.post("/users/spaces/merge/preview", data=data, headers={"Origin": СВОЙ}).status_code
        == 403
    )
    assert (
        client.post(
            "/users/spaces/merge/confirm", data=confirm, headers={"Origin": СВОЙ}
        ).status_code
        == 403
    )


def test_old_space_link_resolves_only_with_destination_access(management, monkeypatch):
    from src.db import spaces

    monkeypatch.setattr(spaces, "merged_target", lambda code: "GE")
    client = management("GE", "admin")
    response = client.get("/administration?tab=spaces&space_code=OLD")
    assert response.status_code == 302 and "space_code=GE" in response.headers["Location"]
    monkeypatch.setattr(spaces, "merged_target", lambda code: "AM")
    assert client.get("/administration?tab=spaces&space_code=OLD").status_code == 404


def test_only_superadmin_can_attach_a_free_country(management):
    client = management("HQ", "superadmin")
    response = client.post(
        "/country/RS/settings/space", data={"space": "GE"}, headers={"Origin": СВОЙ}
    )
    assert response.status_code == 302 and "saved=ok" in response.headers["Location"]
