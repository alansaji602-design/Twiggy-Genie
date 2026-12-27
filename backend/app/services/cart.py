"""The cart. Every change locks the user's row, so parallel requests cannot corrupt it."""

from app import db
from app.catalog import catalog
from app.config import settings
from app.domain.delivery import distance_km, eta_minutes
from app.domain.errors import AppError
from app.domain.guardrails import block_reasons
from app.services import users


def lock_user(conn, user_id: str) -> None:
    conn.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))


def read_items(conn, user_id: str) -> list[dict]:
    rows = conn.execute("SELECT dish_id, quantity FROM cart_items WHERE user_id = %s "
                        "ORDER BY added_at, dish_id", (user_id,)).fetchall()
    return [{"dish": catalog().dishes[r["dish_id"]], "quantity": r["quantity"]} for r in rows]


def summarise(items: list[dict], profile: dict) -> dict:
    """The cart as shown to the user. Prices always come from the menu, never from the caller."""
    if not items:
        return {"restaurant_id": None, "restaurant_name": None, "items": [], "total": 0,
                "eta_minutes": None, "budget": profile["budget"], "warnings": []}
    restaurant = catalog().restaurant_of(items[0]["dish"])
    km = distance_km(users.location(profile), (restaurant["lat"], restaurant["lng"]))
    warnings = [r["message"] for i in items
                for r in block_reasons(i["dish"], restaurant, profile)]
    if profile["unverified_allergens"]:
        listed = ", ".join(profile["unverified_allergens"])
        warnings.append(f"The menu has no labels for: {listed}. Please check with the restaurant.")
    return {
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant["name"],
        "items": [{
            "dish_id": i["dish"]["id"], "name": i["dish"]["name"],
            "veg_type": i["dish"]["veg_type"], "spice_level": i["dish"]["spice_level"],
            "unit_price": i["dish"]["price"], "quantity": i["quantity"],
            "line_total": i["dish"]["price"] * i["quantity"],
        } for i in items],
        "total": sum(i["dish"]["price"] * i["quantity"] for i in items),
        "eta_minutes": eta_minutes(max(i["dish"]["prep_minutes"] for i in items), km),
        "budget": profile["budget"],
        "warnings": list(dict.fromkeys(warnings)),
    }


def view(user_id: str) -> dict:
    profile = users.get_profile(user_id)
    with db.transaction() as conn:
        return summarise(read_items(conn, user_id), profile)


def change(user_id: str, dish_id: str, quantity: int = 1, mode: str = "add",
           restaurant_id: str | None = None, replace_cart: bool = False) -> dict:
    """mode 'add' increases the quantity. mode 'set' makes it exact, and 0 removes the dish."""
    profile = users.get_profile(user_id)
    dish = catalog().dishes.get(dish_id)
    if not dish or (restaurant_id and dish["restaurant_id"] != restaurant_id):
        where = f" at restaurant {restaurant_id}" if restaurant_id else ""
        raise AppError("NOT_FOUND", f"There is no dish with id {dish_id}{where}.",
                       "Use search_restaurants or get_menu to find dish ids.", status=404)
    restaurant = catalog().restaurant_of(dish)
    removing = mode == "set" and quantity == 0
    if not removing:
        if reasons := block_reasons(dish, restaurant, profile):
            raise AppError(reasons[0]["code"], " ".join(r["message"] for r in reasons),
                           "Offer a different dish. This rule cannot be switched off.", status=409)
        if not 1 <= quantity <= settings.max_quantity:
            raise AppError("BAD_QUANTITY",
                           f"Quantity must be between 1 and {settings.max_quantity}.", status=422)

    with db.transaction() as conn:
        lock_user(conn, user_id)
        items = read_items(conn, user_id)
        other = next((i["dish"] for i in items
                      if i["dish"]["restaurant_id"] != restaurant["id"]), None)
        if other and not removing:
            if not replace_cart:
                current = catalog().restaurant_of(other)["name"]
                raise AppError(
                    "DIFFERENT_RESTAURANT",
                    f"The cart already has food from {current}. One order, one restaurant.",
                    "Ask the user, then call again with replace_cart=true.", status=409)
            conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))
            items = []
        current = next((i["quantity"] for i in items if i["dish"]["id"] == dish_id), 0)
        new_quantity = quantity if mode == "set" else current + quantity
        if new_quantity > settings.max_quantity:
            raise AppError("BAD_QUANTITY", f"You can order at most {settings.max_quantity} of one "
                           f"dish, and the cart already has {current}.", status=422)
        if removing:
            conn.execute("DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s",
                         (user_id, dish_id))
        else:
            conn.execute(
                """INSERT INTO cart_items (user_id, dish_id, quantity) VALUES (%s, %s, %s)
                   ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity""",
                (user_id, dish_id, new_quantity))
        return summarise(read_items(conn, user_id), profile)


def clear(user_id: str) -> dict:
    with db.transaction() as conn:
        lock_user(conn, user_id)
        conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))
    return view(user_id)
