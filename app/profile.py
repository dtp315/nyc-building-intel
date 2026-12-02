"""Builds a BuildingProfile by pulling every source in parallel.

If one source fails (timeout, dataset changed, rate limit), the profile still
comes back with whatever did work, and the failure is listed in `sources`.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import date, timedelta
from typing import Any, Awaitable, Callable

import httpx

from app.bbl import BBL
from app.models import BuildingProfile, Complaint, Flag, Lot, SourceStatus, Violation
from app.sources import datasets

Fetcher = Callable[[httpx.AsyncClient, BBL], Awaitable[Any]]

SOURCES: dict[str, Fetcher] = {
    "pluto": datasets.fetch_lot,
    "hpd_violations": datasets.fetch_violations,
    "311_complaints": datasets.fetch_complaints,
}


async def _run(name: str, fetch: Fetcher, client: httpx.AsyncClient, bbl: BBL):
    try:
        result = await fetch(client, bbl)
        count = len(result) if isinstance(result, list) else int(result is not None)
        return result, SourceStatus(name=name, ok=True, records=count)
    except Exception as exc:  # one bad source shouldn't sink the whole profile
        return None, SourceStatus(name=name, ok=False, error=str(exc)[:300])


async def build_profile(
    client: httpx.AsyncClient, bbl: BBL, today: date | None = None
) -> BuildingProfile:
    names = list(SOURCES)
    results = await asyncio.gather(*(_run(n, SOURCES[n], client, bbl) for n in names))
    data = {name: res for name, (res, _) in zip(names, results)}

    lot: Lot | None = data["pluto"]
    violations: list[Violation] = data["hpd_violations"] or []
    complaints: list[Complaint] = data["311_complaints"] or []

    return BuildingProfile(
        bbl=str(bbl),
        borough=bbl.borough_name,
        block=bbl.block,
        lot_number=bbl.lot,
        lot=lot,
        violations=violations,
        complaints=complaints,
        summary=summarize(violations, complaints, today),
        flags=compute_flags(lot, violations, complaints, today),
        sources=[status for _, status in results],
    )


def summarize(
    violations: list[Violation], complaints: list[Complaint], today: date | None = None
) -> dict[str, int]:
    today = today or date.today()
    year_ago = today - timedelta(days=365)
    open_v = [v for v in violations if v.is_open]
    return {
        "violations_total": len(violations),
        "violations_open": len(open_v),
        "violations_open_class_c": sum(1 for v in open_v if v.severity == "C"),
        "complaints_total": len(complaints),
        "complaints_last_12_months": sum(
            1 for c in complaints if c.created_on and c.created_on >= year_ago
        ),
    }


def compute_flags(
    lot: Lot | None,
    violations: list[Violation],
    complaints: list[Complaint],
    today: date | None = None,
) -> list[Flag]:
    """Plain-English takeaways a broker, buyer or renter would care about."""
    s = summarize(violations, complaints, today)
    flags: list[Flag] = []

    if s["violations_open_class_c"]:
        flags.append(Flag(level="risk", message=(
            f"{s['violations_open_class_c']} open Class C (immediately hazardous) HPD violation(s)"
        )))

    units = lot.residential_units if lot else None
    if units and s["violations_open"] / units >= 1:
        flags.append(Flag(level="risk", message=(
            f"{s['violations_open']} open violations across {units} units "
            "(1+ per unit is high)"
        )))
    elif s["violations_open"]:
        flags.append(Flag(level="watch", message=f"{s['violations_open']} open HPD violation(s)"))

    recent = [c for c in complaints if c.created_on and c.created_on >= (today or date.today()) - timedelta(days=365)]
    top = Counter(c.type for c in recent if c.type).most_common(1)
    if top and top[0][1] >= 5:
        flags.append(Flag(level="watch", message=(
            f"Most common 311 complaint in the last year: {top[0][0]} ({top[0][1]}x)"
        )))

    if lot and lot.year_built and lot.year_built < 1960:
        flags.append(Flag(level="info", message=(
            f"Built {lot.year_built}: pre-1960, ask about lead paint disclosures and system upgrades"
        )))

    if not flags:
        flags.append(Flag(level="info", message="No red flags in the data checked"))
    return flags
