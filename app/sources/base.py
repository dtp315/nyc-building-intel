"""Shared plumbing for talking to NYC Open Data (Socrata) and GeoSearch."""

from __future__ import annotations

import os
from datetime import date, datetime
from typing import Any

import httpx

SOCRATA_BASE = "https://data.cityofnewyork.us/resource"
GEOSEARCH_URL = "https://geosearch.planninglabs.nyc/v2/search"
DEFAULT_TIMEOUT = 15.0


class SourceError(RuntimeError):
    pass


async def socrata_query(
    client: httpx.AsyncClient,
    dataset_id: str,
    where: str,
    limit: int = 200,
    order: str | None = None,
) -> list[dict[str, Any]]:
    """Run a SoQL query against one NYC Open Data dataset."""
    params: dict[str, Any] = {"$where": where, "$limit": limit}
    if order:
        params["$order"] = order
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
        raise SourceError(f"{dataset_id}: {exc}") from exc
    data = resp.json()
    if not isinstance(data, list):
        raise SourceError(f"{dataset_id}: unexpected response shape")
    return data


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
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None
