"""Synthetic English questionnaire for the isolated public demo; no workbook content."""

from __future__ import annotations

from src.db import additional_checklists as store
from src.db.space import acting_space
from src.domain.tenants import HQ_TENANT

TITLE = "Delivery channel readiness"
ACTOR = "open-demo-additional"


def seed() -> str:
    """Use the same publication and completion rules as staff, without duplicate examples."""
    with acting_space(HQ_TENANT):
        existing = next(
            (t for t in store.catalogue(editor=True) if t["definition"]["title"] == TITLE), None
        )
        if existing is None:
            template = store.edit_template(
                {
                    "definition": {
                        "title": TITLE,
                        "description": "Fictional example for practising an internal checklist.",
                        "context_label": "Delivery channel",
                        "groups": [
                            {
                                "title": "Customer journey",
                                "items": [
                                    {
                                        "id": "demo_menu",
                                        "title": "The sample menu is available",
                                        "kind": "status",
                                        "required": True,
                                        "hint": "Open the fictional channel and check the menu.",
                                    },
                                    {
                                        "id": "demo_order",
                                        "title": "The team can identify a test order",
                                        "kind": "status",
                                        "required": True,
                                        "hint": "Describe how the team recognises a test order.",
                                    },
                                ],
                            }
                        ],
                    }
                },
                ACTOR,
            )
            store.publish(template, 1, ACTOR)
        else:
            template = existing["id"]
        if not store.runs(template_id=template):
            run = store.start(
                {
                    "template_id": template,
                    "subject": "Sample pizzeria",
                    "context": "Demo Delivery",
                },
                ACTOR,
                "Olivia Hart",
            )
            store.save_run(
                {
                    "id": run,
                    "revision": 1,
                    "answers": {
                        "demo_menu": {"status": "ok"},
                        "demo_order": {"status": "ok", "comment": "Test order labelled clearly."},
                    },
                    "summary": "Fictional channel is ready for the next test.",
                },
                ACTOR,
                finish=True,
            )
    return "Additional checklists: synthetic template and saved result ready"
