"""Business metrics link to the scoped directory ID or the exact source inspection."""

from flask import Flask

from src.web.unit_links import UnitTarget, unit_href


def test_profile_and_inspection_targets():
    app = Flask(__name__)
    app.add_url_rule("/units/<unit_id>", endpoint="unit", view_func=lambda unit_id: "")
    app.add_url_rule(
        "/inspections/<inspection_id>", endpoint="card", view_func=lambda inspection_id: ""
    )
    target = UnitTarget("directory-uuid", "RS")
    with app.test_request_context():
        assert unit_href(target, lang="en") == "/units/directory-uuid?lang=en"
        assert unit_href(target, inspection="inspection-uuid") == "/inspections/inspection-uuid"
        assert unit_href(None) == ""
