<p align="center">
  <img src="docs/images/cover.svg" alt="LeadRadar — local business discovery" width="100%">
</p>

# LeadRadar

I started LeadRadar because finding local businesses that might need a website sounds easy until you actually try doing it. Searching Google Maps one category at a time, copying everything into a spreadsheet, and checking websites manually gets old pretty quickly.

The idea is simple: a local dashboard where I can discover businesses around Jeddah, organize the results, remove duplicates, and figure out which ones are worth researching further.

**This is the first experimental version. It is not working reliably yet.** Clicking Start discovery on my Windows installation currently produces a “Failed to fetch” error. I'm keeping this version here to document the starting point rather than pretending it's finished.

## What I've put together so far

- A local Python backend and a browser-based dashboard.
- A SQLite business directory with Arabic and English name search.
- OpenStreetMap / Overpass discovery by area and business category.
- Importing permitted CSV or Overpass JSON datasets.
- Deduplication, source tracking, website listing checks, and basic lead scoring.
- CSV and Excel exports, with an optional Google Sheets setup.
- A manual bridge for reviewed results from [SiteDoctor](https://github.com/mdaniyalnaved-lgtm/SiteDoctor).

These are implemented code paths, not a claim that the full live workflow is working.

## How it fits together

<img src="docs/images/architecture.svg" alt="Architecture: permitted data sources to local Python server, SQLite and dashboard exports" width="100%">

I deliberately kept the core dependency-free: Python's standard library, SQLite, and a straightforward HTML/CSS/JavaScript interface. No API key is required for the core app.

## Running the alpha

Install Python 3.10+ and clone the repository:

```powershell
git clone https://github.com/mdaniyalnaved-lgtm/LeadRadar.git
cd LeadRadar
py -3 app.py
```

Or on Windows, double-click **Start-LeadRadar.bat**.

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Keep the terminal open. The fictional demo dataset can be loaded from the Overview tab; it's there to explore the interface without using live business data.

For setup, exports, optional Google Sheets configuration and source restrictions, see [the technical guide](docs/guide.md).

## State of the project

| Component | Current status |
| --- | --- |
| Local database, import, scoring, CSV/XLSX export | Automated tests passed |
| Dashboard | Implemented; end-to-end browser verification incomplete |
| Live business discovery | **Known issue: Failed to fetch** |
| Google Sheets | Optional; live integration unverified |
| SiteDoctor | Manual review bridge, not a native integration |
| Windows | Launcher included; full live workflow not verified |

The initial automated suite passed 10/10 tests in Python 3.12. The exported workbook was also opened successfully using openpyxl. These checks do not establish that live discovery works.

```powershell
py -3 -m unittest discover -s tests -v
```

## What's next

- [ ] Reproduce the discovery failure and improve error reporting.
- [ ] Verify Overpass connectivity and request handling on Windows.
- [ ] Test the dashboard and exports end-to-end in a real browser.
- [ ] Refine geographic coverage and deduplication.
- [ ] Test the optional Sheets integration with authorized credentials.

## Data and privacy

This is intended for legitimate business research with permitted public or licensed datasets. It doesn't scrape Google Maps, infer private contact details, or send automated outreach. A missing website listing is not proof that a business has no website.

OpenStreetMap data is credited to [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. Retain attribution and respect source limits, dataset permissions and opt-outs.

---

Part of my ongoing software engineering portfolio. I'm publishing the messy first version too, because getting it working is part of the project.
