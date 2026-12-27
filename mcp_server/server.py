import hmac
import os

import httpx
import uvicorn
from mcp.server import MCPServer
from mcp.server.auth.middleware.bearer_auth import (
    BearerAuthBackend,
    RequireAuthMiddleware,
)
from mcp.server.auth.provider import AccessToken, TokenVerifier
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.types import Receive, Scope, Send

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8001").rstrip("/")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8002"))

mcp = MCPServer("Twiggy Genie")


class StaticBearerTokenVerifier(TokenVerifier):
    """Verify incoming Bearer tokens against MCP_AUTH_TOKEN using constant-time compare."""

    async def verify_token(self, token: str) -> AccessToken | None:
        expected_token = os.getenv("MCP_AUTH_TOKEN")
        if not expected_token:
            return None

        if not hmac.compare_digest(token, expected_token):
            return None

        return AccessToken(
            token=token,
            client_id="twiggy-backend",
            scopes=["mcp:access"],
        )


class _HTTPRequireAuthGate:
    """Apply RequireAuthMiddleware to HTTP/WebSocket traffic while passing lifespan through."""

    def __init__(self, app, required_scopes: list[str]):
        self.app = app
        self.auth_app = RequireAuthMiddleware(app, required_scopes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            await self.auth_app(scope, receive, send)
            return
        await self.app(scope, receive, send)


def create_authenticated_app(host: str = HOST):
    """Build the Streamable HTTP ASGI app protected by MCP_AUTH_TOKEN on every request."""
    base_app = mcp.streamable_http_app(host=host)
    protected_app = _HTTPRequireAuthGate(base_app, required_scopes=["mcp:access"])
    return AuthenticationMiddleware(
        protected_app,
        backend=BearerAuthBackend(StaticBearerTokenVerifier()),
    )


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
    if not os.getenv("MCP_AUTH_TOKEN"):
        raise RuntimeError(
            "MCP_AUTH_TOKEN environment variable is not configured"
        )

    uvicorn.run(
        create_authenticated_app(host=HOST),
        host=HOST,
        port=PORT,
    )
