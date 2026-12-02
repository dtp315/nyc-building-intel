"""Offline demo mode: a fake HTTP transport that serves sample data shaped like
the real NYC APIs. Run with NYCBI_DEMO=1 to try the app with no internet.
The same transport powers the test suite.
"""

from __future__ import annotations

import json

import httpx

DEMO_BBL = "1099990001"

GEOSEARCH = {
    "features": [{
        "properties": {
            "label": "123 DEMO AVENUE, Manhattan, New York, NY, USA",
            "addendum": {"pad": {"bbl": DEMO_BBL, "bin": "1000000"}},
        }
    }]
}

PLUTO = [{
    "borough": "MN", "block": "9999", "lot": "1",
    "address": "123 DEMO AVENUE", "zipcode": "10016",
    "ownername": "SAMPLE OWNER LLC", "bldgclass": "D6",
    "yearbuilt": "1955", "numfloors": "21", "unitsres": "4",
    "unitstotal": "5", "lotarea": "9875", "bldgarea": "120000",
    "zonedist1": "C5-2",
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


def _handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "geosearch" in url:
        return httpx.Response(200, json=GEOSEARCH)
    for dataset, rows in (("64uk-42ks", PLUTO), ("wvxf-dwi5", HPD), ("erm2-nwe9", THREE11)):
        if dataset in url:
            return httpx.Response(200, content=json.dumps(rows))
    return httpx.Response(404, json={"error": "unknown demo endpoint"})


def demo_transport() -> httpx.MockTransport:
    return httpx.MockTransport(_handler)
