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
    assert "country=PL" in html and "variant=clusters" in html
    # Чужая страна не появляется в новом сравнении и карте.
    assert "Russia" not in html
    # Сравнение ведёт в разбор страны; исходные метрики и формула живут в разборе.
    visible = html.split('id="quality-details"', 1)[0]
    if variant == "clusters":
        # Главная кластеров (D817): итог сети, карточка кластера и вход в разбор страны.
        assert "Network score, out of 5" in visible
        assert "variant=cluster&amp;cluster=" in visible
        assert "variant=overview" in visible
    elif variant in {"overview", "metrics"}:
        # Разбор страны (92cbe8ee): выбор блока и источника над таблицей, методика —
        # свёрнутым блоком «How it is calculated» под ней.
        assert 'data-quality-choice="rko"' in visible and 'data-quality-choice="aggs"' in visible
        assert 'class="qa-method-visible"' in html and "Pizzeria total =" in html
        assert "Average included customer experience weights" in html
    else:
        assert "variant=overview" in visible
        assert "50/25/25" in visible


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
    assert next(b for b in focus["blocks"] if b["key"] == "rs")["value"] is None
    assert focus["explain"]["audit_below100"] == 1


def test_zero_is_a_real_score_and_partial_data_is_not_success(чтения: None) -> None:
    focus = _model(чтения, score="0")["focus"]
    assert focus["audit_tone"] == "risk"
    assert next(b for b in focus["blocks"] if b["key"] == "audit")["text"] == "0.00"
    focus = _model(чтения, score="5")["focus"]
    assert focus["complete"] < focus["units"]
    assert focus["state"] == "missing"


def test_metric_weights_and_coverage_are_taken_from_the_source(чтения: None) -> None:
    focus = _model(чтения)["focus"]
    assert focus["explain"]["formula_weights"] == ["50%", "25%", "25%"]
    metrics = {m["key"]: m for m in focus["explain"]["metrics"]}
    assert metrics["rko"]["coverage"] == 2
    assert metrics["rko"]["used"] == 2
    assert metrics["rko"]["raw"] == "85.4"
    assert metrics["kr"]["coverage"] == 1
    assert metrics["aggs"]["coverage"] == 1
    assert metrics["aggs"]["used"] == 1


def test_zero_stays_visible_on_the_common_scale(чтения: None) -> None:
    countries = quality_data.load_period(Reach("HQ", None, ("PL",)), ("PL",), (MONTH,))
    args = (countries, {}, "PL", "ru", True, lambda c, _: c, lambda c: f"?country={c}")
    zero = replace(countries["PL"], values=countries["PL"].values | {"lko": D(0), "rs_adj": D(0)})
    plotted = quality_visuals.build({"PL": zero}, *args[1:])["focus"]
    assert all(b["position"] == 0 for b in plotted["blocks"] if b["key"] in {"lko", "rs"})


def test_country_mean_does_not_hide_a_weak_pizzeria(чтения: None) -> None:
    countries = quality_data.load_period(Reach("HQ", None, ("PL",)), ("PL",), (MONTH,))
    country = countries["PL"]
    first = replace(country.units[0], values=country.units[0].values | {"rs_adj": D("2")})
    countries["PL"] = replace(
        country,
        units=(first, *country.units[1:]),
        values=country.values | {"rs_adj": D("4.8"), "audit_adj": D("4.8"), "total": D("4.8")},
    )
    focus = quality_visuals.build(
        countries, {}, "PL", "ru", True, lambda c, _: c, lambda c: f"?country={c}"
    )["focus"]
    assert focus["total"] == "4.80"
    assert focus["state"] == "risk"
    assert focus["explain"]["risk_units"] == 1
