"""Who owns each unit.

Rule: the buyer on the latest transfer is the owner. The tax roll then acts as a
second opinion, and any disagreement is shown to the user instead of hidden.
"""

from __future__ import annotations

import asyncio
import re
from collections import defaultdict
from datetime import timedelta

import httpx

from app.models import Building, Document, Party, TaxRecord, UnitOwner, UnitsReport
from app.sources.acris import fetch_documents, sort_key
from app.sources.taxroll import fetch_tax_records

NOMINAL = 10_000  # below this it's a gift, trust or estate transfer, not a sale

COMPANY = {"LLC", "INC", "CORP", "CORPORATION", "LP", "LLP", "LTD", "CO", "COMPANY",
           "BANK", "ASSOCIATES", "PARTNERS", "HOLDINGS", "REALTY", "PROPERTIES"}
TRUST = {"TRUST", "TRUSTEE", "TRUSTEES", "ESTATE", "EXECUTOR", "EXECUTRIX"}
NOISE = {"THE", "AND", "OF", "AS", "FOR", "A", "JR", "SR", "II", "III", "TRUST", "TRUSTEE",
         "TRUSTEES", "REVOCABLE", "LIVING", "FAMILY", "LLC", "INC", "CORP", "LP", "LTD", "CO"}
STREET_WORDS = {"EAST": "E", "WEST": "W", "NORTH": "N", "SOUTH": "S", "STREET": "ST",
                "AVENUE": "AVE", "AV": "AVE", "ROAD": "RD", "PLACE": "PL", "BOULEVARD": "BLVD",
                "DRIVE": "DR", "PARKWAY": "PKWY", "LANE": "LN", "COURT": "CT",
                "FIRST": "1", "SECOND": "2", "THIRD": "3", "FOURTH": "4", "FIFTH": "5",
                "SIXTH": "6", "SEVENTH": "7", "EIGHTH": "8", "NINTH": "9", "TENTH": "10"}


async def build_units(client: httpx.AsyncClient, building: Building) -> UnitsReport:
    docs, tax = await asyncio.gather(
        fetch_documents(client, building), _tax_or_error(client, building)
    )
    warnings: list[str] = []
    if isinstance(tax, Exception):
        warnings.append("The tax roll didn't answer, so owner names have no second check.")
        tax = {}
    return assemble(building, docs, tax, warnings)


async def _tax_or_error(client: httpx.AsyncClient, building: Building):
    try:
        return await fetch_tax_records(client, building)
    except Exception as exc:  # the deeds alone are still worth showing
        return exc


def assemble(
    building: Building,
    docs: list[Document],
    tax: dict[str, TaxRecord],
    warnings: list[str] | None = None,
) -> UnitsReport:
    warnings = list(warnings or [])
    grouped: dict[tuple[str, str], list[Document]] = defaultdict(list)  # (bbl, unit) -> docs
    expected = None

    if building.kind == "condo":
        for bbl, name in building.unit_lots.items():
            grouped[(bbl, name or (tax[bbl].unit if bbl in tax else None) or f"Lot {int(bbl[6:])}")]
        names = {bbl: unit for bbl, unit in grouped}
        for doc in docs:
            for bbl in doc.lots:
                if bbl in names:
                    grouped[(bbl, names[bbl])].append(doc)
        expected = len(building.unit_lots)
    elif building.kind == "coop":
        unnamed = 0
        for doc in docs:
            if doc.kind != "transfer" or doc.type.startswith("DEED"):
                continue
            unnamed += not doc.units
            for unit in doc.units:
                grouped[(building.bbl, unit)].append(doc)
        record = tax.get(building.bbl)
        expected = record.coop_apartments if record else None
        if unnamed:
            warnings.append(
                f"{unnamed} co-op transfer(s) were filed without an apartment number, "
                "so some owners below may have since sold."
            )
        if expected and len(grouped) < expected:
            warnings.append(
                f"Found {len(grouped)} of about {expected} apartments. The rest have no "
                "transfer on record, often because the owner bought before 2003 or so."
            )
    else:
        grouped[(building.bbl, "Whole property")] = list(docs)
        expected = 1

    coop = building.kind == "coop"
    units = [
        make_unit(building, bbl, unit, unit_docs, None if coop else tax.get(bbl))
        for (bbl, unit), unit_docs in grouped.items()
    ]
    units.sort(key=lambda u: natural(u.unit))
    return UnitsReport(building=building, units=units, expected_units=expected, warnings=warnings)


def make_unit(
    building: Building,
    bbl: str,
    unit: str,
    docs: list[Document],
    tax: TaxRecord | None,
) -> UnitOwner:
    transfers = sorted(
        (d for d in docs if d.kind == "transfer" and d.to_parties), key=sort_key, reverse=True
    )
    row = UnitOwner(
        unit=unit,
        bbl=bbl,
        sqft=tax.sqft if tax else None,
        use=unit_use(tax.building_class if tax else None, building.kind),
        tax_roll_owner=tax.owner if tax else None,
    )
    if not transfers:
        row.notes.append("No transfer on record")
        if tax and tax.owner:
            row.owners = [tax.owner]
            row.owner_type = owner_type(row.owners)
            row.check = "tax_roll_only"
        return row

    latest = transfers[0]
    row.owners = [p.name for p in latest.to_parties]
    row.owner_type = owner_type(row.owners)
    row.acquired_on = latest.dated or latest.recorded
    row.document_url = latest.url
    row.mailing = next((p for p in latest.to_parties if p.address), None)
    row.mails_elsewhere = mails_elsewhere(row.mailing, building.address)

    sale = next((d for d in transfers if (d.amount or 0) >= NOMINAL), None)
    if sale:
        row.last_sale_on = sale.dated or sale.recorded
        row.last_sale_price = int(sale.amount)
        if sale is latest:
            row.price = int(sale.amount)
        if max(len(sale.units), len(sale.lots)) > 1:
            row.notes.append(f"Price covers {max(len(sale.units), len(sale.lots))} units")
    if sale is not latest:
        row.notes.append("Latest transfer shows no real price (gift, trust, estate or correction)")
    if latest.percent and 0 < latest.percent < 100:
        row.notes.append(f"Only {latest.percent:g}% changed hands, other owners may remain")
    if latest.type == "DEED, LE":
        row.notes.append("Life estate: the seller may still live there")

    row.check = check_owner(row.owners, latest, tax)
    if row.check == "conflict":
        row.notes.append(f"Tax roll says {tax.owner}")
    add_mortgage(row, docs)
    return row


def check_owner(owners: list[str], latest: Document, tax: TaxRecord | None) -> str:
    if not tax or not tax.owner:
        return "deed_only"
    if any(same_name(o, tax.owner) for o in owners):
        return "confirmed"
    recorded = latest.recorded or latest.dated
    # Finance needs time to post a new deed, so a recent sale explains a mismatch.
    if recorded and tax.as_of and recorded > tax.as_of - timedelta(days=120):
        return "deed_newer"
    return "conflict"


def add_mortgage(row: UnitOwner, docs: list[Document]) -> None:
    """Latest mortgage this owner took. It's the original amount, not the balance."""
    if not row.acquired_on:
        return
    start = row.acquired_on - timedelta(days=30)
    for doc in sorted(docs, key=sort_key, reverse=True):
        signed = doc.dated or doc.recorded
        if not signed or signed < start:
            continue
        # A document on many units is the developer's loan, not this owner's.
        if doc.type not in {"MTGE", "M&CON", "AGMT"} or len(doc.lots) > 1 or not doc.amount:
            continue
        if not any(same_name(p.name, o) for p in doc.from_parties for o in row.owners):
            continue
        row.mortgage_amount = int(doc.amount)
        row.mortgage_on = signed
        row.mortgage_lender = doc.to_parties[0].name if doc.to_parties else None
        return


def name_words(name: str) -> set[str]:
    words = re.findall(r"[A-Z0-9]+", name.upper().replace("'", ""))
    return {w for w in words if len(w) > 1 and w not in NOISE}


def same_name(a: str, b: str) -> bool:
    """Loose match: word order, middle names and cut-off names all vary."""
    left, right = name_words(a), name_words(b)
    if not left or not right:
        return a.strip().upper() == b.strip().upper()
    # "9C HOLDINGS LLC" and "9D HOLDINGS LLC" are different companies
    numbered = [{w for w in side if any(c.isdigit() for c in w)} for side in (left, right)]
    if all(numbered) and not numbered[0] & numbered[1]:
        return False
    return len(left & right) >= min(2, len(left), len(right))


def owner_type(owners: list[str]) -> str:
    words = {w for o in owners for w in re.findall(r"[A-Z]+", o.upper().replace(".", ""))}
    if words & TRUST:
        return "trust_or_estate"
    if words & COMPANY:
        return "company"
    return "person" if words else "unknown"


def unit_use(building_class: str | None, kind: str) -> str:
    if kind == "coop":
        return "residential"
    code = (building_class or "").upper()
    if code in {"RG", "RP", "RS", "RT"}:
        return "storage_or_parking"
    if code in {"R1", "R2", "R3", "R4", "R6", "RR"} or code[:1] in {"A", "B", "C", "D"}:
        return "residential"
    if code in {"R5", "R7", "R8", "RA", "RB", "RC", "RI", "RK", "RW", "RH"}:
        return "commercial"
    return "unknown" if not code or code[0] == "R" else "commercial"


def street_key(address: str | None) -> str | None:
    """'15 EAST 30TH STREET, UNIT 25C' -> '15 E 30 ST'."""
    text = re.sub(r"[.,#]", " ", (address or "").upper())
    words = [STREET_WORDS.get(w, w) for w in re.sub(r"(\d)(ST|ND|RD|TH)\b", r"\1", text).split()]
    return " ".join(words) or None


def mails_elsewhere(mailing: Party | None, building_address: str | None) -> bool | None:
    here, there = street_key(building_address), street_key(mailing.address if mailing else None)
    if not here or not there:
        return None
    return not (there + " ").startswith(here + " ")


def natural(unit: str) -> list:
    """Sort 2A before 10A, and penthouses after the numbered floors."""
    parts = re.findall(r"\d+|[A-Z]+", unit.upper())
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts]
