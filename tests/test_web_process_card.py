# ruff: noqa: F811 — fixture imported from the shared web harness
"""Stored process budgets replace zone budgets on both inspection surfaces."""

from typing import Any

import pytest
from flask.testing import FlaskClient
from test_web_app import карточка, стенд, шапка  # noqa: F401

from src.report.explain import Explained
from src.report.letters import LetterError
from src.web import grade_explain
from src.web import inspections as data
from src.web.texts import t


@pytest.mark.parametrize("url", ["/inspections/{id}", "/inspections?inspection={id}"])
@pytest.mark.parametrize("engine_available", [True, False])
def test_process_budgets_and_fallback_never_show_zone_percentages(
    стенд: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
    url: str,
    engine_available: bool,
) -> None:
    head = шапка(pct=98, grade="A")
    detail = карточка(
        head,
        deductions=2,
        counts={"D1": 1, "D2": 0, "D3": 0},
        by_zone={
            "hot": {
                "code": "hot",
                "name_ru": "Место наблюдения",
                "name_en": "Place",
                "scored": False,
                "share": 0,
                "left": None,
                "loss": 0,
            }
        },
        by_process={
            "TEST": {
                "code": "TEST",
                "name_ru": "Пример процесса",
                "name_en": "Synthetic process",
                "scored": True,
                "weight": 20,
                "score": 18,
                "loss": 2,
            }
        },
    )
    monkeypatch.setattr(data, "load_card", lambda *_a, **_k: detail)
    monkeypatch.setattr(data, "load_moves", lambda *_a, **_k: ())
    monkeypatch.setattr(data, "load_units", lambda **_k: (("u-1", head.unit_name),))
    monkeypatch.setattr(data, "load_registry", lambda **_k: data.Registry((head,), True, ()))

    def explain(*_args: Any, **_kwargs: Any) -> Explained:
        if not engine_available:
            raise LetterError("Synthetic unavailable")
        return Explained(
            grade_rule={"index": 0, "if": {"pct_at_least": 95}},
            breakdown={
                "start": 100,
                "total": 98,
                "exact": True,
                "skipped": {},
                "lines": [
                    {
                        "kind": "process_item",
                        "qid": "TEST01",
                        "process_code": "TEST",
                        "level": "D1",
                        "repeat": False,
                        "loss": 2,
                        "count": 1,
                        "observation_ns": [1, 2],
                        "zones": ["hot"],
                    },
                ],
            },
        )

    monkeypatch.setattr(grade_explain.explain_engine, "explain", explain)
    response = стенд.get(url.format(id=head.id))
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert t("card.processes.title", "ru") in html
    assert "Пример процесса" in html
    assert "18 / 20" in html
    assert t("card.zones.title", "ru") not in html
    assert t("explain.zones_only", "ru") not in html
    if engine_available:
        assert "один вычет за пункт, −2%" in html
    else:
        assert t("explain.processes_only", "ru") in html
