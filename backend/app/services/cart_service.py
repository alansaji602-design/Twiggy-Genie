
from backend.app.services.dish_service import get_all_dishes

# Temporary in-memory cart storage
carts = {}

def add_to_cart(user_id, restaurant_id, dish_id, quantity=1):
    dishes = get_all_dishes()

    selected_dish = next(
        (
            dish for dish in dishes
            if str(dish["id"]) == str(dish_id)
            and str(dish["restaurant_id"]) == str(restaurant_id)
        ),
        None
    )

    if selected_dish is None:
        raise ValueError("Dish not found in this restaurant")

    if user_id not in carts:
        carts[user_id] = []

    # Match using both restaurant ID and dish ID
    for item in carts[user_id]:
        if (
            str(item["dish_id"]) == str(dish_id)
            and str(item["restaurant_id"]) == str(restaurant_id)
        ):
            item["quantity"] += quantity
            return item

    cart_item = {
        "user_id": user_id,
        "restaurant_id": restaurant_id,
        "dish_id": dish_id,
        "dish_name": selected_dish["name"],
        "unit_price": float(selected_dish["price"]),
        "quantity": quantity
    }

    carts[user_id].append(cart_item)

    return cart_item

def view_cart(user_id):
    items = carts.get(user_id, [])

    total = sum(
        float(item["unit_price"]) * int(item["quantity"])
        for item in items
    )

    return {
        "user_id": user_id,
        "items": items,
        "total_items": sum(
            int(item["quantity"]) for item in items
        ),
        "total_price": round(total, 2)
    }