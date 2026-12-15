"""CSV export of a building's owners, laid out for a mail merge."""

from __future__ import annotations

import csv
import io

from app.models import UnitsReport

CHECKS = {
    "confirmed": "Deed and tax roll agree",
    "deed_newer": "Recent sale, tax roll not updated yet",
    "conflict": "Check: deed and tax roll disagree",
    "deed_only": "From transfer record only",
    "tax_roll_only": "From tax roll only",
    "unknown": "No owner found",
}
# Phone and Email stay empty: city records don't have them.
HEADER = ["Unit", "Owner", "Other owners", "Owner type", "Mail address", "Mail address 2",
          "City", "State", "Zip", "Acquired", "Price", "Last sale", "Last sale price", "Sq ft",
          "Use", "Owner check", "Notes", "Record", "Phone", "Email"]


def display_name(name: str, owner_type: str) -> str:
    """'DOE, JANE A' -> 'Jane A Doe' for people. Companies keep their filing name."""
    if owner_type != "person" or name.count(",") != 1:
        return name
    last, first = (p.strip() for p in name.split(","))
    return f"{first} {last}".title() if first and last else name


def safe(value) -> str:
    """Stop Excel from running a cell that starts like a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


def units_to_csv(report: UnitsReport) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADER)
    for u in report.units:
        m = u.mailing
        names = [display_name(n, u.owner_type) for n in u.owners]
        writer.writerow([safe(v) for v in (
            u.unit, names[0] if names else None, "; ".join(names[1:]), u.owner_type,
            m and m.address, m and m.address_2, m and m.city, m and m.state, m and m.zipcode,
            u.acquired_on, u.price, u.last_sale_on, u.last_sale_price, u.sqft, u.use,
            CHECKS[u.check], "; ".join(u.notes), u.document_url, None, None,
        )])
    return out.getvalue()
