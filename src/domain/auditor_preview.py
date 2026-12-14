"""Short-lived HQ preview tickets; no Telegram credentials cross the preview boundary."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

AUDIENCE = "decimus-auditor-preview"
TICKET_TTL = 60
BRIDGE_AUDIENCE = "decimus-mini-preview-bridge"
BRIDGE_HEADER = "X-Decimus-Preview-Ticket"


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def issue_ticket(
    secret: str, *, subject: str, lang: str, nonce: str, now: int, audience: str = AUDIENCE
) -> str:
    """Issue a ticket for one explicit, already authorized launch."""
    if len(secret) < 32:
        raise ValueError("Preview signing key is unavailable")
    claims = {"aud": audience, "sub": subject, "lang": lang, "nonce": nonce, "iat": now}
    body = _encode(json.dumps(claims, separators=(",", ":")).encode())
    signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    return body + "." + _encode(signature)


def verify_ticket(secret: str, token: str, *, now: int, audience: str = AUDIENCE) -> dict[str, Any]:
    """Verify authenticity, purpose, shape and lifetime before consuming a nonce."""
    if len(secret) < 32 or len(token) > 4096:
        raise ValueError("Invalid preview ticket")
    try:
        body, signature = token.split(".")
        expected = _encode(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, signature):
            raise ValueError
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if not isinstance(claims, dict) or claims.get("aud") != audience:
            raise ValueError
        if any(
            not isinstance(claims.get(k), str) or not claims[k] for k in ("sub", "lang", "nonce")
        ):
            raise ValueError
        issued = claims.get("iat")
        if type(issued) is not int or not -5 <= now - issued <= TICKET_TTL:
            raise ValueError
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("Invalid preview ticket") from exc
    return claims
