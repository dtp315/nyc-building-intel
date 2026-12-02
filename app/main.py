"""FastAPI app: JSON API + a single-page UI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.bbl import BBL, InvalidBBL
from app.models import BuildingProfile
from app.profile import build_profile
from app.sources.base import DEFAULT_TIMEOUT, SourceError
from app.sources.geosearch import address_to_bbl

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
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True, "demo": os.getenv("NYCBI_DEMO") == "1"}


@app.get("/api/buildings/{bbl}", response_model=BuildingProfile)
async def building_by_bbl(bbl: str, request: Request):
    try:
        parsed = BBL.parse(bbl)
    except InvalidBBL as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return await build_profile(request.app.state.client, parsed)


@app.get("/api/search", response_model=BuildingProfile)
async def search(request: Request, address: str = Query(..., min_length=3)):
    client = request.app.state.client
    try:
        bbl, _label = await address_to_bbl(client, address)
    except SourceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return await build_profile(client, bbl)
