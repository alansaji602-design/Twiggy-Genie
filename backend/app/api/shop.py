"""Search, menus, cart and orders for the web app. The same services power the MCP tools."""

import asyncio
import json
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.models import CartChangeIn
from app.security import current_user
from app.services import cart, orders, search, users

router = APIRouter(prefix="/api", tags=["Shop"])
User = Annotated[str, Depends(current_user)]
STREAM_SECONDS = 50  # serverless requests end, so the browser reconnects after this


@router.get("/search")
def search_food(user: User, query: str = "", cuisine: str = "", city: str = "",
                vegetarian_only: bool = False,
                max_price: Annotated[int | None, Query(ge=1)] = None,
                min_rating: Annotated[float, Query(ge=0, le=5)] = 0,
                max_eta_minutes: Annotated[int | None, Query(ge=1)] = None,
                min_spice: Annotated[int, Query(ge=0, le=5)] = 0,
                max_spice: Annotated[int, Query(ge=0, le=5)] = 5,
                sort: str = "rating",
                limit: Annotated[int, Query(ge=1, le=50)] = 20) -> dict:
    return search.search(users.get_profile(user), query=query, cuisine=cuisine, city=city,
                         vegetarian_only=vegetarian_only, max_price=max_price,
                         min_rating=min_rating, max_eta_minutes=max_eta_minutes,
                         min_spice=min_spice, max_spice=max_spice, sort=sort, limit=limit)


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user: User) -> dict:
    return search.get_menu(users.get_profile(user), restaurant_id)


@router.get("/cart")
def view_cart(user: User) -> dict:
    return cart.view(user)


@router.post("/cart/items")
def change_cart(body: CartChangeIn, user: User) -> dict:
    return cart.change(user, body.dish_id, body.quantity, body.mode,
                       replace_cart=body.replace_cart)


@router.delete("/cart")
def clear_cart(user: User) -> dict:
    return cart.clear(user)


@router.get("/orders")
def list_orders(user: User) -> dict:
    return {"orders": orders.recent(user)}


@router.get("/orders/{order_id}")
def get_order(order_id: str, user: User) -> dict:
    return orders.get(user, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, user: User) -> dict:
    return orders.cancel(user, order_id)


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, user: User, request: Request) -> StreamingResponse:
    """Push each status change to the browser as it happens."""
    first = await anyio.to_thread.run_sync(orders.get, user, order_id)

    async def events():
        order, sent = first, None
        for _ in range(STREAM_SECONDS):
            if order["status"] != sent:
                sent = order["status"]
                yield f"event: status\ndata: {json.dumps(order)}\n\n"
            if sent in ("DELIVERED", "CANCELLED") or await request.is_disconnected():
                return
            await asyncio.sleep(1)
            order = await anyio.to_thread.run_sync(orders.get, user, order_id)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
