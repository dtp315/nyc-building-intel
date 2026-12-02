import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("NYCBI_DEMO", "1")
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/api/health").json() == {"ok": True, "demo": True}


def test_search_by_address(client):
    r = client.get("/api/search", params={"address": "123 demo ave"})
    assert r.status_code == 200
    body = r.json()
    assert body["bbl"] == "1099990001"
    assert body["borough"] == "Manhattan"
    assert body["lot"]["owner"] == "SAMPLE OWNER LLC"


def test_lookup_by_bbl(client):
    assert client.get("/api/buildings/1099990001").status_code == 200


def test_bad_bbl_is_422(client):
    assert client.get("/api/buildings/12345").status_code == 422


def test_ui_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "NYC Building Intel" in r.text
