# LeadRadar — setup and technical notes

A local-first business directory and research dashboard for Jeddah. This is an experimental alpha, not an official census or a guarantee of complete coverage. Live discovery currently fails on at least one Windows installation with “Failed to fetch”; the underlying cause has not been confirmed. No account, paid subscription, or API key is required for the core software.

## Windows quick start

1. Install Python 3.10 or newer from https://www.python.org/downloads/windows/ (check Add Python to PATH).
2. Extract the entire ZIP to a folder you own, such as Documents\LeadRadar.
3. Double-click **Start-LeadRadar.bat**. The browser opens http://127.0.0.1:8765.
4. Click **Load fictional demo data** to explore, then **Remove demo** before real research.
5. Open Discovery, choose a Jeddah area and a category, and start a run. Wait for the run history to finish. No automated repeated requests.
6. Use Businesses to filter, review, check a listed website, and export. Exit by pressing Ctrl+C in the console.

Alternatively in PowerShell: `py -3 app.py`. If port 8765 is occupied: `py -3 app.py --port 8766`. The app listens only on loopback. Your SQLite data is in data/leadradar.sqlite; back it up after closing the app. No executable is bundled; Python is needed. Core application uses the Python standard library only.

## Data sources and lawful use

* **OpenStreetMap** Overpass API at https://overpass-api.de/api/interpreter. Jeddah presets are approximate bounding boxes, not exact administrative boundaries. Categories cover named restaurants/cafes, retail, offices, crafts, fitness, hotels, health and other mapped businesses. Results include only whatever data contributors mapped; phone, email and websites are often missing. Source data may be stale. OSM lacks many real businesses.
* Large city-wide Overpass requests may time out or be rate-limited. Select a smaller area/category or import a permitted offline extract. Only one request at a time; at least 120 seconds between runs (last start time survives restart); additional cooldown on 429/503. No retry loops or proxy rotation. Saved run history and completed imports persist; interrupted requests are marked and can be manually rerun.
* For recurring/bulk use, prefer offline extracts or a self-hosted Overpass instance. See https://wiki.openstreetmap.org/wiki/Overpass_API and https://www.openstreetmap.org/copyright. OpenStreetMap data is ODbL; preserve attribution and comply with share-alike obligations when publicly distributing a derived database. Exports preserve the OSM attribution in license fields.
* **Licensed CSV**: import authorized business registry data or government open data after checking redistribution and marketing permissions. No automated scraping of Justdial, Google Maps, or protected directories. Saudi government dataset availability/terms vary; obtain files from https://open.data.gov.sa/ and check each license. Google Places API is deliberately not a persistent data source: its policy restricts storage and scraping of Google Maps content.
* Use business-level public contacts only, not private individuals' personal contact information. A contact being published does not mean marketing consent. No automated outreach, address harvesting, email guessing, or mass messaging. Respect opt-outs and applicable laws. Review all records before using them.

## Discovery and data model

CSV headers: name,name_ar,name_en,category,district,address,phone,email,website,latitude,longitude,source_id,source_url,license. At least one name field is required. Source is assigned from the import form. Use UTF-8; XLSX is written directly. Import Overpass JSON containing an elements array, nodes and ways/relations with centers. Business names can be searched in Arabic and English; Arabic accents and common Alef forms are normalized. The header language switch prefers Arabic or English business names (UI controls remain English).

Identity matches exact source + source ID; cross-source records merge when normalized names match and coordinates are within 70m, or nonempty addresses match. Branches with different locations stay separate. Provenance is retained; ambiguous records may need manual review. First nonempty contact fields are preserved rather than silently overwritten. Exports include the main source and license plus a provenance_json column with every tracked source; details show provenance links. Demo data is fictional and removable.

Score: 45 for absent listed website, 35 for website availability errors, 10 if public phone/email listed, 10 if coordinates/address provided. Closed and Do not contact score zero. Missing website is only a listing gap, not proof of no site. Check URL uses a bounded public HTTP request with private network blocking, DNS pinning, redirect validation and cooldown. Restricted/429 is inconclusive. SiteDoctor remains a separate tool.

## Optional Google Sheets API

1. Create a Google Cloud project, enable Sheets API, create a service account and download its JSON key (keep it private, do not commit).
2. Share your destination spreadsheet with the account email as Editor.
3. In PowerShell from LeadRadar: `py -3 -m pip install -r requirements-sheets.txt`.
4. Set `$env:GOOGLE_APPLICATION_CREDENTIALS = "C:\path\to\service-account.json"`, then run `py -3 app.py` in that window.
5. Import & export → enter the spreadsheet ID (between /d/ and /edit in its URL), existing tab name, confirm transfer and append. All records, including demo if present, are appended along with a header. Repeated appends create duplicates in Sheets; use a new tab or clear it manually. API quota/authorization applies. Alternatively import the exported CSV into Google Sheets manually.

Docs: https://developers.google.com/sheets/api/reference/rest/v4/spreadsheets.values/append

## Optional SiteDoctor review bridge

Use `py -3 sitedoctor_bridge.py export audit-targets.csv` to export eligible listed URLs. Run your own SiteDoctor on websites you have authorization to audit. Review the findings and fill the website_status and notes columns in the CSV (status options: Reachable, Unreachable, HTTP error, Restricted · inconclusive, Redirect limit, Listed · unverified, Blocked · unsafe URL). Then `py -3 sitedoctor_bridge.py import audit-targets.csv`. Matching IDs and URLs are required. This is a manual interoperability adapter, not a direct native SiteDoctor API integration.

## Tests

`py -3 -m unittest discover -s tests -v` or double-click Run-Tests.bat. Tests cover import, fixture-backed discovery, source deduplication, Arabic search, scoring, exports, local API token and private URL rejection. Live third-party connectivity, Windows startup and Google credentials require testing on your machine.

## Project structure

- app.py — local HTTP server, explicit job handling and endpoints
- core.py — SQLite, OSM query, import/export, website verification, scoring
- static/ — responsive dashboard
- data/demo.json — clearly labeled fictional demo
- tests/ — automated tests
- sitedoctor_bridge.py — manual optional audit interoperability
