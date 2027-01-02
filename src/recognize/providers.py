"""Public catalog and capabilities of the explicitly selected space connection."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    code: str
    name: str
    model: str
    keys_url: str
    vision: bool
    voice: bool
    note_key: str = ""


PROVIDERS = {
    p.code: p
    for p in (
        Provider("openai", "OpenAI", "", "https://platform.openai.com/api-keys", True, True),
        Provider(
            "anthropic",
            "Anthropic",
            "claude-sonnet-4-6",
            "https://console.anthropic.com/settings/keys",
            True,
            False,
            "space_key.voice_note",
        ),
        Provider(
            "deepseek",
            "DeepSeek",
            "deepseek-v4-pro",
            "https://platform.deepseek.com/api_keys",
            False,
            False,
            "space_key.deepseek_note",
        ),
    )
}


def verify(provider: str, key: str) -> None:
    check: Callable[[str], None]
    if provider == "deepseek":
        from .deepseek_client import verify_key as check
    elif provider == "anthropic":
        from .anthropic_client import verify_key as check
    elif provider == "openai":
        from .client import verify_key as check
    else:
        from .errors import ModelUnavailable

        raise ModelUnavailable("Unknown space provider")
    check(key)
