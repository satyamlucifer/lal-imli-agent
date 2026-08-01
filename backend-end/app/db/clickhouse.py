"""
ClickHouse client singleton.

Uses clickhouse-connect (HTTP-based, works with ClickHouse Cloud).
Falls back to clickhouse-driver for self-hosted TCP connections.
"""

from functools import lru_cache

import clickhouse_connect
from clickhouse_connect.driver.client import Client

from app.core.config import settings


@lru_cache(maxsize=1)
def get_clickhouse_client() -> Client:
    """Return a cached ClickHouse HTTP client."""
    return clickhouse_connect.get_client(
        host=settings.CLICKHOUSE_HOST,
        port=settings.CLICKHOUSE_PORT,
        username=settings.CLICKHOUSE_USER,
        password=settings.CLICKHOUSE_PASSWORD,
        database=settings.CLICKHOUSE_DATABASE,
        secure=settings.CLICKHOUSE_PORT == 8443,
    )
