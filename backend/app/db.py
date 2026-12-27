"""PostgreSQL access. State lives here, never in process memory, so any server
can take any request.
"""

import json
import logging
import threading
from contextlib import contextmanager
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import DATASET_DIR, settings

log = logging.getLogger("twiggy.db")

_pool: ConnectionPool | None = None
_lock = threading.Lock()


def _open_pool() -> ConnectionPool:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set")
    pool = ConnectionPool(
        settings.database_url,
        min_size=0,
        max_size=8,
        timeout=15,
        # Hosted pools (Neon, Supabase) do not keep prepared statements between transactions.
        kwargs={"row_factory": dict_row, "prepare_threshold": None},
        check=ConnectionPool.check_connection,
        open=True,
    )
    try:
        with pool.connection() as conn:
            _prepare_database(conn)
    except Exception:
        pool.close()
        raise
    return pool


def _prepare_database(conn) -> None:
    """Create missing tables and load the dataset once. The lock stops two servers racing."""
    conn.execute("SELECT pg_advisory_xact_lock(727001)")
    conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    if conn.execute("SELECT count(*) AS n FROM dishes").fetchone()["n"]:
        return
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    with conn.cursor() as cur:
        for table, rows in (("restaurants", restaurants), ("dishes", dishes)):
            columns = list(rows[0])
            with cur.copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN") as copy:
                for row in rows:
                    copy.write_row([row[c] for c in columns])
    log.info("Seeded %d restaurants and %d dishes", len(restaurants), len(dishes))


def connect() -> ConnectionPool:
    global _pool
    if _pool is None:
        with _lock:
            if _pool is None:
                _pool = _open_pool()
    return _pool


@contextmanager
def transaction():
    """One transaction: commits at the end of the block, rolls back on any error."""
    with connect().connection() as conn:
        yield conn


def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
