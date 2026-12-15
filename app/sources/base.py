"""Shared plumbing for talking to NYC Open Data (Socrata) and GeoSearch."""

from __future__ import annotations

import asyncio
import os
import time
import weakref
from datetime import date, datetime
from typing import Any, Iterable, Iterator, Sequence, TypeVar

import httpx

SOCRATA_BASE = "https://data.cityofnewyork.us/resource"
GEOSEARCH_URL = "https://geosearch.planninglabs.nyc/v2/search"
DEFAULT_TIMEOUT = 45.0  # deed queries on big condos can take a while
MAX_ROWS = 50_000  # Socrata's ceiling for one page
CACHE_SECONDS = 60 * 60
MAX_CACHE_ENTRIES = 500
MAX_PARALLEL = 6  # stay polite: one condo lookup can need 20+ requests

T = TypeVar("T")
# One cache per client, so tests and demo mode never share answers.
_caches: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


class SourceError(RuntimeError):
    pass


async def socrata_query(
    client: httpx.AsyncClient,
    dataset_id: str,
    where: str,
    limit: int = 200,
    order: str | None = None,
    select: str | None = None,
) -> list[dict[str, Any]]:
    """Run a SoQL query against one NYC Open Data dataset.

    Answers are cached in memory for an hour. The city refreshes these tables
    daily at most, and several tabs of the page need the same rows.
    """
    params: dict[str, Any] = {"$where": where, "$limit": limit}
    if order:
        params["$order"] = order
    if select:
        params["$select"] = select

    cache = _caches.setdefault(client, {})
    key = (dataset_id, tuple(sorted(params.items())))
    hit = cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]

    headers = {}
    token = os.getenv("NYC_OPEN_DATA_APP_TOKEN")  # optional, raises rate limits
    if token:
        headers["X-App-Token"] = token
    try:
        resp = await client.get(
            f"{SOCRATA_BASE}/{dataset_id}.json", params=params, headers=headers
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise SourceError(f"{dataset_id}: {exc or type(exc).__name__}") from exc
    data = resp.json()
    if not isinstance(data, list):
        raise SourceError(f"{dataset_id}: unexpected response shape")

    if len(cache) >= MAX_CACHE_ENTRIES:
        cache.pop(next(iter(cache)))  # oldest entry
    cache[key] = (time.monotonic(), data)
    return data


def quote(value: Any) -> str:
    """Escape a value for a SoQL string literal."""
    return "'" + str(value).replace("'", "''") + "'"


def in_list(values: Iterable[Any], text: bool = True) -> str:
    """('a','b') for text columns, (1,2) for number columns."""
    return "(" + ",".join(quote(v) if text else str(int(v)) for v in values) + ")"


def batches(items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


async def query_batches(
    client: httpx.AsyncClient,
    dataset_id: str,
    wheres: Iterable[str],
    select: str | None = None,
) -> list[dict[str, Any]]:
    """Run many queries on one dataset, a few at a time, and join the rows."""
    gate = asyncio.Semaphore(MAX_PARALLEL)

    async def one(where: str) -> list[dict[str, Any]]:
        async with gate:
            return await socrata_query(
                client, dataset_id, where, limit=MAX_ROWS, select=select
            )

    results = await asyncio.gather(*(one(w) for w in wheres))
    return [row for rows in results for row in rows]


def to_int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_date(value: Any) -> date | None:
    """Parse the three date styles the city uses: ISO, YYYYMMDD and MM/DD/YYYY."""
    if not value:
        return None
    text = str(value).strip().replace("Z", "")
    try:
        if len(text) == 8 and text.isdigit():
            return datetime.strptime(text, "%Y%m%d").date()
        if "/" in text:
            return datetime.strptime(text[:10], "%m/%d/%Y").date()
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None
