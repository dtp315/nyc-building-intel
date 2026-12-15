"""Owner rules, using invented people and the awkward cases real records have."""

import csv
import io
from datetime import date

import pytest

from app.export import safe, units_to_csv
from app.models import Building, Document, Party, TaxRecord
from app.sources.acris import clean_unit
from app.units import assemble, mails_elsewhere, natural, same_name, street_key

LOT = "1099991001"
CONDO = Building(bbl="1099997501", kind="condo", address="123 DEMO AVENUE", unit_lots={LOT: "4B"})


def doc(id, kind="transfer", type="DEED", day=date(2020, 1, 2), amount=900_000, buyer="DOE, JANE",
        seller="SPONSOR LLC", lots=(LOT,), units=("4B",), percent=100, recorded=None):
    return Document(
        id=id, kind=kind, type=type, label=type, dated=day, recorded=recorded or day,
        amount=amount, percent=percent, lots=list(lots), units=list(units), url="https://example.com/" + id,
        from_parties=[Party(name=seller)],
        to_parties=[Party(name=buyer, address="123 DEMO AVE", zipcode="10016")],
    )


def roll(owner, as_of=date(2026, 5, 17)):
    return {LOT: TaxRecord(bbl=LOT, owner=owner, building_class="R4", sqft=800, as_of=as_of)}


def only_unit(docs, tax=None, building=CONDO):
    units = assemble(building, docs, tax or {}).units
    assert len(units) == 1
    return units[0]


def test_latest_buyer_is_the_owner():
    u = only_unit([doc("1"), doc("2", day=date(2023, 1, 1), buyer="ROE, RICHARD", seller="DOE, JANE")],
                  roll("ROE, RICHARD"))
    assert u.owners == ["ROE, RICHARD"]
    assert u.check == "confirmed"


def test_developer_paperwork_is_not_an_owner_or_a_mortgage():
    blanket = doc("9", kind="mortgage", type="AGMT", day=date(2024, 1, 1), amount=55_000_000,
                  buyer="BIG BANK", lots=(LOT, "1099991002"))
    u = only_unit([doc("1"), blanket], roll("DOE, JANE"))
    assert u.owners == ["DOE, JANE"]
    assert u.mortgage_amount is None


def test_owners_own_mortgage_is_found():
    loan = doc("2", kind="mortgage", type="MTGE", amount=600_000, buyer="SAMPLE BANK", seller="DOE, JANE")
    u = only_unit([doc("1"), loan])
    assert (u.mortgage_amount, u.mortgage_lender) == (600_000, "SAMPLE BANK")


def test_previous_owners_mortgage_is_not_shown():
    loan = doc("2", kind="mortgage", type="MTGE", day=date(2015, 1, 1), seller="OLD, OWNER")
    assert only_unit([doc("1"), loan]).mortgage_amount is None


def test_zero_dollar_transfer_changes_owner_but_keeps_last_sale():
    u = only_unit([doc("1"), doc("2", day=date(2024, 1, 1), amount=0, buyer="DOE FAMILY TRUST")])
    assert u.owners == ["DOE FAMILY TRUST"] and u.owner_type == "trust_or_estate"
    assert u.price is None
    assert (u.last_sale_price, u.last_sale_on) == (900_000, date(2020, 1, 2))


def test_recent_sale_explains_a_tax_roll_mismatch():
    assert only_unit([doc("1", day=date(2026, 8, 1))], roll("OLD, OWNER")).check == "deed_newer"


def test_old_mismatch_is_flagged():
    u = only_unit([doc("1")], roll("SOMEONE, ELSE"))
    assert u.check == "conflict"
    assert any("SOMEONE" in n for n in u.notes)


def test_no_deed_falls_back_to_tax_roll():
    u = only_unit([], roll("SPONSOR LLC"))
    assert (u.owners, u.check) == (["SPONSOR LLC"], "tax_roll_only")


def test_partial_transfer_and_bulk_price_are_noted():
    u = only_unit([doc("1", percent=50, units=("4B", "4C"), lots=(LOT, "1099991002"))])
    assert any("50%" in n for n in u.notes)
    assert any("2 units" in n for n in u.notes)


def test_coop_owners_come_from_transfer_filings():
    coop = Building(bbl="1099990027", kind="coop", address="35 SAMPLE STREET")
    filings = [doc("1", type="RPTT", units=("8A",)), doc("2", type="RPTT&RET", units=("3C",)),
               doc("3", type="RPTT", units=())]
    tax = {coop.bbl: TaxRecord(bbl=coop.bbl, owner="TENANTS CORP", coop_apartments=5)}
    report = assemble(coop, filings, tax)
    assert [u.unit for u in report.units] == ["3C", "8A"]
    assert all(u.tax_roll_owner is None for u in report.units)  # the roll only names the co-op itself
    assert report.expected_units == 5
    assert len(report.warnings) == 2


def test_single_owner_building_is_one_row():
    house = Building(bbl="3012340056", kind="single_owner", address="9 SAMPLE COURT")
    assert only_unit([doc("1", units=())], building=house).unit == "Whole property"


@pytest.mark.parametrize("a,b,expected", [
    ("DOE, JANE ANN", "JANE DOE", True),
    ("THE 2008 JOHN Q. LONGNAME AND MARY Z. LONGNAME REVOCABLE TRUST", "THE 2008 JOHN Q. LONGNAME AND MARY", True),
    ("DOE, JANE", "DOE, RICHARD", False),
    ("UNIT 9C HOLDINGS LLC", "UNIT 9D HOLDINGS LLC", False),
    ("3 LLC", "3 LLC", True),
])
def test_same_name(a, b, expected):
    assert same_name(a, b) is expected


@pytest.mark.parametrize("raw,unit", [("APT. 8-A", "8A"), ("#8A", "8A"), ("UNIT 12 C", "12C"),
                                      ("PH", "PH"), ("APT 4", "4"), (None, "")])
def test_clean_unit(raw, unit):
    assert clean_unit(raw) == unit


def test_street_forms_match():
    assert street_key("15 EAST 30TH STREET") == street_key("15 E. 30 ST")
    assert mails_elsewhere(Party(name="X", address="15 E 30TH ST, APT 4B"), "15 EAST 30TH STREET") is False
    assert mails_elsewhere(Party(name="X", address="500 EXAMPLE PLAZA"), "15 EAST 30TH STREET") is True
    assert mails_elsewhere(None, "15 EAST 30TH STREET") is None


def test_units_sort_like_a_building():
    assert sorted(["PH1", "10A", "2B", "2A"], key=natural) == ["2A", "2B", "10A", "PH1"]


def test_csv_is_ready_to_mail():
    rows = list(csv.DictReader(io.StringIO(units_to_csv(assemble(CONDO, [doc("1")], roll("DOE, JANE"))))))
    assert rows[0]["Owner"] == "Jane Doe"
    assert rows[0]["Mail address"] == "123 DEMO AVE"
    assert rows[0]["Phone"] == ""


def test_csv_cannot_run_formulas():
    assert safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe("Jane") == "Jane"
