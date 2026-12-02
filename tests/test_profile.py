import asyncio
from datetime import date

import httpx

from app.bbl import BBL
from app.demo import DEMO_BBL, demo_transport
from app.models import Complaint, Lot, Violation
from app.profile import build_profile, compute_flags, summarize

TODAY = date(2026, 12, 1)


def run(coro):
    return asyncio.run(coro)


def test_full_profile_from_demo_data():
    async def go():
        async with httpx.AsyncClient(transport=demo_transport()) as client:
            return await build_profile(client, BBL.parse(DEMO_BBL), today=TODAY)

    p = run(go())
    assert p.lot.address == "123 DEMO AVENUE"
    assert p.lot.year_built == 1955
    assert p.summary["violations_total"] == 5
    assert p.summary["violations_open"] == 4
    assert p.summary["violations_open_class_c"] == 1
    assert p.summary["complaints_last_12_months"] == 6
    assert all(s.ok for s in p.sources)
    levels = [f.level for f in p.flags]
    assert "risk" in levels  # Class C + 4 open violations on 4 units


def test_one_failing_source_does_not_break_profile():
    def handler(request):
        if "erm2-nwe9" in str(request.url):
            return httpx.Response(500)
        return demo_transport().handle_request(request)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await build_profile(client, BBL.parse(DEMO_BBL), today=TODAY)

    p = run(go())
    status = {s.name: s for s in p.sources}
    assert status["311_complaints"].ok is False
    assert status["pluto"].ok and status["hpd_violations"].ok
    assert p.complaints == []
    assert p.summary["violations_open"] == 4


def test_clean_building_gets_no_red_flags():
    flags = compute_flags(Lot(year_built=2010, residential_units=50), [], [], TODAY)
    assert [f.message for f in flags] == ["No red flags in the data checked"]


def test_summary_counts_only_recent_complaints():
    complaints = [
        Complaint(id="1", created_on=date(2026, 6, 1)),
        Complaint(id="2", created_on=date(2024, 6, 1)),
        Complaint(id="3", created_on=None),
    ]
    s = summarize([Violation(id="v", is_open=True, severity="B")], complaints, TODAY)
    assert s["complaints_last_12_months"] == 1
    assert s["violations_open"] == 1
    assert s["violations_open_class_c"] == 0
