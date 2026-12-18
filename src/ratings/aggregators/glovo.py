"""Glovo: оценка известной точки по id магазина и координатам доставки.

**Поиск с сервера не работает** — `v3/feeds/search` и `store_wall/search`
отвечают 503 без браузера. Поэтому точка берётся из справочника привязок
(`agg.points`), наполненного разово поиском в браузере (docs/17-aggregators.md).

**Что такое точка.** Id в адресе магазина — это бренд в городе (у всех пиццерий
Бухареста он один). Какую точку показать, Glovo решает по адресу доставки:
`GET api.glovoapp.com/v3/stores/{id}` с координатами пиццерии в заголовках
отдаёт её точку — `addressId`, адрес и оценку: `ratingInfo.ratingValue`
(доля положительных, 0..1) и точное `ratingInfo.ratingCount`. Ключ точки у
нас — `addressId`. При GLOVO_CHROME запрос идёт в публичной браузерной
сессии (glovo_browser.py), с отдельной локацией для каждой пиццерии.
Если на те же координаты Glovo вдруг отдал другую точку —
привязка устарела, это сбой точки, а не новая оценка.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Protocol

from src.db.agg_store import PointRow

from .base import AggregatorError, Found, Http, dig, number, votes_of

KEY = "glovo"
GAP_SEC = 2.0
SCALE = 100
# Matches the public website: a temporarily closed branch still has a rating.
STORE = "https://api.glovoapp.com/v3/stores/{store_id}?includeClosed=true&includeDisabled=false"


class StoreClient(Protocol):
    def get(self, url: str, headers: Mapping[str, str] | None = None) -> object: ...


@contextmanager
def client() -> Iterator[StoreClient]:
    """Configured CFT visitor session; plain HTTP remains for environments without CFT."""
    executable = os.environ.get("GLOVO_CHROME", "").strip()
    if executable:
        from .glovo_browser import open_client

        with open_client(executable, GAP_SEC) as browser:
            yield browser
    else:
        yield Http(GAP_SEC)


def headers(extra: Mapping[str, object]) -> dict[str, str]:
    return {
        "Glovo-App-Platform": "web",
        "Glovo-App-Type": "customer",
        "Glovo-Language-Code": "en",
        "Glovo-Api-Version": "14",
        "Glovo-Perseus-Client-Id": "web.customer.desktop",
        "Glovo-Perseus-Session-Id": str(uuid.uuid4()),
        "Glovo-Request-Id": str(uuid.uuid4()),
        "Glovo-Location-City-Code": str(extra.get("city_code", "")),
        "Glovo-Location-Country-Code": str(extra.get("country", "")),
        "Glovo-Delivery-Location-Latitude": str(extra.get("lat", "")),
        "Glovo-Delivery-Location-Longitude": str(extra.get("lng", "")),
        "Glovo-Delivery-Location-Accuracy": "10",
        "Glovo-Delivery-Location-Timestamp": str(int(time.time() * 1000)),
    }


def parse(payload: object, point: PointRow) -> Found:
    address_id = dig(payload, "addressId")
    if str(address_id) != point.point_key:
        raise AggregatorError(
            f"Glovo отдал на координаты пиццерии другую точку "
            f"({address_id}, ждали {point.point_key})"
        )
    value = number(dig(payload, "ratingInfo", "ratingValue"))
    votes, exact = votes_of(dig(payload, "ratingInfo", "ratingCount"))
    is_open = dig(payload, "open")
    return Found(
        point_key=point.point_key,
        name=str(dig(payload, "name") or point.name or ""),
        url=point.url,
        lat=point.lat,
        lng=point.lng,
        score=None if value is None else round(value * 100, 1),
        scale=SCALE,
        votes=votes,
        votes_exact=exact,
        is_open=is_open if isinstance(is_open, bool) else None,
        extra={"address": dig(payload, "address")},
    )


def refresh(http: StoreClient, point: PointRow) -> Found:
    store_id = point.extra.get("store_id")
    if store_id is None:
        raise AggregatorError(f"У точки Glovo {point.point_key} нет store_id в справочнике")
    url, location = STORE.format(store_id=store_id), headers(point.extra)
    try:
        payload = http.get(url, location)
    except AggregatorError as exc:
        # Both are public delivery selections, not alternate identities. A
        # forbidden/rate-limited request must never trigger another selection.
        if not re.search(r"\bHTTP 404\b", str(exc)):
            raise
    else:
        if str(dig(payload, "addressId")) == point.point_key:
            return parse(payload, point)
    # includeClosed may choose a neighboring branch. The original selection is
    # useful only if it returns precisely the stored addressId.
    return parse(http.get(url.split("?", 1)[0], location), point)
