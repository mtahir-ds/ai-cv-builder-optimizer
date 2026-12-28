"""Small protections applied to every request."""

import time
from collections import defaultdict, deque

from app.config import get_settings
from app.errors import RateLimited

_hits: dict[str, deque] = defaultdict(deque)


def check_rate_limit(client: str) -> None:
    """Sliding one-minute window per client. In memory: enough for a single server."""
    now = time.monotonic()
    hits = _hits[client]
    while hits and now - hits[0] > 60:
        hits.popleft()
    if len(hits) >= get_settings().rate_limit_per_minute:
        raise RateLimited("Too many requests. Please wait a minute and try again.")
    hits.append(now)
