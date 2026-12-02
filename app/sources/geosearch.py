"""Address -> BBL lookup using NYC Planning Labs GeoSearch (free, no key)."""

from __future__ import annotations

import httpx

from app.bbl import BBL
from app.sources.base import GEOSEARCH_URL, SourceError


async def address_to_bbl(client: httpx.AsyncClient, address: str) -> tuple[BBL, str]:
    """Return (BBL, matched address label) for a free-text NYC address."""
    try:
        resp = await client.get(GEOSEARCH_URL, params={"text": address, "size": 1})
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise SourceError(f"geosearch: {exc}") from exc

    features = resp.json().get("features") or []
    if not features:
        raise SourceError(f"No NYC match for address {address!r}")

    props = features[0].get("properties", {})
    raw_bbl = props.get("addendum", {}).get("pad", {}).get("bbl")
    if not raw_bbl:
        raise SourceError(f"Match for {address!r} has no BBL")
    return BBL.parse(raw_bbl), props.get("label", address)
