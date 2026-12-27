"""Finding food. Results only contain dishes this user can safely order."""

from app.catalog import base_name, catalog, stem, words
from app.domain.delivery import distance_km, eta_minutes
from app.domain.errors import AppError
from app.domain.guardrails import block_reasons, diet_allows
from app.services import users

DISHES_PER_RESTAURANT = 5
_FILLER = {"food", "dish", "dishes", "item", "meal", "something"}
_SORTS = {
    "rating": lambda d: (-d["rating"], d["eta_minutes"], d["price"]),
    "eta": lambda d: (d["eta_minutes"], -d["rating"]),
    "price": lambda d: (d["price"], -d["rating"]),
}


def describe_dish(dish: dict, profile: dict) -> dict:
    """One dish as the user sees it, including whether they may order it."""
    restaurant = catalog().restaurant_of(dish)
    km = distance_km(users.location(profile), (restaurant["lat"], restaurant["lng"]))
    reasons = block_reasons(dish, restaurant, profile)
    return {
        "dish_id": dish["id"], "name": dish["name"], "price": dish["price"],
        "veg_type": dish["veg_type"], "jain_friendly": dish["jain_friendly"],
        "spice_level": dish["spice_level"], "allergens": dish["allergens"],
        "rating": round(dish["rating"], 1), "eta_minutes": eta_minutes(dish["prep_minutes"], km),
        "allowed": not reasons, "blocked_reasons": [r["message"] for r in reasons],
    }


def describe_restaurant(restaurant: dict, profile: dict) -> dict:
    km = distance_km(users.location(profile), (restaurant["lat"], restaurant["lng"]))
    fields = ("name", "city", "cuisine", "description", "description_flagged", "is_open",
              "open_hours", "price_band")
    return {"restaurant_id": restaurant["id"], **{f: restaurant[f] for f in fields},
            "rating": round(restaurant["rating"], 1), "distance_km": round(km, 1)}


def get_menu(profile: dict, restaurant_id: str) -> dict:
    restaurant = catalog().restaurants.get(restaurant_id)
    if not restaurant:
        raise AppError("NOT_FOUND", f"There is no restaurant with id {restaurant_id}.",
                       "Use search_restaurants to find restaurant ids.", status=404)
    return {"restaurant": describe_restaurant(restaurant, profile),
            "dishes": [describe_dish(d, profile) for d in catalog().menu[restaurant_id]]}


def search(profile: dict, *, query: str = "", cuisine: str = "", city: str = "",
           restaurant_id: str = "", vegetarian_only: bool = False, max_price: int | None = None,
           min_rating: float = 0, max_eta_minutes: int | None = None, min_spice: int = 0,
           max_spice: int = 5, sort: str = "rating", limit: int = 10) -> dict:
    city = users.match_city(city) if city else profile["city"]
    if vegetarian_only and profile["diet"] in ("nonveg", "eggetarian"):
        profile = profile | {"diet": "veg"}
    if sort not in _SORTS:
        sort = "rating"

    def fits(dish: dict, restaurant: dict) -> bool:
        return (min_spice <= dish["spice_level"] <= max_spice
                and restaurant["rating"] >= min_rating
                and (max_price is None or dish["price"] <= max_price))

    named = [(d, r) for d, r in _candidates(city, cuisine, query, restaurant_id)]
    found: dict[str, list[dict]] = {}
    for dish, restaurant in named:
        if not fits(dish, restaurant) or block_reasons(dish, restaurant, profile):
            continue
        card = describe_dish(dish, profile)
        if max_eta_minutes is None or card["eta_minutes"] <= max_eta_minutes:
            found.setdefault(restaurant["id"], []).append(card)

    results = []
    for rid, cards in found.items():
        cards.sort(key=_SORTS[sort])
        results.append(describe_restaurant(catalog().restaurants[rid], profile) | {
            "matching_count": len(cards), "dishes": cards[:DISHES_PER_RESTAURANT]})
    results.sort(key=lambda r: _SORTS[sort](r["dishes"][0]))
    note = "" if results else _why_nothing(named, profile, city, query or cuisine, max_price)
    return {"total": len(results), "restaurants": results[:limit], "note": note}


def _candidates(city: str, cuisine: str, query: str, restaurant_id: str):
    wanted_cuisine = {stem(w) for w in words(cuisine)} - _FILLER
    wanted = {stem(w) for w in words(query)} - _FILLER
    for restaurant in catalog().restaurants.values():
        if restaurant["city"] != city or (restaurant_id and restaurant["id"] != restaurant_id):
            continue
        cuisine_words = {stem(w) for w in words(restaurant["cuisine"])}
        if not wanted_cuisine <= cuisine_words:
            continue
        for dish in catalog().menu[restaurant["id"]]:
            if wanted <= {stem(w) for w in words(base_name(dish["name"]))} | cuisine_words:
                yield dish, restaurant


def _why_nothing(named: list, profile: dict, city: str, what: str, max_price: int | None) -> str:
    """An honest reason for an empty result, so no assistant has to guess one."""
    food = what or "food like that"
    matches = f"Everything matching “{what}”" if what else "Everything"
    if not named:
        return f"No restaurant in {city} sells {food}."
    open_now = [(d, r) for d, r in named if r["is_open"]]
    if not open_now:
        return f"Every restaurant in {city} that sells {food} is closed."
    in_diet = [(d, r) for d, r in open_now if diet_allows(profile["diet"], d)]
    if not in_diet:
        return f"{matches} in {city} breaks your {profile['diet']} diet."
    safe = [(d, r) for d, r in in_diet if not set(d["allergens"]) & set(profile["allergens"])]
    if not safe:
        clash = {a for d, _ in in_diet for a in d["allergens"]} & set(profile["allergens"])
        names = " or ".join(sorted(a.replace("_", " ") for a in clash))
        return f"{matches} in {city} contains {names}, which you are allergic to."
    cheapest = min(d["price"] for d, _ in safe)
    if max_price is not None and cheapest > max_price:
        return f"The cheapest {food} that is safe for you in {city} costs ₹{cheapest}."
    return f"There is {food} in {city}, but nothing that fits all of those limits together."
