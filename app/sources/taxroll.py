"""Department of Finance assessment roll: a second opinion on who owns a lot."""

from __future__ import annotations

from typing import Iterable

import httpx

from app.bbl import BBL
from app.models import Building, TaxRecord
from app.sources.base import batches, in_list, query_batches, quote, to_date, to_int

TAX_ROLL = "8y4t-faws"
FIELDS = (
    "parid,year,period,owner,aptno,bldg_class,gross_sqft,curmkttot,curtaxclass,"
    "coop_apts,extracrdt"
)


async def fetch_tax_records(
    client: httpx.AsyncClient, building: Building
) -> dict[str, TaxRecord]:
    """Latest roll entry for every lot in the building, keyed by BBL."""
    if building.kind == "condo" and building.condo_key:
        bbl = BBL.parse(building.bbl)
        wheres = [
            f"boro='{bbl.borough}' AND block='{bbl.block}' "
            f"AND condo_number={quote(building.condo_key)}"
        ]
    else:
        wheres = [f"parid={quote(building.bbl)}"]
    return newest(await query_batches(client, TAX_ROLL, wheres, select=FIELDS))


async def fetch_sqft(client: httpx.AsyncClient, bbls: Iterable[str]) -> dict[str, int]:
    """Unit sizes. Sales data leaves condo square footage blank, the roll has it."""
    rows = await query_batches(
        client,
        TAX_ROLL,
        (f"parid in{in_list(chunk)}" for chunk in batches(sorted(set(bbls)), 150)),
        select=FIELDS,
    )
    return {bbl: rec.sqft for bbl, rec in newest(rows).items() if rec.sqft}


def newest(rows: list[dict]) -> dict[str, TaxRecord]:
    """The roll keeps every year, in a tentative (1) and final (3) version."""
    best: dict[str, dict] = {}
    for row in rows:
        kept = best.get(row["parid"])
        if kept is None or _version(row) > _version(kept):
            best[row["parid"]] = row
    return {
        bbl: TaxRecord(
            bbl=bbl,
            owner=" ".join((r.get("owner") or "").split()) or None,
            unit=r.get("aptno"),
            building_class=r.get("bldg_class"),
            sqft=to_int(r.get("gross_sqft")) or None,
            market_value=to_int(r.get("curmkttot")) or None,
            tax_class=r.get("curtaxclass"),
            coop_apartments=to_int(r.get("coop_apts")) or None,
            roll_year=to_int(r.get("year")),
            as_of=to_date(r.get("extracrdt")),
        )
        for bbl, r in best.items()
    }


def _version(row: dict) -> tuple[int, int]:
    return (to_int(row.get("year")) or 0, to_int(row.get("period")) or 0)
