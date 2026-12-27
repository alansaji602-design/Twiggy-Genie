
import os
import sqlite3
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone

import jwt
from jwt.exceptions import PyJWTError
from pwdlib import PasswordHash


# Database location (override with TWIGGY_AUTH_DB_PATH).
# On Vercel serverless, the project directory is read-only, so fall back to /tmp.
# WARNING: /tmp SQLite is ephemeral and NOT reliably persisted across cold starts/instances.
BASE_DIR = Path(__file__).resolve().parents[2]
_default_db_dir = Path("/tmp") if os.getenv("VERCEL") else BASE_DIR
DB_PATH = Path(
    os.getenv("TWIGGY_AUTH_DB_PATH", str(_default_db_dir / "twiggy_auth.db"))
)

# Password hashing
password_hash = PasswordHash.recommended()

# JWT configuration
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60


def get_secret_key():
    secret = os.getenv("TWIGGY_SECRET_KEY")

    if not secret:
        raise RuntimeError(
            "TWIGGY_SECRET_KEY environment variable is not configured"
        )

    return secret


def initialize_auth_database():
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS auth_users (
                user_id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def register_user(email, password):
    email = email.strip().lower()

    user_id = "U" + uuid.uuid4().hex[:8].upper()
    hashed_password = password_hash.hash(password)

    try:
        with sqlite3.connect(DB_PATH) as connection:
            connection.execute(
                """
                INSERT INTO auth_users
                (user_id, email, password_hash, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    user_id,
                    email,
                    hashed_password,
                    datetime.now(timezone.utc).isoformat()
                )
            )

    except sqlite3.IntegrityError:
        raise ValueError("An account with this email already exists")

    return {
        "user_id": user_id,
        "email": email
    }


def authenticate_user(email, password):
    email = email.strip().lower()

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        user = connection.execute(
            "SELECT * FROM auth_users WHERE email = ?",
            (email,)
        ).fetchone()

    if not user:
        return None

    if not password_hash.verify(password, user["password_hash"]):
        return None

    return {
        "user_id": user["user_id"],
        "email": user["email"]
    }


def create_access_token(user_id):
    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_EXPIRE_MINUTES)
    }

    return jwt.encode(
        payload,
        get_secret_key(),
        algorithm=ALGORITHM
    )


def verify_access_token(token):
    try:
        payload = jwt.decode(
            token,
            get_secret_key(),
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            return None

        return user_id

    except PyJWTError:
        return None


# Create the database table when this module is initialized
initialize_auth_database()
