"""Data models: the 'ontology' of the app.

Raw city datasets each have their own column names and quirks. Every source
maps its rows into these shared objects, so the rest of the app never has to
know where a record came from.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Lot(BaseModel):
    """Physical and ownership facts about a tax lot (from PLUTO)."""

    address: str | None = None
    zipcode: str | None = None
    owner: str | None = None
    building_class: str | None = None
    year_built: int | None = None
    floors: float | None = None
    residential_units: int | None = None
    total_units: int | None = None
    lot_area_sqft: int | None = None
    building_area_sqft: int | None = None
    zoning: str | None = None


class Violation(BaseModel):
    """An HPD housing maintenance code violation."""

    id: str
    severity: Literal["A", "B", "C", "I", "unknown"] = "unknown"
    inspected_on: date | None = None
    status: str | None = None
    is_open: bool = False
    description: str | None = None


class Complaint(BaseModel):
    """A 311 service request tied to the lot."""

    id: str
    type: str | None = None
    descriptor: str | None = None
    created_on: date | None = None
    status: str | None = None


class SourceStatus(BaseModel):
    name: str
    ok: bool
    records: int = 0
    error: str | None = None


class Flag(BaseModel):
    level: Literal["info", "watch", "risk"]
    message: str


class BuildingProfile(BaseModel):
    bbl: str
    borough: str
    block: int
    lot_number: int
    lot: Lot | None = None
    violations: list[Violation] = Field(default_factory=list)
    complaints: list[Complaint] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
    flags: list[Flag] = Field(default_factory=list)
    sources: list[SourceStatus] = Field(default_factory=list)
