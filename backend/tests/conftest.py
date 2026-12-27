"""Starts the real app on a free port, against a real PostgreSQL database.

Set TWIGGY_BASE_URL to run the contract tests against a deployed site instead.
"""

import asyncio
import json
import os
import socket
import threading
import time
from contextlib import asynccontextmanager

os.environ.setdefault("DATABASE_URL", "postgresql://twiggy@127.0.0.1:5432/twiggy_test")
os.environ.setdefault("TWIGGY_SECRET_KEY", "test-secret-key-that-is-long-enough-123")
os.environ.pop("GEMINI_API_KEY", None)  # tests must not depend on a model or a network
os.environ.pop("GROQ_API_KEY", None)

import httpx  # noqa: E402
import pytest  # noqa: E402

REMOTE = os.getenv("TWIGGY_BASE_URL", "").rstrip("/")


@pytest.fixture(scope="session")
def base_url():
    if REMOTE:
        yield REMOTE
        return
    import uvicorn
    from app import db
    from app.main import app

    with db.transaction() as conn:
        conn.execute("TRUNCATE users, rate_limits CASCADE")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


class Customer:
    """A fresh user, able to use the REST API, the MCP server and the chat."""

    def __init__(self, base_url: str, **profile):
        self.base_url = base_url
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | profile
        response = httpx.post(f"{base_url}/api/eval/token", json=body, timeout=30)
        assert response.status_code == 200, response.text
        self.token = response.json()["token"]
        self.http = httpx.Client(base_url=base_url, timeout=60,
                                 headers={"Authorization": f"Bearer {self.token}"})

    @asynccontextmanager
    async def mcp(self):
        import httpx2
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
        headers = {"Authorization": f"Bearer {self.token}"}
        async with (httpx2.AsyncClient(headers=headers, timeout=60) as http,
                    streamable_http_client(f"{self.base_url}/mcp", http_client=http) as (r, w),
                    ClientSession(r, w) as session):
            await session.initialize()
            yield session

    def tools(self, *calls):
        """Run (name, args) tool calls in order over MCP. Returns their structured results."""
        async def go():
            async with self.mcp() as session:
                results = []
                for name, args in calls:
                    if callable(args):
                        args = args(results)
                    answer = await session.call_tool(name, args)
                    result = answer.structured_content
                    if result is None:  # the arguments did not match the schema
                        result = {"ok": False, "error": {"code": "BAD_INPUT"}}
                    assert answer.is_error == (not result["ok"])
                    results.append(result)
                return results
        return asyncio.run(go())

    def tool(self, name, **args):
        return self.tools((name, args))[0]

    def say(self, message: str) -> dict:
        """Send one chat message. Returns the reply text, cards, trace and events."""
        events = []
        with self.http.stream("POST", "/api/genie/chat", json={"message": message}) as response:
            assert response.status_code == 200
            kind = None
            for line in response.iter_lines():
                if line.startswith("event: "):
                    kind = line[7:]
                elif line.startswith("data: "):
                    events.append((kind, json.loads(line[6:])))
        kinds = [k for k, _ in events]
        assert "error" not in kinds, events
        last = dict(events)
        return {"text": last["text"]["text"], "done": last["done"], "events": events,
                "cards": {k: v for k, v in events if k in (
                    "dishes", "preview", "order", "second_confirmation")},
                "tools": [d for k, d in events if k == "tool_end"]}

    def cart(self) -> dict:
        return self.http.get("/api/cart").json()

    def orders(self) -> list:
        return self.http.get("/api/orders").json()["orders"]


@pytest.fixture
def customer(base_url):
    if not REMOTE:  # tests create many users from one address, so start each with fresh limits
        from app import db
        with db.transaction() as conn:
            conn.execute("DELETE FROM rate_limits")
    return lambda **profile: Customer(base_url, **profile)


@pytest.fixture(scope="session")
def data():
    """The raw dataset, read directly so tests do not trust the code they are testing."""
    from pathlib import Path
    folder = Path(__file__).resolve().parents[1] / "dataset"
    text = {name: (folder / f"{name}.json").read_text(encoding="utf-8")
            for name in ("restaurants", "dishes")}
    restaurants = {r["id"]: r for r in json.loads(text["restaurants"])}
    dishes = json.loads(text["dishes"])
    for dish in dishes:
        dish["restaurant"] = restaurants[dish["restaurant_id"]]
    return dishes
