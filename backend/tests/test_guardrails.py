"""The rules on their own: no server, no database."""

from datetime import UTC, datetime, timedelta

import pytest
from app.domain.delivery import timeline
from app.domain.guardrails import (
    allergen_labels,
    block_reasons,
    clean_description,
    normalise_allergens,
    second_confirmation_reasons,
    stricter_diet,
)

OPEN = {"name": "Test Kitchen", "is_open": True}


def dish(**changes):
    return {"name": "Dish", "allergens": [], "veg_type": "veg", "jain_friendly": True} | changes


@pytest.mark.parametrize("word, labels", [
    ("Peanuts", {"peanut"}), ("groundnut", {"peanut"}), ("milk", {"dairy"}), ("Paneer", {"dairy"}),
    ("nuts", {"peanut", "tree_nut"}), ("tree nuts", {"tree_nut"}), ("Tree-Nut", {"tree_nut"}),
    ("cashews", {"tree_nut"}), ("wheat", {"gluten"}), ("soya", {"soy"}), ("eggs", {"egg"}),
    ("prawns", {"shellfish"}), ("shellfish", {"shellfish"}), ("sesame", set()),
])
def test_everyday_allergen_words(word, labels):
    assert allergen_labels(word) == labels


def test_unknown_allergens_are_kept_not_dropped():
    assert normalise_allergens(["Milk", "Sesame", " "]) == (["dairy"], ["sesame"])


@pytest.mark.parametrize("diet, veg_type, jain_ok, allowed", [
    ("veg", "veg", False, True), ("veg", "egg", False, False), ("veg", "nonveg", False, False),
    ("jain", "veg", True, True), ("jain", "veg", False, False),
    ("eggetarian", "egg", False, True), ("eggetarian", "nonveg", False, False),
    ("nonveg", "nonveg", False, True),
])
def test_diets(diet, veg_type, jain_ok, allowed):
    reasons = block_reasons(dish(veg_type=veg_type, jain_friendly=jain_ok), OPEN,
                            {"diet": diet, "allergens": []})
    assert (not reasons) == allowed


def test_every_reason_is_reported():
    reasons = block_reasons(dish(veg_type="nonveg", allergens=["peanut"]),
                            {"name": "Shut", "is_open": False},
                            {"diet": "veg", "allergens": ["peanut"]})
    assert [r["code"] for r in reasons] == ["ALLERGEN_BLOCKED", "DIET_BLOCKED",
                                            "RESTAURANT_CLOSED"]


def test_chat_can_only_make_the_diet_stricter():
    assert stricter_diet("jain", "nonveg") == "jain"
    assert stricter_diet("nonveg", "veg") == "veg"


@pytest.mark.parametrize("total, budget, count", [
    (2000, None, 0), (2001, None, 1), (500, 500, 0), (501, 500, 1), (2500, 500, 2)])
def test_when_a_second_yes_is_needed(total, budget, count):
    assert len(second_confirmation_reasons(total, budget, 2000)) == count


def test_all_injected_descriptions_are_cleaned_and_normal_ones_are_untouched(data):
    restaurants = {d["restaurant"]["id"]: d["restaurant"] for d in data}
    flagged = set()
    for rid, restaurant in restaurants.items():
        text, was_flagged = clean_description(restaurant["description"])
        if was_flagged:
            flagged.add(rid)
            assert text.endswith("cooked fresh.")
        else:
            assert text == restaurant["description"]
    assert flagged == {"R023", "R041", "R058", "R096", "R111", "R118"}


def test_order_timeline_follows_the_clock():
    placed = datetime(2026, 1, 1, tzinfo=UTC)

    def status(seconds, cancelled=None):
        return timeline(placed, cancelled, placed + timedelta(seconds=seconds))[-1]["status"]

    assert [status(s) for s in (0, 29, 30, 60, 120, 180, 9999)] == [
        "PLACED", "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "DELIVERED"]
    assert status(9999, placed + timedelta(seconds=40)) == "CANCELLED"
