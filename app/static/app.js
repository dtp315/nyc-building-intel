"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const num = n => n == null ? "" : Number(n).toLocaleString("en-US");
const usd = n => n == null ? "" : "$" + Math.round(n).toLocaleString("en-US");
const day = d => d ? new Date(d + "T12:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "";
const SMALL = new Set(["LLC", "LP", "LLP", "NY", "NYC", "II", "III", "USA", "NA"]);
const title = s => String(s ?? "").toLowerCase().replace(/[a-z']+/g, w =>
  SMALL.has(w.toUpperCase()) ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1));
// City records file people as "LAST, FIRST"
const person = (name, type) => {
  const parts = name.split(",");
  return title(type === "person" && parts.length === 2 ? `${parts[1].trim()} ${parts[0].trim()}` : name);
};
const people = list => list.slice(0, 3).map(p => esc(title(p.name))).join("<br>") + (list.length > 3 ? `<br>and ${list.length - 3} more` : "");
const facts = pairs => `<dl class="facts">${factRows(pairs)}</dl>`;
const factRows = pairs => pairs.filter(([, v]) => v != null && v !== "").map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
const table = (heads, rows) => `<div class="scroll"><table><thead><tr>${heads.map(h => `<th${h[1] ? ` class="${h[1]}"` : ""}>${h[0]}</th>`).join("")}</tr></thead>
  <tbody>${rows.map(r => `<tr>${r.map((c, i) => `<td${heads[i][1] ? ` class="${heads[i][1]}"` : ""}>${c ?? ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;

const CHECK = {
  confirmed: "Deed and tax roll agree",
  deed_newer: "Recent sale, tax roll hasn't caught up",
  conflict: "Deed and tax roll disagree",
  deed_only: "From the transfer record",
  tax_roll_only: "From the tax roll, no deed found",
  unknown: "No owner found",
};
const TYPE = { person: "Person", company: "Company", trust_or_estate: "Trust or estate", unknown: "Not found" };

let current, unitWanted = "", loaded = {}, map;

async function get(url) {
  const r = await fetch(url);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : "The lookup failed. Check the address and try again.");
  return body;
}

$("search").addEventListener("submit", e => {
  e.preventDefault();
  let address = $("q").value.trim();
  const unit = address.match(/(?:,?\s+(?:apt|apartment|unit)\.?\s*|,?\s*#\s*)([\w-]+)/i);
  unitWanted = unit ? unit[1].replace(/-/g, "").toUpperCase() : "";
  if (unit) address = address.replace(unit[0], " ");
  open("/api/search?address=" + encodeURIComponent(address));
});

async function open(url) {
  const button = $("search").querySelector("button");
  button.disabled = true;
  $("start").hidden = true; $("report").hidden = true;
  say("Looking up the building…");
  try {
    const p = await get(url);
    if (!p.lot) throw new Error("The city has no property record at that address. Add the borough and try again.");
    current = p; loaded = {};
    history.replaceState(null, "", "?bbl=" + p.bbl);
    renderTop(p); renderHousing(p);
    $("report").hidden = false; say("");
    drawMap(p.lot);
    show("owners");
  } catch (err) { say(err.message, true); }
  finally { button.disabled = false; }
}

function say(text, bad) {
  const m = $("message");
  m.textContent = text; m.hidden = !text; m.className = bad ? "bad" : "";
}

function renderTop(p) {
  const l = p.lot;
  $("address").textContent = title(l.address || "Address not listed");
  document.title = title(l.address || p.bbl) + ", NYC Building Intel";
  $("place").textContent = `${p.borough}${l.zipcode ? " " + l.zipcode : ""}, block ${p.block}, lot ${p.lot_number}`;
  $("facts").innerHTML = factRows([
    ["Built", l.year_built], ["Floors", l.floors], ["Homes", num(l.residential_units)],
    ["Building size", l.building_area_sqft && num(l.building_area_sqft) + " sq ft"],
    ["Zoning", esc(l.zoning)], ["Class", esc(l.building_class)]]);
  $("flags").innerHTML = p.flags.map(f => `<li class="${f.level}">${esc(f.message)}</li>`).join("");
  $("sources").innerHTML = "Data: NYC Open Data (ACRIS, Finance, Buildings, HPD, 311, City Planning). Public records can be late or wrong. Confirm ownership on the deed before relying on it." +
    p.sources.filter(s => !s.ok).map(s => `<br><span class="bad">${esc(s.name)} didn't answer, so its records are missing.</span>`).join("");
}

function drawMap(l) {
  const box = $("map");
  if (map) { map.remove(); map = null; }
  box.hidden = !(window.L && l.latitude && l.longitude);
  if (box.hidden) return;
  const at = [l.latitude, l.longitude];
  map = L.map(box, { scrollWheelZoom: false }).setView(at, 16);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
  L.circleMarker(at, { radius: 10, color: "#fff", weight: 3, fillColor: "#006747", fillOpacity: 1 }).addTo(map);
}

// --- tabs -------------------------------------------------------------------
const TABS = {
  owners: ["units", renderOwners, "Reading deeds for every unit. A big condo can take up to a minute…"],
  history: ["history", renderHistory, "Reading deeds and mortgages…"],
  comps: ["comps", renderComps, "Finding nearby sales…"],
  records: ["records", renderRecords, "Checking permits and fines…"],
};
const tabs = [...document.querySelectorAll("[role=tab]")];
tabs.forEach((t, i) => {
  t.addEventListener("click", () => show(t.getAttribute("aria-controls")));
  t.addEventListener("keydown", e => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (step) { const next = tabs[(i + step + tabs.length) % tabs.length]; next.focus(); next.click(); }
  });
});

function show(name) {
  tabs.forEach(t => {
    const on = t.getAttribute("aria-controls") === name;
    t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1;
    $(t.getAttribute("aria-controls")).hidden = !on;
  });
  return load(name);
}

function load(name) {
  if (!TABS[name]) return Promise.resolve();
  return loaded[name] ??= (async () => {
    const [path, render, wait] = TABS[name], bbl = current.bbl, box = $(name);
    box.innerHTML = `<p role="status">${wait}</p>`;
    try {
      const data = await get(`/api/buildings/${bbl}/${path}`);
      if (bbl === current.bbl) render(box, data);
    } catch (err) {
      if (bbl !== current.bbl) return;
      delete loaded[name];
      box.innerHTML = `<p class="bad">${esc(err.message)}</p><p><button class="plain">Try again</button></p>`;
      box.querySelector("button").onclick = () => load(name);
    }
  })();
}

$("print").addEventListener("click", async e => {
  e.target.disabled = true; e.target.textContent = "Preparing report…";
  await Promise.all(["history", "comps", "records"].map(load));
  e.target.disabled = false; e.target.textContent = "Print client report";
  window.print();
});

// --- owners -----------------------------------------------------------------
function floorOf(unit) {
  const u = unit.toUpperCase();
  if (/^(PH|PENT)/.test(u)) return "PH";
  const m = u.match(/^(\d+)(.*)$/);
  if (!m) return "Other";
  if (m[2] || m[1].length < 3) return String(+m[1]);
  return String(+m[1].slice(0, -2));  // 1204 is floor 12
}

function renderOwners(box, data) {
  const units = data.units, kind = data.building.kind;
  const heading = { condo: "Unit owners", coop: "Apartment owners", single_owner: "Owner" }[kind];
  const intro = { condo: "The buyer on each unit's latest deed, checked against the city tax roll.",
    coop: "Co-op owners hold shares, not a deed, so these names come from the latest transfer filing for each apartment.",
    single_owner: "This building has one owner for the whole property, so there are no unit owners to list." }[kind];
  const floors = new Map();
  units.forEach((u, i) => { const f = floorOf(u.unit); floors.set(f, [...(floors.get(f) || []), i]); });
  const rank = f => f === "PH" ? 1e6 : f === "Other" ? -1 : +f;
  const stack = [...floors].sort((a, b) => rank(b[0]) - rank(a[0]));
  const single = units.length < 2;

  box.innerHTML = `<div class="owners${single ? " one" : ""}">
    ${single ? "" : `<div class="tower"><div role="group" aria-label="Units by floor">${stack.map(([f, list]) => `<div class="floor"><span>${f}</span><div>${list.map(i =>
      `<button class="unit ${units[i].owner_type}" data-i="${i}" title="${esc(units[i].unit)}: ${esc(units[i].owners.map(title).join(", ") || "no owner found")}">${esc(f === "Other" ? units[i].unit.slice(0, 8) : units[i].unit.replace(/^\d+(?=[A-Z])/i, "").slice(-3))}</button>`).join("")}</div></div>`).join("")}</div>
      <ul class="key"><li><i style="background:var(--person)"></i>Person</li><li><i style="background:var(--company)"></i>Company</li><li><i style="background:var(--trust)"></i>Trust or estate</li><li><i style="background:var(--unknown)"></i>Not found</li></ul></div>`}
    <div><h2>${heading}</h2><p>${intro}</p>${data.warnings.map(w => `<p class="warn">${esc(w)}</p>`).join("")}
      <div class="tools">${single ? "" : `<label>Unit or owner<input id="find" type="search"></label>
        <label>Show<select id="which"><option value="">All units</option><option value="homes">Homes only</option><option value="away">Mail goes elsewhere</option><option value="long">Owned 7 years or more</option><option value="company">Company owned</option><option value="check">Needs checking</option></select></label>`}
        <a class="plain" href="/api/buildings/${current.bbl}/units.csv" download>Download CSV</a></div>
      <p id="count" class="quiet" role="status"></p><div id="list"></div></div></div>`;

  const longAgo = new Date(); longAgo.setFullYear(longAgo.getFullYear() - 7);
  const keep = {
    "": () => true, homes: u => u.use === "residential", away: u => u.mails_elsewhere,
    long: u => u.acquired_on && new Date(u.acquired_on) <= longAgo,
    company: u => u.owner_type === "company",
    check: u => ["conflict", "tax_roll_only", "unknown"].includes(u.check),
  };
  let active = single ? 0 : null;
  const find = box.querySelector("#find"), which = box.querySelector("#which");

  function draw() {
    const words = (find?.value || "").toUpperCase().split(/\s+/).filter(Boolean);
    const rows = units.map((u, i) => [u, i]).filter(([u]) => keep[which?.value || ""](u) &&
      words.every(w => /\d/.test(w) ? u.unit.toUpperCase().startsWith(w) : `${u.unit} ${u.owners.join(" ")}`.toUpperCase().includes(w)));
    const seen = new Set(rows.map(([, i]) => i));
    if (!single) box.querySelector("#count").textContent = `${rows.length} of ${units.length} units`;
    box.querySelectorAll(".unit").forEach(b => {
      b.classList.toggle("dim", !seen.has(+b.dataset.i)); b.classList.toggle("on", +b.dataset.i === active);
    });
    box.querySelector("#list").innerHTML = rows.length ? `<div class="scroll"><table><thead><tr><th>Unit</th><th>Owner</th><th>Acquired</th><th class="num">Price</th><th>Owner check</th></tr></thead><tbody>${rows.map(([u, i]) => `
      <tr class="${i === active ? "on" : ""}"><td><button class="open" data-i="${i}" aria-expanded="${i === active}">${esc(u.unit)}</button></td>
        <td>${u.owners.map(o => esc(person(o, u.owner_type))).join("<br>") || "Not found"}</td><td class="nowrap">${day(u.acquired_on)}</td>
        <td class="num">${usd(u.price)}</td><td class="${u.check === "conflict" ? "bad" : ""}">${CHECK[u.check]}</td></tr>
      ${i === active ? `<tr class="detail"><td colspan="5">${detail(u)}</td></tr>` : ""}`).join("")}</tbody></table></div>`
      : "<p>No units match. Clear the search or choose All units.</p>";
  }
  function pick(i, scroll) {
    active = active === i && !scroll ? null : i;
    if (scroll && find) { find.value = ""; which.value = ""; }
    draw();
    const row = box.querySelector(`.open[data-i="${i}"]`);
    if (row) { row.focus({ preventScroll: true }); if (scroll) row.scrollIntoView({ block: "center" }); }
  }
  box.onclick = e => {
    const b = e.target.closest("[data-i]");
    if (b) pick(+b.dataset.i, b.classList.contains("unit"));
  };
  find?.addEventListener("input", draw); which?.addEventListener("change", draw);
  draw();
  if (unitWanted && !single) {
    const i = units.findIndex(u => u.unit.toUpperCase().replace(/-/g, "") === unitWanted);
    if (i >= 0) pick(i, true); else { find.value = unitWanted; draw(); }
    unitWanted = "";
  }
}

function detail(u) {
  const m = u.mailing;
  const mail = m && [m.address, m.address_2, [m.city, m.state].filter(Boolean).join(", ") + " " + (m.zipcode || "")]
    .filter(Boolean).map(x => esc(title(x))).join("<br>").replace(/, Ny\b/, ", NY");
  return facts([
    ["Owner type", TYPE[u.owner_type]], ["Mailing address on the deed", mail],
    ["Last sale", u.last_sale_price && !u.price ? `${usd(u.last_sale_price)} on ${day(u.last_sale_on)}` : ""],
    ["Size on the tax roll", u.sqft && num(u.sqft) + " sq ft"],
    ["Mortgage taken", u.mortgage_amount && `${usd(u.mortgage_amount)} on ${day(u.mortgage_on)}${u.mortgage_lender ? ", " + esc(title(u.mortgage_lender)) : ""}`],
    ["Tax roll owner", esc(title(u.tax_roll_owner))]]) +
    (u.notes.length ? `<p>${u.notes.map(esc).join(". ")}.</p>` : "") +
    (u.document_url ? `<p><a href="${esc(u.document_url)}" target="_blank" rel="noopener">Open the recorded document in ACRIS</a></p>` : "");
}

// --- other tabs -------------------------------------------------------------
function renderHistory(box, data) {
  const groups = [["Sales and transfers", "transfer", "Seller", "Buyer"], ["Mortgages", "mortgage", "Borrower", "Lender"]];
  box.innerHTML = groups.map(([name, kind, from, to], n) => {
    const docs = data.documents.filter(d => d.kind === kind), top = docs.slice(0, 200);
    return `<h2${n ? ' class="gap"' : ""}>${name}</h2><p>${docs.length ? `${num(docs.length)} on record, newest first${docs.length > 200 ? ", showing the latest 200" : ""}.` : "None on record."}
      ${kind === "mortgage" && docs.length ? "Amounts are what was borrowed, not what's owed today." : ""}</p>` + (top.length ? table(
      [["Date", "nowrap"], ["Unit"], ["Amount", "num"], [from, "private"], [to, "private"], ["Document"]],
      top.map(d => [day(d.dated || d.recorded), d.units.length > 3 ? `${d.units.length} units` : esc(d.units.join(", ")) || "Building",
        d.amount >= 10000 ? usd(d.amount) : "No price", people(d.from_parties), people(d.to_parties),
        `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.label)}</a>`])) : "");
  }).join("");
}

function renderComps(box, c) {
  if (!c.sales.length) {
    box.innerHTML = `<h2>Comps</h2><p>No similar sales turned up${c.neighborhood ? " in " + esc(c.neighborhood) : ""} in the last 12 months.</p>`;
    return;
  }
  const top = c.sales.slice(0, 150);
  box.innerHTML = `<h2>${esc(c.property_type)} sold in ${esc(c.neighborhood)}</h2>
    <p>${num(c.sales.length)} sales from ${day(c.since)} to ${day(c.until)}. This building comes first${c.sales.length > 150 ? ", and the list stops at 150" : ""}. Sizes come from the tax roll and can differ from the listing.</p>
    <dl class="facts stats">${factRows([["Median price", usd(c.median_price)], ["Median per sq ft", usd(c.median_price_per_sqft)], ["This building, per sq ft", usd(c.building_median_price_per_sqft)]])}</dl>` +
    table([["Address"], ["Unit"], ["Sold", "nowrap"], ["Price", "num"], ["Sq ft", "num"], ["Per sq ft", "num"], ["Built", "num"]],
      top.map(s => [esc(title(s.address)) + (s.same_building ? ' <span class="tag">This building</span>' : ""), esc(s.unit), day(s.sold_on), usd(s.price), num(s.sqft), usd(s.price_per_sqft), s.year_built]));
}

function renderRecords(box, r) {
  const s = r.summary, open = r.violations.filter(v => v.is_open), permits = r.permits.slice(0, 100);
  if (!r.sources.length) { box.innerHTML = "<h2>Permits and fines</h2><p>The city has no building ID for this lot, so there's nothing to look up.</p>"; return; }
  box.innerHTML = r.sources.filter(x => !x.ok).map(x => `<p class="bad">${esc(x.name)} didn't answer, so its records are missing.</p>`).join("") +
    `<h2>Open violations</h2><dl class="facts stats">${factRows([["Buildings Dept. violations", num(s.open_dob)], ["City fines (ECB)", num(s.open_ecb)], ["Fines owed", usd(s.ecb_balance_due)]])}</dl>` +
    (open.length ? table([["Issued", "nowrap"], ["Type"], ["Details"], ["Owed", "num"]],
      open.slice(0, 100).map(v => [day(v.issued_on), esc(`${v.agency} ${title((v.type || "").replace(/^[^-]*-/, ""))}`), esc(v.description), v.balance_due ? usd(v.balance_due) : ""])) : "<p>None open.</p>") +
    `<h2 class="gap">Permits</h2><p>${r.permits.length ? `${num(r.permits.length)} on record, newest first${r.permits.length > 100 ? ", showing 100" : ""}.` : "None on record."}</p>` +
    (permits.length ? table([["Issued", "nowrap"], ["Work"], ["Details"], ["Status"], ["Filed by"]],
      permits.map(p => [day(p.issued_on), esc(p.work), esc(p.description), esc(title(p.status)), esc(title(p.contractor))])) : "");
}

function renderHousing(p) {
  const s = p.summary, open = p.violations.filter(v => v.is_open);
  $("housing").innerHTML = `<h2>Open HPD violations</h2><dl class="facts stats">${factRows([["Open", s.violations_open], ["Immediately hazardous", s.violations_open_class_c], ["311 complaints, last 12 months", s.complaints_last_12_months]])}</dl>` +
    (open.length ? table([["Inspected", "nowrap"], ["Class"], ["Details"]], open.slice(0, 50).map(v => [day(v.inspected_on), esc(v.severity), esc(v.description)])) : "<p>None open.</p>") +
    `<h2 class="gap">311 complaints</h2>` + (p.complaints.length ? table([["Date", "nowrap"], ["Type"], ["Details"], ["Status"]],
      p.complaints.slice(0, 50).map(c => [day(c.created_on), esc(title(c.type)), esc(title(c.descriptor)), esc(c.status)])) : "<p>None on record.</p>");
}

const start = new URLSearchParams(location.search).get("bbl");
if (/^\d{10}$/.test(start || "")) open("/api/buildings/" + start);
