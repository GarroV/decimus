"""Fixed official Chat Completions boundary; text-only V4 Pro, no fallback."""

from __future__ import annotations

import json
import math
from typing import Any, Sequence

import httpx

from .errors import ModelKeyRejected, ModelUnavailable

BASE_URL = "https://api.deepseek.com"


def _request(key: str, method: str, path: str, *, timeout: float = 15, body: Any = None) -> Any:
    try:
        with httpx.Client(
            base_url=BASE_URL, timeout=min(max(timeout, 0.1), 60), follow_redirects=False
        ) as client:
            response = client.request(
                method, path, headers={"Authorization": "Bearer " + key}, json=body
            )
        if response.status_code in {401, 403}:
            raise ModelKeyRejected("Provider rejected the space key")
        if response.status_code != 200:
            raise ModelUnavailable("Provider request failed")
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (httpx.HTTPError, ValueError):
        raise ModelUnavailable("Provider unavailable") from None


def verify_key(key: str) -> None:
    _request(key, "GET", "/models")


def _valid(value: Any, schema: dict[str, Any]) -> bool:
    """Validate the finite JSON-schema vocabulary emitted by Decimus, fail closed."""
    if set(schema) - {
        "type",
        "anyOf",
        "enum",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "description",
        "title",
    }:
        return False
    if "anyOf" in schema:
        return any(_valid(value, branch) for branch in schema["anyOf"])
    types: dict[str, type | tuple[type, ...]] = {
        "object": dict,
        "array": list,
        "string": str,
        "boolean": bool,
        "integer": int,
        "number": (int, float),
        "null": type(None),
    }
    kind = schema.get("type")
    if isinstance(kind, list):
        return any(_valid(value, {**schema, "type": item}) for item in kind)
    if kind and (kind not in types or not isinstance(value, types[kind])):
        return False
    if kind in {"integer", "number"} and (isinstance(value, bool) or not math.isfinite(value)):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        props = schema.get("properties", {})
        if not set(schema.get("required", ())) <= value.keys():
            return False
        if schema.get("additionalProperties") is False and not value.keys() <= props.keys():
            return False
        return all(_valid(v, props[k]) for k, v in value.items() if k in props)
    if isinstance(value, list):
        return all(_valid(v, schema.get("items", {})) for v in value)
    return True


def ask(
    key: str,
    model: str,
    instructions: str,
    question: str,
    schema: dict[str, Any],
    photos: Sequence[bytes],
    timeout: float,
) -> tuple[dict[str, Any], dict[str, int]]:
    if photos:
        raise ModelUnavailable(
            "Photo analysis unavailable; enter text and retain photos as evidence"
        )
    data = _request(
        key,
        "POST",
        "/chat/completions",
        timeout=timeout,
        body={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": instructions
                    + "\nReturn a JSON object matching this JSON schema: "
                    + json.dumps(schema)
                    + "\nExample JSON object: {}",
                },
                {"role": "user", "content": question},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 8000,
            "thinking": {"type": "disabled"},
            "stream": False,
        },
    )
    try:
        choice = data["choices"][0]
        message = choice["message"]
        if choice["finish_reason"] != "stop" or message.get("refusal"):
            raise ValueError
        payload = json.loads(
            message["content"], parse_constant=lambda s: (_ for _ in ()).throw(ValueError())
        )
        if not isinstance(payload, dict) or not _valid(payload, schema):
            raise ValueError
        usage = data.get("usage", {})
        counts = {
            "input": usage.get("prompt_tokens", 0),
            "output": usage.get("completion_tokens", 0),
        }
        if any(type(v) is not int or v < 0 for v in counts.values()):
            raise ValueError
        return payload, counts
    except (KeyError, IndexError, TypeError, ValueError, RecursionError):
        raise ModelUnavailable("Provider response invalid or incomplete") from None
