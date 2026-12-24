"""Яндекс Еда: поиск у координат пиццерии, затем карточка заведения.

Поиск `POST eda.yandex.by/eats/v1/full-text-search/v1/search {text, location}`
отдаёт заведения, что доставляют на эту точку, ВКЛЮЧАЯ закрытые сейчас
(`available: false`). Своя точка пиццерии в своей зоне доставки всегда — если
её нет в выдаче, её нет на Яндекс Еде (сверено на Бресте 11.10.2026).
Хост зависит от страны (#1429): Армению `.by` не знает (отвечает пустой выдачей),
её Додо находится на `.uz`. Беларусь — на `.by`: с 07.11 по 03.12.2026 он отвечал 502 и
страна шла через `.uz`, но с 03.12.2026 `.uz` координаты Беларуси не обслуживает, а `.by`
снова работает. KG — `.uz`: Додо там на Яндекс Еде нет, `.uz` отвечает пустой выдачей,
а мёртвый `.by` давал ошибку на каждую пиццерию. Таблица `HOSTS`.
Карточка `GET /api/v2/catalog/{slug}?latitude&longitude` — оценка из 5,
число оценок и координаты точки. Нужен заголовок `x-platform: desktop_web`.

Адресу сервера площадки Яндекс отвечает 429, затем 401 (D397), а с домашнего
адреса поиск открыт. Поэтому, когда задан `MIGROS_RELAY_URL` (адрес ретранслятора
на домашнем сервере, D661, `migros_relay.py`), оба запроса идут через него, а
сбор включён в `collect.SEARCHERS`; не задан — сборщик на паузе.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping

from .base import AggregatorError, Found, Http, dig, is_dodo, number, votes_of
from .migros import RELAY_VAR

KEY = "yandex_eda"
# 1,5 с на проде 11.10.2026 — 12 отказов 429 на 76 пиццерий; 4 с — с запасом.
GAP_SEC = 4.0
SCALE = 5
#: Зона Яндекс Еды по стране; по умолчанию `.by`. Эти же зоны разрешает ретранслятор.
#: Беларусь — на `.by`: с 03.12.2026 `.uz` на её координатах отвечает «ничего не
#: найдено», а `.by` снова работает (в 07.11–03.12 он отвечал 502, #1429).
DEFAULT_ZONE = "by"
HOSTS = {"BY": "by", "AM": "uz", "KG": "uz"}
SEARCH = "/eats/v1/full-text-search/v1/search"
CARD = "/api/v2/catalog/{slug}?latitude={lat}&longitude={lng}"
HEADERS = {"x-platform": "desktop_web"}
#: Страны IMF, где Яндекс Еда работает и где искать Додо (сверено 11.10.2026).
COUNTRIES = frozenset({"BY", "AM", "KG"})


def relay_base() -> str:
    """Адрес ретранслятора на домашнем сервере или пустая строка — ходим напрямую."""
    return os.environ.get(RELAY_VAR, "").strip().rstrip("/")


def reason(exc: AggregatorError) -> str:
    """Причина сбоя словами и без адреса ретранслятора (как у Migros)."""
    code = str(exc).split(" — ")[0]
    if code.startswith("HTTP "):
        return f"Яндекс Еда ответила {code} (через домашний сервер)"
    return f"домашний сервер не отвечает ({code})"


def places(payload: object) -> dict[str, bool | None]:
    """Заведения Додо в выдаче поиска: slug → доступно ли сейчас."""
    found: dict[str, bool | None] = {}

    def walk(node: object) -> None:
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            slug, brand = node.get("slug"), dig(node, "brand", "slug")
            if isinstance(slug, str) and isinstance(brand, str) and is_dodo(node.get("title")):
                available = node.get("available")
                found[slug] = available if isinstance(available, bool) else None
            for child in node.values():
                walk(child)

    walk(payload)
    return found


def zone_of(country: str) -> str:
    return HOSTS.get(country, DEFAULT_ZONE)


def card(
    payload: object, slug: str, is_open: bool | None, zone: str = DEFAULT_ZONE
) -> Found | None:
    place = dig(payload, "payload", "foundPlace", "place")
    if not isinstance(place, dict):
        return None
    votes, exact = votes_of(place.get("ratingCount"))
    brand = dig(place, "brand", "slug") or "dodo_picca"
    return Found(
        point_key=slug,
        name=str(place.get("name") or ""),
        url=f"https://eda.yandex.{zone}/r/{brand}?placeSlug={slug}",
        lat=number(dig(place, "address", "location", "latitude")),
        lng=number(dig(place, "address", "location", "longitude")),
        score=number(place.get("rating")),
        scale=SCALE,
        votes=votes,
        votes_exact=exact,
        is_open=is_open,
        extra={"address": dig(place, "address", "short")},
    )


def search(
    http: Http, lat: float, lng: float, country: str, cache: MutableMapping[str, object]
) -> list[Found]:
    relay = relay_base()
    try:
        return _search(http, lat, lng, cache, relay, zone_of(country))
    except AggregatorError as exc:
        if not relay:
            raise
        raise AggregatorError(reason(exc)) from exc


def _search(
    http: Http, lat: float, lng: float, cache: MutableMapping[str, object], relay: str, zone: str
) -> list[Found]:
    # Зону ретранслятору говорим, только когда она не по умолчанию: старый
    # ретранслятор параметра не знает и отвечал бы 404 даже Беларуси.
    host_arg = f"&host={zone}" if zone != DEFAULT_ZONE else ""
    origin = f"https://eda.yandex.{zone}"
    search_url = (
        f"{relay}/yandex/search{host_arg.replace('&', '?', 1)}" if relay else origin + SEARCH
    )
    found = []
    body = {"text": "Додо", "location": {"latitude": lat, "longitude": lng}}
    for slug, is_open in places(http.post(search_url, body, HEADERS)).items():
        key = f"{KEY}:{slug}"
        if key not in cache:
            card_url = (
                f"{relay}/yandex/catalog/{slug}?latitude={lat}&longitude={lng}{host_arg}"
                if relay
                else origin + CARD.format(slug=slug, lat=lat, lng=lng)
            )
            fresh = card(http.get(card_url, HEADERS), slug, is_open, zone)
            if fresh is None:
                # Ответ 200 без заведения — площадка или ретранслятор отдал не то: это
                # сбой, а не «точки нет». В кэш не кладём, повтор спросит заново.
                raise AggregatorError(f"Яндекс Еда: у карточки {slug} нет заведения в ответе")
            cache[key] = fresh
        point = cache[key]
        if isinstance(point, Found):
            found.append(point)
    return found
