"""Where session state lives: Neon Postgres when configured, otherwise memory (tests, demos).

Free hosts wipe their disk on restart, so a database is what lets a session resume.
Uploaded files are never stored: only the extracted text, and only until the user deletes it.
"""

from contextlib import asynccontextmanager

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import get_settings


@asynccontextmanager
async def open_checkpointer():
    """Yield (checkpointer, connection pool or None) for the life of the app."""
    url = get_settings().database_url
    if url is None:
        yield InMemorySaver(), None
        return
    pool = AsyncConnectionPool(
        url.get_secret_value(), min_size=1, max_size=5, open=False,
        # Neon closes idle connections, so test each one before using it
        check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
    )
    await pool.open(wait=True, timeout=30)
    try:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()   # creates the tables on first run
        yield saver, pool
    finally:
        await pool.close()
