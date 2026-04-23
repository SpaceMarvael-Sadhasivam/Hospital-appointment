"""
db/pool.py
----------
Single shared asyncpg connection pool.

Rules:
- Initialised once at application startup (init_pool).
- All query functions borrow a connection from the pool; no new
  connections are created per request.
- Pool is closed cleanly at shutdown (close_pool).
"""

import asyncpg
import os
from dotenv import load_dotenv

load_dotenv()

_pool: asyncpg.Pool | None = None

# Pool size constants — tune only here, nowhere else.
_MIN_SIZE = 1
_MAX_SIZE = 10


async def init_pool() -> None:
    """Create the global connection pool. Call once at startup."""
    global _pool

    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL not set in .env")

    _pool = await asyncpg.create_pool(
        dsn=dsn,
        min_size=_MIN_SIZE,
        max_size=_MAX_SIZE,
        command_timeout=10,  # cancel any query hanging > 10 s
    )
    print(f"[DB] Pool ready (min={_MIN_SIZE}, max={_MAX_SIZE})")


def get_pool() -> asyncpg.Pool:
    """Return the shared pool. Raises if init_pool() was not called."""
    if _pool is None:
        raise RuntimeError("DB pool not initialised. Call init_pool() first.")
    return _pool


async def close_pool() -> None:
    """Gracefully close the pool. Call once at shutdown."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        print("[DB] Pool closed.")
