"""Новая пиццерия из веб-админки: кого экран пускает и что передаёт базе (#437).

Права — ядро: ошибка здесь не кричит. Партнёр, заведший точку в справочник
УК, или точка, молча обновившая чужую строку, выглядят обычными данными.
Поэтому проверяется прежде всего, КОГО маршрут пускает к двери базы и с чем.
Слой базы подменён на границе: его поведение — `test_db_unit_create.py`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from flask.testing import FlaskClient
from test_web_country import данные, открыть
from web_harness import СВОЙ, войти, подменить_двери, собрать

from src.db.directory import CreatedUnit
from src.db.errors import PushError, UnitExistsError
from src.db.reach import Reach
from src.web import auth, unit_add
from src.web import country as country_data

ЗАГОЛОВКИ = {"Origin": СВОЙ}
АДРЕС = "/country/RS/units/new"


@pytest.fixture
def заведено(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    позвали: list[dict[str, Any]] = []

    def _create(name: str, **поля: Any) -> CreatedUnit:
        позвали.append({"name": name, **поля})
        if name == "Belgrade-1":
            raise UnitExistsError("есть", unit_id="u-old", name="Belgrade-1", country="RS")
        if name == "Batumi-1":
            # Синоним грузинского ввода ведёт к точке другой страны.
            raise UnitExistsError("есть", unit_id="u-far", name="Batumi-1", country="AM")
        if name == "Novi Sad-9":
            raise PushError("база не ответила")
        if name == "Novi Sad-12":
            return CreatedUnit(id="u-new", taken_aliases=("Нови Сад 12",))
        return CreatedUnit(id="u-new")

    monkeypatch.setattr(unit_add.directory, "create_unit", _create)
    monkeypatch.setattr(country_data, "countries", lambda **_: (("RS", 1),))
    return позвали


def стенд(monkeypatch: pytest.MonkeyPatch, *, tenant: str, role: str) -> Iterator[FlaskClient]:
    подменить_двери(monkeypatch, tenant=tenant, role=role)
    with собрать(tenant="HQ").test_client() as client:
        assert войти(client).status_code == 302
        yield client


@pytest.fixture
def уК(monkeypatch: pytest.MonkeyPatch, заведено: Any) -> Iterator[FlaskClient]:
    yield from стенд(monkeypatch, tenant="HQ", role="developer")


@pytest.fixture
def партнёр(monkeypatch: pytest.MonkeyPatch, заведено: Any) -> Iterator[FlaskClient]:
    # Охват партнёра — страна его кода (`web_harness.охват_без_базы`): RS.
    yield from стенд(monkeypatch, tenant="RS", role="admin")


def отправить(client: FlaskClient, **форма: str) -> Any:
    return client.post(АДРЕС, data=форма, headers=ЗАГОЛОВКИ)


# --- права -----------------------------------------------------------------


def test_уК_открывает_форму(уК: FlaskClient) -> None:
    ответ = уК.get(АДРЕС)
    assert ответ.status_code == 200
    assert 'name="name"' in ответ.get_data(as_text=True)


def test_партнёр_не_видит_ни_формы_ни_записи(
    партнёр: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    # Своя страна партнёра — и всё равно нет: справочник пополняет только УК (D234).
    assert партнёр.get(АДРЕС).status_code == 404
    assert отправить(партнёр, name="Belgrade-6").status_code == 404
    assert заведено == []


@pytest.mark.parametrize("код", ["ZZ", "R5", "RSS"])
def test_страна_вне_словаря_как_несуществующий_адрес(
    уК: FlaskClient, заведено: list[dict[str, Any]], код: str
) -> None:
    assert уК.get(f"/country/{код}/units/new").status_code == 404
    ответ = уК.post(f"/country/{код}/units/new", data={"name": "X-1"}, headers=ЗАГОЛОВКИ)
    assert ответ.status_code == 404
    assert заведено == []


def test_страна_вне_охвата_закрыта() -> None:
    узкий = Reach("HQ", None, ("GE",))
    assert unit_add.may_add_in("HQ", узкий, "GE")
    assert not unit_add.may_add_in("HQ", узкий, "RS")
    assert unit_add.may_add_in("HQ", Reach("HQ", None, None), "RS")
    assert not unit_add.may_add_in("RS", Reach("RS", None, None), "RS")


def test_чужой_источник_запроса_отказ(уК: FlaskClient, заведено: list[dict[str, Any]]) -> None:
    ответ = уК.post(АДРЕС, data={"name": "Belgrade-6"}, headers={"Origin": "https://evil.example"})
    assert ответ.status_code == 403
    assert заведено == []


def test_вход_на_экране_страны_только_у_уК(monkeypatch: pytest.MonkeyPatch, заведено: Any) -> None:
    # Список стран шапки — справочник базы, как в `test_web_country`.
    monkeypatch.setattr(country_data, "countries", lambda **_: (("GE", 1),))
    for client in стенд(monkeypatch, tenant="HQ", role="admin"):
        страница = открыть(client, monkeypatch, данные(), "/country/GE")
        assert "/country/GE/units/new" in страница
    # Партнёру экран страны открыт (D508), а входа «Добавить пиццерию» на нём нет —
    # ни кнопки, ни самой формы.
    for client in стенд(monkeypatch, tenant="GE", role="admin"):
        assert "/country/GE/units/new" not in открыть(client, monkeypatch, данные(), "/country/GE")
        assert client.get("/country/GE/units/new").status_code == 404


# --- что уходит в базу -------------------------------------------------------


def test_имя_и_код_берутся_из_справочника_пиццерий(
    уК: FlaskClient, заведено: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """D538: набрано кириллицей, справочник знает строку — заводится его латинское имя и код."""
    from src.db import unit_profiles

    код = "ef" * 16
    строка = unit_profiles.Profile(
        country_code="RS", name="Belgrade-6", stage="open", status="", dodo_id=код
    )
    monkeypatch.setattr(unit_add, "reference_rows", lambda _страна: (строка,))
    monkeypatch.setattr(unit_add.unit_profiles, "upsert", lambda _p: None)
    monkeypatch.setattr(unit_add.unit_profiles, "set_unit_codes", lambda _c: 0)

    ответ = отправить(уК, name="Белград 6")

    assert ответ.status_code == 302
    assert (заведено[0]["name"], заведено[0]["code"]) == ("Belgrade-6", код)
    assert заведено[0]["aliases"] == ("Белград 6",)


def test_заводит_каноническое_имя_со_страной_и_синонимом(
    уК: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    ответ = отправить(уК, name="Белград 6")
    assert ответ.status_code == 302
    # D536: после добавления — экран «Страны» с новой пиццерией справа, а не карточка точки.
    место = ответ.headers["Location"]
    assert "/country/RS" in место and "unit=u-new" in место and "added=1" in место
    assert заведено == [
        {
            "name": "Belgrade-6",
            "country": "RS",
            "city": "beograd",
            "aliases": ("Белград 6",),
            "code": None,
            "tenant": "HQ",
        }
    ]


def test_дубль_отказ_со_ссылкой_на_существующую(
    уК: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    ответ = отправить(уК, name="Белград-1")
    страница = ответ.get_data(as_text=True)
    assert ответ.status_code == 409
    assert "Belgrade-1" in страница and "/units/u-old" in страница


def test_город_другой_страны_не_доходит_до_базы(
    уК: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    ответ = отправить(уК, name="Ереван-4")
    assert ответ.status_code == 400
    assert "Yerevan-4" in ответ.get_data(as_text=True)
    assert заведено == []


def test_без_номера_отказ_словами(уК: FlaskClient, заведено: list[dict[str, Any]]) -> None:
    ответ = отправить(уК, name="Земун")
    assert ответ.status_code == 400
    assert "Земун" in ответ.get_data(as_text=True)
    assert заведено == []


def test_незнакомый_город_сначала_переспрашивает(
    уК: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    первый = отправить(уК, name="Zemun 2")
    assert первый.status_code == 200
    assert 'name="confirm" value="Zemun-2"' in первый.get_data(as_text=True)
    assert заведено == []

    # Подтверждение другого имени не считается: имя поправили — переспросить.
    assert отправить(уК, name="Zemun 3", confirm="Zemun-2").status_code == 200
    assert заведено == []

    assert отправить(уК, name="Zemun 2", confirm="Zemun-2").status_code == 302
    assert [з["name"] for з in заведено] == ["Zemun-2"]
    assert заведено[0]["city"] is None and заведено[0]["country"] == "RS"


def test_отказ_базы_не_выдаётся_за_успех(уК: FlaskClient, заведено: list[dict[str, Any]]) -> None:
    ответ = отправить(уК, name="Нови Сад 9")
    assert ответ.status_code == 503


def test_без_Origin_и_Referer_отказ_и_в_базе_ничего(
    уК: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    # Заслон разрешает совпадение, а не отсутствие данных (`src/web/origin.py`).
    ответ = уК.post(АДРЕС, data={"name": "Belgrade-6"})
    assert ответ.status_code == 403
    assert заведено == []


@pytest.fixture
def уК_узкий(monkeypatch: pytest.MonkeyPatch, заведено: Any) -> Iterator[FlaskClient]:
    """УК, чей охват сужен до Грузии: правило «пишешь только туда, что видишь»."""
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    monkeypatch.setattr(auth, "reach_of", lambda tenant: Reach(tenant, None, ("GE",)))
    with собрать(tenant="HQ").test_client() as client:
        assert войти(client).status_code == 302
        yield client


def test_маршрут_вне_охвата_как_несуществующий(
    уК_узкий: FlaskClient, заведено: list[dict[str, Any]]
) -> None:
    assert уК_узкий.get(АДРЕС).status_code == 404
    assert отправить(уК_узкий, name="Belgrade-6").status_code == 404
    assert заведено == []
    # Своя (суженная) страна открыта — отказ выше не из-за поломки стенда.
    assert уК_узкий.get("/country/GE/units/new").status_code == 200


def test_занятый_синоним_не_теряется_молча(уК: FlaskClient, заведено: list[dict[str, Any]]) -> None:
    ответ = отправить(уК, name="Нови Сад 12")
    assert ответ.status_code == 302
    assert "alias_taken=1" in ответ.headers["Location"]
    assert "alias_taken" not in отправить(уК, name="Белград 6").headers["Location"]


def test_дубль_вне_охвата_без_ссылки(уК_узкий: FlaskClient, заведено: list[dict[str, Any]]) -> None:
    ответ = уК_узкий.post("/country/GE/units/new", data={"name": "Батуми 1"}, headers=ЗАГОЛОВКИ)
    страница = ответ.get_data(as_text=True)
    assert ответ.status_code == 409
    assert "Batumi-1" in страница and "/units/u-far" not in страница


# --- сведения справочника при заведении (D536) -------------------------------


@pytest.fixture
def профили(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Справочник пиццерий: что в нём лежит и что в него записали."""
    from datetime import date

    from src.db import unit_profiles

    журнал: dict[str, Any] = {"upsert": [], "codes": [], "rows": ()}
    журнал["rows"] = (
        unit_profiles.Profile(
            country_code="RS", name="Belgrade-7", name_normalized="belgrade-7", stage="pipeline",
            status="Открывается", address="Knez Mihailova 1", partner="Dodo RS",
            restaurant_on=date(2026, 12, 1), dodo_id="a" * 32,
        ),
    )  # fmt: skip
    monkeypatch.setattr(unit_add.unit_profiles, "by_country", lambda _c: журнал["rows"])
    monkeypatch.setattr(unit_add.unit_profiles, "upsert", журнал["upsert"].append)
    monkeypatch.setattr(
        unit_add.unit_profiles, "set_unit_codes", lambda pairs: журнал["codes"].extend(pairs)
    )
    monkeypatch.setattr(unit_add.directory, "list_units", lambda **_: [])
    return журнал


def test_адрес_и_сведения_справочника_ложатся_при_заведении(
    уК: FlaskClient, заведено: list[dict[str, Any]], профили: dict[str, Any]
) -> None:
    ответ = отправить(
        уК,
        name="Belgrade-6",
        address="  Terazije   5 ",
        partner="Dodo RS",
        stage="pipeline",
        opened="2026-11-15",
        dodo_id="B" * 32,
    )
    assert ответ.status_code == 302 and "profile_failed" not in ответ.headers["Location"]
    (запись,) = профили["upsert"]
    assert запись.address == "Terazije 5" and запись.partner == "Dodo RS"
    assert запись.stage == "pipeline" and str(запись.restaurant_on) == "2026-11-15"
    assert запись.dodo_id == "b" * 32 and запись.country_code == "RS"
    # Код Dodo ложится и в точку справочника: по нему экран связывает её со сводом.
    assert профили["codes"] == [("u-new", "b" * 32)]


def test_название_из_справочника_добирает_пустые_поля(
    уК: FlaskClient, заведено: list[dict[str, Any]], профили: dict[str, Any]
) -> None:
    отправить(уК, name="Belgrade-7")
    (запись,) = профили["upsert"]
    assert запись.address == "Knez Mihailova 1" and запись.partner == "Dodo RS"
    assert запись.dodo_id == "a" * 32 and запись.name_normalized == "belgrade-7"


def test_подставить_из_справочника_заполняет_поля_формы(
    уК: FlaskClient, профили: dict[str, Any]
) -> None:
    ответ = уК.get(f"{АДРЕС}?name=Belgrade-7&prefill=1")
    страница = ответ.get_data(as_text=True)
    assert ответ.status_code == 200
    assert 'value="Knez Mihailova 1"' in страница and 'value="2026-12-01"' in страница
    # Без нажатия «Подставить» поля пусты: форма ничего не угадывает сама.
    assert "Knez Mihailova" not in уК.get(f"{АДРЕС}?name=Belgrade-7").get_data(as_text=True)


@pytest.mark.parametrize("поля", [{"dodo_id": "не-код"}, {"stage": "closed"}, {"opened": "завтра"}])
def test_негодные_сведения_отказ_словами_и_в_базе_ничего(
    уК: FlaskClient, заведено: list[dict[str, Any]], профили: dict[str, Any], поля: dict[str, str]
) -> None:
    ответ = отправить(уК, name="Belgrade-6", **поля)
    assert ответ.status_code == 400
    assert заведено == [] and профили["upsert"] == []


def test_сведения_не_легли_точка_заведена_и_экран_говорит_об_этом(
    уК: FlaskClient,
    заведено: list[dict[str, Any]],
    профили: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.db.errors import RatingsError

    def сбой(_p: Any) -> None:
        raise RatingsError("база молчит")

    monkeypatch.setattr(unit_add.unit_profiles, "upsert", сбой)
    ответ = отправить(уК, name="Belgrade-6", address="Terazije 5")
    assert ответ.status_code == 302 and "profile_failed=1" in ответ.headers["Location"]
    assert len(заведено) == 1  # точка заведена и верна; неудача справочника её не откатывает


def test_код_dodo_и_подстановка_из_справочника_объясняют_себя(уК: FlaskClient) -> None:
    # Act (#2173)
    страница = уК.get(АДРЕС).get_data(as_text=True)

    # Assert
    assert "Идентификатор пиццерии в Dodo IS" in страница
    assert "Ничего не сохраняется, пока не нажато" in страница
