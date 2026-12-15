"""FastAPI app: JSON API + a single-page UI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.bbl import BBL, InvalidBBL
from app.export import units_to_csv
from app.models import (
    Building,
    BuildingProfile,
    BuildingRecords,
    CompsReport,
    HistoryReport,
    UnitsReport,
)
from app.profile import build_profile
from app.sources.acris import fetch_documents
from app.sources.base import DEFAULT_TIMEOUT, SourceError
from app.sources.buildings import resolve_building
from app.sources.dob import fetch_building_records
from app.sources.geosearch import address_to_bbl
from app.sources.sales import fetch_comps
from app.units import build_units

STATIC = Path(__file__).parent / "static"


def make_client() -> httpx.AsyncClient:
    if os.getenv("NYCBI_DEMO") == "1":
        from app.demo import demo_transport

        return httpx.AsyncClient(transport=demo_transport())
    return httpx.AsyncClient(timeout=DEFAULT_TIMEOUT)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = make_client()  # one shared connection pool
    yield
    await app.state.client.aclose()


app = FastAPI(
    title="NYC Building Intel",
    description="One profile per NYC building, stitched together from city open data.",
    version="0.2.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True, "demo": os.getenv("NYCBI_DEMO") == "1"}


def parse_bbl(raw: str) -> BBL:
    try:
        return BBL.parse(raw)
    except InvalidBBL as exc:
        raise HTTPException(status_code=422, detail=str(exc))


async def load_building(request: Request, raw_bbl: str) -> Building:
    return await resolve_building(request.app.state.client, parse_bbl(raw_bbl))


@app.exception_handler(SourceError)
async def source_failed(request: Request, exc: SourceError):
    return JSONResponse(status_code=502, content={"detail": f"City data problem: {exc}"})


@app.get("/api/buildings/{bbl}", response_model=BuildingProfile)
async def building_by_bbl(bbl: str, request: Request):
    return await build_profile(request.app.state.client, parse_bbl(bbl))


@app.get("/api/buildings/{bbl}/units", response_model=UnitsReport)
async def units(bbl: str, request: Request):
    """Owner of every unit, checked against the tax roll."""
    return await build_units(request.app.state.client, await load_building(request, bbl))


@app.get("/api/buildings/{bbl}/units.csv")
async def units_csv(bbl: str, request: Request):
    """The same owner list as a spreadsheet for mailings."""
    report = await build_units(request.app.state.client, await load_building(request, bbl))
    return Response(
        "\ufeff" + units_to_csv(report),  # the BOM makes Excel read accents correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="owners-{report.building.bbl}.csv"'},
    )


@app.get("/api/buildings/{bbl}/history", response_model=HistoryReport)
async def history(bbl: str, request: Request):
    """Recorded deeds, co-op transfers and mortgages, newest first."""
    building = await load_building(request, bbl)
    documents = await fetch_documents(request.app.state.client, building)
    return HistoryReport(building=building, documents=documents)


@app.get("/api/buildings/{bbl}/records", response_model=BuildingRecords)
async def records(bbl: str, request: Request):
    """DOB permits, DOB violations and ECB fines."""
    return await fetch_building_records(
        request.app.state.client, await load_building(request, bbl)
    )


@app.get("/api/buildings/{bbl}/comps", response_model=CompsReport)
async def comps(bbl: str, request: Request):
    """Sales of similar property in the neighborhood over the last 12 months."""
    return await fetch_comps(request.app.state.client, await load_building(request, bbl))


@app.get("/api/search", response_model=BuildingProfile)
async def search(request: Request, address: str = Query(..., min_length=3)):
    client = request.app.state.client
    try:
        bbl, _label = await address_to_bbl(client, address)
    except SourceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return await build_profile(client, bbl)
