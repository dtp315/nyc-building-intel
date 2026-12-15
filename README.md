# NYC Building Intel

![tests](https://github.com/dtp315/nyc-building-intel/actions/workflows/ci.yml/badge.svg)

Type in any NYC address and see who owns every unit, what they paid, nearby comps, permits, fines and housing complaints. All of it comes from free public records.

![screenshot](docs/screenshot.png)
<sub>Screenshot uses built-in sample data (demo mode). The people and building are made up.</sub>

## Why I built this

I work as a licensed real estate agent in NYC. The facts about a building are spread across separate city systems: ACRIS for deeds, Finance for the tax roll and sales, DOB for permits, HPD for violations, 311 for complaints. Each one has its own website, column names and lookup method. This app joins them so one search answers the questions a broker, buyer or owner actually asks.

## What it does

- **Unit owners.** Owner, purchase date, price, mailing address and mortgage for each unit in a condo or co-op. Search or filter the list, click a unit on the building diagram, or download a CSV for mailings.
- **Sales and mortgages.** Recorded deeds, co-op transfers and loans, each linked to its ACRIS record.
- **Comps.** Similar sales in the neighborhood over the last 12 months, with price per square foot for condos.
- **Permits and fines.** DOB permits, DOB violations and ECB fines with the balance owed.
- **Housing complaints.** HPD violations, 311 complaints and plain-English red flags.
- **Client report.** A print layout that leaves out owner names and addresses.

## How it finds a unit's owner

```
address ─► billing lot ─► condo ─► every unit's own tax lot
                                        │
              ACRIS legals ◄────────────┤
                   │                    │
        master (what, when, how much)   │
                   │                    │
           parties (who) ─► latest deed ─► compare ◄─ Finance tax roll
```

1. **A condo has three kinds of tax lot.** Address search returns the billing lot, older permits use the base lot, and deeds sit on each unit's lot. `app/sources/buildings.py` links them.
2. **Most recorded documents aren't deeds.** One unit in a new condo can carry 70+ developer loan documents. Only transfers decide the owner, and a loan on many units is never shown as one owner's mortgage.
3. **Co-ops have no deeds.** Owners hold shares, so names come from transfer tax filings, which include the apartment number.
4. **The tax roll is a second opinion.** Every condo owner is marked as confirmed, newer than the tax roll, or in conflict. Disagreements are shown, not hidden.

Other design choices:

- **One shared data model** (`app/models.py`). Each source maps its rows into the same objects, so nothing else deals with a dataset's column names.
- **Failures stay small.** If one city API is down, the rest of the report still loads and says what's missing.
- **Filter on the server, sort here.** Sorting the ACRIS tables on the server times out, so the app pulls only the rows it needs, in batches, and caches them for an hour.

## Limits

- **No phone numbers or emails.** City records don't have them. The CSV leaves those columns blank.
- **Records lag.** A new deed takes time to appear, and the tax roll is slower.
- **LLCs and trusts** show the entity's name, not the person behind it.
- **Co-ops have gaps.** Apartments that haven't changed hands in the online records won't appear.
- **Mortgage amounts** are what was borrowed, not what's owed now.
- **Using this for outreach?** Check New York's cease and desist lists for real estate solicitation and the Do Not Call rules first.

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
| `GET /api/buildings/{bbl}/units` | Owner of every unit |
| `GET /api/buildings/{bbl}/units.csv` | Same list as a CSV |
| `GET /api/buildings/{bbl}/history` | Deeds, co-op transfers and mortgages |
| `GET /api/buildings/{bbl}/comps` | Similar sales, last 12 months |
| `GET /api/buildings/{bbl}/records` | Permits, DOB violations and ECB fines |
| `GET /api/health` | Status |

## Tests

```bash
pytest -q
```

Tests run fully offline against made-up records shaped like the city's. They cover the owner rules (trust transfers, bulk sales, partial sales, stale tax rolls), co-ops, CSV safety, source failures and every endpoint. GitHub Actions runs them on each push.

`python -m scripts.check_live` runs the same code on real city data for three buildings and prints counts only. It also runs on pull requests.

## Data sources

All public, from [NYC Open Data](https://opendata.cityofnewyork.us/) and NYC Planning Labs:

| Data | Dataset |
|---|---|
| Address to tax lot | [GeoSearch](https://geosearch.planninglabs.nyc/) |
| Lot and building facts | PLUTO `64uk-42ks` |
| Condos and their units | Digital Tax Map `p8u6-a6it`, `eguu-7ie3` |
| Deeds and mortgages | ACRIS `8h5j-fqxa`, `bnx9-e6tj`, `636b-3b5g` |
| Tax roll | Finance `8y4t-faws` |
| Sales | Finance `usep-8jbt`, `w2pb-icbu` |
| Permits | DOB `ipu4-2q9a`, `rbx6-tga4` |
| DOB violations and ECB fines | `3h2n-5cm9`, `6bgk-3dad` |
| Lot to building ID | Building footprints `5zhs-2jue` |
| Housing violations | HPD `wvxf-dwi5` |
| 311 complaints | `erm2-nwe9` |

Maps by OpenStreetMap contributors.

## Roadmap

- [x] DOB permits and DOB/ECB violations
- [x] Sale history
- [x] Cached responses
- [x] Unit owners and mailing lists
- [ ] Compare two buildings side by side
- [ ] Rent-stabilized unit counts
