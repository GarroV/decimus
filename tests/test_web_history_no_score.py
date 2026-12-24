# ruff: noqa: F811 — фикстуры стенда приходят импортом из test_web_app
"""Визит без балла (D794) на экранах: «без балла» вместо процента и ни одного падения.

Читатели оценок обязаны пропустить такую проверку (там, где она не входит в
средние и «последний балл»), а экраны, которые её показывают, — написать «без
балла» на двух языках, а не «None» и не падение на `None`.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from flask.testing import FlaskClient
from test_web_app import карточка, стенд, шапка  # noqa: F401

from src.db import queries
from src.db.models import InspectionRow
from src.web import action_plans, unit_card
from src.web import inspections as data
from src.web import overview as ov
from src.web.country_page import _trend

ПРИЧИНА = "только текст замечаний"
ИСТОЧНИК = "https://buildin.example/audits/belgrade-1"


def _визит(**поля: Any) -> InspectionRow:
    return шапка(
        pct=None,
        grade=None,
        chat_id=0,
        origin="legacy",
        checklist_version="legacy:unlabelled",
        no_score=True,
        no_score_reason=ПРИЧИНА,
        source_ref=ИСТОЧНИК,
        findings_count=0,
        **поля,
    )


def _с_баллом(ид: str, когда: date, pct: float, grade: str) -> InspectionRow:
    return шапка(id=ид, inspection_date=когда, pct=pct, grade=grade)


@pytest.mark.parametrize(("язык", "ждём"), [("ru", "без балла"), ("en", "no score")])
@pytest.mark.parametrize("стенд", ["admin"], indirect=True)
def test_карточка_визита_без_балла_пишет_слова_причину_и_источник(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch, язык: str, ждём: str
) -> None:
    # Arrange
    деталь = карточка(_визит(), deductions=0.0, counts={}, by_zone={}, findings=())
    monkeypatch.setattr(data, "load_card", lambda *_a, **_k: деталь)
    monkeypatch.setattr(action_plans, "card_plan", lambda *_a, **_k: (None, True))
    monkeypatch.setattr(action_plans, "is_hq", lambda: True)

    # Act
    ответ = стенд.get(f"/inspections/{деталь.inspection.id}?lang={язык}")
    страница = ответ.get_data(as_text=True)

    # Assert
    assert ответ.status_code == 200
    assert ждём in страница
    assert ПРИЧИНА in страница and ИСТОЧНИК in страница
    assert "None" not in страница
    # Карточка не говорит об оценке, которой нет, и не зовёт к предписанию.
    заголовок = {"ru": "Исторический визит без оценки", "en": "Historical visit without a score"}
    assert заголовок[язык] in страница
    assert "оценка по методике того времени" not in страница
    assert "scored under the methodology" not in страница
    assert "Нарушений не зафиксировано" not in страница
    assert "/actions/prescriptions/new" not in страница


@pytest.mark.parametrize(("язык", "ждём"), [("ru", "без балла"), ("en", "no score")])
@pytest.mark.parametrize("стенд", ["admin"], indirect=True)
def test_реестр_пишет_без_балла_вместо_процента(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch, язык: str, ждём: str
) -> None:
    # Arrange — в реестре визит без балла рядом с проверкой с баллом.
    строки = (_визит(), _с_баллом("b", date(2026, 9, 10), 80.0, "C"))
    monkeypatch.setattr(data, "load_registry", lambda **_: data.Registry(строки, True, ()))

    # Act
    ответ = стенд.get(f"/inspections?lang={язык}")
    страница = ответ.get_data(as_text=True)

    # Assert
    assert ответ.status_code == 200
    assert ждём in страница and "80.0" in страница
    assert "None" not in страница


def test_карточка_точки_последний_балл_не_визит_и_визит_назван() -> None:
    # Arrange — свежий визит без балла поверх двух проверок с баллом.
    ряд = (
        _визит(id="v", inspection_date=date(2026, 9, 20)),
        _с_баллом("b", date(2026, 9, 10), 80.0, "C"),
        _с_баллом("a", date(2026, 9, 1), 90.0, "B"),
    )
    queries_list = lambda **_: list(ряд)  # noqa: E731

    # Act
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(queries, "list_inspections", queries_list)
        mp.setattr(queries, "get_inspection", lambda *_a, **_k: None)
        mp.setattr(queries, "findings_by_unit", lambda **_: [])
        mp.setattr(queries, "unit_geography", lambda **_: {})
        карточка_точки = unit_card.load(reach=object(), unit="Demo Pizzeria #1")  # type: ignore[arg-type]

    # Assert
    assert карточка_точки.last is not None and карточка_точки.last.id == "b"
    assert карточка_точки.newer_no_score is not None and карточка_точки.newer_no_score.id == "v"
    assert [b.pct for b in карточка_точки.bars] == [90.0, 80.0]
    assert карточка_точки.audits_count == 3
    assert карточка_точки.floor == 75.0  # от худшей оценки с баллом, а не от пустоты


def test_карточка_точки_только_с_визитом_без_балла_не_падает() -> None:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(queries, "list_inspections", lambda **_: [_визит()])
        mp.setattr(queries, "get_inspection", lambda *_a, **_k: None)
        mp.setattr(queries, "findings_by_unit", lambda **_: [])
        mp.setattr(queries, "unit_geography", lambda **_: {})
        снимок = unit_card.load(reach=object(), unit="Demo Pizzeria #1")  # type: ignore[arg-type]
    assert (снимок.last, снимок.bars, снимок.audits_count) == (None, (), 1)
    assert снимок.newer_no_score is not None


def test_движение_страны_считается_по_двум_последним_с_баллом() -> None:
    ряд = (
        _визит(id="v", inspection_date=date(2026, 9, 20)),
        _с_баллом("b", date(2026, 9, 10), 80.0, "C"),
        _с_баллом("a", date(2026, 9, 1), 90.0, "B"),
    )
    assert _trend(ряд) == -10.0
    assert _trend(ряд[:2]) is None  # одна оценка и визит — сравнивать не с чем


def test_обзор_точка_и_средняя_только_по_оценкам() -> None:
    ряд = (
        _визит(id="v", inspection_date=date(2026, 9, 20)),
        _с_баллом("b", date(2026, 9, 10), 80.0, "C"),
        _с_баллом("a", date(2026, 9, 1), 90.0, "B"),
    )
    assert ov._average(ряд) == 85.0
    (точка,) = ov._points(ряд, geo={}, counts={}, worst={})
    assert (точка.pct, точка.grade, точка.delta, точка.inspection_id) == (80.0, "C", -10.0, "b")
    assert ov._attention(ряд[:1], counts={"v": {"D3": 1}}) == ()


@pytest.mark.parametrize("стенд", ["admin"], indirect=True)
def test_карточка_небезопасный_источник_текстом_без_ссылки(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    плохой = "https://evil.example\\@buildin.ai"
    деталь = карточка(
        replace(_визит(), source_ref=плохой), deductions=0.0, counts={}, by_zone={}, findings=()
    )
    monkeypatch.setattr(data, "load_card", lambda *_a, **_k: деталь)
    monkeypatch.setattr(action_plans, "card_plan", lambda *_a, **_k: (None, True))
    monkeypatch.setattr(action_plans, "is_hq", lambda: True)

    # Act
    страница = стенд.get(f"/inspections/{деталь.inspection.id}").get_data(as_text=True)

    # Assert
    assert "evil.example" in страница
    assert 'href="https://evil.example' not in страница
