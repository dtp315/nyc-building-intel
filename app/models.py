"""Data models: the 'ontology' of the app.

Raw city datasets each have their own column names and quirks. Every source
maps its rows into these shared objects, so the rest of the app never has to
know where a record came from.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class Lot(BaseModel):
    """Physical and ownership facts about a tax lot (from PLUTO)."""

    address: Optional[str] = None
    zipcode: Optional[str] = None
    owner: Optional[str] = None
    building_class: Optional[str] = None
    year_built: Optional[int] = None
    floors: Optional[float] = None
    residential_units: Optional[int] = None
    total_units: Optional[int] = None
    lot_area_sqft: Optional[int] = None
    building_area_sqft: Optional[int] = None
    zoning: Optional[str] = None


class Violation(BaseModel):
    """An HPD housing maintenance code violation."""

    id: str
    severity: Literal["A", "B", "C", "I", "unknown"] = "unknown"
    inspected_on: Optional[date] = None
    status: Optional[str] = None
    is_open: bool = False
    description: Optional[str] = None


class Complaint(BaseModel):
    """A 311 service request tied to the lot."""

    id: str
    type: Optional[str] = None
    descriptor: Optional[str] = None
    created_on: Optional[date] = None
    status: Optional[str] = None


class SourceStatus(BaseModel):
    name: str
    ok: bool
    records: int = 0
    error: Optional[str] = None


class Flag(BaseModel):
    level: Literal["info", "watch", "risk"]
    message: str


class BuildingProfile(BaseModel):
    bbl: str
    borough: str
    block: int
    lot_number: int
    lot: Optional[Lot] = None
    violations: List[Violation] = Field(default_factory=list)
    complaints: List[Complaint] = Field(default_factory=list)
    summary: Dict[str, int] = Field(default_factory=dict)
    flags: List[Flag] = Field(default_factory=list)
    sources: List[SourceStatus] = Field(default_factory=list)
