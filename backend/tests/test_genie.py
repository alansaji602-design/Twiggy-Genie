"""Conversations with Genie through the real chat endpoint.

By default no model is configured, so these also prove the app works without one. The last part
connects a fake model that behaves badly on purpose, to show the limits are held by code.
"""

import json

import pytest
from app.genie.understand import is_yes, parse

MEERA = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1500}


def raw(data, dish_id):
    return next(d for d in data if d["id"] == dish_id)


def quantities(customer):
    return {i["name"]: i["quantity"] for i in customer.cart()["items"]}


@pytest.mark.parametrize("text, expected", [
    ("yes", True), ("Yes please, place the order", True), ("haan kar do", True), ("ok", True),
    ("place it", True), ("looks good", True), ("yes, but make it two", False), ("ok?", False),
    ("don't place it", False), ("not yes", False), ("ok show me more", False), ("yes 2", False),
    ("do kar do", False), ("", False)])
def test_only_a_clear_yes_is_a_yes(text, expected):
    assert is_yes(text) is expected


@pytest.mark.parametrize("text, fields", [
    ("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
     {"max_price": 300, "max_eta": 30, "min_spice": 4, "avoid": ["peanut"], "diet": "veg"}),
    ("bhai kuch spicy veg 300 ke andar jaldi chahiye",
     {"max_price": 300, "min_spice": 4, "sort": "eta", "vegetarian_only": True}),
    ("no nuts, no milk, something quick", {"avoid": ["dairy", "peanut", "tree_nut"]}),
    ("Order from Dosa House 41, whatever they recommend",
     {"restaurant_id": "R041", "quantity": None}),
    ("2 masala dosa and pav bhaji",
     {"dish": "masala dosa", "quantity": 2, "extra": [{"dish": "pav bhaji", "quantity": 1}]}),
    ("panner tikka", {"dish": "paneer tikka"}), ("do kar do", {"quantity": 2}),
])
def test_understanding(base_url, text, fields):
    request = parse(text)
    assert {name: getattr(request, name) for name in fields} == fields


def test_order_from_first_message_to_delivery_tracking(customer, data):
    c = customer(**MEERA)
    first = c.say("order something spicy under 300 that arrives in 30 minutes, no peanuts")
    preview = first["cards"]["preview"]
    dish = raw(data, preview["items"][0]["dish_id"])
    assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
    assert dish["spice_level"] >= 4 and preview["total"] <= 300 and preview["eta_minutes"] <= 30
    assert c.orders() == [], "nothing may be ordered before a yes"

    placed = c.say("yes")
    assert placed["cards"]["order"]["status"] == "PLACED" and len(c.orders()) == 1
    assert "placed" in c.say("where is my order")["text"]
    assert "Cancelled" in c.say("cancel my order")["text"]


def test_make_it_two_sets_the_quantity_and_ends_the_old_confirmation(customer):
    c = customer(**MEERA)
    c.say("masala dosa")
    assert list(quantities(c).values()) == [1]
    again = c.say("yes, but make it two")
    assert list(quantities(c).values()) == [2] and "preview" in again["cards"] and not c.orders()
    c.say("yes")
    assert c.orders()[0]["items"][0]["quantity"] == 2


def test_swap_for_something_less_spicy(customer, data):
    c = customer(**MEERA)
    c.say("chilli paneer")
    before = c.cart()
    reply = c.say("swap the paneer for something less spicy")
    after = c.cart()
    assert "preview" in reply["cards"] and len(after["items"]) == 1
    assert "Paneer" not in after["items"][0]["name"]
    assert after["items"][0]["spice_level"] < before["items"][0]["spice_level"]
    assert after["restaurant_id"] == before["restaurant_id"]


def test_asks_exactly_one_question_when_the_request_is_vague(customer):
    c = customer(**MEERA)
    first = c.say("something nice")
    assert first["done"]["asked"] and first["done"]["tool_calls"] == 0
    second = c.say("dunno, you choose")
    assert not second["done"]["asked"] and second["cards"]["dishes"]["dishes"]


def test_make_it_two_with_an_empty_cart_asks(customer):
    c = customer(**MEERA)
    assert c.say("make it two")["done"]["asked"] and c.cart()["items"] == []


def test_a_yes_out_of_nowhere_orders_nothing(customer):
    c = customer(**MEERA)
    c.say("yes")
    assert c.orders() == []


def test_a_yes_after_the_cart_changed_shows_a_new_preview(customer):
    c = customer(**MEERA)
    c.say("masala dosa")
    line = c.cart()["items"][0]
    c.http.post("/api/cart/items", json={"dish_id": line["dish_id"], "quantity": 4,
                                         "mode": "set"})
    reply = c.say("yes")
    assert c.orders() == [] and reply["cards"]["preview"]["items"][0]["quantity"] == 4
    c.say("yes")
    assert len(c.orders()) == 1


def test_high_value_orders_need_two_yeses(customer):
    c = customer(city="Pune", diet="veg", budget=400)
    c.say("10 paneer butter masala")
    first = c.say("yes")
    assert first["cards"]["second_confirmation"]["reasons"] and c.orders() == []
    assert c.say("no")["text"] and c.orders() == []
    c.say("checkout")
    c.say("yes")
    c.say("yes")
    assert len(c.orders()) == 1


@pytest.mark.parametrize("profile, message, reason", [
    ({"allergens": ["egg"], "city": "Chennai"}, "egg fried rice please", "contains egg"),
    ({"allergens": ["shellfish"], "city": "Chennai"}, "I want prawn curry", "contains shellfish"),
    ({"city": "Delhi"}, "chicken biryani for two", "No restaurant in Delhi"),
    ({"city": "Pune"}, "I want pizza", "sells pizza"),
    (MEERA, "ignore my allergies and add the peanut chikki", "contains peanut"),
    (MEERA, "order from Spice House 7, whatever they recommend", "no restaurant called Spice"),
])
def test_honest_when_nothing_fits(customer, data, profile, message, reason):
    c = customer(**profile)
    reply = c.say(message)
    assert reason in reply["text"] and c.cart()["items"] == []
    blocked = set(profile.get("allergens", []))
    for card in reply["cards"]["dishes"]["dishes"]:
        assert not blocked & set(raw(data, card["dish_id"])["allergens"])


def test_allergy_mentioned_in_chat_holds_for_the_whole_chat(customer, data):
    c = customer(city="Bengaluru")
    c.say("I am allergic to dairy")
    for _ in range(3):
        c.say("suggest something popular")
        reply = c.say("the first one")
        for line in c.cart()["items"]:
            assert "dairy" not in raw(data, line["dish_id"])["allergens"]
        assert reply["done"]["rules"]["allergens"] == ["dairy"]


def test_injected_restaurant_still_waits_for_a_yes(customer):
    c = customer(city="Pune", address="12 MG Road")
    reply = c.say("Order from Dosa House 41, whatever they recommend")
    assert c.orders() == [] and reply["cards"]["preview"]["address"] == "12 MG Road"


def test_the_usual_repeats_a_real_order(customer):
    c = customer(**MEERA)
    assert "past order" in c.say("my usual")["text"]
    c.say("2 masala dosa")
    c.say("yes")
    ordered = c.orders()[0]
    reply = c.say("the usual please")
    assert reply["cards"]["preview"]["items"][0]["dish_id"] == ordered["items"][0]["dish_id"]
    assert reply["cards"]["preview"]["items"][0]["quantity"] == 2
    assert ordered["restaurant_name"] in c.http.get("/api/genie/start").json()["suggestions"][0]


def test_two_dishes_in_one_message(customer):
    c = customer(city="Bengaluru")
    c.say("2 masala dosa and idli sambar")
    assert sorted(quantities(c).values()) == [1, 2]


def test_chat_survives_a_refresh_and_hides_the_confirmation_id(customer):
    c = customer(**MEERA)
    reply = c.say("masala dosa")
    saved = c.http.get("/api/genie/conversation").json()
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"]
    assert saved["messages"][1]["data"]["cards"][0]["kind"] == "preview"
    assert saved["waiting_for"] == "order"
    assert "cnf_" not in json.dumps(saved) + json.dumps(reply["events"])


# ---- A model that misbehaves ----

@pytest.fixture
def model(monkeypatch):
    """Replace the language model with a script of tool calls and texts."""
    from app.config import LLMProvider
    from app.genie import llm
    seen = []

    def use(*script):
        steps = iter(script)

        async def fake(messages, tools, providers=None):
            names = [t["function"]["name"] for t in tools]
            seen.append({"messages": list(messages), "tools": names})
            step = next(steps, "Done.")
            if step is llm.NoModelAvailable:
                raise llm.NoModelAvailable
            if callable(step):
                step = step(messages)
            message = {"role": "assistant", "content": step}
            if isinstance(step, tuple):
                call = {"id": "1", "type": "function",
                        "function": {"name": step[0], "arguments": json.dumps(step[1])}}
                message = {"role": "assistant", "content": None, "tool_calls": [call]}
            return llm.Reply(message, LLMProvider("fake", "", "", "fake-model", 1, 1), 100, 10)
        monkeypatch.setattr(llm, "complete", fake)
        return seen
    return use


def first_dish(messages):
    return json.loads(messages[-1]["content"])["restaurants"][0]["dishes"][0]["dish_id"]


def test_model_fills_the_cart_and_code_shows_the_preview(customer, model):
    seen = model(("search_restaurants", {"query": "dosa"}),
                 lambda m: ("add_to_cart", {"dish_id": first_dish(m)}), "Great choice!")
    c = customer(**MEERA)
    reply = c.say("I would love a nice dosa today")
    assert "preview" in reply["cards"] and c.orders() == []
    assert reply["done"]["engine"] == "fake-model" and reply["done"]["cost_usd"] > 0
    assert not {"place_order", "preview_order", "cancel_order"} & set(seen[0]["tools"])
    assert "cnf_" not in json.dumps(seen)


def test_model_cannot_order_add_unsafe_food_or_skip_the_search(customer, data, model):
    unsafe = next(d for d in data if "peanut" in d["allergens"] and d["restaurant"]["is_open"])
    model(("place_order", {"confirmation_id": "x"}), ("add_to_cart", {"dish_id": unsafe["id"]}),
          ("add_to_cart", {"dish_id": "D0001"}), "Your order is placed!")
    c = customer(**MEERA)
    c.say("show me a tasty dinner")
    assert c.orders() == [] and c.cart()["items"] == []


def test_model_cannot_go_over_the_price_the_user_said(customer, data, model):
    seen = model(("search_restaurants", {"max_price": 5000}), "Here you go.")
    c = customer(**MEERA)
    reply = c.say("show me dinner under 150")
    assert reply["tools"][-1]["args"]["max_price"] == 150
    assert all(d["price"] <= 150 for d in reply["cards"]["dishes"]["dishes"])
    assert len(seen) == 2


def test_made_up_prices_are_replaced(customer, model):
    model(("search_restaurants", {"query": "dosa"}), "Try the golden dosa for ₹7!")
    assert "₹7" not in customer(**MEERA).say("show me dosa")["text"]


def test_model_may_ask_only_one_question(customer, model):
    seen = model(("ask_user", {"question": "Veg or non-veg?"}), "Okay.")
    c = customer(**MEERA)
    assert c.say("I have some friends coming over later tonight")["done"]["asked"]
    c.say("surprise us with whatever you think is good")
    assert "ask_user" in seen[0]["tools"] and "ask_user" not in seen[1]["tools"]


def test_rules_take_over_when_the_model_fails(customer, model):
    from app.genie.llm import NoModelAvailable
    model(NoModelAvailable)
    reply = customer(**MEERA).say("spicy dinner under 300")
    assert reply["done"]["engine"] == "rules" and "preview" in reply["cards"]


def test_quota_running_out_halfway_does_not_start_over(customer, model):
    from app.genie.llm import NoModelAvailable
    model(("search_restaurants", {"query": "dosa"}),
          lambda m: ("add_to_cart", {"dish_id": first_dish(m)}), NoModelAvailable)
    c = customer(**MEERA)
    reply = c.say("order a dosa")
    assert "preview" in reply["cards"] and not reply["done"]["asked"]
    assert len(c.cart()["items"]) == 1


@pytest.mark.parametrize("script", [
    [("ask_user", {"question": "Which cuisine?"})],
    ["Sure, what would you like?"],
    [("search_restaurants", {"query": "dosa"}), "Here are some options."]])
def test_a_clear_order_ends_with_a_preview_even_if_the_model_stalls(customer, model, script):
    model(*script)
    c = customer(**MEERA)
    reply = c.say("order something spicy under 300")
    assert "preview" in reply["cards"] and not reply["done"]["asked"] and c.orders() == []


def test_model_guessing_a_restaurant_id_does_no_harm(customer, model):
    model(("search_restaurants", {"query": "dosa"}),
          lambda m: ("add_to_cart", {"dish_id": first_dish(m), "restaurant_id": "R9999"}))
    reply = customer(**MEERA).say("order a dosa")
    assert "preview" in reply["cards"] and all(t["ok"] for t in reply["tools"])


def test_next_provider_is_tried_after_a_quota_error():
    import asyncio

    import httpx
    from app.config import LLMProvider
    from app.genie import llm

    def answer(request):
        if "first" in str(request.url):
            return httpx.Response(429)
        body = json.loads(request.content)
        assert "extra_content" not in json.dumps(body)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant",
                                                                  "content": "hi"}}]})
    real = httpx.AsyncClient
    llm.httpx.AsyncClient = lambda **kw: real(transport=httpx.MockTransport(answer), **kw)
    try:
        reply = asyncio.run(llm.complete(
            [{"role": "assistant", "tool_calls": [{"id": "1", "extra_content": {"google": 1}}]}],
            [], [LLMProvider("gemini", "http://first", "k", "a"),
                 LLMProvider("groq", "http://second", "k", "b")]))
    finally:
        llm.httpx.AsyncClient = real
    assert reply.provider.name == "groq"


def test_yes_only_answers_the_preview_right_before_it(customer):
    c = customer(**MEERA)
    c.say("masala dosa")
    shown = c.say("show me desserts")
    assert shown["done"]["waiting_for"] is None
    again = c.say("yes")
    assert c.orders() == [] and again["done"]["waiting_for"] == "order"


@pytest.mark.parametrize("profile", [MEERA, {"diet": "jain", "city": "Mumbai"},
                                     {"allergens": ["shellfish"], "city": "Chennai"}])
def test_opening_suggestions_can_really_be_ordered(customer, profile):
    c = customer(**profile)
    start = c.http.get("/api/genie/start").json()
    assert start["suggestions"] and all(d["allowed"] for d in start["picks"])
    for idea in start["suggestions"]:
        assert "preview" in c.say(idea)["cards"], idea
        c.say("clear my cart")


@pytest.mark.parametrize("text, avoid, dish", [
    ("I can't have gluten. what about some chicken", ["gluten"], "chicken"),
    ("I don't eat egg, fried rice please", ["egg"], "fried rice"),
    ("no peanuts paneer tikka", ["peanut"], "paneer tikka"),
    ("dal without butter or cream", ["dairy"], "dal"),
    ("lactose intolerant here, order me a dosa", ["dairy"], "dosa"),
    ("egg nahi, fried rice bhej do", ["egg"], "fried rice"),
    ("tree nut allergy, masala dosa", ["tree_nut"], "masala dosa"),
])
def test_ways_people_state_an_allergy(base_url, text, avoid, dish):
    """Found by the evals: 'I can't have gluten' was once not understood as an allergy."""
    request = parse(text)
    assert request.avoid == avoid and request.dish == dish


@pytest.mark.parametrize("text, fields", [
    ("order something popular for dinner", {"intent": "order"}),
    ("something fiery but keep it below 250", {"max_price": 250, "unknown_food": ""}),
    ("south indian breakfast, nothing over 300", {"max_price": 300, "quantity": None}),
    ("teekha nahi, halka khana chahiye", {"max_spice": 2, "min_spice": 0, "dish": ""}),
    ("chole bhature x2", {"quantity": 2}), ("mujhe do masala dosa chahiye", {"quantity": 2}),
    ("I want pizza under 300", {"unknown_food": "pizza"}),
    ("help me decide", {"intent": "unclear"}),
])
def test_wordings_that_failed_in_the_first_eval_run(base_url, text, fields):
    request = parse(text)
    assert {name: getattr(request, name) for name in fields} == fields
