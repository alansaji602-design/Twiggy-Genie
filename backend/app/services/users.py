"""Accounts and profiles."""

import secrets
from contextlib import contextmanager
from contextvars import ContextVar

import psycopg

from app import db, security
from app.catalog import catalog
from app.domain.errors import AppError
from app.domain.guardrails import normalise_allergens, stricter_diet

_PROFILE_FIELDS = ("name", "address", "city", "lat", "lng", "diet", "allergens",
                   "unverified_allergens", "budget")


# Rules a user states in chat ("no peanuts today"). They can only add to the saved profile.
_chat_rules: ContextVar[dict | None] = ContextVar("chat_rules", default=None)


@contextmanager
def with_chat_rules(avoid: list[str], diet: str):
    """Apply extra safety rules to everything done inside this block, in every service."""
    reset = _chat_rules.set({"avoid": avoid, "diet": diet})
    try:
        yield
    finally:
        _chat_rules.reset(reset)


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def match_city(city: str) -> str:
    for known in catalog().cities:
        if known.lower() == city.strip().lower():
            return known
    if city.strip().lower() == "bangalore":
        return "Bengaluru"
    raise AppError("UNKNOWN_CITY", f"Twiggy does not deliver in '{city}'.",
                   f"Choose one of: {', '.join(catalog().cities)}.", status=422)


def create_user(profile: dict, kind: str, email: str | None = None,
                password: str | None = None) -> str:
    """Always creates a new user. Raises if the email is already registered."""
    user_id = new_id("usr")
    row = _clean_profile(profile)
    try:
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, kind) VALUES (%s, %s, %s, %s)",
                (user_id, email.strip().lower() if email else None,
                 security.hash_password(password) if password else None, kind))
            conn.execute(
                f"""INSERT INTO profiles (user_id, {', '.join(_PROFILE_FIELDS)})
                    VALUES (%s, {', '.join(['%s'] * len(_PROFILE_FIELDS))})""",
                (user_id, *(row[f] for f in _PROFILE_FIELDS)))
    except psycopg.errors.UniqueViolation:
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.",
                       "Log in instead.", status=409) from None
    return user_id


def log_in(email: str, password: str) -> str:
    with db.transaction() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE email = %s",
                            (email.strip().lower(),)).fetchone()
    if not security.verify_password(password, user["password_hash"] if user else None):
        raise AppError("WRONG_LOGIN", "That email and password do not match.", status=401)
    return user["id"]


def get_profile(user_id: str) -> dict:
    with db.transaction() as conn:
        profile = conn.execute(
            """SELECT p.*, u.email, u.kind FROM profiles p JOIN users u ON u.id = p.user_id
               WHERE p.user_id = %s""", (user_id,)).fetchone()
    if not profile:
        raise AppError("NOT_SIGNED_IN", "This account no longer exists.", status=401)
    if rules := _chat_rules.get():
        profile["allergens"] = sorted({*profile["allergens"], *rules["avoid"]})
        profile["diet"] = stricter_diet(profile["diet"], rules["diet"] or profile["diet"])
    return profile


def update_profile(user_id: str, changes: dict) -> dict:
    row = _clean_profile(get_profile(user_id) | changes)
    with db.transaction() as conn:
        conn.execute(
            f"UPDATE profiles SET {', '.join(f'{f} = %s' for f in _PROFILE_FIELDS)} "
            "WHERE user_id = %s", (*(row[f] for f in _PROFILE_FIELDS), user_id))
    return get_profile(user_id)


def location(profile: dict) -> tuple[float, float]:
    """Where to deliver. Without coordinates we use the centre of the user's city."""
    if profile["lat"] is not None and profile["lng"] is not None:
        return profile["lat"], profile["lng"]
    return catalog().city_centre[profile["city"]]


def _clean_profile(profile: dict) -> dict:
    known, unknown = normalise_allergens(profile.get("allergens") or [])
    kept = [w for w in profile.get("unverified_allergens") or [] if w not in unknown]
    return {
        "name": (profile.get("name") or "").strip(),
        "address": (profile.get("address") or "").strip(),
        "city": match_city(profile["city"]),
        "lat": profile.get("lat"),
        "lng": profile.get("lng"),
        "diet": profile["diet"],
        "allergens": known,
        "unverified_allergens": sorted(unknown + kept),
        "budget": profile.get("budget"),
    }
