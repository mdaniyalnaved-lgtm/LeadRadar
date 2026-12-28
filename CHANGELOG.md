# Changelog

## v0.1.1-alpha — Discovery reliability

- Local connection diagnostics, reconnect and stale-session recovery.
- Automatic free-port selection when the default is occupied.
- Use named OSM features and body/center output to preserve coordinates.
- Validate upstream JSON, handle source errors, persist cooldown and honor Retry-After.
- Idempotent request IDs prevent duplicate jobs within a running server.
- Downloadable Overpass query and offline import path.
- Regression suite exercises actual local HTTP and a fixture upstream. Live Windows/public source still unverified.


## v0.1.0-alpha — Initial experimental release

- Initial source snapshot: local dashboard, database, import, deduplication, scoring and exports.
- Included a fictional demo dataset, launch scripts, optional Sheets setup and SiteDoctor review bridge.
- Added documentation and project illustrations.
- **Known blocker:** Start discovery reports “Failed to fetch” on the user's Windows installation. Cause unconfirmed; no fix in this release.
- 10 automated tests passed; live connectivity and full browser workflow remain unverified.

This is a prerelease, not a stable version.
