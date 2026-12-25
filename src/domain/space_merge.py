"Pure input and plan contracts for consolidation; effects live in db.space_merge."

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence, TypedDict


class Member(TypedDict):
    id: str
    tenant: str
    login: str
    email: str | None
    role: str
    disabled: bool


class KeyView(TypedDict):
    tenant: str
    provider: str
    last4: str


class Preview(TypedDict):
    ticket: str
    revision: str
    target: str
    source: str
    countries: list[str]
    people: list[Member]
    keys: list[KeyView]
    policy: dict[str, Any]
    conflicts: Sequence[str]
    inspections: int
    limits: list[dict[str, Any]]
    unit_usage: list[dict[str, Any]]
    usage: list[dict[str, Any]]


@dataclass(frozen=True)
class Policy:
    key: str
    inspections: int | None
    spend: str | None

    def data(self) -> dict[str, Any]:
        return asdict(self)


def policy_from(values: Mapping[str, str]) -> Policy:
    """All three decisions must be explicit; 'none' means unlimited/off."""
    key = values.get("key", "")
    if key not in {"target", "source", "none"}:
        raise ValueError("key_choice")
    try:
        raw_count, raw_spend = values["inspections"], values["spend"]
        count = None if raw_count == "none" else int(raw_count)
        spend = None if raw_spend == "none" else Decimal(raw_spend)
        if count is not None and (count < 1 or count > 2147483647):
            raise ValueError("policy")
        if spend is not None and (
            not spend.is_finite()
            or spend < 0
            or spend > 1000000
            or spend != spend.quantize(Decimal("0.01"))
        ):
            raise ValueError("policy")
    except (KeyError, InvalidOperation, ValueError, OverflowError):
        raise ValueError("policy") from None
    return Policy(key, count, None if spend is None else str(spend))


def conflicts(state: Mapping[str, Any], artifacts: Mapping[str, Any]) -> tuple[str, ...]:
    problems = [*state["conflicts"], *artifacts["conflicts"]]
    key = state["policy"]["key"]
    chosen = state[key] if key in {"target", "source"} else None
    if chosen and not any(k["tenant"] == chosen for k in state["keys"]):
        problems.append("missing_key")
    return tuple(dict.fromkeys(problems))
