
import uuid
import time

from backend.app.services.cart_service import carts, view_cart

# Temporary in-memory storage
pending_confirmations = {}
orders = {}


def preview_order(user_id):
    cart = view_cart(user_id)

    if not cart["items"]:
        raise ValueError("Your cart is empty")

    confirmation_id = str(uuid.uuid4())

    # Store a snapshot so the cart cannot silently change
    # between preview and order placement.
    pending_confirmations[confirmation_id] = {
        "user_id": user_id,
        "items": cart["items"].copy(),
        "total_items": cart["total_items"],
        "total_price": cart["total_price"],
        "expires_at": time.time() + 300
    }

    return {
        "message": "Order preview created. Please confirm before placing.",
        "confirmation_id": confirmation_id,
        "items": cart["items"],
        "total_items": cart["total_items"],
        "total_price": cart["total_price"],
        "expires_in_seconds": 300
    }


def place_order(user_id, confirmation_id):
    confirmation = pending_confirmations.get(confirmation_id)

    if not confirmation:
        raise ValueError("Invalid confirmation ID")

    if confirmation["user_id"] != user_id:
        raise ValueError("Confirmation does not belong to this user")

    if time.time() > confirmation["expires_at"]:
        del pending_confirmations[confirmation_id]
        raise ValueError("Confirmation ID has expired")

    cart = view_cart(user_id)

    if not cart["items"]:
        raise ValueError("Your cart is empty")

    # Reject placement if the cart changed after preview.
    if (
        cart["items"] != confirmation["items"]
        or cart["total_items"] != confirmation["total_items"]
        or cart["total_price"] != confirmation["total_price"]
    ):
        del pending_confirmations[confirmation_id]
        raise ValueError("Your cart changed. Please create a new order preview.")

    order_id = "ORD-" + uuid.uuid4().hex[:8].upper()

    orders[order_id] = {
        "order_id": order_id,
        "user_id": user_id,
        "items": cart["items"].copy(),
        "total_price": cart["total_price"],
        "status": "PLACED",
        "created_at": time.time()
    }

    carts[user_id] = []

    # Confirmation IDs are single-use.
    del pending_confirmations[confirmation_id]

    return {
        "message": "Order placed successfully",
        "order": orders[order_id]
    }


def track_order(order_id, user_id):
    order = orders.get(order_id)

    if not order:
        raise ValueError("Order not found")

    if order["user_id"] != user_id:
        raise ValueError("This order does not belong to this user")

    return order


def cancel_order(order_id, user_id):
    order = orders.get(order_id)

    if not order:
        raise ValueError("Order not found")

    if order["user_id"] != user_id:
        raise ValueError("This order does not belong to this user")

    if order["status"] != "PLACED":
        raise ValueError("Only newly placed orders can be cancelled")

    order["status"] = "CANCELLED"

    return {
        "message": "Order cancelled successfully",
        "order": order
    }
