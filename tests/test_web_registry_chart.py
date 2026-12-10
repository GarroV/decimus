"""«Проверки»: средний по месяцам, отбор «Результат», график без скриптов.

Ядро здесь — числа, которые читают как факт: средний балл за месяц и по отбору
не должен считать проверки без балла (`pct is None`) ни нулём, ни единицей в
знаменателе, а график не должен рисовать их точкой на шкале баллов. Ошибка тут
не падает, а даёт правдоподобное неверное число.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date

import pytest
from flask.testing import FlaskClient
from test_web_app import ТЕНАНТ, шапка
from web_harness import войти, подменить_двери, собрать

from src.db.models import InspectionRow
from src.web import inspections as data
from src.web import registry_chart as chart
from src.web import registry_view
from src.web.registry_period import Period


def _row(
    n: int, day: date, pct: float | None, unit: str = "Tbilisi-1", **fields: object
) -> InspectionRow:
    """Строка проверки; `pct=None` — визит без балла (`no_score`, причина и пустая буква)."""
    base: dict[str, object] = {
        "id": f"00000000-0000-0000-0000-{n:012d}",
        "unit_name": unit,
        "inspection_date": day,
        "pct": pct,
        "grade": None if pct is None else ("A" if pct >= 90 else "B"),
    }
    if pct is None:
        base |= {"no_score": True, "no_score_reason": "в отчёте нет процента"}
    return шапка(**{**base, **fields})


ROWS = (
    _row(1, date(2026, 9, 3), 90.0),
    _row(2, date(2026, 9, 20), 80.0, unit="Batumi-1"),
    _row(3, date(2026, 9, 25), None, unit="Batumi-1"),
    _row(4, date(2026, 10, 5), 100.0),
    _row(5, date(2026, 10, 6), None),
)


def test_средний_по_месяцам_не_считает_проверки_без_балла() -> None:
    # Act
    result = chart.monthly_averages(ROWS)

    # Assert — сентябрь: (90 + 80) / 2, а не / 3; октябрь: 100, а не 50.
    assert result == ((2026, 9, 85.0, 2), (2026, 10, 100.0, 1))


def test_месяц_только_из_проверок_без_балла_в_ряд_не_попадает() -> None:
    assert chart.monthly_averages((_row(1, date(2026, 8, 1), None),)) == ()


def test_итог_считает_без_балла_отдельно_и_средний_только_по_баллам() -> None:
    # Act
    summary = chart.summarize(ROWS)

    # Assert
    assert (summary.total, summary.unscored, summary.units) == (5, 2, 2)
    assert summary.average == pytest.approx((90 + 80 + 100) / 3)


def test_итог_без_единого_балла_не_выдумывает_средний() -> None:
    assert chart.summarize((_row(1, date(2026, 8, 1), None),)).average is None
    assert chart.summarize(()).average is None


def test_месяцы_списка_новые_сверху_со_средним_по_баллам() -> None:
    # Act
    groups = chart.group_by_month(ROWS)

    # Assert
    assert [(g.year, g.month, len(g.rows), g.average) for g in groups] == [
        (2026, 10, 2, 100.0),
        (2026, 9, 3, 85.0),
    ]
    assert [r.inspection_date.day for r in groups[1].rows] == [25, 20, 3]


@pytest.mark.parametrize(
    ("result", "ids"),
    [("", {1, 2, 3, 4, 5}), ("score", {1, 2, 4}), ("none", {3, 5}), ("мусор", {1, 2, 3, 4, 5})],
)
def test_отбор_результат(result: str, ids: set[int]) -> None:
    # Arrange
    current = registry_view.Filter(result=result)

    # Act
    kept = {int(r.id[-12:]) for r in ROWS if current.keeps(r, ("", ""))}

    # Assert
    assert kept == ids


def test_отбор_пиццерия_точно_по_названию_а_не_по_части() -> None:
    current = registry_view.Filter(unit="Batumi-1")
    assert [int(r.id[-12:]) for r in ROWS if current.keeps(r, ("", ""))] == [2, 3]
    assert not registry_view.Filter(unit="Batumi").keeps(ROWS[1], ("", ""))


def _build(rows: tuple[InspectionRow, ...] = ROWS, **kw: object) -> chart.Chart:
    built = chart.build_chart(
        rows, period=Period(None, None), lang="ru", href=lambda i: f"/x?inspection={i}", **kw
    )
    assert built is not None
    return built


def test_график_точки_только_у_проверок_с_баллом_ромбы_у_остальных() -> None:
    # Act
    built = _build()

    # Assert
    assert (built.scored, built.unscored) == (3, 2)
    assert {d.id[-1] for d in built.dots} == {"1", "2", "4"}
    assert {d.id[-1] for d in built.diamonds} == {"3", "5"}
    assert [d.tone for d in built.dots] == ["good", "mid", "good"]


def test_график_линия_среднего_идёт_через_два_месяца() -> None:
    assert _build().average_path.count("L") == 1
    assert _build().unit_path == ""


def test_график_выбранная_пиццерия_даёт_свою_линию_и_пунктир_сравнения() -> None:
    # Arrange — «Batumi-1»: одна проверка с баллом, линии из одной точки нет.
    own = tuple(r for r in ROWS if r.unit_name == "Tbilisi-1")

    # Act
    built = _build(own, unit="Tbilisi-1", reference_rows=ROWS)

    # Assert
    assert built.unit_mode and built.unit_path.startswith("M")
    assert built.average_path != ""


def test_график_без_строк_нет() -> None:
    assert chart.build_chart((), period=Period(None, None), lang="ru", href=str) is None


def test_график_только_без_балла_рисует_полосу_и_не_падает() -> None:
    built = _build((_row(1, date(2026, 8, 1), None),))
    assert built.dots == () and len(built.diamonds) == 1
    assert built.average_path == ""


def test_график_шкала_опускается_до_десятка_ниже_наименьшего_балла() -> None:
    low = _build((_row(1, date(2026, 8, 1), 41.5),))
    assert low.grid[0].label == "40"
    assert _build().grid[0].label == "60"


# ── экран: без скриптов, путь «страна → точка → проверка» ───────────────────


@pytest.fixture
def стенд(monkeypatch: pytest.MonkeyPatch) -> Iterator[FlaskClient]:
    подменить_двери(monkeypatch, tenant=ТЕНАНТ)
    with собрать(tenant=ТЕНАНТ).test_client() as client:
        assert войти(client).status_code == 302
        yield client


ГЕО = {"Tbilisi-1": ("GE", "tbilisi"), "Batumi-1": ("GE", "batumi"), "Antalya-1": ("TR", "antalya")}
ЭКРАН = (
    *ROWS,
    _row(6, date(2026, 10, 9), 70.0, unit="Antalya-1"),
)
ЖДУТ = (_row(7, date(2026, 11, 1), 95.0, unit="Tbilisi-1"),)


def _экран(monkeypatch: pytest.MonkeyPatch, *, review: tuple[InspectionRow, ...] = ЖДУТ) -> None:
    monkeypatch.setattr(
        data, "load_registry", lambda **_: data.Registry(ЭКРАН, True, review=review)
    )
    monkeypatch.setattr(data, "load_geography", lambda **_: ГЕО)


def test_экран_рисует_график_и_месяцы_без_скриптов(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    _экран(monkeypatch)

    # Act
    page = стенд.get("/inspections?lang=ru").get_data(as_text=True)

    # Assert — график серверный: точки — ссылки на проверку, ромбы — ссылки, итог и месяцы на месте.
    assert page.count('class="rchart__dot') == 4
    assert page.count('class="rchart__dia') == 2
    assert re.search(
        r'<a class="rchart__dot[^>]*href="[^"]*inspection=00000000-0000-0000-0000-000000000001',
        page,
    )
    assert "без балла" in page
    assert page.count('class="rmonth"') == 2
    assert "средний 85,0" in page  # сентябрь: 90 и 80, проверка без балла не в счёт


def test_строка_итога_средний_только_по_баллам(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _экран(monkeypatch)
    page = стенд.get("/inspections?lang=ru").get_data(as_text=True)
    # 6 проверок, 2 без балла, 3 пиццерии, средний (90+80+100+70)/4 = 85,0
    summary = re.search(r'<p class="rsum".*?</p>', page, re.S)
    assert summary is not None
    text = re.sub(r"<[^>]+>", " ", summary[0])
    assert re.search(r"проверок:\s*6", text)
    assert re.search(r"без балла:\s*2", text)
    assert re.search(r"пиццерий:\s*3", text)
    assert "85,0" in text


def test_результат_без_балла_оставляет_ромбы_и_убирает_средний(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _экран(monkeypatch)
    page = стенд.get("/inspections?lang=ru&result=none").get_data(as_text=True)
    assert page.count('class="rchart__dot') == 0
    assert page.count('class="rchart__dia') == 2
    summary = re.search(r'<p class="rsum".*?</p>', page, re.S)
    assert summary is not None and "средний" not in summary[0]


def test_путь_страна_точка_проверка(стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    _экран(monkeypatch)

    # Act — выбрали страну, на графике остались точки её пиццерий; нажали точку.
    georgia = стенд.get("/inspections?lang=ru&country=GE").get_data(as_text=True)
    hrefs = re.findall(r'<a class="rchart__dot[^>]*href="([^"]+)"', georgia)
    opened = стенд.get(hrefs[0].replace("&amp;", "&"))

    # Assert
    assert len(hrefs) == 3 and all("country=GE" in h for h in hrefs)
    assert "Antalya-1" not in georgia.split('class="rchart"', 1)[1].split("</figure>", 1)[0]
    assert opened.status_code == 200
    assert 'class="sdrawer' in opened.get_data(as_text=True)


def test_проверка_без_балла_в_строке_и_на_графике_не_роняет_экран(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange — строка с признаком источника, как её принесёт ветка history-no-score.
    legacy = _row(
        8,
        date(2026, 8, 12),
        None,
        unit="Tbilisi-1",
        origin="legacy",
        source_ref="https://example.test/report/8",
        no_score_reason="отчёт без процента",
    )
    monkeypatch.setattr(data, "load_registry", lambda **_: data.Registry((*ЭКРАН, legacy), True))
    monkeypatch.setattr(data, "load_geography", lambda **_: ГЕО)

    # Act
    page = стенд.get("/inspections?lang=ru").get_data(as_text=True)

    # Assert
    assert 'href="https://example.test/report/8"' in page
    assert "отчёт без процента" in page  # причина — в строке и в подсказке ромба
    assert page.count('class="rchart__dia') == 3


def test_баннер_приёмки_открывает_панель_и_блока_в_списке_нет(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    _экран(monkeypatch)

    # Act
    page = стенд.get("/inspections?lang=ru&period=all").get_data(as_text=True)
    panel = стенд.get("/inspections?lang=ru&period=all&review=1").get_data(as_text=True)

    # Assert — в списке блока нет, есть кнопка с числом; панель показывает ждущую проверку.
    assert "slist--review" not in page and 'class="sdrawer' not in page
    assert re.search(r"Проверки ждут приёмки[^<]*<[^>]*>\s*1\s*<", page)
    assert 'class="sdrawer' in panel and "slist--review" in panel


def test_нет_ожидающих_кнопки_нет(стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _экран(monkeypatch, review=())
    page = стенд.get("/inspections?lang=ru").get_data(as_text=True)
    assert "Ждут приёмки" not in page


def test_английский_экран_тоже_собран(стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _экран(monkeypatch)
    page = стенд.get("/inspections?lang=en").get_data(as_text=True)
    assert (
        "Inspections awaiting acceptance" in page and "without a score" in page and "Result" in page
    )


def test_график_пунктир_сравнения_не_выходит_за_ось_пиццерии() -> None:
    # Arrange — у выбранной пиццерии одна проверка в октябре, у отбора есть и сентябрь.
    own = (_row(1, date(2026, 10, 5), 95.0),)
    reference = (_row(2, date(2026, 9, 5), 70.0, unit="Batumi-1"), *own)

    # Act
    built = _build(own, unit="Tbilisi-1", reference_rows=reference)

    # Assert — на оси один месяц, линия среднего из одной точки пути не даёт
    assert built.average_path == ""
    assert all(0 <= tick.left <= 100 for tick in built.ticks)


def test_график_подсказка_называет_пиццерию_дату_балл_и_нарушения() -> None:
    # Act
    built = _build()
    by_id = {d.id[-1]: d for d in built.dots + built.diamonds}

    # Assert
    assert by_id["1"].tip == "Tbilisi-1 · 03.09.2026\nбалл 90.0 · A · нарушений 4"
    assert by_id["3"].tip == "Batumi-1 · 25.09.2026\nбез балла\nпричина: в отчёте нет процента"


def test_график_подсказка_у_краёв_прижата_к_краю_а_на_оси_нечётные_подписи_прячутся() -> None:
    # Arrange — первый и последний день семи месяцев: края оси и подписей больше, чем влезает
    rows = (_row(1, date(2026, 1, 1), 90.0), _row(2, date(2026, 7, 31), 95.0))

    # Act
    built = _build(rows)

    # Assert
    assert [d.align for d in built.dots] == ["is-left", "is-right"]
    assert [tick.minor for tick in built.ticks] == [False, True, False, True, False, True, False]


def test_ссылка_источника_только_http_а_имя_без_ссылки_остаётся_подписью() -> None:
    # Arrange
    link = _row(1, date(2026, 8, 1), None, source_ref="https://www.buildin.ai/x")
    name = _row(2, date(2026, 8, 1), None, source_ref="Письмо")
    bad = _row(3, date(2026, 8, 1), None, source_ref="javascript:alert(1)")

    # Assert
    assert chart.source_url(link) == "https://www.buildin.ai/x"
    # вид источника, а не хост: ссылка уже есть в строке
    assert chart.source_label(link, "ru") == "Buildin"
    assert (
        chart.source_label(
            _row(5, date(2026, 8, 1), None, source_ref="https://other.example/x"), "ru"
        )
        == ""
    )
    assert (
        chart.source_label(
            _row(4, date(2026, 8, 1), None, source_ref="https://app.buildin.ai/x"), "ru"
        )
        == "Buildin"
    )
    assert (chart.source_url(name), chart.source_label(name, "ru")) == ("", "Письмо")
    assert chart.source_url(bad) == ""


def test_без_баллов_нет_поля_шкалы_и_лишних_пунктов_легенды(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    _экран(monkeypatch)

    # Act
    только_без = стенд.get("/inspections?lang=ru&result=none").get_data(as_text=True)
    обычный = стенд.get("/inspections?lang=ru").get_data(as_text=True)

    # Assert — без баллов: полоса ромбов и ось, ни поля 60–100, ни линии, ни цветов точек
    рисунок = только_без.split('class="rchart', 1)[1].split("</figure>", 1)[0]
    assert "rchart__plot" not in рисунок and "rchart__ylab" not in рисунок
    assert "rchart__key--avg" not in рисунок and "rchart__key--dot" not in рисунок
    assert "rchart__key--nos" in рисунок
    assert "Нажмите на кружок" not in рисунок and "Нажмите на ромб" in рисунок
    # с баллами всё на месте, и пункты легенды только по тем уровням, что есть
    assert "rchart__plot" in обычный and "rchart__key--avg" in обычный
    assert "Нажмите на кружок" in обычный
    assert chart.build_chart(
        (_row(1, date(2026, 9, 3), 95.0),), period=Period(None, None), lang="ru", href=str
    ).tones == ("good",)


def test_строка_без_балла_ссылка_короткая_и_хост_не_дублируется(
    стенд: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    row = _row(8, date(2026, 8, 12), None, source_ref="https://app.buildin.ai/r/8")
    monkeypatch.setattr(data, "load_registry", lambda **_: data.Registry((row,), True))
    monkeypatch.setattr(data, "load_geography", lambda **_: ГЕО)

    # Act
    page = стенд.get("/inspections?lang=ru").get_data(as_text=True)

    # Assert
    assert ">Buildin ↗</a>" in page and "app.buildin.ai</" not in page


def test_вид_источника_ссылки_берётся_по_хосту_а_не_по_подстроке() -> None:
    # Arrange
    def kind(ref: str) -> str:
        return chart.source_label(_row(1, date(2026, 8, 1), None, source_ref=ref), "ru")

    # Assert
    assert kind("https://buildin.ai/r/1") == "Buildin"
    assert kind("https://app.buildin.ai/r/1") == "Buildin"
    assert kind("https://evil.example/buildin.ai") == ""
    assert kind("https://buildin.ai.evil.example/r") == ""
    assert kind("https://evil.example/?u=https://buildin.ai") == ""
    assert kind("Buildin") == "Buildin"  # не ссылка: по подстроке, как раньше


def test_небезопасная_ссылка_источника_не_ссылка_и_без_метки() -> None:
    # Arrange
    def pair(ref: str) -> tuple[str, str]:
        row = _row(1, date(2026, 8, 1), None, source_ref=ref)
        return chart.source_url(row), chart.source_label(row, "ru")

    # Assert
    for bad in (
        "https://evil.example\\@buildin.ai",
        "https://buildin.ai@evil.example",
        "https://user:pw@buildin.ai/x",
        "https://buildin.ai/a b",
        "https://buildin.ai/a\tb",
        "https:///buildin.ai",
    ):
        assert pair(bad) == ("", ""), bad
    assert pair("https://buildin.ai/r/1") == ("https://buildin.ai/r/1", "Buildin")
