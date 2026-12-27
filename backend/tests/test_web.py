"""Accounts, sessions and live tracking, as the web app uses them."""

import httpx
import pytest

PROFILE = {"city": "Mumbai", "diet": "jain", "allergens": ["milk", "sesame"], "budget": 600}


@pytest.fixture
def browser(customer, base_url):
    customer()  # clears rate limits
    return httpx.Client(base_url=base_url, timeout=60)


def test_sign_up_log_out_and_log_in(browser):
    account = {"email": "Asha@Example.com", "password": "correct horse"} | PROFILE
    created = browser.post("/api/auth/register", json=account)
    assert created.status_code == 201
    assert created.json()["allergens"] == ["dairy"]
    assert created.json()["unverified_allergens"] == ["sesame"]
    assert "password" not in created.text and "HttpOnly" in created.headers["set-cookie"]
    assert browser.get("/api/me").json()["email"] == "asha@example.com"
    assert browser.post("/api/auth/register", json=account).status_code == 409

    browser.post("/api/auth/logout")
    assert browser.get("/api/me").status_code == 401
    wrong = browser.post("/api/auth/login", json={"email": "asha@example.com", "password": "nope"})
    missing = browser.post("/api/auth/login", json={"email": "no@example.com", "password": "nope"})
    assert wrong.status_code == missing.status_code == 401 and wrong.json() == missing.json()
    good = {"email": "asha@example.com", "password": "correct horse"}
    assert browser.post("/api/auth/login", json=good).status_code == 200


def test_demo_users_are_never_shared(base_url, browser):
    other = httpx.Client(base_url=base_url, timeout=60)
    for client in (browser, other):
        assert client.post("/api/auth/demo/meera").json()["allergens"] == ["peanut"]
    browser.post("/api/genie/chat", json={"message": "masala dosa"})
    assert browser.get("/api/cart").json()["items"] and not other.get("/api/cart").json()["items"]


def test_unknown_allergies_are_warned_about(browser):
    browser.post("/api/auth/register", json={"email": "u@example.com", "password": "password1",
                                             **PROFILE})
    found = browser.get("/api/search").json()["restaurants"][0]["dishes"][0]
    cart = browser.post("/api/cart/items", json={"dish_id": found["dish_id"]}).json()
    assert "sesame" in cart["warnings"][0]


def test_private_pages_need_a_login_and_unknown_pages_are_404(browser):
    for path in ("/api/me", "/api/cart", "/api/orders", "/api/search", "/api/genie/conversation"):
        assert browser.get(path).status_code == 401
    assert browser.get("/api/nope").status_code == 404
    assert browser.get("/api/health").json()["dishes"] == 3000


def test_login_attempts_are_limited(browser):
    body = {"email": "x@example.com", "password": "guess"}
    codes = [browser.post("/api/auth/login", json=body).status_code for _ in range(22)]
    assert codes[0] == 401 and codes[-1] == 429


def test_live_tracking_pushes_each_stage(browser, monkeypatch):
    from app.domain import delivery
    faster = (("ACCEPTED", 1), ("PREPARING", 2), ("OUT_FOR_DELIVERY", 3), ("DELIVERED", 4))
    monkeypatch.setattr(delivery, "settings", type("S", (), {
        **{k: getattr(delivery.settings, k) for k in ("road_factor", "speed_kmph")},
        "stage_seconds": faster}))
    browser.post("/api/auth/demo/meera")
    browser.post("/api/genie/chat", json={"message": "masala dosa under 400"})
    browser.post("/api/genie/chat", json={"message": "yes"})
    order = browser.get("/api/orders").json()["orders"][0]
    with browser.stream("GET", f"/api/orders/{order['order_id']}/events") as response:
        text = "".join(response.iter_text())
    assert text.count("event: status") >= 4 and '"status": "DELIVERED"' in text
