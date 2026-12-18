"""Public Glovo visitor session, with an explicit delivery location per request.

No account, persisted cookies, copied credentials or challenge handling. The
website creates its own visitor headers; they stay in this short-lived browser.
The caller still checks addressId against the restaurant binding (glovo.parse).
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Error, Page, Request, sync_playwright

from .base import BACKOFF_SEC, RETRIES, RETRY_CODES, AggregatorError

HOME = "https://glovoapp.com/en/"
BOOTSTRAP_MS = 15_000
FETCH_MS = 25_000
MAX_BYTES = 2_000_000
_STORE = re.compile(
    r"https://api\.glovoapp\.com/v3/stores/[0-9]{1,12}"
    r"(?:\?includeClosed=true&includeDisabled=false)?"
)


# Diagnostics are stored in the service language (English by default). The
# interactive binding returns the existing localized link result to the user.
ERRORS = {
    "store_url": {
        "en": "Glovo browser: invalid store URL",
        "ru": "Браузер Glovo: неверный адрес магазина",
    },
    "location_missing": {
        "en": "Glovo browser: missing delivery location",
        "ru": "Браузер Glovo: не задан адрес доставки",
    },
    "location_invalid": {
        "en": "Glovo browser: invalid delivery location",
        "ru": "Браузер Glovo: неверные координаты доставки",
    },
    "city_missing": {
        "en": "Glovo browser: missing delivery city/country",
        "ru": "Браузер Glovo: не заданы город или страна доставки",
    },
    "redirect": {
        "en": "Glovo browser: unexpected website redirect",
        "ru": "Браузер Glovo: неожиданное перенаправление сайта",
    },
    "visitor": {
        "en": "Glovo browser: public visitor session unavailable",
        "ru": "Браузер Glovo: публичная сессия недоступна",
    },
    "http": {
        "en": "Glovo browser HTTP {status}",
        "ru": "Браузер Glovo: HTTP {status}",
    },
    "request": {
        "en": "Glovo browser: public request failed",
        "ru": "Браузер Glovo: публичный запрос не выполнен",
    },
    "chrome": {
        "en": "Glovo browser: Chrome for Testing unavailable",
        "ru": "Браузер Glovo: Chrome for Testing недоступен",
    },
    "response": {
        "en": "Glovo browser: invalid response",
        "ru": "Браузер Glovo: неверный ответ",
    },
}


def failure(code: str, lang: str = "en", **params: object) -> AggregatorError:
    entry = ERRORS[code]
    return AggregatorError(entry.get(lang, entry["en"]).format(**params))


def delivery_request(url: str, headers: Mapping[str, str]) -> dict[str, str]:
    """Validate the only allowed operation; retain delivery fields, never auth."""
    if not _STORE.fullmatch(url):
        raise failure("store_url")
    values = {k.lower(): v for k, v in headers.items()}
    result: dict[str, str] = {}
    for field, limit in (("latitude", 90), ("longitude", 180)):
        key = f"glovo-delivery-location-{field}"
        try:
            value = float(values[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise failure("location_missing") from exc
        if not math.isfinite(value) or abs(value) > limit:
            raise failure("location_invalid")
        result[key] = str(value)
    for key, pattern in (
        ("glovo-location-city-code", r"[A-Z0-9]{1,12}"),
        ("glovo-location-country-code", r"[A-Z]{2}"),
    ):
        code = values.get(key, "")
        if not re.fullmatch(pattern, code):
            raise failure("city_missing")
        result[key] = code
    return result


class BrowserClient:
    """One anonymous browser for a bounded collection, then all state is closed."""

    def __init__(self, page: Page, gap_sec: float) -> None:
        self.page = page
        self.gap_sec = gap_sec
        self.last_request = 0.0
        self.visitor: dict[str, str] = {}
        page.on("request", self._capture)
        page.goto(HOME, wait_until="domcontentloaded", timeout=30_000)
        if urlsplit(page.url).hostname != "glovoapp.com":
            raise failure("redirect")
        deadline = time.monotonic() + BOOTSTRAP_MS / 1000
        while not self.visitor and time.monotonic() < deadline:
            page.wait_for_timeout(100)
        if not self.visitor:
            raise failure("visitor")

    def _capture(self, request: Request) -> None:
        if urlsplit(request.url).hostname != "api.glovoapp.com":
            return
        headers = request.all_headers()
        if headers.get("glovo-client-info"):
            self.visitor = {k: v for k, v in headers.items() if k.startswith("glovo-")}

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> Any:
        location = delivery_request(url, headers or {})
        for attempt in range(RETRIES):
            if attempt:
                self.page.wait_for_timeout(BACKOFF_SEC * attempt * 1000)
            result = self._fetch(url, location)
            status = result.get("status") if isinstance(result, dict) else None
            if status == 200:
                return result.get("payload")
            if status not in RETRY_CODES or attempt == RETRIES - 1:
                raise (failure("http", status=status) if status else failure("response"))
        raise failure("response")

    def _fetch(self, url: str, location: Mapping[str, str]) -> Any:
        wait = self.gap_sec - (time.monotonic() - self.last_request)
        if wait > 0:
            self.page.wait_for_timeout(wait * 1000)
        self.last_request = time.monotonic()
        try:
            result = self.page.evaluate(
                """async ({url, visitor, location, timeout, maxBytes}) => {
                  const headers = {...visitor, ...location,
                    'glovo-delivery-location-accuracy': '10',
                    'glovo-delivery-location-timestamp': String(Date.now()),
                    'glovo-request-id': crypto.randomUUID()};
                  const r = await fetch(url, {headers, redirect: 'error',
                    signal: AbortSignal.timeout(timeout)});
                  if (!r.ok) return {status: r.status};
                  const reader = r.body.getReader();
                  const decoder = new TextDecoder();
                  let size = 0, text = '';
                  while (true) {
                    const {done, value} = await reader.read();
                    if (done) break;
                    size += value.byteLength;
                    if (size > maxBytes) {
                      await reader.cancel();
                      return {error: 'oversized response'};
                    }
                    text += decoder.decode(value, {stream: true});
                  }
                  text += decoder.decode();
                  const j = JSON.parse(text);
                  return {status: r.status, payload: {addressId: j.addressId,
                    name: j.name, address: j.address, open: j.open,
                    ratingInfo: j.ratingInfo}};
                }""",
                {
                    "url": url,
                    "visitor": self.visitor,
                    "location": location,
                    "timeout": FETCH_MS,
                    "maxBytes": MAX_BYTES,
                },
            )
        except Error:
            # Browser exceptions can contain request details. Never log their text.
            raise failure("request") from None
        return result


@contextmanager
def open_client(executable: str, gap_sec: float) -> Iterator[BrowserClient]:
    """Explicit lifecycle: cleanup on startup failure, failed point and success."""
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=executable, headless=True)
            try:
                context = browser.new_context(locale="en-US")
                yield BrowserClient(context.new_page(), gap_sec)
            finally:
                browser.close()
    except Error:
        raise failure("chrome") from None
