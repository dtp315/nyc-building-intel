# NYC Building Intel

![tests](https://github.com/dtp315/nyc-building-intel/actions/workflows/ci.yml/badge.svg)

Type in any NYC address and get one profile for the building: who owns it, what it is, open HPD housing violations, 311 complaint history, and plain-English red flags.

![screenshot](docs/screenshot.png)
<sub>Screenshot uses built-in sample data (demo mode).</sub>

## Why I built this

I work as a licensed real estate agent in NYC. Before showing a building, the useful facts are spread across separate city systems: PLUTO for ownership and building specs, HPD for violations, 311 for complaints. Each one has its own website, column names and lookup method. Checking one building by hand takes 15+ minutes.

This app joins all of them on one key, the **BBL** (borough-block-lot tax lot ID), and turns the raw records into something a broker, buyer or renter can act on in seconds.

## How it works

```
address ──► GeoSearch ──► BBL ──┬──► PLUTO (lot + owner)      ──┐
                                ├──► HPD violations             ├──► BuildingProfile ──► flags ──► UI / JSON API
                                └──► 311 service requests      ──┘
```

- **One shared data model** (`app/models.py`). Every source maps its raw rows into the same objects (`Lot`, `Violation`, `Complaint`), so the rest of the app never deals with a dataset's column names.
- **Sources run in parallel** (`asyncio.gather`), so a lookup takes about as long as the slowest dataset, not the sum of all of them.
- **Partial failure is expected.** If one city API times out or changes, the profile still returns with everything else, and the failed source is listed under `sources`.
- **Adding a dataset** = one fetch/map function in `app/sources/datasets.py` and one line in `app/profile.py`.
- **Flags** (`compute_flags`) are simple, explainable rules: open Class C violations, open violations per unit, repeat 311 complaint types, pre-1960 construction.

## Run it

Requires Python 3.9+.

```bash
git clone https://github.com/dtp315/nyc-building-intel.git
cd nyc-building-intel
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --reload          # live NYC data
NYCBI_DEMO=1 uvicorn app.main:app      # offline sample data
```

Open http://localhost:8000. Interactive API docs are at http://localhost:8000/docs.

Optional: set `NYC_OPEN_DATA_APP_TOKEN` (free from data.cityofnewyork.us) for higher rate limits.

## API

| Endpoint | Returns |
|---|---|
| `GET /api/search?address=350 5th Ave` | Building profile for an address |
| `GET /api/buildings/{bbl}` | Building profile for a 10-digit BBL |
| `GET /api/health` | Status |

## Tests

```bash
pytest -q
```

Tests run fully offline using a mock HTTP transport that serves API-shaped sample data. They cover BBL parsing, the profile aggregation, a source failing mid-request, and the API endpoints. GitHub Actions runs them on every push.

## Data sources

All public, from [NYC Open Data](https://opendata.cityofnewyork.us/) and NYC Planning Labs:

- [GeoSearch](https://geosearch.planninglabs.nyc/) for address to BBL
- PLUTO (`64uk-42ks`) for lot, owner and building facts
- HPD Housing Maintenance Code Violations (`wvxf-dwi5`)
- 311 Service Requests (`erm2-nwe9`)

## Roadmap

- [ ] DOB permits and DOB/ECB violations
- [ ] ACRIS sale history (last sale price and date)
- [ ] Compare two buildings side by side
- [ ] Cache responses so repeat lookups are instant
- [ ] Rent-stabilized unit counts
