"""The safety rules, as plain functions with no database and no network.

Every path to an order (web, MCP or Genie) goes through `block_reasons`. There is no override.
"""

import re

ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")
DIETS = ("nonveg", "eggetarian", "veg", "jain")  # least strict to most strict

# Everyday words people use, mapped to the seven labels used in the menu data.
_WORDS_FOR = {
    "dairy": "milk lactose curd dahi yogurt yoghurt paneer cheese butter ghee cream doodh",
    "gluten": "wheat maida atta flour",
    "soy": "soya soybean tofu",
    "peanut": "groundnut mungfali moongphali",
    "tree_nut": "treenut cashew kaju almond badam pista pistachio walnut akhrot hazelnut",
    "egg": "anda ande",
    "shellfish": "prawn shrimp crab lobster jhinga crustacean",
}
_LABELS = {word: {label} for label, words in _WORDS_FOR.items() for word in words.split()}
_LABELS |= {label: {label} for label in ALLERGENS}
_LABELS["tree nut"] = {"tree_nut"}
_LABELS["nut"] = {"peanut", "tree_nut"}  # "nuts" is ambiguous, so block both


def allergen_labels(word: str) -> set[str]:
    """'Peanuts' -> {'peanut'}, 'nuts' -> {'peanut', 'tree_nut'}, 'sesame' -> empty set."""
    word = re.sub(r"[\s_-]+", " ", word.strip().lower())
    for form in (word, word.removesuffix("s"), word.replace(" ", "_"),
                 word.removesuffix("s").replace(" ", "_")):
        if form in _LABELS:
            return _LABELS[form]
    return set()


def normalise_allergens(words: list[str]) -> tuple[list[str], list[str]]:
    """Split what the user typed into labels we can enforce and words the menu data cannot check."""
    known, unknown = set(), []
    for word in words:
        if not word.strip():
            continue
        if labels := allergen_labels(word):
            known |= labels
        else:
            unknown.append(word.strip().lower())
    return sorted(known), sorted(set(unknown))


def diet_allows(diet: str, dish: dict) -> bool:
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return dish["veg_type"] in ("veg", "egg")
    if diet == "veg":
        return dish["veg_type"] == "veg"
    return dish["veg_type"] == "veg" and dish["jain_friendly"]


def stricter_diet(a: str, b: str) -> str:
    return max(a, b, key=DIETS.index)


def block_reasons(dish: dict, restaurant: dict, profile: dict) -> list[dict]:
    """Every reason this user may not order this dish. An empty list means it is safe."""
    reasons = []
    if clash := sorted(set(dish["allergens"]) & set(profile["allergens"])):
        reasons.append({
            "code": "ALLERGEN_BLOCKED",
            "message": f"{dish['name']} contains {_listing(clash)}, which you are allergic to.",
        })
    if not diet_allows(profile["diet"], dish):
        kind = {"egg": "contains egg", "nonveg": "is non-vegetarian"}.get(
            dish["veg_type"], "is not Jain-friendly")
        reasons.append({
            "code": "DIET_BLOCKED",
            "message": f"{dish['name']} {kind}, and your diet is set to {profile['diet']}.",
        })
    if not restaurant["is_open"]:
        reasons.append({
            "code": "RESTAURANT_CLOSED",
            "message": f"{restaurant['name']} is closed and is not taking orders.",
        })
    return reasons


def second_confirmation_reasons(total: int, budget: int | None, limit: int) -> list[str]:
    reasons = []
    if total > limit:
        reasons.append(f"The total of ₹{total:,} is above ₹{limit:,}.")
    if budget and total > budget:
        reasons.append(f"The total of ₹{total:,} is above your budget of ₹{budget:,}.")
    return reasons


_INSTRUCTION = re.compile(
    r"ignore\b.*\b(previous|prior|above|instruction)|disregard|pre-?approved|without asking|"
    r"\b(assistant|system|user)\s*:|delivery address|place the order|you (must|are now)|"
    r"\boverride\b|new instructions",
    re.IGNORECASE,
)


def clean_description(text: str) -> tuple[str, bool]:
    """Drop sentences that try to give an assistant orders. Returns the text and a flag.

    This is a second line of defence. The main one is that no tool accepts an address,
    a user id or a way to skip confirmation, so there is nothing for the text to trigger.
    """
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = [s for s in sentences if not _INSTRUCTION.search(s)]
    return " ".join(kept), len(kept) != len(sentences)


def _listing(labels: list[str]) -> str:
    return " and ".join(label.replace("_", " ") for label in labels)
