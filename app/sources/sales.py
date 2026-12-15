"""Comparable sales from the Department of Finance's rolling 12-month file."""

from __future__ import annotations

from statistics import median

import httpx

from app.bbl import BBL
from app.models import Building, CompsReport, Sale
from app.sources.base import MAX_ROWS, quote, socrata_query, to_date, to_int
from app.sources.taxroll import fetch_sqft

ROLLING_SALES = "usep-8jbt"  # last 12 months
ANNUAL_SALES = "w2pb-icbu"  # prior years, only used to find the neighborhood
NOMINAL = 10_000

# Finance's sale categories start with a two-digit code.
CATEGORIES = {
    "condo": ("Condo apartments", ["12", "13", "15"]),
    "coop": ("Co-op apartments", ["09", "10", "17"]),
    "A": ("One-family homes", ["01"]),
    "B": ("Two-family homes", ["02"]),
    "C0": ("Three-family homes", ["03"]),
    "C": ("Walk-up rental buildings", ["07"]),
    "D": ("Elevator rental buildings", ["08"]),
}


def category_for(building: Building) -> tuple[str, list[str]] | None:
    if building.kind in CATEGORIES:
        return CATEGORIES[building.kind]
    code = (building.building_class or "").upper()
    return CATEGORIES.get(code) or CATEGORIES.get(code[:1])


async def find_neighborhood(client: httpx.AsyncClient, bbl: BBL) -> str | None:
    for dataset in (ROLLING_SALES, ANNUAL_SALES):
        rows = await socrata_query(
            client, dataset, f"borough='{bbl.borough}' AND block='{bbl.block}'", limit=1
        )
        if rows and rows[0].get("neighborhood"):
            return rows[0]["neighborhood"]
    return None


async def fetch_comps(client: httpx.AsyncClient, building: Building) -> CompsReport:
    bbl = BBL.parse(building.bbl)
    category = category_for(building)
    neighborhood = await find_neighborhood(client, bbl)
    if not category or not neighborhood:
        return CompsReport(neighborhood=neighborhood)

    label, codes = category
    kinds = " OR ".join(f"building_class_category like '{c}%'" for c in codes)
    rows = await socrata_query(
        client,
        ROLLING_SALES,
        f"borough='{bbl.borough}' AND neighborhood={quote(neighborhood)} AND ({kinds})",
        limit=MAX_ROWS,
    )
    own_lots = set(building.unit_lots) | {building.bbl}
    sales = [s for s in (map_sale(r, own_lots) for r in rows) if s and s.price >= NOMINAL]

    if building.kind == "condo":
        sizes = await fetch_sqft(client, [s.bbl for s in sales if not s.sqft])
        for sale in sales:
            sale.sqft = sale.sqft or sizes.get(sale.bbl)
    for sale in sales:
        if sale.sqft and building.kind != "coop":  # a co-op's size is the whole building's
            sale.price_per_sqft = round(sale.price / sale.sqft)
    sales.sort(key=lambda s: (s.same_building, str(s.sold_on or "")), reverse=True)

    dates = [s.sold_on for s in sales if s.sold_on]
    return CompsReport(
        neighborhood=neighborhood.title(),
        property_type=label,
        sales=sales,
        median_price=_median([s.price for s in sales]),
        median_price_per_sqft=_median([s.price_per_sqft for s in sales]),
        building_median_price_per_sqft=_median(
            [s.price_per_sqft for s in sales if s.same_building]
        ),
        since=min(dates, default=None),
        until=max(dates, default=None),
    )


def _median(values: list) -> int | None:
    real = [v for v in values if v]
    return round(median(real)) if real else None


def map_sale(r: dict, own_lots: set[str]) -> Sale | None:
    price = to_int(r.get("sale_price"))
    numbers = [to_int(r.get(k)) for k in ("borough", "block", "lot")]
    if not price or not all(numbers):
        return None
    bbl = str(BBL(*numbers))
    street, _, tail = (r.get("address") or "").partition(",")
    return Sale(
        address=" ".join(street.split()),
        unit=r.get("apartment_number") or tail.strip() or None,
        bbl=bbl,
        sold_on=to_date(r.get("sale_date")),
        price=price,
        sqft=to_int(str(r.get("gross_square_feet") or "").replace(",", "")) or None,
        year_built=to_int(r.get("year_built")) or None,
        same_building=bbl in own_lots,
    )
