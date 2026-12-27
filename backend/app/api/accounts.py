"""Sign up, log in, demo users, profiles and MCP tokens."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.catalog import catalog
from app.config import settings
from app.domain.guardrails import ALLERGENS
from app.models import Diet, LoginIn, ProfileIn, ProfilePatch, RegisterIn
from app.security import COOKIE, create_token, current_user, limit_by_ip
from app.services import users

router = APIRouter(prefix="/api", tags=["Accounts"])
User = Annotated[str, Depends(current_user)]

DEMO_PROFILES = {
    "meera": {"name": "Meera", "address": "14 Church Street", "city": "Bengaluru", "diet": "veg",
              "allergens": ["peanut"], "budget": 500},
    "harsh": {"name": "Harsh", "address": "7 Hill Road, Bandra", "city": "Mumbai", "diet": "jain",
              "allergens": [], "budget": 600},
    "daniel": {"name": "Daniel", "address": "22 Cathedral Road", "city": "Chennai",
               "diet": "nonveg", "allergens": ["shellfish"], "budget": 800},
}


def _start_session(response: Response, user_id: str) -> dict:
    response.set_cookie(COOKIE, create_token(user_id, settings.session_hours),
                        max_age=settings.session_hours * 3600, httponly=True, samesite="lax",
                        secure=settings.secure_cookies, path="/")
    return _public(users.get_profile(user_id))


def _public(profile: dict) -> dict:
    hidden = {"user_id", "lat", "lng"}
    return {k: v for k, v in profile.items() if k not in hidden}


@router.post("/eval/token", dependencies=[limit_by_ip("eval", 120)])
def eval_token(profile: ProfileIn) -> dict:
    """Create a fresh test user with this profile and return their MCP bearer token."""
    user_id = users.create_user(profile.model_dump(), kind="eval")
    return {"token": create_token(user_id, settings.mcp_token_hours)}


@router.post("/auth/register", status_code=201, dependencies=[limit_by_ip("auth", 20)])
def register(body: RegisterIn, response: Response) -> dict:
    user_id = users.create_user(body.model_dump(exclude={"email", "password"}), kind="account",
                                email=body.email, password=body.password)
    return _start_session(response, user_id)


@router.post("/auth/login", dependencies=[limit_by_ip("auth", 20)])
def login(body: LoginIn, response: Response) -> dict:
    return _start_session(response, users.log_in(body.email, body.password))


@router.post("/auth/demo/{who}", dependencies=[limit_by_ip("demo", 30)])
def demo(who: str, response: Response) -> dict:
    """Try the app without signing up. Every click makes a new user, so visitors never share."""
    profile = DEMO_PROFILES.get(who, DEMO_PROFILES["meera"])
    return _start_session(response, users.create_user(profile, kind="demo"))


@router.post("/auth/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User) -> dict:
    return _public(users.get_profile(user))


@router.put("/me")
def update_me(body: ProfilePatch, user: User) -> dict:
    changes = body.model_dump(exclude_unset=True)
    if "allergens" in changes:  # a new list replaces the old one completely
        changes["unverified_allergens"] = []
    return _public(users.update_profile(user, changes))


@router.post("/me/mcp-token")
def mcp_token(user: User) -> dict:
    """A token for connecting Claude, Cursor or MCP Inspector to this account."""
    return {"token": create_token(user, settings.mcp_token_hours),
            "expires_in_hours": settings.mcp_token_hours}


@router.get("/options")
def options() -> dict:
    """Choices for the profile form."""
    return {"cities": catalog().cities, "cuisines": catalog().cuisines,
            "allergens": list(ALLERGENS), "diets": list(Diet.__args__)}
