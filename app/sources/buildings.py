"""Works out how the city files a building: condo, co-op or one owner.

This matters because a condo has three kinds of tax lot. Address search returns
the billing lot (75xx), older permits sit on the base lot, and deeds are filed
under each unit's own lot.
"""

from __future__ import annotations

import httpx

from app.bbl import BBL
from app.models import Building
from app.sources.base import MAX_ROWS, SourceError, in_list, quote, socrata_query
from app.sources.datasets import PLUTO

CONDOS = "p8u6-a6it"  # Digital Tax Map: condominiums
CONDO_UNITS = "eguu-7ie3"  # Digital Tax Map: condominium units
FOOTPRINTS = "5zhs-2jue"  # Building footprints, used for lot -> BIN

# C6/C8/D4/D0: co-ops. CC/DC: co-ops on leased land or inside a condo.
COOP_CLASSES = {"C6", "C8", "CC", "D0", "D4", "DC"}


def is_billing_lot(bbl: BBL) -> bool:
    return 7501 <= bbl.lot <= 7599


async def resolve_building(client: httpx.AsyncClient, bbl: BBL) -> Building:
    """Accepts a building's lot or a single condo unit's lot."""
    units: list[dict] = []
    condos = await socrata_query(
        client, CONDOS, f"condo_billing_bbl={quote(bbl)} OR condo_base_bbl={quote(bbl)}"
    )
    if not condos and not is_billing_lot(bbl):
        # Maybe this is one unit's lot: walk back up to its condo.
        unit = await socrata_query(client, CONDO_UNITS, f"unit_bbl={quote(bbl)}", limit=1)
        if unit:
            condos = await socrata_query(
                client, CONDOS, f"condo_key={quote(unit[0]['condo_key'])}"
            )

    key = condos[0]["condo_key"] if condos else None
    billing = next((c["condo_billing_bbl"] for c in condos if c.get("condo_billing_bbl")), None)
    if key:
        units = await socrata_query(
            client, CONDO_UNITS, f"condo_key={quote(key)}", limit=MAX_ROWS
        )
    main = BBL.parse(billing) if billing else bbl

    rows = await socrata_query(
        client,
        PLUTO,
        f"borough='{main.borough_code}' AND block={main.block} AND lot={main.lot}",
        limit=1,
    )
    pluto = rows[0] if rows else {}
    building_class = pluto.get("bldgclass")

    if units:
        kind = "condo"
    elif is_billing_lot(main):
        raise SourceError(f"{main} is a condo, but the city has no unit list for it")
    elif building_class in COOP_CLASSES:
        kind = "coop"
    else:
        kind = "single_owner"

    return Building(
        bbl=str(main),
        kind=kind,
        name=next((c["condo_name"] for c in condos if c.get("condo_name")), None),
        address=pluto.get("address"),
        building_class=building_class,
        condo_key=key,
        base_bbls=sorted({c["condo_base_bbl"] for c in condos if c.get("condo_base_bbl")}),
        unit_lots={u["unit_bbl"]: u.get("unit_designation") for u in units},
    )


async def fetch_bins(client: httpx.AsyncClient, building: Building) -> list[str]:
    """Building ID numbers on this lot. DOB files by building, not by lot."""
    lots = in_list([building.bbl, *building.base_bbls])
    rows = await socrata_query(
        client, FOOTPRINTS, f"mappluto_bbl in{lots} OR base_bbl in{lots}", select="bin"
    )
    # x000000 is a placeholder the city uses when it doesn't know the building
    return sorted({r["bin"] for r in rows if r.get("bin") and not r["bin"].endswith("000000")})
