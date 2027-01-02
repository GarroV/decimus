"""Native Anthropic Messages boundary; no OpenAI endpoint or credential fallback.

Contract: https://platform.claude.com/docs/en/api/http/messages/create
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any, Sequence

import httpx

from .errors import ModelKeyRejected, ModelUnavailable


def _request(key: str, method: str, path: str, *, timeout: float = 15, body: Any = None) -> Any:
    try:
        with httpx.Client(
            timeout=timeout,
            base_url=os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
        ) as client:
            response = client.request(
                method,
                path,
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json=body,
            )
        if response.status_code in {401, 403}:
            rejected = ModelKeyRejected("Provider rejected the space key")
            rejected.retry_connection = True
            raise rejected
        if response.status_code != 200:
            error = ModelUnavailable("Provider request failed")
            error.status_code = response.status_code
            error.retry_connection = (
                response.status_code in {402, 429} or response.status_code >= 500
            )
            raise error
        return response.json()
    except (httpx.HTTPError, ValueError):
        error = ModelUnavailable("Provider unavailable")
        error.retry_connection = True
        raise error from None


def verify_key(key: str) -> None:
    """Read-only authentication probe, without token generation."""
    _request(key, "GET", "/v1/models")


def ask(
    key: str,
    model: str,
    instructions: str,
    question: str,
    schema: dict[str, Any],
    photos: Sequence[bytes],
    timeout: float,
) -> tuple[dict[str, Any], dict[str, int]]:
    content: list[dict[str, Any]] = [{"type": "text", "text": question}]
    for photo in photos:
        # Callers normalize audit photos to JPEG/PNG before the provider boundary.
        media = "image/png" if photo.startswith(b"\x89PNG") else "image/jpeg"
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media,
                    "data": base64.b64encode(photo).decode("ascii"),
                },
            }
        )
    data = _request(
        key,
        "POST",
        "/v1/messages",
        timeout=timeout,
        body={
            "model": model,
            "max_tokens": 8000,
            "system": instructions,
            "messages": [{"role": "user", "content": content}],
            "output_config": {"format": {"type": "json_schema", "schema": schema}},
        },
    )
    if data.get("stop_reason") != "end_turn":
        raise ModelUnavailable("Provider response incomplete")
    try:
        payload = json.loads(
            "".join(block["text"] for block in data["content"] if block["type"] == "text")
        )
        if not isinstance(payload, dict):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ModelUnavailable("Provider response invalid") from None
    usage = data.get("usage", {})
    return payload, {
        "input": sum(
            int(usage.get(key, 0))
            for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        ),
        "output": int(usage.get("output_tokens", 0)),
    }
