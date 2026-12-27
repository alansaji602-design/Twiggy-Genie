"""Genie: one chat turn, from message to reply.

How a turn is decided, in this order:
1. A pending confirmation. Only code can place an order, only when the message is purely a yes.
2. Edits, tracking, "the usual": understood by rules, so they are exact and cost nothing.
3. Everything else: a language model with tools, or the rules when no model is available.

The model can search and fill the cart. It cannot preview, place or cancel, and it never sees a
confirmation id. Whenever a turn changes the cart, code shows a preview and waits for a yes.
"""

import json
import logging
import re
import time
from collections import Counter

import anyio
from mcp import Client

from app.catalog import base_name, catalog, stem, words
from app.domain.guardrails import DIETS, stricter_diet
from app.genie import llm, store
from app.genie.prompt import ASK_USER_TOOL, system_prompt
from app.genie.understand import Request, describe, is_no, is_yes, parse
from app.mcp_server import acting_as, mcp
from app.services import orders, users

log = logging.getLogger("twiggy.genie")

MAX_MODEL_STEPS = 5
MODEL_TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "track_order"}
CLARIFY = ("What are you in the mood for? You can name a dish or cuisine, or just say something "
           "like “spicy, under ₹300”.")


class Turn:
    """Handles one message. `emit` receives (event, data) pairs as things happen."""

    def __init__(self, user_id: str, message: str, emit):
        self.user_id, self.message, self.emit = user_id, message, emit
        self.cards: list[dict] = []   # what the user was shown, saved so a refresh restores it
        self.tools: list[dict] = []   # the visible trace
        self.usage = {"engine": "rules", "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
        self.asked = False
        self.cart_changed = False

    async def run(self) -> None:
        started = time.perf_counter()
        chat = await _thread(store.current, self.user_id)
        self.chat_id, self.state = chat["id"], chat["state"]
        self.request = parse(self.message)
        self._remember_rules()
        with (acting_as(self.user_id),
              users.with_chat_rules(self.state.get("avoid", []), self.state.get("diet", ""))):
            self.profile = await _thread(users.get_profile, self.user_id)
            async with Client(mcp) as self.client:
                reply = await self._decide()
        self.state["asked"] = self.asked
        metrics = {**self.usage, "ms": round((time.perf_counter() - started) * 1000),
                   "tool_calls": len(self.tools), "asked": self.asked}
        await _thread(store.save_turn, self.chat_id, self.state, self.message, reply,
                      {"cards": self.cards, "tools": self.tools, "metrics": metrics})
        self.emit("text", {"text": reply})
        waiting = (self.state.get("pending") or {}).get("kind")
        self.emit("done", metrics | {"rules": self._active_rules(), "waiting_for": waiting})

    # ---- 1. Decide -------------------------------------------------------------------------

    async def _decide(self) -> str:
        pending = self.state.get("pending")
        if is_yes(self.message):
            if pending and pending["kind"] == "order":
                return await self._place(pending["confirmation_id"])
            if pending and pending["kind"] == "replace_cart":
                self.state["pending"] = None
                return await self._add(pending["dish_id"], pending["quantity"], replace=True)
            cart = await self._cart()
            if cart["items"]:
                return await self._preview("Before I order anything, here is what is in your cart.")
            return "There is nothing waiting to be confirmed. What would you like to eat?"
        self.state["pending"] = None  # a yes only counts right after the preview it answers
        if pending and (is_no(self.message) or self.request.intent == "cancel_order"):
            return "Okay, nothing was ordered. Your cart is still here if you want to change it."

        if is_no(self.message):
            return "No problem. Tell me if you would like something else."

        r = self.request
        handler = {
            "set_quantity": self._set_quantity, "swap": self._swap, "remove": self._remove,
            "clear_cart": self._clear_cart, "show_cart": self._show_cart, "pick": self._pick,
            "checkout": self._checkout, "track": self._track, "cancel_order": self._cancel_order,
            "usual": self._usual,
        }.get(r.intent)
        if handler:
            return await handler()
        if r.intent == "greet":
            return self._greeting()
        if r.intent == "unclear" and len(words(self.message)) < 5:
            return await self._clarify_or_choose()
        if r.unknown_restaurant:
            return await self._no_such_restaurant()
        try:
            return await self._ask_model()
        except llm.NoModelAvailable:
            if self.cart_changed:  # the quota ran out after a dish was added: finish, not restart
                return await self._preview("This is what I have added so far." if r.extra else "")
            if r.intent == "unclear":
                return await self._clarify_or_choose()
            return await (self._browse() if r.intent == "browse" else self._order())

    async def _clarify_or_choose(self) -> str:
        """Ask once. If the answer is still vague, choose something and say so."""
        if not self.state.get("asked"):
            return self._question(CLARIFY)
        self.request = Request(intent="browse")
        return await self._browse("No problem, here are the best-rated dishes that fit your "
                                  "profile. Tap Add on anything you like.")

    def _question(self, text: str) -> str:
        self.asked = True
        return text

    # ---- 2. Rule-based actions -------------------------------------------------------------

    async def _order(self) -> str:
        r, quantity = self.request, self.request.quantity or 1
        cart = await self._cart() if r.adding else {"items": []}
        found = None
        if cart["items"] and not r.restaurant_id:  # "also add": try the same restaurant first
            found = await self._search(restaurant_id=cart["restaurant_id"])
            if not found["restaurants"]:
                return (f"{cart['restaurant_name']} has no {describe(r)} that is safe for you. One "
                        "order comes from one restaurant, so I left your cart as it is.")
        found = found or await self._search()
        if not found["restaurants"]:
            return await self._nothing_found(found["note"])
        if r.extra:
            return await self._add_several(found)
        best = found["restaurants"][0]["dishes"][0]
        return await self._add(best["dish_id"], quantity)

    async def _add_several(self, found: dict) -> str:
        """Several dishes in one message: prefer a restaurant that has all of them."""
        r = self.request
        menus = []
        for restaurant in found["restaurants"][:3]:
            menu = await self._tool("get_menu", restaurant_id=restaurant["restaurant_id"])
            have = [next((d for d in sorted(menu["dishes"], key=lambda d: -d["rating"])
                          if d["allowed"] and _names(x["dish"], d)), None) for x in r.extra]
            menus.append((restaurant, have))
        restaurant, have = max(menus, key=lambda m: sum(d is not None for d in m[1]))
        reply = await self._add(restaurant["dishes"][0]["dish_id"], r.quantity or 1)
        if not self.cart_changed:
            return reply
        missing = [x["dish"] for x, dish in zip(r.extra, have, strict=True) if not dish]
        for wanted, dish in zip(r.extra, have, strict=True):
            if dish:
                await self._tool("add_to_cart", dish_id=dish["dish_id"],
                                 quantity=wanted["quantity"])
        self.cards.clear()
        return await self._preview(f"{restaurant['name']} has no {_listing(missing)} that is safe "
                                   "for you, so I left it out." if missing else "")

    async def _browse(self, intro: str = "") -> str:
        found = await self._search()
        if not found["restaurants"]:
            return await self._nothing_found(found["note"])
        self._show_dishes(found)
        return intro or f"Here is {describe(self.request)} you can order right now."

    async def _add(self, dish_id: str, quantity: int, replace: bool = False,
                   mode: str = "add") -> str:
        result = await self._tool("add_to_cart", dish_id=dish_id, quantity=quantity, mode=mode,
                                  **({"replace_cart": True} if replace else {}))
        if result["ok"]:
            self.state["last_dish"] = dish_id
            return await self._preview()
        if result["error"]["code"] == "DIFFERENT_RESTAURANT":
            dish = catalog().dishes[dish_id]
            self.state["pending"] = {"kind": "replace_cart", "dish_id": dish_id,
                                     "quantity": quantity}
            return self._question(
                f"{result['error']['message']} Shall I empty it and start again with "
                f"{dish['name']} from {catalog().restaurant_of(dish)['name']}?")
        return result["error"]["message"]

    async def _preview(self, intro: str = "") -> str:
        """Show the order and remember its confirmation id. The only way to reach a yes."""
        result = await self._tool("preview_order")
        if not result["ok"]:
            self.state["pending"] = None
            return result["error"]["message"]
        self.state["pending"] = {"kind": "order", "confirmation_id": result["confirmation_id"]}
        self._card("preview", {k: v for k, v in result.items() if k != "confirmation_id"})
        items = _listing([f"{i['quantity']} × {i['name']}" for i in result["items"]])
        text = (f"{intro} " if intro else "") + (
            f"{items} from {result['restaurant_name']}, ₹{result['total']:,}, in about "
            f"{result['eta_minutes']} minutes.")
        if result["reasons"]:
            text += " " + " ".join(result["reasons"]) + " I will ask you twice before ordering."
        return text + " Shall I place it?"

    async def _place(self, confirmation_id: str) -> str:
        result = await self._tool("place_order", confirmation_id=confirmation_id)
        self.state["pending"] = None
        if result["ok"]:
            self.state["last_order"] = result["order_id"]
            self._card("order", result)
            return (f"Done. {result['restaurant_name']} has your order, and it should reach "
                    f"{result['address']} in about {result['eta_minutes']} minutes.")
        error = result["error"]
        if error["code"] == "SECOND_CONFIRMATION_REQUIRED":
            self.state["pending"] = {"kind": "order",
                                     "confirmation_id": error["next_confirmation_id"]}
            self._card("second_confirmation", {"reasons": error["reasons"]})
            return " ".join(error["reasons"]) + " Nothing is ordered yet. Are you sure?"
        if error["code"].startswith("CONFIRMATION_"):
            return await self._preview(f"{error['message']} Here is the current version.")
        return error["message"]

    async def _set_quantity(self) -> str:
        cart = await self._cart()
        target = self._find_line(cart, self.request.dish)
        if not target:
            number = self.request.quantity
            return self._question(f"Happy to make it {number}, but {number} of what? Your cart is "
                                  "empty." if not cart["items"] else
                                  f"Which dish should I make {number}?")
        return await self._add(target["dish_id"], self.request.quantity, mode="set")

    async def _swap(self) -> str:
        r, cart = self.request, await self._cart()
        old = self._find_line(cart, r.swap_out)
        if not old:
            has = _listing([i["name"] for i in cart["items"]]) if cart["items"] else "nothing"
            return self._question(f"Your cart has {has} in it. Which dish should I swap?")
        menu = await self._tool("get_menu", restaurant_id=cart["restaurant_id"])
        low, high = 0, 5
        if r.max_spice < 5:
            high = old["spice_level"] - 1
        if r.min_spice > 0:
            low = old["spice_level"] + 1
        avoid = {stem(w) for w in r.swap_out.split()} or {stem(w) for w in
                                                          words(base_name(old["name"]))}
        wanted = {stem(w) for w in words(r.dish)}

        def suits(dish: dict) -> bool:
            name = {stem(w) for w in words(base_name(dish["name"]))}
            return (dish["allowed"] and low <= dish["spice_level"] <= high
                    and wanted <= name and not (avoid & name and not wanted)
                    and (not r.max_price or dish["price"] <= r.max_price))

        # Best rated first, but a swap should not quietly make the order much more expensive.
        options = sorted(filter(suits, menu["dishes"]),
                         key=lambda d: (d["price"] > old["unit_price"] * 1.2, -d["rating"]))
        if not options:
            return (f"{cart['restaurant_name']} has nothing else that fits, so I left "
                    f"{old['name']} in your cart. Want me to look at another restaurant?")
        new = options[0]
        added = await self._tool("add_to_cart", dish_id=new["dish_id"], quantity=old["quantity"])
        if not added["ok"]:
            return added["error"]["message"]
        await self._tool("add_to_cart", dish_id=old["dish_id"], quantity=0, mode="set")
        self.state["last_dish"] = new["dish_id"]
        return await self._preview(f"Swapped {old['name']} (spice {old['spice_level']}) for "
                                   f"{new['name']} (spice {new['spice_level']}).")

    async def _remove(self) -> str:
        cart = await self._cart()
        target = self._find_line(cart, self.request.dish)
        if not target:
            return "I could not find that in your cart."
        left = await self._tool("add_to_cart", dish_id=target["dish_id"], quantity=0, mode="set")
        if not left["items"]:
            self.state["pending"] = None
            return f"Removed {target['name']}. Your cart is empty now."
        return await self._preview(f"Removed {target['name']}.")

    async def _clear_cart(self) -> str:
        for item in (await self._cart())["items"]:
            await self._tool("add_to_cart", dish_id=item["dish_id"], quantity=0, mode="set")
        self.state["pending"] = None
        return "Your cart is empty now."

    async def _show_cart(self) -> str:
        cart = await self._cart()
        if not cart["items"]:
            return "Your cart is empty. What would you like to eat?"
        return await self._preview()

    async def _checkout(self) -> str:
        if (await self._cart())["items"]:
            return await self._preview()
        return "Your cart is empty, so there is nothing to order yet. What would you like to eat?"

    async def _pick(self) -> str:
        shown = self.state.get("shown", [])
        if len(shown) < self.request.pick:
            return self._question("Which dish do you mean? Tell me its name.")
        return await self._add(shown[self.request.pick - 1], self.request.quantity or 1)

    async def _track(self) -> str:
        order = await self._latest_order()
        if not order:
            return "You have no orders yet."
        result = await self._tool("track_order", order_id=order["order_id"])
        self._card("order", result)
        return (f"Your order from {result['restaurant_name']} is "
                f"{result['status'].replace('_', ' ').lower()}.")

    async def _cancel_order(self) -> str:
        order = await self._latest_order()
        if not order:
            return "You have no orders to cancel."
        result = await self._tool("cancel_order", order_id=order["order_id"])
        if not result["ok"]:
            return result["error"]["message"] + " " + result["error"]["next_step"]
        self._card("order", result)
        return f"Cancelled your order from {result['restaurant_name']}."

    async def _usual(self) -> str:
        """Preference memory: a real past order, checked against today's rules."""
        past = [o for o in await _thread(orders.recent, self.user_id, 30)
                if o["status"] != "CANCELLED"]
        if wanted := self.request.restaurant_id:
            past = [o for o in past if o["restaurant_id"] == wanted]
        if not past:
            return "I do not have a past order to repeat yet. What would you like this time?"
        favourite = Counter(o["restaurant_id"] for o in past).most_common(1)[0][0]
        order = next(o for o in past if o["restaurant_id"] == favourite)
        skipped, replace = [], True
        for item in order["items"]:
            result = await self._tool("add_to_cart", dish_id=item["dish_id"], mode="set",
                                      quantity=item["quantity"], replace_cart=replace)
            if not result["ok"]:
                skipped.append(result["error"]["message"])
        if len(skipped) == len(order["items"]):
            return "I cannot repeat that order. " + " ".join(skipped)
        return await self._preview(" ".join([f"Your usual from {order['restaurant_name']}.",
                                             *skipped]))

    async def _no_such_restaurant(self) -> str:
        name = self.request.unknown_restaurant
        brand = name.split()[0].lower()
        here = [x for x in catalog().restaurants.values()
                if x["city"] == self.profile["city"] and x["is_open"]]
        similar = [x["name"] for x in here if x["name"].lower().startswith(brand)][:3]
        self.request.unknown_restaurant = ""
        found = await self._search()
        if found["restaurants"]:
            self._show_dishes(found)
        text = f"There is no restaurant called {name} in {self.profile['city']}."
        if similar:
            text += f" Did you mean {_listing(similar, 'or')}?"
        return text + " Nothing was added. Here are some well-rated dishes you can have instead."

    async def _nothing_found(self, note: str) -> str:
        """Say the real reason, then offer safe food. Never loosen diet, allergy, price or time."""
        r = self.request
        if r.unknown_food:
            note = f"No restaurant in {self.profile['city']} sells {r.unknown_food}."
        r.dish = r.cuisine = r.unknown_food = r.restaurant_id = ""
        found = await self._search()
        if not found["restaurants"]:
            return f"{note} I also found nothing else within those limits, so nothing was added."
        self._show_dishes(found)
        return f"{note} I have not added anything. These are safe for you and within your limits:"

    # ---- 3. Language model -----------------------------------------------------------------

    async def _ask_model(self) -> str:
        cart = await self._cart()
        history = await _thread(store.messages, self.chat_id, 8)
        messages = [{"role": "system", "content": system_prompt(self.profile, cart, self.request)}]
        messages += [{"role": m["role"], "content": m["content"]} for m in history]
        messages.append({"role": "user", "content": self.message})
        listed = await self.client.list_tools()
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                   "parameters": t.input_schema}}
                 for t in listed.tools if t.name in MODEL_TOOLS]
        if not self.state.get("asked"):
            tools.append(ASK_USER_TOOL)

        # A clear order must end with an order to confirm, whatever the model decides to say.
        r = self.request
        clear = (r.intent == "order" and "?" not in self.message and bool(
            r.dish or r.cuisine or r.max_price or r.max_eta or r.min_spice > 0 or r.max_spice < 5))
        text, found = "", None
        for _ in range(MAX_MODEL_STEPS):
            self.emit("status", {"text": "Thinking"})
            reply = await llm.complete(messages, tools)
            self._count(reply)
            messages.append(reply.message)
            calls = reply.message.get("tool_calls") or []
            if not calls:
                text = (reply.message.get("content") or "").strip()
                break
            for call in calls:
                name, args = call["function"]["name"], _arguments(call)
                if name == "ask_user":
                    if clear:
                        return await (self._preview() if self.cart_changed else self._order())
                    return self._question(str(args.get("question") or CLARIFY)[:300])
                result = await self._model_tool(name, args)
                if name == "search_restaurants" and result.get("restaurants"):
                    found = result
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": json.dumps(_compact(result))})
        if self.cart_changed:
            return await self._preview()
        if clear:
            return await self._order()
        if found:
            self._show_dishes(found)
        return self._grounded(text, found)

    async def _model_tool(self, name: str, args: dict) -> dict:
        """Run a tool the model asked for. Code, not the prompt, holds the user's stated limits."""
        r = self.request
        if name not in MODEL_TOOLS:
            return {"ok": False, "error": {"code": "NOT_ALLOWED", "message": "Unknown tool."}}
        if name == "search_restaurants":
            for key, limit in (("max_price", r.max_price), ("max_eta_minutes", r.max_eta)):
                if limit:
                    args[key] = min(args.get(key) or limit, limit)
        if name == "add_to_cart":
            args.pop("restaurant_id", None)  # the dish decides the restaurant; models guess ids
            dish = catalog().dishes.get(str(args.get("dish_id")))
            if dish and dish["id"] not in self.state.get("shown", []):
                return {"ok": False, "error": {"code": "SEARCH_FIRST", "message":
                                               "Only add dishes returned by a search."}}
            cost = dish["price"] * int(args.get("quantity") or 1) if dish else 0
            if r.max_price and cost > r.max_price:
                return {"ok": False, "error": {"code": "OVER_STATED_PRICE", "message":
                                               f"The user said under ₹{r.max_price}."}}
        result = await self._tool(name, **args)
        if name == "search_restaurants" and result["ok"]:
            ids = [d["dish_id"] for x in result["restaurants"] for d in x["dishes"]]
            self.state["shown"] = (ids + self.state.get("shown", []))[:60]
        if name == "add_to_cart" and result["ok"]:
            self.state["last_dish"] = args["dish_id"]
        return result

    def _grounded(self, text: str, found: dict | None) -> str:
        """Prices in the reply must be real. If one is not, use a plain sentence instead."""
        real = {str(d["price"]) for x in (found or {}).get("restaurants", []) for d in x["dishes"]}
        said = set(_digits(self.message)) | real | {str(self.profile["budget"])}
        if text and set(_digits(text, after="₹")) <= said:
            return text
        return ("Here is what I found." if found else
                "I could not find a good match. Could you try different words?")

    def _count(self, reply: llm.Reply) -> None:
        self.usage["engine"] = reply.provider.model
        self.usage["input_tokens"] += reply.input_tokens
        self.usage["output_tokens"] += reply.output_tokens
        self.usage["cost_usd"] += reply.cost_usd

    # ---- Helpers ---------------------------------------------------------------------------

    async def _tool(self, name: str, **args) -> dict:
        """Call one MCP tool and show it in the trace."""
        self.emit("tool_start", {"name": name})
        started = time.perf_counter()
        answer = await self.client.call_tool(name, args)
        result = answer.structured_content or {
            "ok": False, "error": {"code": "BAD_INPUT", "message": answer.content[0].text}}
        shown = {k: v for k, v in args.items() if k != "confirmation_id" and v not in ("", None)}
        step = {"name": name, "args": shown, "ok": result["ok"],
                "ms": round((time.perf_counter() - started) * 1000),
                "result": _summary(name, result)}
        if not result["ok"]:
            step["code"] = result["error"]["code"]
        self.tools.append(step)
        self.emit("tool_end", step)
        if name == "add_to_cart" and result["ok"]:
            self.cart_changed = True
        if name in ("add_to_cart", "view_cart") and result["ok"]:
            self.emit("cart", result)
        if name == "place_order" and result["ok"]:
            self.emit("cart", {"items": [], "total": 0})
        return result

    async def _cart(self) -> dict:
        return await self._tool("view_cart")

    async def _search(self, restaurant_id: str = "") -> dict:
        r, quantity = self.request, self.request.quantity or 1
        args = {"query": r.dish or r.unknown_food, "cuisine": r.cuisine,
                "restaurant_id": restaurant_id or r.restaurant_id, "sort": r.sort, "limit": 6}
        if r.max_price:
            args["max_price"] = max(1, r.max_price // quantity)  # "under 500 for two" is a total
        if r.max_eta:
            args["max_eta_minutes"] = r.max_eta
        if r.vegetarian_only:
            args["vegetarian_only"] = True
        if r.min_spice > 0:
            args["min_spice"] = r.min_spice
        if r.max_spice < 5:
            args["max_spice"] = r.max_spice
        return await self._tool("search_restaurants", **{k: v for k, v in args.items() if v != ""})

    def _show_dishes(self, found: dict) -> None:
        """Up to six cards: the best dish of each restaurant first, then more from the top one."""
        pairs = [(x, x["dishes"][0]) for x in found["restaurants"]]
        pairs += [(x, d) for x in found["restaurants"] for d in x["dishes"][1:]]
        cards, seen = [], set()
        for restaurant, dish in pairs:
            if base_name(dish["name"]) in seen:
                continue
            seen.add(base_name(dish["name"]))
            cards.append(dish | {"restaurant_id": restaurant["restaurant_id"],
                                 "restaurant_name": restaurant["name"]})
        cards = cards[:6]
        self.state["shown"] = [d["dish_id"] for d in cards]
        self._card("dishes", {"dishes": cards})

    def _card(self, kind: str, data: dict) -> None:
        self.cards.append({"kind": kind, "data": data})
        self.emit(kind, data)

    def _find_line(self, cart: dict, wanted: str) -> dict | None:
        """The cart line the user means: by name, or else the one that changed last."""
        lines = cart["items"]
        if wanted:
            return next((i for i in lines if _names(wanted, i)), None)
        last = next((i for i in lines if i["dish_id"] == self.state.get("last_dish")), None)
        return last or (lines[-1] if lines else None)

    async def _latest_order(self) -> dict | None:
        return next(iter(await _thread(orders.recent, self.user_id, 1)), None)

    def _remember_rules(self) -> None:
        """'No peanuts' and 'I am vegetarian' hold for the whole chat. They only ever add rules."""
        self.state["avoid"] = sorted({*self.state.get("avoid", []), *self.request.avoid})
        if self.request.diet:
            self.state["diet"] = stricter_diet(self.state.get("diet") or DIETS[0],
                                               self.request.diet)

    def _active_rules(self) -> dict:
        return {"diet": self.profile["diet"], "allergens": self.profile["allergens"]}

    def _greeting(self) -> str:
        name = f" {self.profile['name']}" if self.profile["name"] else ""
        return (f"Hi{name}. Tell me what you feel like eating, for example “something spicy under "
                f"₹300” or “chicken biryani for two”. I will always show you the order first.")


async def _thread(function, *args):
    return await anyio.to_thread.run_sync(function, *args)


def _listing(items: list[str], word: str = "and") -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


def _names(wanted: str, dish: dict) -> bool:
    """Does this dish name contain every word the user said?"""
    return {stem(w) for w in words(wanted)} <= {stem(w) for w in words(dish["name"])}


def _digits(text: str, after: str = "") -> list[str]:
    return [n.replace(",", "") for n in re.findall(rf"{after}\s*(\d[\d,]*)", text)]


def _arguments(call: dict) -> dict:
    try:
        args = json.loads(call["function"].get("arguments") or "{}")
        return args if isinstance(args, dict) else {}
    except json.JSONDecodeError:
        return {}


def _summary(name: str, result: dict) -> str:
    """One short line for the visible trace."""
    if not result["ok"]:
        return result["error"]["message"]
    if name == "search_restaurants":
        count = sum(x["matching_count"] for x in result["restaurants"])
        return result["note"] or f"{count} safe dishes at {result['total']} restaurants"
    if name == "get_menu":
        safe = sum(d["allowed"] for d in result["dishes"])
        return f"{safe} of {len(result['dishes'])} dishes are safe for you"
    if name in ("add_to_cart", "view_cart", "preview_order"):
        count = sum(i["quantity"] for i in result["items"])
        return f"{count} item{'' if count == 1 else 's'}, ₹{result['total']:,}"
    return result["status"].replace("_", " ").lower()


def _compact(result: dict) -> dict:
    """What the model gets to read: the few fields it needs, and no restaurant descriptions."""
    if not result.get("ok"):
        return {"ok": False, "error": result.get("error")}
    if "restaurants" in result:
        return {"note": result["note"], "restaurants": [
            {"name": x["name"], "cuisine": x["cuisine"], "dishes": [
                {k: d[k] for k in ("dish_id", "name", "price", "spice_level", "rating",
                                   "eta_minutes")} for d in x["dishes"]]}
            for x in result["restaurants"][:5]]}
    if "dishes" in result:
        return {"dishes": [{k: d[k] for k in ("dish_id", "name", "price", "spice_level")}
                           for d in result["dishes"] if d["allowed"]]}
    return {k: v for k, v in result.items() if v not in (None, [], "")}
