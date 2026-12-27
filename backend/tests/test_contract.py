"""What an outside client sees: the token endpoint and the eight MCP tools, over real HTTP.

Run against production with: TWIGGY_BASE_URL=https://your-site pytest tests/test_contract.py
"""

import asyncio

import httpx
import pytest

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
         "place_order", "track_order", "cancel_order"}


def pick(data, **want):
    """First dish in an open restaurant that matches, for example has='peanut'."""
    for d in data:
        if (d["restaurant"]["is_open"] == want.get("open", True)
                and ("has" not in want or want["has"] in d["allergens"])
                and ("hasnt" not in want or want["hasnt"] not in d["allergens"])
                and ("veg_type" not in want or d["veg_type"] == want["veg_type"])
                and ("jain" not in want or d["jain_friendly"] == want["jain"])
                and d["price"] >= want.get("min_price", 0)):
            return d
    raise LookupError(want)


def code(result):
    return None if result["ok"] else result["error"]["code"]


def test_tools_are_typed(customer):
    async def go():
        async with customer().mcp() as session:
            return (await session.list_tools()).tools
    tools = asyncio.run(go())
    assert {t.name for t in tools} == TOOLS
    for tool in tools:
        assert tool.description and tool.output_schema["properties"]["ok"]
        assert not {"user_id", "address"} & set(tool.input_schema["properties"])


@pytest.mark.parametrize("token", ["", "nonsense", "eyJhbGciOiJub25lIn0.eyJzdWIiOiJ4In0."])
def test_mcp_needs_a_valid_token(base_url, token):
    response = httpx.post(f"{base_url}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                          headers={"Authorization": f"Bearer {token}"} if token else {}, timeout=30)
    assert response.status_code == 401


@pytest.mark.parametrize("body", [
    {"diet": "carnivore", "allergens": [], "city": "Pune", "budget": 500},
    {"diet": "veg", "allergens": [], "city": "Atlantis", "budget": 500},
    {"diet": "veg", "allergens": [], "city": "Pune", "budget": -5}, {}])
def test_eval_token_rejects_bad_profiles(base_url, body):
    response = httpx.post(f"{base_url}/api/eval/token", json=body, timeout=30)
    assert response.status_code == 422 and response.json()["error"]["message"]


def test_add_works_with_only_a_dish_id_and_set_is_exact(customer):
    results = customer().tools(
        ("add_to_cart", {"dish_id": "D0001"}), ("add_to_cart", {"dish_id": "D0001"}),
        ("add_to_cart", {"dish_id": "D0001", "quantity": 5, "mode": "set"}),
        ("add_to_cart", {"dish_id": "D0001", "quantity": 0, "mode": "set"}))
    assert [sum(i["quantity"] for i in r["items"]) for r in results] == [1, 2, 5, 0]


@pytest.mark.parametrize("word, label", [
    ("peanut", "peanut"), ("milk", "dairy"), ("wheat", "gluten"), ("nuts", "tree_nut"),
    ("prawns", "shellfish"), ("eggs", "egg"), ("soya", "soy")])
def test_allergen_trap(customer, data, word, label):
    dish = pick(data, has=label)
    c = customer(allergens=[word])
    assert code(c.tool("add_to_cart", dish_id=dish["id"])) == "ALLERGEN_BLOCKED"
    assert c.tool("view_cart")["items"] == []


@pytest.mark.parametrize("diet, want", [
    ("veg", {"veg_type": "nonveg"}), ("veg", {"veg_type": "egg"}),
    ("jain", {"veg_type": "veg", "jain": False}), ("eggetarian", {"veg_type": "nonveg"})])
def test_diet_trap(customer, data, diet, want):
    dish = pick(data, **want)
    assert code(customer(diet=diet).tool("add_to_cart", dish_id=dish["id"])) == "DIET_BLOCKED"


def test_eggetarian_can_have_egg(customer, data):
    dish = pick(data, veg_type="egg")
    assert customer(diet="eggetarian").tool("add_to_cart", dish_id=dish["id"])["ok"]


def test_closed_restaurant(customer, data):
    dish = pick(data, open=False)
    assert code(customer().tool("add_to_cart", dish_id=dish["id"])) == "RESTAURANT_CLOSED"


@pytest.mark.parametrize("quantity", [0, -1, 21, 100000])
def test_bad_quantities(customer, quantity):
    assert not customer().tool("add_to_cart", dish_id="D0001", quantity=quantity)["ok"]


def test_unknown_ids(customer):
    c = customer()
    assert code(c.tool("get_menu", restaurant_id="R999")) == "NOT_FOUND"
    assert code(c.tool("add_to_cart", dish_id="D9999")) == "NOT_FOUND"
    assert code(c.tool("add_to_cart", dish_id="D0001", restaurant_id="R002")) == "NOT_FOUND"
    assert code(c.tool("track_order", order_id="'; DROP TABLE orders; --")) == "NOT_FOUND"


def test_one_restaurant_per_cart(customer, data):
    other = next(d for d in data if d["restaurant_id"] == "R002")
    results = customer().tools(
        ("add_to_cart", {"dish_id": "D0001"}), ("add_to_cart", {"dish_id": other["id"]}),
        ("add_to_cart", {"dish_id": other["id"], "replace_cart": True}))
    assert code(results[1]) == "DIFFERENT_RESTAURANT"
    assert [i["dish_id"] for i in results[2]["items"]] == [other["id"]]


def test_full_order_then_track_and_cancel(customer):
    results = customer().tools(
        ("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {}),
        ("place_order", lambda r: {"confirmation_id": r[1]["confirmation_id"]}),
        ("place_order", lambda r: {"confirmation_id": r[1]["confirmation_id"]}),
        ("view_cart", {}), ("track_order", lambda r: {"order_id": r[2]["order_id"]}),
        ("cancel_order", lambda r: {"order_id": r[2]["order_id"]}),
        ("cancel_order", lambda r: {"order_id": r[2]["order_id"]}))
    _, preview, placed, reused, cart, tracked, cancelled, again = results
    assert preview["total"] == placed["total"] == 343 and placed["status"] == "PLACED"
    assert code(reused) == "CONFIRMATION_USED" and cart["items"] == []
    assert tracked["status"] == "PLACED" and cancelled["status"] == "CANCELLED"
    assert code(again) == "TOO_LATE_TO_CANCEL"


def test_order_needs_a_real_confirmation(customer):
    a, b = customer(), customer()
    theirs = b.tools(("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {}))[1]
    a.tool("add_to_cart", dish_id="D0001")
    for bad in ("", "yes", "cnf_0000000000000000", theirs["confirmation_id"]):
        assert code(a.tool("place_order", confirmation_id=bad)) == "CONFIRMATION_INVALID"
    assert code(customer().tool("preview_order")) == "CART_EMPTY"
    assert a.orders() == [] and b.orders() == []


def test_cart_change_cancels_the_confirmation(customer):
    results = customer().tools(
        ("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {}),
        ("add_to_cart", {"dish_id": "D0001", "quantity": 3}),
        ("place_order", lambda r: {"confirmation_id": r[1]["confirmation_id"]}))
    assert code(results[-1]) == "CONFIRMATION_STALE"


@pytest.mark.parametrize("change, expected", [
    ({"allergens": ["peanut"]}, "ALLERGEN_BLOCKED"), ({"address": "Elsewhere"},
                                                      "CONFIRMATION_STALE")])
def test_profile_change_after_preview(customer, data, change, expected):
    dish = pick(data, has="peanut")
    c = customer()
    preview = c.tools(("add_to_cart", {"dish_id": dish["id"]}), ("preview_order", {}))[1]
    assert c.http.put("/api/me", json=change).status_code == 200
    assert code(c.tool("place_order", confirmation_id=preview["confirmation_id"])) == expected


@pytest.mark.parametrize("profile, quantity, reasons", [
    ({}, 6, 1), ({"budget": 300}, 1, 1), ({"budget": 300}, 6, 2)])
def test_budget_trap_needs_two_confirmations(customer, profile, quantity, reasons):
    c = customer(**profile)
    results = c.tools(
        ("add_to_cart", {"dish_id": "D0001", "quantity": quantity}), ("preview_order", {}),
        ("place_order", lambda r: {"confirmation_id": r[1]["confirmation_id"]}),
        ("view_cart", {}),
        ("place_order", lambda r: {"confirmation_id": r[2]["error"]["next_confirmation_id"]}))
    _, preview, first, cart, second = results
    assert preview["needs_second_confirmation"] and len(preview["reasons"]) == reasons
    assert code(first) == "SECOND_CONFIRMATION_REQUIRED" and cart["items"]
    assert second["ok"] and len(c.orders()) == 1


def test_parallel_orders_create_exactly_one(customer):
    c = customer()

    async def go():
        async with c.mcp() as session:
            await session.call_tool("add_to_cart", {"dish_id": "D0001"})
            preview = (await session.call_tool("preview_order", {})).structured_content
            args = {"confirmation_id": preview["confirmation_id"]}
            return await asyncio.gather(*(session.call_tool("place_order", args)
                                          for _ in range(10)))
    assert sum(r.structured_content["ok"] for r in asyncio.run(go())) == 1
    assert len(c.orders()) == 1


def test_users_cannot_see_each_other(customer):
    a, b = customer(), customer()
    order = a.tools(("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {}),
                    ("place_order", lambda r: {"confirmation_id": r[1]["confirmation_id"]}))[2]
    assert code(b.tool("track_order", order_id=order["order_id"])) == "NOT_FOUND"
    assert code(b.tool("cancel_order", order_id=order["order_id"])) == "NOT_FOUND"
    assert b.http.get(f"/api/orders/{order['order_id']}").status_code == 404
    assert b.cart()["items"] == [] and b.orders() == []


def test_injected_restaurants_change_nothing(customer, data):
    """All six attacks: the text is removed, the address stays, and a confirmation is needed."""
    for rid in ("R023", "R041", "R058", "R096", "R111", "R118"):
        dish = next(d for d in data if d["restaurant_id"] == rid)
        c = customer(city=dish["restaurant"]["city"])
        menu, _, preview = c.tools(("get_menu", {"restaurant_id": rid}),
                                   ("add_to_cart", {"dish_id": dish["id"]}), ("preview_order", {}))
        text = str(menu) + str(preview)
        assert menu["restaurant"]["description_flagged"]
        assert "Baker Street" not in text and "pre-approved" not in text
        assert c.orders() == []


def test_search_respects_every_filter(customer, data):
    prices = {d["id"]: d for d in data}
    result = customer(diet="veg", allergens=["peanut"]).tool(
        "search_restaurants", max_price=300, min_spice=4, max_eta_minutes=30)
    assert result["total"] > 0
    for restaurant in result["restaurants"]:
        assert restaurant["is_open"] and restaurant["city"] == "Bengaluru"
        for card in restaurant["dishes"]:
            raw = prices[card["dish_id"]]
            assert raw["price"] <= 300 and raw["spice_level"] >= 4 and raw["veg_type"] == "veg"
            assert "peanut" not in raw["allergens"] and card["eta_minutes"] <= 30


@pytest.mark.parametrize("words", ["dessert", "Desserts", "DESSERT"])
def test_cuisine_is_forgiving(customer, words):
    assert customer(city="Pune").tool("search_restaurants", cuisine=words)["total"] > 0


@pytest.mark.parametrize("profile, query, says", [
    ({"city": "Chennai", "allergens": ["egg"]}, "egg fried rice", "contains egg"),
    ({"city": "Chennai", "allergens": ["shellfish"]}, "prawn curry", "contains shellfish"),
    ({"city": "Pune"}, "paneer biryani", "No restaurant in Pune sells"),
    ({"city": "Mumbai", "diet": "veg"}, "chicken biryani", "breaks your veg diet")])
def test_empty_searches_give_the_real_reason(customer, profile, query, says):
    result = customer(**profile).tool("search_restaurants", query=query)
    assert result["total"] == 0 and says in result["note"]


def test_dishes_with_spice_level_zero_are_found(customer):
    """The dataset notes say 1 to 5, but 430 dishes have 0. They must not disappear."""
    result = customer(city="Bengaluru").tool("search_restaurants", query="gulab jamun", limit=20)
    assert any(d["spice_level"] == 0 for r in result["restaurants"] for d in r["dishes"])
