# ruff: noqa: F811 — фикстуры набора загрузки приходят импортом (как в test_db_import_modes)
"""Историческая проверка без балла (D794) — ядро: чего нет в оценках и что остаётся в истории.

Визит был, процента в старом отчёте нет. Такая проверка — факт визита: пиццерия,
дата, причина, источник. Молчаливая ошибка здесь — пустая оценка, прочитанная
как ноль: она утянула бы вниз средние, тренд, «последний балл» точки, движение
«было/стало» и отбор по букве, оставаясь правдоподобным числом. Поэтому тест
стоит на смеси: две проверки с баллом и одна без, и каждое чтение оценок обязано
видеть только первые две, а каждое чтение визитов — все три.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from conftest import requires_db
from db_harness import set_retraction_env  # noqa: F401

psycopg = pytest.importorskip("psycopg")

from test_db_imports import (  # noqa: E402, F401 — фикстуры набора загрузки
    КТО,
    ТОЧКА,
    _записано,
    сеть,
    хранилище,
)

from src.db import imports as db  # noqa: E402
from src.db import inspection_timeline, swarm_read  # noqa: E402
from src.db.errors import HistoryImportError  # noqa: E402
from src.db.queries import (  # noqa: E402
    count_by_place,
    country_summary,
    list_inspections,
    slice_no_score,
    slice_summary,
    unit_last_inspections,
)
from src.db.reach import own_reach, reach_of  # noqa: E402
from src.mcp import import_modes as modes  # noqa: E402
from src.mcp import imports, tools  # noqa: E402
from src.mcp.checklist import Store  # noqa: E402
from src.mcp.errors import ToolError  # noqa: E402

pytestmark = [requires_db, pytest.mark.usefixtures("сеть")]

ПЕРВАЯ, ВТОРАЯ, БЕЗ_БАЛЛА = "2024-03-10", "2024-03-15", "2024-03-20"
ПРИЧИНА = "только текст замечаний"
ИСТОЧНИК = "https://buildin.example/audits/batumi-1"


def _принять(склад: Store, ident: str, day: str) -> None:
    imports.import_accept_inspection(
        tenant="HQ",
        store=склад,
        actor=КТО,
        inspection_id=ident,
        confirm_unit=ТОЧКА,
        confirm_date=day,
    )


def _с_баллом(склад: Store, day: str, pct: float, grade: str) -> str:
    ответ = imports.import_create_inspection(
        tenant="HQ",
        store=склад,
        actor=КТО,
        mode="history",
        unit=ТОЧКА,
        date=day,
        reported_pct=pct,
        reported_grade=grade,
        legacy_method="Qvalon 133",
        source_ref="qvalon.pdf",
    )
    ident = str(ответ["id"])
    _принять(склад, ident, day)
    return ident


def _без_балла(склад: Store, day: str, **поля: Any) -> dict[str, Any]:
    аргументы: dict[str, Any] = {
        "mode": "history",
        "unit": ТОЧКА,
        "date": day,
        "no_score": True,
        "no_score_reason": ПРИЧИНА,
        "source_ref": ИСТОЧНИК,
        **поля,
    }
    return imports.import_create_inspection(tenant="HQ", store=склад, actor=КТО, **аргументы)


@pytest.fixture
def смесь(хранилище: Store) -> dict[str, str]:
    """Две проверки с баллом (90 B, 80 C) и позже — визит без балла."""
    первая = _с_баллом(хранилище, ПЕРВАЯ, 90.0, "B")
    вторая = _с_баллом(хранилище, ВТОРАЯ, 80.0, "C")
    ответ = _без_балла(хранилище, БЕЗ_БАЛЛА)
    ident = str(ответ["id"])
    _принять(хранилище, ident, БЕЗ_БАЛЛА)
    return {"первая": первая, "вторая": вторая, "без": ident}


# --- заведение ---------------------------------------------------------------


def test_без_балла_заводится_пустой_оценкой_причиной_и_источником(хранилище: Store) -> None:
    # Act
    ответ = _без_балла(хранилище, БЕЗ_БАЛЛА)

    # Assert
    assert (ответ["pct"], ответ["grade"], ответ["no_score"]) == (None, None, True)
    assert ответ["no_score_reason"] == ПРИЧИНА and ответ["source_ref"] == ИСТОЧНИК
    строка = _записано(str(ответ["id"])).inspection
    assert (строка.pct, строка.grade, строка.no_score) == (None, None, True)
    assert строка.no_score_reason == ПРИЧИНА
    assert строка.checklist_version == "legacy:unlabelled"


def test_без_балла_принимается_и_записи_можно_класть_без_класса(хранилище: Store) -> None:
    # Arrange
    ident = str(_без_балла(хранилище, БЕЗ_БАЛЛА)["id"])

    # Act
    imports.import_add_finding(
        tenant="HQ", store=хранилище, actor=КТО, inspection_id=ident, text="грязно у печи"
    )
    _принять(хранилище, ident, БЕЗ_БАЛЛА)

    # Assert
    принятая = _записано(ident)
    assert принятая.inspection.on_review is False
    assert (принятая.inspection.pct, принятая.inspection.grade) == (None, None)
    assert [(f.level, f.text) for f in принятая.findings] == [("NC", "грязно у печи")]
    вид = imports.import_get_inspection(
        tenant="HQ", store=хранилище, actor=КТО, inspection_id=ident
    )
    assert (вид["pct"], вид["no_score"], вид["status"]) == (None, True, "accepted")


def test_отсутствие_балла_без_признака_по_прежнему_отказ(хранилище: Store) -> None:
    with pytest.raises(ToolError, match="reported_pct"):
        imports.import_create_inspection(
            tenant="HQ", store=хранилище, actor=КТО, mode="history", unit=ТОЧКА, date=БЕЗ_БАЛЛА,
            source_ref=ИСТОЧНИК,
        )  # fmt: skip


@pytest.mark.parametrize(
    ("поля", "ждём"),
    [
        ({"no_score_reason": None}, "no_score_reason"),
        ({"no_score_reason": "  "}, "no_score_reason"),
        ({"source_ref": None}, "source_ref"),
        ({"reported_pct": 90.0}, "reported_pct"),
        ({"reported_grade": "B"}, "reported_pct"),
        ({"mode": "current", "auditor": "Ivan Petrov"}, "history"),
    ],
)
def test_без_балла_без_причины_источника_или_с_баллом_или_в_current_отказ(
    хранилище: Store, поля: dict[str, Any], ждём: str
) -> None:
    with pytest.raises(ToolError, match=ждём):
        _без_балла(хранилище, БЕЗ_БАЛЛА, **поля)


def test_причина_без_признака_отказ_а_не_молча_проглочена(хранилище: Store) -> None:
    with pytest.raises(ToolError, match="no_score"):
        imports.import_create_inspection(
            tenant="HQ", store=хранилище, actor=КТО, mode="history", unit=ТОЧКА, date=БЕЗ_БАЛЛА,
            reported_pct=90.0, no_score_reason=ПРИЧИНА,
        )  # fmt: skip


def test_база_не_пускает_пустую_оценку_без_признака(хранилище: Store, pg_dsn: str) -> None:
    """Пустая оценка у проверки с баллом и ноль у проверки без балла — оба отказ базы."""
    # Arrange
    с_баллом = str(
        imports.import_create_inspection(
            tenant="HQ", store=хранилище, actor=КТО, mode="history", unit=ТОЧКА, date=ПЕРВАЯ,
            reported_pct=90.0, source_ref="q.pdf",
        )["id"]
    )  # fmt: skip
    без = str(_без_балла(хранилище, БЕЗ_БАЛЛА)["id"])

    # Act / Assert
    with psycopg.connect(pg_dsn) as conn:
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "update inspections set pct = null, grade = null where id = %s", (с_баллом,)
            )
        conn.rollback()
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("update inspections set pct = 0 where id = %s", (без,))
        conn.rollback()
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("update inspections set source_ref = null where id = %s", (без,))


def test_слой_базы_отказывает_визиту_без_причины_источника_и_в_текущей(хранилище: Store) -> None:
    from src.db.imports import NewDraft

    база = {
        "tenant": "HQ", "unit": ТОЧКА, "inspection_date": date(2024, 3, 20), "kind": "planned",
        "checklist_code": "bizdev", "checklist_version": "legacy:x", "auditor": "",
        "report_lang": "ru", "speech_lang": "ru", "origin": "legacy", "no_score": True,
    }  # fmt: skip
    for лишнее in (
        {"source_ref": ИСТОЧНИК},
        {"no_score_reason": ПРИЧИНА},
        {"no_score_reason": ПРИЧИНА, "source_ref": ИСТОЧНИК, "reported_pct": 1.0},
    ):
        with pytest.raises(HistoryImportError):
            db.create_draft(NewDraft(**{**база, **лишнее}), apply_score=None)  # type: ignore[arg-type]


# --- метка методики: приставка не удваивается ---------------------------------


@pytest.mark.parametrize(
    ("метка", "версия"),
    [
        ("Qvalon 133", "legacy:Qvalon 133"),
        ("legacy:Qvalon 133", "legacy:Qvalon 133"),
        ("legacy:", "legacy:unlabelled"),
        (None, "legacy:unlabelled"),
        ("old legacy:x", "legacy:old legacy:x"),
    ],
)
def test_метка_методики_не_удваивает_приставку(метка: str | None, версия: str) -> None:
    assert modes.legacy_version(метка) == версия


# --- аналитика: оценки без визита без балла, визиты со всеми -------------------


def test_сводка_среза_и_страны_считают_только_проверки_с_баллом(смесь: dict[str, str]) -> None:
    # Act
    точек, группы = slice_summary(reach=reach_of("HQ"))
    страны = country_summary(reach=reach_of("HQ"))

    # Assert — без визита: 2 проверки, сумма 170, ни одной «пустой» группы.
    assert точек == 1
    assert sorted(группы) == [("B", 1, 90.0), ("C", 1, 80.0)]
    assert [(c, n, s) for c, _u, _ch, n, s, _d in страны if c == "GE"] == [("GE", 2, 170.0)]


def test_сводка_без_балла_считает_визиты_отдельно_и_точки_только_с_визитом(
    хранилище: Store,
) -> None:
    # Arrange — у точки единственный визит, и тот без балла.
    ident = str(_без_балла(хранилище, БЕЗ_БАЛЛА)["id"])
    _принять(хранилище, ident, БЕЗ_БАЛЛА)

    # Act
    точек, группы = slice_summary(reach=reach_of("HQ"))
    визитов, только_визиты = slice_no_score(reach=reach_of("HQ"))

    # Assert
    assert (точек, группы) == (0, [])
    assert (визитов, только_визиты) == (1, 1)


def test_визит_без_балла_не_проходит_отбор_по_букве(смесь: dict[str, str]) -> None:
    for буква, ждём in (("B", 1), ("C", 1), ("D", 0)):
        assert len(list_inspections(reach=reach_of("HQ"), grade=буква)) == ждём
    assert slice_no_score(reach=reach_of("HQ"), grade="B") == (0, 0)


def test_движение_по_месяцам_и_дням_не_видит_визит_без_балла(смесь: dict[str, str]) -> None:
    # Act
    месяцы = inspection_timeline.months(
        reach=reach_of("HQ"), countries=None, today=date(2024, 4, 1)
    )
    дни = inspection_timeline.days(reach=reach_of("HQ"), countries=None, today=date(2024, 4, 1))

    # Assert
    assert [(m.count, m.total) for m in месяцы] == [(2, 170.0)]
    assert [(d.start.isoformat(), d.count) for d in дни] == [(ПЕРВАЯ, 1), (ВТОРАЯ, 1)]


def test_лента_swarm_не_берёт_визит_и_он_не_бывает_прошлой_проверкой(
    смесь: dict[str, str], хранилище: Store
) -> None:
    # Arrange — ещё один визит без балла МЕЖДУ двумя проверками с баллом.
    между = str(_без_балла(хранилище, "2024-03-12")["id"])
    _принять(хранилище, между, "2024-03-12")

    # Act
    ряд = swarm_read.inspections(reach=reach_of("HQ"), date_from=None, date_to=None, limit=10)

    # Assert
    assert [(r.inspection_date.isoformat(), r.pct) for r in ряд] == [(ВТОРАЯ, 80.0), (ПЕРВАЯ, 90.0)]
    assert ряд[0].previous is not None and ряд[0].previous.pct == 90.0


def test_последний_балл_пиццерии_берётся_с_проверок_с_баллом(смесь: dict[str, str]) -> None:
    from src.db.queries import previous_inspection

    # «Прошлая» для повтора — и так не историческая; визит без балла историческая тоже.
    assert previous_inspection(tenant="HQ", unit=ТОЧКА) is None


def test_история_визитов_и_реестр_видят_все_три(смесь: dict[str, str]) -> None:
    # Act
    ряд = list_inspections(reach=reach_of("HQ"))
    последние = unit_last_inspections(reach=reach_of("HQ"))
    места = count_by_place(reach=reach_of("HQ"))

    # Assert
    assert [(r.inspection_date.isoformat(), r.pct, r.no_score) for r in ряд] == [
        (БЕЗ_БАЛЛА, None, True),
        (ВТОРАЯ, 80.0, False),
        (ПЕРВАЯ, 90.0, False),
    ]
    assert [(n, d.isoformat(), k) for n, _c, d, k in последние if n == ТОЧКА] == [
        (ТОЧКА, БЕЗ_БАЛЛА, 3)
    ]
    assert sum(места.values()) == 3


def test_mcp_читает_визит_с_пустой_оценкой_признаком_и_источником(смесь: dict[str, str]) -> None:
    # Act
    история = tools.unit_history(tenant="HQ", unit=ТОЧКА)
    список = tools.list_inspections(tenant="HQ")
    карточка = tools.get_inspection(tenant="HQ", id=смесь["без"])
    сеть_ = tools.network_summary(tenant="HQ")

    # Assert
    последняя = history_first(история)
    assert (последняя["pct"], последняя["grade"], последняя["no_score"]) == (None, None, True)
    assert последняя["no_score_reason"] == ПРИЧИНА and последняя["source_ref"] == ИСТОЧНИК
    assert [r["pct"] for r in список["inspections"]] == [None, 80.0, 90.0]  # type: ignore[attr-defined]
    assert список["inspections"][0]["no_score"] is True  # type: ignore[index]
    assert карточка["inspection"]["no_score"] is True  # type: ignore[index]
    assert карточка["inspection"]["pct"] is None  # type: ignore[index]
    # Сводка сети: визит в счёте проверок, но не лучшая/худшая и не в буквах.
    assert сеть_["inspections"] == 3
    assert (сеть_["best"]["pct"], сеть_["worst"]["pct"]) == (90.0, 80.0)  # type: ignore[index]
    assert сеть_["grades"] == {"B": 1, "C": 1}


def history_first(история: dict[str, object]) -> dict[str, Any]:
    return history_rows(история)[0]


def history_rows(история: dict[str, object]) -> list[dict[str, Any]]:
    return list(история["history"])  # type: ignore[call-overload]


def test_ни_одно_чтение_не_читает_пустую_оценку_нулём(смесь: dict[str, str]) -> None:
    """Страховка от главной ошибки: среднее по сводке ровно 85, а не 56,7."""
    _, группы = slice_summary(reach=own_reach("HQ"))
    n = sum(g[1] for g in группы)
    assert round(sum(g[2] for g in группы) / n, 1) == 85.0


def test_визит_без_балла_снимается_как_любая_проверка(
    смесь: dict[str, str], pg_dsn: str, db_env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Описание в подтверждении снятия не падает на пустой оценке (`{None:g}` — TypeError)."""
    from src.mcp import retraction

    # Arrange / Act
    строка = retraction._detail(смесь["без"], tenant="HQ")

    # Assert
    assert строка is not None
    assert "без балла" in retraction._describe(строка)
