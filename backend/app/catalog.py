"""Restaurants and dishes, read from the database once per process. They never change at runtime."""

import re
from functools import lru_cache

from app import db
from app.domain.guardrails import clean_description


class Catalog:
    def __init__(self, restaurants: list[dict], dishes: list[dict]):
        self.restaurants = {}
        for r in restaurants:
            text, flagged = clean_description(r["description"])
            self.restaurants[r["id"]] = r | {"description": text, "description_flagged": flagged}
        self.dishes = {d["id"]: d for d in dishes}
        self.menu = {rid: [] for rid in self.restaurants}
        for d in dishes:
            self.menu[d["restaurant_id"]].append(d)
        self.cities = sorted({r["city"] for r in restaurants})
        self.cuisines = sorted({r["cuisine"] for r in restaurants})
        self.city_centre = {}
        for city in self.cities:
            here = [r for r in restaurants if r["city"] == city]
            self.city_centre[city] = (sum(r["lat"] for r in here) / len(here),
                                      sum(r["lng"] for r in here) / len(here))
        # Words that appear in dish names, used to recognise food in a sentence.
        self.dish_words = {stem(w) for d in dishes for w in words(base_name(d["name"]))}

    def restaurant_of(self, dish: dict) -> dict:
        return self.restaurants[dish["restaurant_id"]]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def stem(word: str) -> str:
    """'biryanis' -> 'biryani', 'desserts' -> 'dessert'. Enough for menu words."""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def base_name(dish_name: str) -> str:
    """'Paneer Biryani (Large)' -> 'Paneer Biryani'"""
    return dish_name.split(" (")[0]


@lru_cache(maxsize=1)
def catalog() -> Catalog:
    with db.transaction() as conn:
        restaurants = conn.execute("SELECT * FROM restaurants ORDER BY id").fetchall()
        dishes = conn.execute("SELECT * FROM dishes ORDER BY id").fetchall()
    return Catalog(restaurants, dishes)
