"""Chat endpoints. Replies are streamed as server-sent events."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.catalog import base_name
from app.genie import store
from app.genie.agent import Turn
from app.genie.understand import parse
from app.models import ChatIn
from app.security import current_user, enforce_limit
from app.services import orders, search, users

router = APIRouter(prefix="/api/genie", tags=["Genie"])
User = Annotated[str, Depends(current_user)]
log = logging.getLogger("twiggy.genie")
_FINISHED = ("finished", None)

# Ideas by Indian time of day: (from hour, suggestions). Only ideas that can really be ordered by
# this user are shown.
_IDEAS = [
    (5, ["Masala dosa for breakfast", "Idli sambar", "Aloo paratha", "Something light under ₹250"]),
    (11, ["Something spicy under ₹300", "A quick lunch in 35 minutes", "Biryani for two",
          "Veg thali", "Chole bhature"]),
    (16, ["Pani puri", "Pav bhaji", "Vada pav", "A quick snack under ₹200"]),
    (19, ["Biryani for two", "Something spicy under ₹300", "Paneer butter masala",
          "Something mild for dinner", "A dessert under ₹200"]),
    (23, ["Something quick", "A dessert under ₹200", "Fried rice", "Pav bhaji"]),
]


@router.post("/chat")
def chat(body: ChatIn, user: User) -> StreamingResponse:
    enforce_limit(f"chat:{user}", 40)

    async def events():
        queue: asyncio.Queue = asyncio.Queue()

        async def work():
            try:
                turn = Turn(user, body.message.strip(), lambda *e: queue.put_nowait(e))
                await turn.run()
            except Exception:
                log.exception("turn failed")
                queue.put_nowait(("error", {"message": "I hit a problem and nothing was ordered. "
                                                       "Please try that again."}))
            finally:
                queue.put_nowait(_FINISHED)

        task = asyncio.create_task(work())
        while (event := await queue.get()) != _FINISHED:
            yield f"event: {event[0]}\ndata: {json.dumps(event[1])}\n\n"
        await task

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/conversation")
def conversation(user: User) -> dict:
    chat = store.current(user)
    waiting = (chat["state"].get("pending") or {}).get("kind")
    return {"messages": store.messages(chat["id"]), "waiting_for": waiting}


@router.post("/reset")
def reset(user: User) -> dict:
    store.start(user)
    return {"ok": True}


@router.get("/start")
def start(user: User) -> dict:
    """Opening suggestions, from past orders and the time of day in India."""
    profile = users.get_profile(user)
    hour = (datetime.now(UTC) + timedelta(hours=5, minutes=30)).hour
    ideas = next((x[1] for x in reversed(_IDEAS) if hour >= x[0]), _IDEAS[-1][1])
    suggestions = [idea for idea in ideas if _can_order(profile, idea)][:3]
    past = [o for o in orders.recent(user) if o["status"] != "CANCELLED"]
    if past:
        suggestions.insert(0, f"My usual from {past[0]['restaurant_name']}")
    picks = []
    for idea in ideas:
        for restaurant in _find(profile, idea):
            dish = restaurant["dishes"][0]
            if base_name(dish["name"]) not in [base_name(p["name"]) for p in picks]:
                picks.append(dish | {"restaurant_name": restaurant["name"]})
    return {"name": profile["name"], "suggestions": suggestions, "picks": picks[:4]}


def _find(profile: dict, idea: str) -> list[dict]:
    r = parse(idea)
    return search.search(profile, query=r.dish, cuisine=r.cuisine, max_price=r.max_price,
                         max_eta_minutes=r.max_eta, min_spice=r.min_spice, max_spice=r.max_spice,
                         sort=r.sort, limit=2)["restaurants"]


def _can_order(profile: dict, idea: str) -> bool:
    return bool(_find(profile, idea))
