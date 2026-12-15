"""Deeds, co-op transfers and mortgages from ACRIS, the city's property records.

ACRIS is three tables joined on document_id: legals (which lot), master (what
and when) and parties (who). These tables are huge, so every query filters on
an indexed column and sorting happens here. Asking the server to sort times out.
"""

from __future__ import annotations

import re
from collections import defaultdict

import httpx

from app.bbl import BBL
from app.models import Building, Document, Party
from app.sources.base import batches, in_list, query_batches, to_date, to_float

LEGALS = "8h5j-fqxa"
MASTER = "bnx9-e6tj"
PARTIES = "636b-3b5g"
DOCUMENT_URL = "https://a836-acris.nyc.gov/DS/DocumentSearch/DocumentDetail?doc_id="

DEEDS = {
    "DEED": "Deed",
    "DEEDO": "Deed (other)",
    "DEEDP": "Deed",
    "DEED, RC": "Deed with restrictive covenant",
    "DEED, LE": "Life estate deed",
    "CORRD": "Correction deed",
    "CONDEED": "Confirmatory deed",
    "IDED": "In rem (tax foreclosure) deed",
    "REIT": "REIT deed",
}
# Co-op owners hold shares, so there's no deed. The sale shows up as a transfer
# tax filing that carries the apartment number, buyer, seller and price.
COOP_TRANSFERS = {
    "RPTT&RET": "Co-op transfer",
    "RPTT": "Co-op transfer",
    "RETT": "Co-op transfer",
    "ASTU": "Unit assignment",
}
MORTGAGES = {
    "MTGE": "Mortgage",
    "M&CON": "Mortgage and consolidation",
    "AGMT": "Mortgage agreement",
    "CORRM": "Correction mortgage",
    "ASST": "Mortgage assignment",
}
SATISFACTIONS = {"SAT": "Mortgage paid off"}

IDS_PER_QUERY = 150  # keeps the URL a safe length
LOTS_PER_QUERY = 300


def clean_unit(raw: str | None) -> str:
    """'APT. 8-A' and '#8A' are both unit 8A."""
    text = (raw or "").upper().strip()
    text = re.sub(r"^(APARTMENT|APT|UNIT|NO|#)[\s.:#]*(?=[\w-])", "", text)
    return re.sub(r"[\s.\-#]", "", text)


def classify(doc_type: str, coop: bool) -> tuple[str, str] | None:
    if doc_type in DEEDS:
        return "transfer", DEEDS[doc_type]
    if coop and doc_type in COOP_TRANSFERS:
        return "transfer", COOP_TRANSFERS[doc_type]
    if doc_type in MORTGAGES:
        return "mortgage", MORTGAGES[doc_type]
    if doc_type in SATISFACTIONS:
        return "satisfaction", SATISFACTIONS[doc_type]
    return None


async def fetch_documents(client: httpx.AsyncClient, building: Building) -> list[Document]:
    """Every transfer, mortgage and payoff on the building, newest first."""
    lots = list(building.unit_lots) or [building.bbl]
    by_block: dict[tuple[int, int], list[int]] = defaultdict(list)
    for raw in lots:
        bbl = BBL.parse(raw)
        by_block[(bbl.borough, bbl.block)].append(bbl.lot)

    legals = await query_batches(
        client,
        LEGALS,
        (
            f"borough={boro} AND block={block} AND lot in{in_list(chunk, text=False)}"
            for (boro, block), numbers in by_block.items()
            for chunk in batches(sorted(numbers), LOTS_PER_QUERY)
        ),
        select="document_id,borough,block,lot,unit",
    )
    doc_lots: dict[str, set[str]] = defaultdict(set)
    doc_units: dict[str, set[str]] = defaultdict(set)
    for row in legals:
        doc_id = row["document_id"]
        bbl = str(BBL(int(row["borough"]), int(row["block"]), int(row["lot"])))
        doc_lots[doc_id].add(bbl)
        unit = building.unit_lots.get(bbl) or clean_unit(row.get("unit"))
        if unit:
            doc_units[doc_id].add(unit)

    coop = building.kind == "coop"
    wanted = [*DEEDS, *MORTGAGES, *SATISFACTIONS, *(COOP_TRANSFERS if coop else [])]
    ids = sorted(doc_lots)
    master = await query_batches(
        client,
        MASTER,
        (
            f"document_id in{in_list(chunk)} AND doc_type in{in_list(wanted)}"
            for chunk in batches(ids, IDS_PER_QUERY)
        ),
        select="document_id,doc_type,document_date,document_amt,recorded_datetime,percent_trans",
    )
    rows = {r["document_id"]: r for r in master}  # dedupes if a record was re-issued
    parties = await fetch_parties(client, sorted(rows))

    docs = []
    for doc_id, row in rows.items():
        found = classify(row["doc_type"], coop)
        if not found:
            continue
        kind, label = found
        docs.append(
            Document(
                id=doc_id,
                kind=kind,
                type=row["doc_type"],
                label=label,
                dated=to_date(row.get("document_date")),
                recorded=to_date(row.get("recorded_datetime")),
                amount=to_float(row.get("document_amt")),
                percent=to_float(row.get("percent_trans")),
                lots=sorted(doc_lots[doc_id]),
                units=sorted(doc_units[doc_id]),
                from_parties=parties.get((doc_id, "1"), []),
                to_parties=parties.get((doc_id, "2"), []),
                url=DOCUMENT_URL + doc_id,
            )
        )
    return sorted(docs, key=sort_key, reverse=True)


def sort_key(doc: Document) -> tuple[str, str, str]:
    """By signing date, then recording date. Some old records have no signing date."""
    signed = doc.dated or doc.recorded
    return (str(signed or ""), str(doc.recorded or ""), doc.id)


async def fetch_parties(
    client: httpx.AsyncClient, ids: list[str]
) -> dict[tuple[str, str], list[Party]]:
    rows = await query_batches(
        client,
        PARTIES,
        (f"document_id in{in_list(chunk)}" for chunk in batches(ids, IDS_PER_QUERY)),
        select="document_id,party_type,name,address_1,address_2,city,state,zip",
    )
    found: dict[tuple[str, str], list[Party]] = defaultdict(list)
    for r in rows:
        name = " ".join((r.get("name") or "").split())
        group = found[(r["document_id"], str(r.get("party_type")))]
        if not name or any(p.name == name for p in group):
            continue
        group.append(
            Party(
                name=name,
                address=r.get("address_1"),
                address_2=r.get("address_2"),
                city=r.get("city"),
                state=r.get("state"),
                zipcode=r.get("zip"),
            )
        )
    return found
