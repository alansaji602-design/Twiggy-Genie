"""Passwords, signed tokens, the current user, and rate limits."""

import time
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, Request
from pwdlib import PasswordHash

from app import db
from app.config import settings
from app.domain.errors import AppError

COOKIE = "twiggy_session"
_ALGORITHM = "HS256"
_hasher = PasswordHash.recommended()
# Checked when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    return _hasher.verify(password, password_hash or _DUMMY_HASH) and password_hash is not None


def create_token(user_id: str, hours: int) -> str:
    if len(settings.secret_key) < 32:
        raise RuntimeError("TWIGGY_SECRET_KEY must be set to at least 32 random characters")
    now = datetime.now(UTC)
    claims = {"sub": user_id, "iat": now, "exp": now + timedelta(hours=hours)}
    return jwt.encode(claims, settings.secret_key, algorithm=_ALGORITHM)


def read_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM],
                          options={"require": ["sub", "exp"]})
    except jwt.PyJWTError:
        return None


def current_user(request: Request) -> str:
    """The user id from a verified token: the bearer header first, then the web app's cookie."""
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.cookies.get(COOKIE, "")
    if token and (claims := read_token(token)):
        return claims["sub"]
    raise AppError("NOT_SIGNED_IN", "Please sign in first.", status=401)


def enforce_limit(key: str, limit: int, seconds: int = 60) -> None:
    """Fixed-window limit kept in the database, so it holds across all servers."""
    window = int(time.time()) // seconds
    with db.transaction() as conn:
        hits = conn.execute(
            """INSERT INTO rate_limits (key, window_start, hits) VALUES (%s, %s, 1)
               ON CONFLICT (key, window_start) DO UPDATE SET hits = rate_limits.hits + 1
               RETURNING hits""", (key, window)).fetchone()["hits"]
        if hits == 1:
            conn.execute("DELETE FROM rate_limits WHERE key = %s AND window_start < %s",
                         (key, window))
    if hits > limit:
        raise AppError("TOO_MANY_REQUESTS", "Too many requests. Please wait a minute.", status=429)


def limit_by_ip(name: str, limit: int):
    def check(request: Request) -> None:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        client = forwarded or (request.client.host if request.client else "unknown")
        enforce_limit(f"{name}:{client}", limit)
    return Depends(check)
