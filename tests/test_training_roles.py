"""Должность курса по названию и нормы (docs/20-training.md, src/domain/training_roles.py).

Названия — как в iSpring по странам (отчёт команды обучения, 02.12.2026).
"""

from __future__ import annotations

import pytest

from src.domain import training_roles as tr
from src.domain.training_metrics import Counters


@pytest.mark.parametrize(
    ("title", "role"),
    [
        ("Пиццамейкер — курс", "pizzamaker"),
        ("Pizzacı – son test", "pizzamaker"),
        ("Pitsameister - Lõpptest", "pizzamaker"),
        ("Kassapidaja - Kursus", "cashier"),
        ("Hamur Ustası (Pizzacı) — son test", "doughmaker"),
        ("Kurye - Final test", "courier"),
        ("Сourier - course", "courier"),
        ("Dostavljač — Kurs", "courier"),
        ("Куриер – Финален тест", "courier"),
        ("Пиццамейкэр — Курс", "pizzamaker"),
        ("Пицар — Курс", "pizzamaker"),
        ("Тестомесач - Курс", "doughmaker"),
        ("Касиер — Курс", "cashier"),
        ("Vardiya Müdürü – kurs", "shift"),
        ("Encargado del turno — Curso", "shift"),
        ("Müdür – kurs", "store"),
        ("Menadžer - Kurs", "store"),
        ("Preparador de masa - Curso", "doughmaker"),
        ("Pizza maker – Course", "pizzamaker"),
        ("Pica majstor — Kurs", "pizzamaker"),
        ("Cashier — Course", "cashier"),
        ("Courier - Course", "courier"),
        ("Manager de tură — Curs", "shift"),
        ("Shift supervisor - Course", "shift"),
        ("Store manager - Course", "store"),
        ("Тестомейкер — курс", "doughmaker"),
        ("Food safety and hygiene", None),
    ],
)
def test_должность_по_названию(title: str, role: str | None) -> None:
    assert tr.role_of(title) == role


def test_начали_это_всё_кроме_не_начатых() -> None:
    c = Counters(assigned=10, not_started=4, completed=2)
    assert tr.started(c) == 6
    assert tr.activity_pct(c) == 60.0


@pytest.mark.parametrize(
    ("pct", "band"), [(None, "none"), (80.0, "good"), (79.9, "mid"), (60.0, "mid"), (59.9, "bad")]
)
def test_нормы_отчёта(pct: float | None, band: str) -> None:
    assert tr.band(pct) == band
