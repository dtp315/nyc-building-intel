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
    latitude: Optional[float] = None
    longitude: Optional[float] = None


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


# --- Property records -------------------------------------------------------

BuildingKind = Literal["condo", "coop", "single_owner"]


class Building(BaseModel):
    """How the city files one building. A condo has a billing lot, a base lot and
    a separate tax lot for every unit, and each dataset uses a different one."""

    bbl: str
    kind: BuildingKind
    name: Optional[str] = None
    address: Optional[str] = None
    building_class: Optional[str] = None
    condo_key: Optional[str] = None
    base_bbls: List[str] = Field(default_factory=list)
    unit_lots: Dict[str, Optional[str]] = Field(default_factory=dict)  # unit BBL -> unit name


class Party(BaseModel):
    """Someone named on a recorded document."""

    name: str
    address: Optional[str] = None
    address_2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zipcode: Optional[str] = None


class Document(BaseModel):
    """A deed, co-op transfer or mortgage recorded in ACRIS."""

    id: str
    kind: Literal["transfer", "mortgage", "satisfaction", "other"]
    type: str
    label: str
    dated: Optional[date] = None
    recorded: Optional[date] = None
    amount: Optional[float] = None
    percent: Optional[float] = None
    lots: List[str] = Field(default_factory=list)  # BBLs the document covers here
    units: List[str] = Field(default_factory=list)
    from_parties: List[Party] = Field(default_factory=list)  # seller or borrower
    to_parties: List[Party] = Field(default_factory=list)  # buyer or lender
    url: str


class TaxRecord(BaseModel):
    """One lot on the Department of Finance assessment roll."""

    bbl: str
    owner: Optional[str] = None
    unit: Optional[str] = None
    building_class: Optional[str] = None
    sqft: Optional[int] = None
    market_value: Optional[int] = None
    tax_class: Optional[str] = None
    coop_apartments: Optional[int] = None
    roll_year: Optional[int] = None
    as_of: Optional[date] = None


OwnerCheck = Literal["confirmed", "deed_newer", "conflict", "deed_only", "tax_roll_only", "unknown"]


class UnitOwner(BaseModel):
    """Who owns one unit, and how sure the records let us be."""

    unit: str
    bbl: str
    owners: List[str] = Field(default_factory=list)
    owner_type: Literal["person", "company", "trust_or_estate", "unknown"] = "unknown"
    acquired_on: Optional[date] = None
    price: Optional[int] = None
    last_sale_on: Optional[date] = None
    last_sale_price: Optional[int] = None
    mailing: Optional[Party] = None
    mails_elsewhere: Optional[bool] = None
    mortgage_amount: Optional[int] = None
    mortgage_lender: Optional[str] = None
    mortgage_on: Optional[date] = None
    sqft: Optional[int] = None
    use: Literal["residential", "commercial", "storage_or_parking", "unknown"] = "unknown"
    tax_roll_owner: Optional[str] = None
    check: OwnerCheck = "unknown"
    notes: List[str] = Field(default_factory=list)
    document_url: Optional[str] = None


class UnitsReport(BaseModel):
    building: Building
    units: List[UnitOwner] = Field(default_factory=list)
    expected_units: Optional[int] = None
    warnings: List[str] = Field(default_factory=list)


class HistoryReport(BaseModel):
    building: Building
    documents: List[Document] = Field(default_factory=list)


class Permit(BaseModel):
    id: str
    work: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    issued_on: Optional[date] = None
    expires_on: Optional[date] = None
    contractor: Optional[str] = None


class BuildingViolation(BaseModel):
    """A DOB violation, or an ECB summons that carries a fine."""

    id: str
    agency: Literal["DOB", "ECB"]
    type: Optional[str] = None
    description: Optional[str] = None
    issued_on: Optional[date] = None
    is_open: bool = False
    balance_due: Optional[float] = None


class BuildingRecords(BaseModel):
    permits: List[Permit] = Field(default_factory=list)
    violations: List[BuildingViolation] = Field(default_factory=list)
    summary: Dict[str, float] = Field(default_factory=dict)
    sources: List[SourceStatus] = Field(default_factory=list)


class Sale(BaseModel):
    address: str
    unit: Optional[str] = None
    bbl: str
    sold_on: Optional[date] = None
    price: int
    sqft: Optional[int] = None
    price_per_sqft: Optional[int] = None
    year_built: Optional[int] = None
    same_building: bool = False


class CompsReport(BaseModel):
    neighborhood: Optional[str] = None
    property_type: Optional[str] = None
    sales: List[Sale] = Field(default_factory=list)
    median_price: Optional[int] = None
    median_price_per_sqft: Optional[int] = None
    building_median_price_per_sqft: Optional[int] = None
    since: Optional[date] = None
    until: Optional[date] = None
