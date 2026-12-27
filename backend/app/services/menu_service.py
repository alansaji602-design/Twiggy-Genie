from backend.app.services.dish_service import get_all_dishes

def get_restaurant_menu(restaurant_id: str):
    """Return all dishes belonging to a restaurant."""

    dishes = get_all_dishes()

    menu = [
        dish for dish in dishes
        if str(dish["restaurant_id"]) == str(restaurant_id)
    ]

    return menu