"""One function per city dataset. Each fetches rows for a BBL and maps them
into the shared models. Adding a new source = adding one function here and
registering it in app/profile.py.
"""

from __future__ import annotations

import httpx

from app.bbl import BBL
from app.models import Complaint, Lot, Violation
from app.sources.base import socrata_query, to_date, to_float, to_int

# Dataset IDs on data.cityofnewyork.us
PLUTO = "64uk-42ks"  # Primary Land Use Tax Lot Output
HPD_VIOLATIONS = "wvxf-dwi5"  # Housing Maintenance Code Violations
SERVICE_311 = "erm2-nwe9"  # 311 Service Requests


async def fetch_lot(client: httpx.AsyncClient, bbl: BBL) -> Lot | None:
    rows = await socrata_query(
        client,
        PLUTO,
        where=f"borough='{bbl.borough_code}' AND block={bbl.block} AND lot={bbl.lot}",
        limit=1,
    )
    return map_lot(rows[0]) if rows else None


def map_lot(row: dict) -> Lot:
    return Lot(
        address=row.get("address"),
        zipcode=row.get("zipcode"),
        owner=row.get("ownername"),
        building_class=row.get("bldgclass"),
        year_built=to_int(row.get("yearbuilt")) or None,
        floors=to_float(row.get("numfloors")),
        residential_units=to_int(row.get("unitsres")),
        total_units=to_int(row.get("unitstotal")),
        lot_area_sqft=to_int(row.get("lotarea")),
        building_area_sqft=to_int(row.get("bldgarea")),
        zoning=row.get("zonedist1"),
        latitude=to_float(row.get("latitude")),
        longitude=to_float(row.get("longitude")),
    )


async def fetch_violations(client: httpx.AsyncClient, bbl: BBL) -> list[Violation]:
    rows = await socrata_query(
        client,
        HPD_VIOLATIONS,
        where=f"bbl='{bbl}'",
        order="inspectiondate DESC",
        limit=500,
    )
    return [map_violation(r) for r in rows]


def map_violation(row: dict) -> Violation:
    severity = (row.get("class") or "").upper()
    status = row.get("violationstatus") or row.get("currentstatus")
    return Violation(
        id=str(row.get("violationid", "")),
        severity=severity if severity in {"A", "B", "C", "I"} else "unknown",
        inspected_on=to_date(row.get("inspectiondate")),
        status=status,
        is_open=(row.get("violationstatus") or "").lower() == "open",
        description=row.get("novdescription"),
    )


async def fetch_complaints(client: httpx.AsyncClient, bbl: BBL) -> list[Complaint]:
    rows = await socrata_query(
        client,
        SERVICE_311,
        where=f"bbl='{bbl}'",
        order="created_date DESC",
        limit=500,
    )
    return [map_complaint(r) for r in rows]


def map_complaint(row: dict) -> Complaint:
    return Complaint(
        id=str(row.get("unique_key", "")),
        type=row.get("complaint_type"),
        descriptor=row.get("descriptor"),
        created_on=to_date(row.get("created_date")),
        status=row.get("status"),
    )
