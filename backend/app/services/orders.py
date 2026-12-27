"""Preview, place, track and cancel.

An order needs a confirmation id that only `preview` can create. The id is random, belongs to one
user, expires after five minutes, works once, and is tied to a fingerprint of exactly what the
user saw. This lives in code because a prompt is a request, and code is a rule.
"""

import hashlib
import json
from datetime import UTC, datetime

from app import db
from app.catalog import catalog
from app.config import settings
from app.domain.delivery import CANCELLABLE, timeline
from app.domain.errors import AppError
from app.domain.guardrails import block_reasons, second_confirmation_reasons
from app.services import cart, users

_PREVIEW_AGAIN = "Call preview_order again and show the user the new preview."


def preview(user_id: str) -> dict:
    profile = users.get_profile(user_id)
    with db.transaction() as conn:
        cart.lock_user(conn, user_id)
        items = cart.read_items(conn, user_id)
        _check_items(items, profile)
        summary = cart.summarise(items, profile)
        reasons = second_confirmation_reasons(summary["total"], profile["budget"],
                                              settings.high_value_limit)
        confirmation = _new_confirmation(conn, user_id, _fingerprint(items, profile), reasons)
    return {**summary, **confirmation, "address": _address(profile),
            "needs_second_confirmation": bool(reasons), "reasons": reasons}


def place(user_id: str, confirmation_id: str) -> dict:
    profile = users.get_profile(user_id)
    second = None
    with db.transaction() as conn:
        cart.lock_user(conn, user_id)  # parallel calls for one user wait here, in line
        saved = conn.execute("SELECT * FROM confirmations WHERE id = %s AND user_id = %s",
                             (confirmation_id, user_id)).fetchone()
        if not saved:
            raise AppError("CONFIRMATION_INVALID", "This confirmation id is not valid.",
                           _PREVIEW_AGAIN)
        if saved["used_at"]:
            raise AppError("CONFIRMATION_USED", "This confirmation id was already used.",
                           _PREVIEW_AGAIN, status=409)
        if saved["expires_at"] <= datetime.now(UTC):
            raise AppError("CONFIRMATION_EXPIRED", "This confirmation has expired.",
                           _PREVIEW_AGAIN)
        items = cart.read_items(conn, user_id)
        _check_items(items, profile)
        fingerprint = _fingerprint(items, profile)
        if fingerprint != saved["fingerprint"]:
            raise AppError("CONFIRMATION_STALE",
                           "The cart or profile changed after the preview.", _PREVIEW_AGAIN)

        conn.execute("UPDATE confirmations SET used_at = now() WHERE id = %s", (confirmation_id,))
        if saved["reasons"] and saved["step"] == 1:
            # Ask again. The server hands out a new id, so no caller can skip this with a flag.
            second = _new_confirmation(conn, user_id, fingerprint, saved["reasons"], step=2)
        else:
            order_id = _save_order(conn, user_id, confirmation_id, items, profile)
    if second:
        raise AppError(
            "SECOND_CONFIRMATION_REQUIRED",
            " ".join(saved["reasons"]) + " Please confirm once more.",
            "Nothing was ordered. Ask the user again. Only if they agree, call place_order with "
            "next_confirmation_id.",
            status=409, next_confirmation_id=second["confirmation_id"], reasons=saved["reasons"])
    return get(user_id, order_id)


def get(user_id: str, order_id: str) -> dict:
    with db.transaction() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = %s AND user_id = %s",
                             (order_id, user_id)).fetchone()
        if not order:
            raise AppError("NOT_FOUND", f"You have no order with id {order_id}.", status=404)
        return _describe(conn, order)


def recent(user_id: str, limit: int = 10) -> list[dict]:
    with db.transaction() as conn:
        rows = conn.execute("SELECT * FROM orders WHERE user_id = %s ORDER BY placed_at DESC "
                            "LIMIT %s", (user_id, limit)).fetchall()
        return [_describe(conn, row) for row in rows]


def cancel(user_id: str, order_id: str) -> dict:
    with db.transaction() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = %s AND user_id = %s FOR UPDATE",
                             (order_id, user_id)).fetchone()
        if not order:
            raise AppError("NOT_FOUND", f"You have no order with id {order_id}.", status=404)
        status = timeline(order["placed_at"], order["cancelled_at"])[-1]["status"]
        if status not in CANCELLABLE:
            raise AppError("TOO_LATE_TO_CANCEL",
                           f"This order is already {status.replace('_', ' ').lower()}.",
                           "Orders can be cancelled only before the kitchen starts.", status=409)
        conn.execute("UPDATE orders SET cancelled_at = now() WHERE id = %s", (order_id,))
    return get(user_id, order_id)


def _check_items(items: list[dict], profile: dict) -> None:
    """The same rules as adding to the cart, because the profile may have changed since."""
    if not items:
        raise AppError("CART_EMPTY", "The cart is empty.", "Add a dish first.")
    for item in items:
        restaurant = catalog().restaurant_of(item["dish"])
        if reasons := block_reasons(item["dish"], restaurant, profile):
            raise AppError(reasons[0]["code"], " ".join(r["message"] for r in reasons),
                           "Remove this dish from the cart.", status=409)


def _fingerprint(items: list[dict], profile: dict) -> str:
    seen = {
        "items": sorted((i["dish"]["id"], i["quantity"], i["dish"]["price"]) for i in items),
        "address": _address(profile), "diet": profile["diet"],
        "allergens": sorted(profile["allergens"]), "budget": profile["budget"],
    }
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()


def _address(profile: dict) -> str:
    """Only ever the profile address. No tool or message can supply a different one."""
    return profile["address"] or f"{profile['city']} (city centre)"


def _new_confirmation(conn, user_id, fingerprint, reasons, step=1) -> dict:
    row = conn.execute(
        """INSERT INTO confirmations (id, user_id, fingerprint, reasons, step, expires_at)
           VALUES (%s, %s, %s, %s, %s, now() + make_interval(mins => %s))
           RETURNING id AS confirmation_id, expires_at""",
        (users.new_id("cnf"), user_id, fingerprint, reasons, step,
         settings.confirmation_minutes)).fetchone()
    return {"confirmation_id": row["confirmation_id"], "expires_at": row["expires_at"].isoformat()}


def _save_order(conn, user_id, confirmation_id, items, profile) -> str:
    order_id = users.new_id("ord")
    summary = cart.summarise(items, profile)
    conn.execute(
        """INSERT INTO orders (id, user_id, restaurant_id, confirmation_id, address, total,
                               eta_minutes) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (order_id, user_id, summary["restaurant_id"], confirmation_id, _address(profile),
         summary["total"], summary["eta_minutes"]))
    for item in summary["items"]:
        conn.execute("INSERT INTO order_items (order_id, dish_id, name, unit_price, quantity) "
                     "VALUES (%s, %s, %s, %s, %s)",
                     (order_id, item["dish_id"], item["name"], item["unit_price"],
                      item["quantity"]))
    conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))
    return order_id


def _describe(conn, order: dict) -> dict:
    items = conn.execute("SELECT dish_id, name, unit_price, quantity FROM order_items "
                         "WHERE order_id = %s ORDER BY dish_id", (order["id"],)).fetchall()
    stages = timeline(order["placed_at"], order["cancelled_at"])
    return {
        "order_id": order["id"], "status": stages[-1]["status"], "timeline": stages,
        "can_cancel": stages[-1]["status"] in CANCELLABLE,
        "restaurant_id": order["restaurant_id"],
        "restaurant_name": catalog().restaurants[order["restaurant_id"]]["name"],
        "items": items, "total": order["total"], "address": order["address"],
        "eta_minutes": order["eta_minutes"], "placed_at": order["placed_at"].isoformat(),
    }
