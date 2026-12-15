from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.sources.base import quote, to_date
from app.sources.sales import map_sale

BBL = "/api/buildings/1099997501"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("NYCBI_DEMO", "1")
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_every_unit_is_listed_once(client):
    body = client.get(BBL + "/units").json()
    units = {u["unit"]: u for u in body["units"]}
    assert len(units) == len(body["units"]) == body["expected_units"] == 49
    assert units["8D"]["check"] == "conflict"
    assert units["9C"]["check"] == "deed_newer"
    assert units["13D"]["check"] == "tax_roll_only"
    assert units["RETAIL"]["use"] == "commercial"


def test_one_units_lot_opens_its_building(client):
    body = client.get("/api/buildings/1099991005/units").json()
    assert body["building"]["bbl"] == "1099997501"


def test_csv_download(client):
    r = client.get(BBL + "/units.csv")
    assert r.headers["content-type"].startswith("text/csv")
    assert len(r.text.strip().splitlines()) == 50


def test_history_is_newest_first(client):
    docs = client.get(BBL + "/history").json()["documents"]
    dates = [d["dated"] for d in docs]
    assert dates == sorted(dates, reverse=True)
    assert {"transfer", "mortgage"} <= {d["kind"] for d in docs}


def test_records(client):
    body = client.get(BBL + "/records").json()
    assert body["summary"] == {"permits": 2, "open_dob": 1, "open_ecb": 1, "ecb_balance_due": 2500}


def test_comps_put_this_building_first_and_add_size(client):
    body = client.get(BBL + "/comps").json()
    assert [s["same_building"] for s in body["sales"][:4]] == [True, True, True, False]
    assert all(s["price_per_sqft"] for s in body["sales"])


def test_city_outage_is_a_clear_error(client):
    import httpx

    from app.main import app

    app.state.client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    r = client.get(BBL + "/units")
    assert r.status_code == 502
    assert "City data problem" in r.json()["detail"]


def test_city_date_styles():
    assert to_date("2026-05-17T00:00:00.000") == date(2026, 5, 17)
    assert to_date("20260517") == date(2026, 5, 17)
    assert to_date("05/17/2026") == date(2026, 5, 17)
    assert to_date("nonsense") is None


def test_quotes_are_escaped():
    assert quote("HELL'S KITCHEN") == "'HELL''S KITCHEN'"


def test_transfers_with_no_price_are_not_sales():
    assert map_sale({"sale_price": "0", "borough": "1", "block": "1", "lot": "1"}, set()) is None
