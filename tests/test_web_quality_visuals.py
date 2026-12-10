"""Три компоновки: одна оценка, сохранение фильтров и ограничения данных/доступа."""

# ruff: noqa: F811

from dataclasses import replace
from decimal import Decimal as D

import pytest
from flask.testing import FlaskClient
from test_web_quality import MONTH, _client, ук, чтения  # noqa: F401

from src.db.reach import Reach
from src.ratings import quality_data
from src.web import quality_visuals


@pytest.mark.parametrize("variant", quality_visuals.VARIANTS)
def test_variant_keeps_scope_period_and_detail_access(ук: FlaskClient, variant: str) -> None:
    response = ук.get(f"/quality?country=PL&month=2026-09&variant={variant}&lang=en")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert f"qa-proposal--{variant}" in html
    assert 'id="quality-details"' in html
    assert "All indicators and sources" in html
    assert "Customer experience" in html and "Developer audit" in html
    assert f'name="variant" value="{variant}"' in html
    assert "country=PL" in html and "variant=map" in html
    # Чужая страна не появляется в новом сравнении и карте.
    assert "Russia" not in html


@pytest.mark.parametrize("variant", quality_visuals.VARIANTS)
def test_control_has_no_audit_in_any_variant(
    monkeypatch: pytest.MonkeyPatch, чтения: None, variant: str
) -> None:
    for client in _client(monkeypatch, role="control", countries=("PL",)):
        html = client.get(f"/quality?country=PL&month=2026-09&variant={variant}").get_data(
            as_text=True
        )
    assert "Аудит девелопера" not in html
    assert "Аудит недоступен вашей роли" in html
    assert "Болгария" not in html


def _model(чтения: None, *, missing: bool = False, score: str = "2") -> dict:
    countries = quality_data.load_period(Reach("HQ", None, ("PL",)), ("PL",), (MONTH,))
    country = countries["PL"]
    values = country.values | {"audit_adj": D(score), "total": D("4.7")}
    if missing:
        values |= {"rs_adj": None}
    countries["PL"] = replace(country, values=values)
    return quality_visuals.build(
        countries, {}, "PL", "ru", True, lambda c, _: c, lambda c: f"/quality?country={c}"
    )


def test_weak_audit_is_visible_even_with_high_total_and_missing_data(чтения: None) -> None:
    focus = _model(чтения, missing=True)["focus"]
    assert focus["total"] == "4.70"
    assert focus["state"] == "risk"
    assert not focus["plottable"]


def test_zero_is_a_real_map_coordinate_and_partial_data_is_not_success(чтения: None) -> None:
    focus = _model(чтения, score="0")["focus"]
    assert focus["audit_tone"] == "risk"
    assert focus["plottable"]
    focus = _model(чтения, score="5")["focus"]
    assert focus["complete"] < focus["units"]
    assert focus["state"] == "missing"


def test_map_zoom_does_not_move_measurements_and_full_scale_is_available(чтения: None) -> None:
    countries = quality_data.load_period(Reach("HQ", None, ("PL",)), ("PL",), (MONTH,))
    args = (countries, {}, "PL", "ru", True, lambda c, _: c, lambda c: f"?country={c}")
    zoom = quality_visuals.build(*args)
    full = quality_visuals.build(*args, full_scale=True)
    assert zoom["low"] > full["low"] == 0
    assert zoom["focus"]["blocks"] == full["focus"]["blocks"]
    assert 70 <= zoom["focus"]["cx"] <= 690
    assert 50 <= zoom["focus"]["cy"] <= 350
    zero = replace(countries["PL"], values=countries["PL"].values | {"lko": D(0), "rs_adj": D(0)})
    plotted = quality_visuals.build({"PL": zero}, *args[1:])["focus"]
    assert plotted["plottable"] and plotted["cx"] == 70 and plotted["cy"] == 350
