# ruff: noqa: F811
"""The human constructor and MCP produce publishable, pinned checklist editions."""

from dataclasses import replace
from html.parser import HTMLParser

import pytest
from test_methodology_technical_editor import store  # noqa: F401
from web_harness import СВОЙ, войти, подменить_двери, собрать
from werkzeug.datastructures import MultiDict

from src.domain.bot_checklists import available
from src.domain.checklist_store import applied
from src.domain.config import check_environment
from src.mcp import checklist_tools, checklists
from src.mcp.checklist import current_version, read_item, tip_version
from src.mcp.errors import ChecklistError
from src.web import methodology as method


class ConfigurationForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.form = None
        self.select = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.form = []
        if self.form is None:
            return
        if tag == "input" and attrs.get("name"):
            if attrs.get("type") not in ("checkbox", "radio") or "checked" in attrs:
                self.form.append((attrs["name"], attrs.get("value", "")))
        if tag == "select":
            self.select = attrs.get("name")
        if tag == "option" and self.select and "selected" in attrs:
            self.form.append((self.select, attrs.get("value", "")))

    def handle_endtag(self, tag):
        if tag == "select":
            self.select = None
        if tag == "form" and self.form is not None:
            self.forms.append(self.form)
            self.form = None

    def data(self):
        return MultiDict(next(form for form in self.forms if ("configuration", "1") in form))


def test_form_saves_process_configuration_and_mcp_can_read_it_without_publishing(
    store, monkeypatch
):
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    published = current_version(store)
    checklist_tools.configure_checklist(
        tenant="HQ",
        store=store,
        patch={"items": {"CLN01": {"process_code": "clean"}, "CLN02": {"process_code": "clean"}}},
    )
    before = tip_version(store)
    with собрать(tenant="HQ").test_client() as client:
        войти(client)
        page = client.get("/admin?checklist=bizdev&panel=scoring")
        assert page.status_code == 200
        parsed = ConfigurationForm()
        parsed.feed(page.text)
        data = parsed.data()
        data["scoring_model"] = "process_proposal_20261201"
        codes = data.getlist("process_code")
        for code in codes:
            data["weight_" + code] = str(100 / len(codes))
        for ident in data.getlist("rule_id"):
            for condition in ["min_d3", "min_d2", "max_d2"]:
                data[condition + "_" + ident] = ""
            if not any(
                data.get(key + "_" + ident) for key in ["pct_at_least", "pct_above", "pct_below"]
            ):
                data["grade_" + ident] = ""
        response = client.post(
            "/admin/scoring?checklist=bizdev", data=data, headers={"Origin": СВОЙ}
        )
        assert response.status_code == 200
        latest = tip_version(store)
        import re

        error = re.findall(r'<div class="note__title">(.*?)</div>', response.text)
        assert latest != before, error
        cfg = checklist_tools.scoring(tenant="HQ", store=store, version=latest)
        assert cfg["scoring_model"] == "process_proposal_20261201"
        assert cfg["process_weights"] and cfg["grades"]["rules"]
        assert current_version(store) == published
        stale = client.post("/admin/scoring?checklist=bizdev", data=data, headers={"Origin": СВОЙ})
        assert tip_version(store) == latest
        assert "измен" in stale.text.lower()


def test_published_constructor_checklist_appears_without_manual_access_toggle(domain_env, store):
    created = replace(store, code="manual-constructor")
    checklists.create(
        created, tenant="HQ", name_ru="Синтетический набор", name_en="Synthetic checklist"
    )
    assert created.code not in {c.code for c in available(check_environment(), tenant="HQ")}
    old_default = applied(store.root)
    with pytest.raises(ChecklistError):
        checklist_tools.publish_checklist_version(
            tenant="HQ", store=created, version=current_version(created)
        )
    added = method.add_item(
        created,
        tenant="HQ",
        author="editor",
        code="SYN01",
        process="Проба",
        question_ru="Синтетический вопрос",
        question_en="Synthetic question",
        levels="D1",
        zones="*",
        days="7",
        criteria="D1: synthetic fact",
        localized={"question_tr": "Sentetik soru", "process_tr": "Deneme"},
    )
    assert created.code not in {c.code for c in available(check_environment(), tenant="HQ")}
    checklist_tools.publish_checklist_version(tenant="HQ", store=created, version=added.version)
    assert created.code in {c.code for c in available(check_environment(), tenant="HQ")}
    assert applied(store.root) == old_default
    assert read_item(created, code="SYN01", version=added.version)["question_tr"] == "Sentetik soru"


def test_mcp_and_extra_field_form_share_validation_and_keep_current_edition(store, monkeypatch):
    before = current_version(store)
    changed = checklist_tools.configure_checklist(
        tenant="HQ",
        store=store,
        expected_version=tip_version(store),
        patch={
            "items": {
                "CLN01": {
                    "process_code": "sample",
                    "question_tr": "Sentetik güncelleme",
                    "knowledge_link": "https://example.invalid/synthetic",
                }
            }
        },
    )
    assert read_item(store, code="CLN01", version=changed["version"])["process_code"] == "sample"
    assert current_version(store) == before
    latest = tip_version(store)
    with pytest.raises(ChecklistError):
        checklist_tools.configure_checklist(
            tenant="HQ", store=store, patch={"scoring": {"floor_pct": float("nan")}}
        )
    with pytest.raises(ChecklistError):
        checklist_tools.configure_checklist(
            tenant="HQ", store=store, patch={"items": {"CLN01": {"id": "OTHER"}}}
        )
    assert tip_version(store) == latest
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    with собрать(tenant="HQ").test_client() as client:
        войти(client)
        response = client.post(
            "/admin/items/CLN01?checklist=bizdev",
            data={
                "extra_fields": "1",
                "expected_version": latest,
                "extra__knowledge_link": "https://example.invalid/revised",
            },
            headers={"Origin": СВОЙ},
        )
        assert response.status_code == 200
    assert (
        read_item(store, code="CLN01", version=tip_version(store))["knowledge_link"]
        == "https://example.invalid/revised"
    )


def test_multiple_checkpoint_requirements_are_editable_in_web_and_mcp(store):
    from test_methodology_technical_editor import fields

    from src.domain.technical import manifest
    from src.mcp.checklist import _version_dir

    edited = method.edit_technical(
        store,
        tenant="HQ",
        author="editor",
        code="CLN01",
        check_id="",
        expected_version=tip_version(store),
        fields=fields(item_codes=["CLN01", "CLN02"], title_tr="Sentetik kontrol", scope="zone"),
    )
    cfg = method.load_important(store, version=edited.version)
    assert cfg["checks"][0]["item_codes"] == ["CLN01", "CLN02"]
    assert cfg["checks"][0]["title_tr"] == "Sentetik kontrol"
    cfg["checks"][0]["guidance_tr"] = "Sentetik açıklama"
    changed = checklist_tools.configure_checklist(
        tenant="HQ", store=store, expected_version=edited.version, patch={"technical": cfg}
    )
    assert (
        manifest(_version_dir(store, changed["version"]))[0]["guidance_tr"] == "Sentetik açıklama"
    )
    latest = tip_version(store)
    cfg["checks"][0]["item_codes"] = ["MISSING"]
    with pytest.raises(ChecklistError):
        checklist_tools.configure_checklist(tenant="HQ", store=store, patch={"technical": cfg})
    assert tip_version(store) == latest
