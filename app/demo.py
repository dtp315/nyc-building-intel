"""Offline demo mode: a fake HTTP transport that serves sample data shaped like
the real NYC APIs. Run with NYCBI_DEMO=1 to try the app with no internet.
The same transport powers the test suite.

The building, people and companies here are all made up.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta

import httpx

DEMO_BBL = "1099997501"  # condo billing lot
BASE_BBL = "1099990001"
CONDO_KEY = "109999"

GEOSEARCH = {
    "features": [{
        "properties": {
            "label": "123 DEMO AVENUE, Manhattan, New York, NY, USA",
            "addendum": {"pad": {"bbl": DEMO_BBL, "bin": "1000000"}},
        }
    }]
}

PLUTO = [{
    "borough": "MN", "block": "9999", "lot": "7501",
    "address": "123 DEMO AVENUE", "zipcode": "10016",
    "ownername": "SAMPLE OWNER LLC", "bldgclass": "R4",
    "yearbuilt": "1955", "numfloors": "13", "unitsres": "48",
    "unitstotal": "49", "lotarea": "9875", "bldgarea": "120000",
    "zonedist1": "C5-2", "latitude": "40.7457", "longitude": "-73.9850",
}]

HPD = [
    {"violationid": "101", "class": "C", "inspectiondate": "2026-10-01T00:00:00.000",
     "violationstatus": "Open", "currentstatus": "NOV SENT OUT",
     "novdescription": "Sample: repair broken smoke detector in apartment 4B"},
    {"violationid": "102", "class": "B", "inspectiondate": "2026-08-12T00:00:00.000",
     "violationstatus": "Open", "novdescription": "Sample: repair leaky faucet"},
    {"violationid": "103", "class": "B", "inspectiondate": "2026-03-02T00:00:00.000",
     "violationstatus": "Open", "novdescription": "Sample: paint peeling in hallway"},
    {"violationid": "104", "class": "A", "inspectiondate": "2026-01-15T00:00:00.000",
     "violationstatus": "Open", "novdescription": "Sample: post registration notice"},
    {"violationid": "105", "class": "A", "inspectiondate": "2024-05-20T00:00:00.000",
     "violationstatus": "Close", "novdescription": "Sample: closed older violation"},
]

THREE11 = [
    {"unique_key": str(500 + i), "complaint_type": t, "descriptor": d,
     "created_date": dt, "status": "Closed"}
    for i, (t, d, dt) in enumerate([
        ("HEAT/HOT WATER", "ENTIRE BUILDING", "2026-11-20T08:00:00.000"),
        ("HEAT/HOT WATER", "APARTMENT ONLY", "2026-11-02T08:00:00.000"),
        ("Noise - Residential", "Loud Music/Party", "2026-07-04T23:00:00.000"),
        ("HEAT/HOT WATER", "ENTIRE BUILDING", "2026-02-10T08:00:00.000"),
        ("HEAT/HOT WATER", "ENTIRE BUILDING", "2026-01-22T08:00:00.000"),
        ("HEAT/HOT WATER", "APARTMENT ONLY", "2026-01-05T08:00:00.000"),
        ("UNSANITARY CONDITION", "PESTS", "2025-09-01T10:00:00.000"),
    ])
]


CONDOS = [{"condo_base_bbl": BASE_BBL, "condo_key": CONDO_KEY,
           "condo_name": "DEMO HOUSE CONDOMINIUM", "condo_billing_bbl": DEMO_BBL}]
FOOTPRINTS = [{"bin": "1999999", "mappluto_bbl": DEMO_BBL, "base_bbl": BASE_BBL}]

_FIRST = ["ADA", "BRUNO", "CORA", "DESMOND", "ELIF", "FELIX", "GRETA", "HUGO", "IMANI", "JONAS"]
_LAST = ["SAMPLETON", "MOCKRIDGE", "PLACEHOLT", "TESTERMAN", "FAUXLEY", "EXEMPLAR", "DUMMOND"]
_LENDERS = ["SAMPLE SAVINGS BANK", "EXAMPLE FEDERAL CREDIT UNION", "DEMO HOME LENDING"]


def _build_records() -> dict:
    """49 units with the messy cases real buildings have."""
    units, legals, master, parties, tax, sales = [], [], [], [], [], []
    names = ["RETAIL"] + [f"{f}{c}" for f in range(2, 14) for c in "ABCD"]
    sponsor = "DEMO AVENUE SPONSOR LLC"

    def record(doc_id, kind, day, amount, lots, sellers, buyers, percent="100"):
        for lot, unit in lots:
            legals.append({"document_id": doc_id, "borough": "1", "block": "9999",
                           "lot": str(lot), "unit": unit})
        master.append({"document_id": doc_id, "doc_type": kind, "document_amt": str(amount),
                       "document_date": f"{day}T00:00:00.000", "percent_trans": percent,
                       "recorded_datetime": f"{day + timedelta(days=12)}T00:00:00.000"})
        for side, group in (("1", sellers), ("2", buyers)):
            for name, line1, line2 in group:
                parties.append({"document_id": doc_id, "party_type": side, "name": name,
                                "address_1": line1, "address_2": line2, "city": "NEW YORK",
                                "state": "NY", "zip": "10016"})

    all_lots = [(1001 + i, n) for i, n in enumerate(names)]
    for i, (lot, name) in enumerate(all_lots):
        bbl = f"1{9999:05d}{lot}"
        units.append({"unit_bbl": bbl, "unit_designation": name, "condo_key": CONDO_KEY})
        owner = f"{_LAST[i % 7]}, {_FIRST[i % 10]}"
        line1, line2 = "123 DEMO AVENUE", f"UNIT {name}"
        if i % 9 == 4:
            owner, line1, line2 = f"UNIT {name} HOLDINGS LLC", "500 EXAMPLE PLAZA", "SUITE 9"
        sqft = 620 + (i % 4) * 190 + i * 4
        bought = date(2016, 3, 1) + timedelta(days=i * 61)
        price = sqft * (1450 + i * 9)
        on_roll = owner
        if name == "13D":  # sponsor never sold it, so there's no deed
            on_roll = sponsor
        else:
            record(f"D{lot}", "DEED", bought, price, [(lot, name)],
                   [(sponsor, "1 BUILDER WAY", None)], [(owner, line1, line2)])
        if i % 3 == 1 and name != "13D":
            record(f"M{lot}", "MTGE", bought, int(price * 0.7), [(lot, name)],
                   [(owner, line1, line2)], [(_LENDERS[i % len(_LENDERS)], "9 LOAN ST", None)])
        if name in {"5B", "9C", "12A"}:  # resold after the tax roll was printed
            buyer = f"NEWCOMBE, {_FIRST[(i + 3) % 10]}"
            record(f"R{lot}", "DEED", date(2026, 8, 3) + timedelta(days=i), int(price * 1.15),
                   [(lot, name)], [(owner, line1, line2)], [(buyer, "123 DEMO AVENUE", line2)])
            sales.append(_sale(lot, "123 DEMO AVENUE", name, int(price * 1.15), "2026-08-20"))
        if name == "7A":  # moved into a family trust for no money
            owner = f"THE {_LAST[i % 7]} FAMILY TRUST"
            record(f"T{lot}", "DEED", date(2024, 5, 6), 0, [(lot, name)],
                   [(on_roll, line1, line2)], [(owner, line1, line2)])
            on_roll = owner
        if name == "8D":
            on_roll = "ODDFELLOW, MARTIN"  # roll and deed disagree
        for year, period, who in (("2026", "3", sponsor), ("2027", "3", on_roll)):
            tax.append({"parid": bbl, "boro": "1", "block": "9999", "condo_number": CONDO_KEY,
                        "year": year, "period": period, "owner": who, "aptno": name,
                        "bldg_class": "R5" if name == "RETAIL" else "R4",
                        "gross_sqft": str(sqft), "curmkttot": str(price // 4),
                        "extracrdt": f"{int(year) - 1}-05-17T00:00:00.000"})
    # The developer's construction loan touches every unit. It must not show up
    # as anyone's mortgage.
    record("B1", "AGMT", date(2015, 6, 1), 55_000_000, all_lots,
           [(sponsor, "1 BUILDER WAY", None)], [("DEMO CONSTRUCTION BANK", "9 LOAN ST", None)])
    for i in range(14):
        lot = 1101 + i
        sales.append(_sale(lot, f"{200 + i * 3} SAMPLE STREET", f"{i + 2}B",
                           1_050_000 + i * 85_000, f"2026-{i % 11 + 1:02d}-14"))
        tax.append({"parid": f"109999{lot}", "year": "2027", "period": "3",
                    "gross_sqft": str(700 + i * 45), "extracrdt": "2026-05-17T00:00:00.000"})
    return {"units": units, "legals": legals, "master": master, "parties": parties,
            "tax": tax, "sales": sales}


def _sale(lot, address, unit, price, day) -> dict:
    return {"borough": "1", "block": "9999", "lot": str(lot), "neighborhood": "MURRAY HILL",
            "building_class_category": "13 CONDOS - ELEVATOR APARTMENTS",
            "address": f"{address}, {unit}", "apartment_number": unit, "year_built": "1955",
            "sale_price": str(price), "sale_date": f"{day}T00:00:00.000"}


_R = _build_records()

BIS_PERMITS = [{"bin__": "1999999", "job__": "100200300", "permit_sequence__": "01",
                "job_type": "A2", "permit_status": "ISSUED", "issuance_date": "04/16/2019",
                "expiration_date": "04/16/2020",
                "permittee_s_business_name": "SAMPLE PLUMBING CORP"}]
NOW_PERMITS = [{"bin": "1999999", "work_permit": "M00000001-I1-GC", "work_type": "General Construction",
                "job_description": "Sample: combine two apartments on the 9th floor. No change in use.",
                "permit_status": "Permit Issued", "issued_date": "2026-07-01T00:00:00.000",
                "expired_date": "2027-07-01T00:00:00.000",
                "applicant_business_name": "EXAMPLE BUILDERS INC"}]
DOB_VIOLATIONS = [
    {"bin": "1999999", "number": "V010126E0001", "issue_date": "20260105",
     "violation_category": "V-DOB VIOLATION - ACTIVE", "violation_type": "E-ELEVATOR",
     "description": "Sample: elevator inspection report not filed"},
    {"bin": "1999999", "number": "V030319B0002", "issue_date": "20190303",
     "violation_category": "V*-DOB VIOLATION - DISMISSED", "violation_type": "LBLVIO-LOW PRESSURE BOILER"},
]
ECB_VIOLATIONS = [
    {"bin": "1999999", "ecb_violation_number": "39000001X", "ecb_violation_status": "ACTIVE",
     "issue_date": "20260210", "violation_type": "Construction", "balance_due": "2500",
     "violation_description": "Sample: failure to maintain exterior wall"},
    {"bin": "1999999", "ecb_violation_number": "39000002X", "ecb_violation_status": "RESOLVE",
     "issue_date": "20180210", "violation_type": "Boilers", "balance_due": "0"},
]

DATASETS = {
    "64uk-42ks": PLUTO, "wvxf-dwi5": HPD, "erm2-nwe9": THREE11, "p8u6-a6it": CONDOS,
    "eguu-7ie3": _R["units"], "5zhs-2jue": FOOTPRINTS, "8h5j-fqxa": _R["legals"],
    "bnx9-e6tj": _R["master"], "636b-3b5g": _R["parties"], "8y4t-faws": _R["tax"],
    "usep-8jbt": _R["sales"], "w2pb-icbu": [], "ipu4-2q9a": BIS_PERMITS,
    "rbx6-tga4": NOW_PERMITS, "3h2n-5cm9": DOB_VIOLATIONS, "6bgk-3dad": ECB_VIOLATIONS,
}


def _matches(row: dict, where: str) -> bool:
    """Just enough SoQL to make the demo honor ID filters."""
    def test(clause: str) -> bool:
        listed = re.search(r"(\w+) in\((.*)\)", clause)
        if listed:
            return str(row.get(listed[1])) in re.findall(r"[^',]+", listed[2].replace("','", ","))
        like = re.search(r"(\w+) like '(.*?)%'", clause)
        if like:
            return str(row.get(like[1], "")).startswith(like[2])
        equal = re.search(r"(\w+)='?([^']*)'?", clause)
        return not equal or equal[1] not in row or str(row[equal[1]]) == equal[2]

    # doc types like 'DEED, RC' have commas, which the simple list parser splits harmlessly
    return all(any(test(c) for c in group.split(" OR ")) for group in where.split(" AND "))


def _handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "geosearch" in url:
        return httpx.Response(200, json=GEOSEARCH)
    for dataset, rows in DATASETS.items():
        if dataset in url:
            where = request.url.params.get("$where", "")
            limit = int(request.url.params.get("$limit", 1000))
            found = [r for r in rows if _matches(r, where)]
            return httpx.Response(200, content=json.dumps(found[:limit]))
    return httpx.Response(404, json={"error": "unknown demo endpoint"})


def demo_transport() -> httpx.MockTransport:
    return httpx.MockTransport(_handler)
