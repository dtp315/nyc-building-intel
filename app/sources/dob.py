"""Department of Buildings: permits, DOB violations and ECB fines."""

from __future__ import annotations

import asyncio

import httpx

from app.models import Building, BuildingRecords, BuildingViolation, Permit, SourceStatus
from app.sources.base import in_list, socrata_query, to_date, to_float
from app.sources.buildings import fetch_bins

PERMITS_BIS = "ipu4-2q9a"  # older system
PERMITS_NOW = "rbx6-tga4"  # DOB NOW
DOB_VIOLATIONS = "3h2n-5cm9"
ECB_VIOLATIONS = "6bgk-3dad"

JOB_TYPES = {"NB": "New building", "DM": "Demolition", "A1": "Major alteration",
             "A2": "Alteration", "A3": "Minor alteration", "SG": "Sign"}


async def fetch_building_records(
    client: httpx.AsyncClient, building: Building
) -> BuildingRecords:
    bins = await fetch_bins(client, building)
    if not bins:
        return BuildingRecords()
    ids = in_list(bins)
    jobs = {
        "dob_permits": (PERMITS_BIS, f"bin__ in{ids}", map_bis_permit),
        "dob_now_permits": (PERMITS_NOW, f"bin in{ids}", map_now_permit),
        "dob_violations": (DOB_VIOLATIONS, f"bin in{ids}", map_dob_violation),
        "ecb_violations": (ECB_VIOLATIONS, f"bin in{ids}", map_ecb_violation),
    }

    async def run(name: str):
        dataset, where, mapper = jobs[name]
        try:
            rows = await socrata_query(client, dataset, where, limit=5000)
            found = [mapper(r) for r in rows]
            return found, SourceStatus(name=name, ok=True, records=len(found))
        except Exception as exc:
            return [], SourceStatus(name=name, ok=False, error=str(exc)[:300])

    results = await asyncio.gather(*(run(n) for n in jobs))
    items = [item for found, _ in results for item in found]
    permits = [i for i in items if isinstance(i, Permit)]
    violations = [i for i in items if isinstance(i, BuildingViolation)]
    permits.sort(key=lambda p: str(p.issued_on or ""), reverse=True)
    violations.sort(key=lambda v: (v.is_open, str(v.issued_on or "")), reverse=True)
    return BuildingRecords(
        permits=permits,
        violations=violations,
        summary={
            "permits": len(permits),
            "open_dob": sum(v.is_open for v in violations if v.agency == "DOB"),
            "open_ecb": sum(v.is_open for v in violations if v.agency == "ECB"),
            "ecb_balance_due": sum(v.balance_due or 0 for v in violations),
        },
        sources=[status for _, status in results],
    )


def map_bis_permit(r: dict) -> Permit:
    return Permit(
        id=f"{r.get('job__', '')}-{r.get('permit_sequence__', '')}",
        work=JOB_TYPES.get(r.get("job_type") or "", r.get("job_type")),
        status=r.get("permit_status"),
        issued_on=to_date(r.get("issuance_date")),
        expires_on=to_date(r.get("expiration_date")),
        contractor=r.get("permittee_s_business_name"),
    )


def map_now_permit(r: dict) -> Permit:
    return Permit(
        id=r.get("work_permit") or r.get("job_filing_number") or "",
        work=r.get("work_type"),
        description=r.get("job_description"),
        status=r.get("permit_status"),
        issued_on=to_date(r.get("issued_date")),
        expires_on=to_date(r.get("expired_date")),
        contractor=r.get("applicant_business_name"),
    )


def map_dob_violation(r: dict) -> BuildingViolation:
    return BuildingViolation(
        id=r.get("number") or r.get("isn_dob_bis_viol") or "",
        agency="DOB",
        type=r.get("violation_type"),
        description=r.get("description"),
        issued_on=to_date(r.get("issue_date")),
        is_open="ACTIVE" in (r.get("violation_category") or "").upper(),
    )


def map_ecb_violation(r: dict) -> BuildingViolation:
    return BuildingViolation(
        id=r.get("ecb_violation_number") or "",
        agency="ECB",
        type=r.get("violation_type"),
        description=r.get("violation_description"),
        issued_on=to_date(r.get("issue_date")),
        is_open=(r.get("ecb_violation_status") or "").upper() == "ACTIVE",
        balance_due=to_float(r.get("balance_due")),
    )
