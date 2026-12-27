
import os
import httpx
from mcp.server import MCPServer

BACKEND_URL = "http://127.0.0.1:8001"

mcp = MCPServer("Twiggy Genie")


def backend_request(method, path, **kwargs):
    try:
        internal_key = os.getenv("TWIGGY_INTERNAL_API_KEY")

        headers = kwargs.pop("headers", {})
        if internal_key:
            headers["X-Internal-API-Key"] = internal_key

        response = httpx.request(
            method,
            f"{BACKEND_URL}{path}",
            timeout=20,
            headers=headers,
            **kwargs
        )

        response.raise_for_status()
        return response.json()

    except httpx.HTTPStatusError as error:
        return {
            "error": f"Backend returned HTTP {error.response.status_code}",
            "details": error.response.text
        }

    except httpx.RequestError as error:
        return {
            "error": f"Could not connect to Twiggy backend: {error}"
        }


@mcp.tool()
def search_restaurants(
    city: str = "",
    cuisine: str = "",
    min_rating: float = 0,
    max_price: int = 0,
    vegetarian_only: bool = False
):
    """Search Twiggy restaurants by city, cuisine, rating and price."""
    params = {}

    if city:
        params["city"] = city
    if cuisine:
        params["cuisine"] = cuisine
    if min_rating > 0:
        params["min_rating"] = min_rating
    if max_price > 0:
        params["max_price"] = max_price
    if vegetarian_only:
        params["vegetarian_only"] = True

    return backend_request(
        "GET",
        "/search/restaurants",
        params=params
    )


@mcp.tool()
def get_menu(restaurant_id: str):
    """Get all dishes available at a restaurant."""
    return backend_request(
        "GET",
        f"/restaurants/{restaurant_id}/menu"
    )


@mcp.tool()
def add_to_cart(
    user_id: str,
    restaurant_id: str,
    dish_id: str,
    quantity: int = 1
):
    """Add a dish to a user's shopping cart."""
    return backend_request(
        "POST",
        "/cart/add",
        json={
            "user_id": user_id,
            "restaurant_id": restaurant_id,
            "dish_id": dish_id,
            "quantity": quantity
        }
    )


@mcp.tool()
def view_cart(user_id: str):
    """View a user's shopping cart and total price."""
    return backend_request(
        "GET",
        f"/cart/{user_id}"
    )


@mcp.tool()
def preview_order(user_id: str):
    """Create an order preview and return a confirmation ID."""
    return backend_request(
        "POST",
        "/orders/preview",
        json={"user_id": user_id}
    )


@mcp.tool()
def place_order(user_id: str, confirmation_id: str):
    """Place an order using a valid order preview confirmation ID."""
    return backend_request(
        "POST",
        "/orders/place",
        json={
            "user_id": user_id,
            "confirmation_id": confirmation_id
        }
    )


@mcp.tool()
def track_order(order_id: str, user_id: str):
    """Check the status of an order belonging to a user."""
    return backend_request(
        "GET",
        f"/orders/{order_id}",
        params={"user_id": user_id}
    )


@mcp.tool()
def cancel_order(order_id: str, user_id: str):
    """Cancel an eligible order belonging to the specified user."""
    return backend_request(
        "POST",
        f"/orders/{order_id}/cancel",
        json={"user_id": user_id}
    )


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8002
    )
