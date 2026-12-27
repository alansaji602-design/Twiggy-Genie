"""Conversations live in the database, so the browser cannot fake what was said or shown."""

import json

from app import db
from app.services.users import new_id


def current(user_id: str) -> dict:
    """The user's latest conversation, or a new one."""
    with db.transaction() as conn:
        row = conn.execute("SELECT id, state FROM conversations WHERE user_id = %s "
                           "ORDER BY updated_at DESC LIMIT 1", (user_id,)).fetchone()
    return row or start(user_id)


def start(user_id: str) -> dict:
    with db.transaction() as conn:
        return conn.execute("INSERT INTO conversations (id, user_id) VALUES (%s, %s) "
                            "RETURNING id, state", (new_id("chat"), user_id)).fetchone()


def messages(conversation_id: str, limit: int = 60) -> list[dict]:
    with db.transaction() as conn:
        rows = conn.execute("SELECT id, role, content, data FROM messages "
                            "WHERE conversation_id = %s ORDER BY id DESC LIMIT %s",
                            (conversation_id, limit)).fetchall()
    return rows[::-1]


def save_turn(conversation_id: str, state: dict, said: str, reply: str, data: dict) -> None:
    with db.transaction() as conn:
        conn.execute("UPDATE conversations SET state = %s, updated_at = now() WHERE id = %s",
                     (json.dumps(state), conversation_id))
        for role, content, extra in (("user", said, {}), ("assistant", reply, data)):
            conn.execute("INSERT INTO messages (conversation_id, role, content, data) "
                         "VALUES (%s, %s, %s, %s)",
                         (conversation_id, role, content, json.dumps(extra)))
