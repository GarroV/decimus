"""Criterion confirmations and severity without a model, from the pinned methodology."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from .criteria import CriteriaUnavailable, ItemCriteria, read_item_criteria
from .errors import ValidationError

HEAD = re.compile(r"(?m)^\s*(D[123])\s*:\s*(?=\S)")


def word_hash(words: str) -> str:
    return hashlib.sha256(words.encode()).hexdigest()


def conditions(item: ItemCriteria) -> list[dict[str, str]]:
    """Keep complete class sections, including exceptions and joint conditions.

    Unstructured or incomplete multi-class criteria cannot be guessed. All
    qualifications stay visible; individual bullets are not separate rules.
    """
    if len(item.levels) == 1:
        return []
    heads = list(HEAD.finditer(item.criteria))
    found: dict[str, str] = {}
    for index, head in enumerate(heads):
        level = head[1]
        text = item.criteria[
            head.end() : heads[index + 1].start() if index + 1 < len(heads) else len(item.criteria)
        ].strip()
        if level in found or level not in item.levels or not text:
            raise CriteriaUnavailable("Критерии классов требуют уточнения в методологии")
        found[level] = text
    if set(found) != set(item.levels):
        raise CriteriaUnavailable("В методологии не описаны все допустимые классы пункта")
    common = item.criteria[: heads[0].start()].strip()
    return [
        {
            "id": word_hash(item.criteria_hash + level),
            "level": level,
            "text": "\n\n".join(part for part in (common, found[level]) if part),
        }
        for level in sorted(found, reverse=True)
    ]


def evaluate(item: ItemCriteria, answers: Any) -> dict[str, Any]:
    options = conditions(item)
    if (
        not isinstance(answers, dict)
        or len(answers) > 3
        or any(
            not isinstance(key, str) or type(value) is not bool for key, value in answers.items()
        )
    ):
        raise ValidationError("Нужны ответы да/нет по условиям методики")
    if set(answers) - {option["id"] for option in options}:
        raise ValidationError("Ответы относятся к другим критериям")
    result: dict[str, Any] = {
        "status": "needs_fact",
        "level": None,
        "provisional_level": None,
        "need_fact": "",
        "reason": "",
        "rule_options": options,
        "rule_answers": answers,
        "rule_criteria_hash": item.criteria_hash,
        "via": "rules",
    }
    if not options:
        result.update(status="ready", level=item.levels[0])
        return result
    # Higher severity has priority. An unanswered higher condition cannot be
    # silently treated as false, even when a lower one is already confirmed.
    for option in options:
        value = answers.get(option["id"])
        if value is None:
            return result
        if value:
            result.update(status="ready", level=option["level"])
            return result
    result.update(status="not_established", need_fact=None)
    return result


def bound_rules(
    chat_id: int,
    context: Any,
    *,
    code: str,
    level: str,
    words: str,
    reading_c: float | None,
) -> dict[str, Any]:
    """Recompute at save; never trust a client-supplied class or old criteria."""
    if not isinstance(context, dict) or set(context) != {
        "criteria_hash",
        "answers",
        "words_hash",
        "reading_c",
    }:
        raise ValidationError("Неверный контекст условий методики")
    item = read_item_criteria(chat_id, code)
    if (
        context["criteria_hash"] != item.criteria_hash
        or context["words_hash"] != word_hash(words)
        or context["reading_c"] != reading_c
    ):
        raise ValidationError("Изменились факты или критерии; подтвердите условия заново")
    result = evaluate(item, context["answers"])
    if result["status"] != "ready" or result["level"] != level:
        raise ValidationError("Класс не соответствует подтверждённым условиям")
    return {**context, "conditions": conditions(item), "level": level}
