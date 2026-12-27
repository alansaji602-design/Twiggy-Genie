import os

import httpx
import jwt
from jwt.exceptions import PyJWTError
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import (
    AuthContextMiddleware,
    get_access_token,
)
from mcp.server.auth.middleware.bearer_auth import (
    BearerAuthBackend,
    RequireAuthMiddleware,
)
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.types import Receive, Scope, Send

# Must match backend/app/services/auth_service.py
JWT_ALGORITHM = "HS256"
MCP_PATH = "/remote-mcp"

mcp = MCPServer("Twiggy Genie")


class JWTBearerTokenVerifier(TokenVerifier):
    """Verify per-user JWTs issued by Twiggy backend using TWIGGY_SECRET_KEY."""

    async def verify_token(self, token: str) -> AccessToken | None:
        secret = os.getenv("TWIGGY_SECRET_KEY")
        if not secret:
            return None

        try:
            payload = jwt.decode(
                token,
                secret,
                algorithms=[JWT_ALGORITHM],
            )
        except PyJWTError:
            return None

        user_id = payload.get("sub")
        if not user_id or not isinstance(user_id, str):
            return None

        exp = payload.get("exp")
        expires_at = int(exp) if isinstance(exp, (int, float)) else None

        return AccessToken(
            token=token,
            client_id="twiggy-user",
            scopes=["mcp:access"],
            subject=user_id,
            expires_at=expires_at,
            claims=payload,
        )


def _get_authenticated_user_id() -> str:
    """Extract the verified user_id (JWT sub) from MCP auth context."""
    access_token = get_access_token()
    if not access_token or not access_token.subject:
        raise PermissionError("Authentication required")
    return access_token.subject


def _build_transport_security() -> TransportSecuritySettings:
    """Build host/origin security settings compatible with Vercel deployments and bindings.

    If ALLOWED_MCP_HOSTS is configured (comma-separated), strict DNS rebinding host
    validation is enabled with those hosts plus Vercel deployment hosts and localhost.
    Otherwise, DNS rebinding host checks are disabled because Vercel internal service
    bindings use dynamic, non-static hostnames and every HTTP request requires a valid
    per-user Bearer JWT.
    """
    configured_hosts = os.getenv("ALLOWED_MCP_HOSTS", "")
    explicit_hosts = [
        h.strip() for h in configured_hosts.split(",") if h.strip()
    ]
    if not explicit_hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)

    allowed_hosts = list(explicit_hosts)
    for env_name in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL"):
        value = (os.getenv(env_name) or "").strip()
        if value and value not in allowed_hosts:
            allowed_hosts.append(value)

    for local_host in ("127.0.0.1:*", "localhost:*", "[::1]:*"):
        if local_host not in allowed_hosts:
            allowed_hosts.append(local_host)

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        validate_origin=False,
    )


class _PathNormalizeAndAuthGate:
    """Normalize /remote-mcp/ trailing slash and enforce JWT auth on HTTP/WS traffic.

    Passes ASGI lifespan events directly through so StreamableHTTPSessionManager runs cleanly.
    """

    def __init__(self, app, required_scopes: list[str]):
        self.app = app
        self.auth_app = RequireAuthMiddleware(app, required_scopes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            path = scope.get("path", "")
            if path == f"{MCP_PATH}/":
                scope = dict(scope)
                scope["path"] = MCP_PATH
                scope["raw_path"] = MCP_PATH.encode("ascii")
            await self.auth_app(scope, receive, send)
            return
        await self.app(scope, receive, send)


def create_app():
    """Build the stateless Streamable HTTP ASGI app protected by per-user JWT auth."""
    base_app = mcp.streamable_http_app(
        streamable_http_path=MCP_PATH,
        stateless_http=True,
        json_response=True,
        transport_security=_build_transport_security(),
        host="0.0.0.0",
    )
    # Middleware execution order (outer -> inner):
    # 1. AuthenticationMiddleware verifies Bearer JWT and populates scope["user"]
    # 2. AuthContextMiddleware sets contextvar for get_access_token() inside tools
    # 3. _PathNormalizeAndAuthGate enforces RequireAuthMiddleware (401 on missing/invalid/expired)
    # 4. base_app handles stateless Streamable HTTP MCP requests on /remote-mcp
    protected_app = _PathNormalizeAndAuthGate(base_app, required_scopes=["mcp:access"])
    context_app = AuthContextMiddleware(protected_app)
    return AuthenticationMiddleware(
        context_app,
        backend=BearerAuthBackend(JWTBearerTokenVerifier()),
    )


def _get_backend_url() -> str:
    """Resolve backend base URL dynamically from Vercel service binding BACKEND_URL."""
    return (os.getenv("BACKEND_URL") or "http://127.0.0.1:8001").rstrip("/")


def backend_request(method: str, path: str, **kwargs):
    try:
        internal_key = os.getenv("TWIGGY_INTERNAL_API_KEY")

        headers = kwargs.pop("headers", {})
        if internal_key:
            headers["X-Internal-API-Key"] = internal_key

        response = httpx.request(
            method,
            f"{_get_backend_url()}{path}",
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
    restaurant_id: str,
    dish_id: str,
    quantity: int = 1,
    user_id: str = "",
):
    """Add a dish to the authenticated user's shopping cart."""
    authenticated_user_id = _get_authenticated_user_id()
    return backend_request(
        "POST",
        "/cart/add",
        json={
            "user_id": authenticated_user_id,
            "restaurant_id": restaurant_id,
            "dish_id": dish_id,
            "quantity": quantity
        }
    )


@mcp.tool()
def view_cart(user_id: str = ""):
    """View the authenticated user's shopping cart and total price."""
    authenticated_user_id = _get_authenticated_user_id()
    return backend_request(
        "GET",
        f"/cart/{authenticated_user_id}"
    )


@mcp.tool()
def preview_order(user_id: str = ""):
    """Create an order preview and return a confirmation ID for the authenticated user."""
    authenticated_user_id = _get_authenticated_user_id()
    return backend_request(
        "POST",
        "/orders/preview",
        json={"user_id": authenticated_user_id}
    )


@mcp.tool()
def place_order(confirmation_id: str, user_id: str = ""):
    """Place an order using a valid order preview confirmation ID for the authenticated user."""
    authenticated_user_id = _get_authenticated_user_id()
    return backend_request(
        "POST",
        "/orders/place",
        json={
            "user_id": authenticated_user_id,
            "confirmation_id": confirmation_id
        }
    )


@mcp.tool()
def track_order(order_id: str, user_id: str = ""):
    """Check the status of an order belonging to the authenticated user."""
    authenticated_user_id = _get_authenticated_user_id()
    return backend_request(
        "GET",
        f"/orders/{order_id}",
        params={"user_id": authenticated_user_id}
    )


@mcp.tool()
def cancel_order(order_id: str, user_id: str = ""):
    """Cancel an eligible order belonging to the authenticated user."""
    authenticated_user_id = _get_authenticated_user_id()
    return backend_request(
        "POST",
        f"/orders/{order_id}/cancel",
        json={"user_id": authenticated_user_id}
    )


# Top-level ASGI app for Vercel Python/FastAPI service entrypoint (`server:app`).
app = create_app()
