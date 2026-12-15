"""Runs the real app logic against live city data and prints counts only.

Catches what offline tests can't: renamed columns, slow queries, changed IDs.
No owner names are printed, because CI logs on a public repo are public.

    python -m scripts.check_live
"""

from __future__ import annotations

import asyncio
import sys
import time
from collections import Counter

from app.main import make_client
from app.sources.acris import fetch_documents
from app.sources.buildings import resolve_building
from app.sources.dob import fetch_building_records
from app.sources.geosearch import address_to_bbl
from app.sources.sales import fetch_comps
from app.units import build_units

# address, expected kind, smallest share of units that must have an owner
BUILDINGS = [
    ("15 East 30 Street, Manhattan", "condo", 0.95),
    ("35 East 30 Street, Manhattan", "coop", 0.6),
    ("350 5 Avenue, Manhattan", "single_owner", 1.0),
]


async def main() -> int:
    failed = 0
    client = make_client()
    for address, kind, floor in BUILDINGS:
        start = time.monotonic()
        try:
            bbl, _ = await address_to_bbl(client, address)
            building = await resolve_building(client, bbl)
            report = await build_units(client, building)
            docs = await fetch_documents(client, building)
            records = await fetch_building_records(client, building)
            comps = await fetch_comps(client, building)
            owned = sum(bool(u.owners) for u in report.units)
            share = owned / (report.expected_units or len(report.units) or 1)
            down = [s.name for s in records.sources if not s.ok]
            ok = building.kind == kind and share >= floor and not down
            say("notice" if ok else "error", (
                f"{address}: {building.kind}, owners for {owned} of {report.expected_units} units, "
                f"checks {dict(Counter(u.check for u in report.units))}, {len(docs)} documents, "
                f"{len(records.permits)} permits, {len(records.violations)} DOB/ECB violations, "
                f"{len(comps.sales)} comps (median/sqft {comps.median_price_per_sqft}), "
                f"down={down}, {time.monotonic() - start:.0f}s"
            ))
            failed += not ok
        except Exception as exc:
            failed += 1
            say("error", f"{address}: {type(exc).__name__}: {exc}")
    await client.aclose()
    return 1 if failed else 0


def say(level: str, text: str) -> None:
    print(f"::{level}::{text}", flush=True)  # GitHub shows these on the run page


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
