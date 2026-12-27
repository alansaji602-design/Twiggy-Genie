
from backend.app.services.restaurant_service import get_all_restaurants
from backend.app.services.dish_service import get_all_dishes


def search_restaurants(
    city=None,
    cuisine=None,
    min_rating=None,
    max_price=None,
    vegetarian_only=False
):
    restaurants = get_all_restaurants()
    dishes = get_all_dishes()

    results = []

    for restaurant in restaurants:

        # Filter by city
        if city and restaurant["city"].lower() != city.lower():
            continue

        # Filter by cuisine
        if cuisine and cuisine.lower() not in restaurant["cuisine"].lower():
            continue

        # Filter by rating
        if min_rating is not None and float(restaurant["rating"]) < min_rating:
            continue

        # Filter by price
        if max_price is not None and int(restaurant["price_band"]) > max_price:
            continue

        # Filter restaurants with vegetarian dishes
        if vegetarian_only:
            restaurant_dishes = [
                dish for dish in dishes
                if dish["restaurant_id"] == restaurant["id"]
                and dish["veg_type"] == "veg"
            ]

            if not restaurant_dishes:
                continue

        results.append(restaurant)

    return results
