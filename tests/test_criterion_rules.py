"""Methodology conditions, no SDK, guesses, network or real business data."""

from dataclasses import replace

import pytest

from src.domain.criteria import CriteriaUnavailable, ItemCriteria
from src.domain.criterion_rules import conditions, evaluate, word_hash
from src.domain.errors import ValidationError

CRITERIA = (
    "D1:\nOne synthetic surface is affected.\n"
    "D2:\nA whole synthetic station is affected.\n"
    "D3:\nSynthetic work must stop; only while the station is operating."
)
ITEM = ItemCriteria(
    "SYN01", ("D1", "D2", "D3"), CRITERIA, word_hash(CRITERIA), "run", "edition", "en"
)


def answers(**values):
    return {
        option["id"]: values[option["level"]]
        for option in conditions(ITEM)
        if option["level"] in values
    }


@pytest.mark.parametrize(
    "facts,status,level",
    [
        ({}, "needs_fact", None),
        ({"D1": True}, "needs_fact", None),
        ({"D3": False, "D2": False, "D1": True}, "ready", "D1"),
        ({"D3": False, "D2": True, "D1": True}, "ready", "D2"),
        ({"D3": True, "D2": True}, "ready", "D3"),
        ({"D3": False, "D2": False, "D1": False}, "not_established", None),
    ],
)
def test_only_confirmed_conditions_and_higher_priority(facts, status, level):
    result = evaluate(ITEM, answers(**facts))
    assert (result["status"], result["level"]) == (status, level)
    assert "only while the station is operating" in result["rule_options"][0]["text"]


def test_single_class_is_immediate_and_not_a_lexical_guess():
    result = evaluate(replace(ITEM, levels=("D2",)), {})
    assert result["level"] == "D2" and result["rule_options"] == []


@pytest.mark.parametrize(
    "criteria",
    [
        "D1:\nOnly one condition",
        "Unstructured text",
        "D1:\none\nD2:\ntwo\nD2:\nduplicate\nD3:\nthree",
    ],
)
def test_incomplete_or_duplicate_criteria_are_never_filled_in(criteria):
    with pytest.raises(CriteriaUnavailable):
        conditions(replace(ITEM, criteria=criteria))


@pytest.mark.parametrize("value", [[], {"unknown": True}, {conditions(ITEM)[0]["id"]: 1}])
def test_no_forged_condition_or_truthy_answer(value):
    with pytest.raises(ValidationError):
        evaluate(ITEM, value)
