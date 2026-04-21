# TrackTune Signals DB

A team-maintained SQLite catalog of NFM signals captured at the raceway, plus
an interferer-identification workflow that cross-references detected channels
against a registry of *known* localized sources (race control, pit, safety,
trackside services, nearby broadcast, etc.).

Channel detection is delegated to the existing `scan_iq.py` tool in the
TrackTune project root — this package imports its SigMF + FFT routines
directly rather than shelling out, so ingest runs in-process.

## Layout

```
tracktune_signals_db/
├── pyproject.toml
├── requirements.txt
├── README.md
├── data/
│   └── known_sources.example.csv   # seed file — copy to known_sources.csv and edit
└── src/tracktune_signals_db/
    ├── db.py           # SQLite schema + connection helpers
    ├── locations.py    # registered raceway sites
    ├── pairing.py      # resolves + validates .sigmf-meta / .sigmf-data pairs
    ├── ingest.py       # SigMF → DB, calls scan_iq._scan_sigmf_iq_channels
    ├── sources.py      # add / list / bulk-import known sources (per-location)
    ├── interferers.py  # location-scoped classification
    ├── research.py     # FCC ULS / RadioReference lookup URLs
    └── cli.py          # `tracktune-db` command line
```

## Schema

| Table                 | Purpose |
| --------------------- | ------- |
| `locations`           | Registered capture sites (Kern Raceway, Tri-City Raceway, …). |
| `captures`            | One row per SigMF capture, tagged with a `location_id`. |
| `channels`            | One row per channel detected by `scan_iq` inside a capture. |
| `known_sources`       | Per-location registry of expected transmitters. `location_id IS NULL` = global (applies everywhere). |
| `interferer_matches`  | Per-channel classification. Matching is **scoped by location** — a Kern capture is only matched against Kern sources plus globals. |

## Install

```bash
cd tracktune_signals_db
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

`scan_iq.py` is auto-located by walking up from the package directory. If it
lives elsewhere, set `TRACKTUNE_SCAN_IQ_PATH=/abs/path/to/scan_iq.py`.

## Typical workflow

```bash
# 1. Create the database
tracktune-db init --db tracktune_signals.db

# 2. Register your raceway sites
tracktune-db add-location "Kern Raceway"     --lat 35.272 --lon -118.954
tracktune-db add-location "Tri-City Raceway" --lat 46.234 --lon -119.184

# 3. Seed / bulk-import your team's known raceway sources
cp data/known_sources.example.csv data/known_sources.csv
# …edit with real frequencies, set `site` per row…
tracktune-db import-sources data/known_sources.csv

# 4. Ingest captures (tag each run with the raceway it was recorded at)
tracktune-db ingest-dir "../March 14 2026 Captures" --site "Kern Raceway"

# 5. Classify channels and list interferer candidates
tracktune-db find-interferers --site "Kern Raceway" --tolerance-khz 7.5
tracktune-db list-interferers --site "Kern Raceway"

# 6. Research a flagged frequency
tracktune-db research 462.1625 --state CA --county Kern --open
```

See [USAGE.md](USAGE.md) for a beginner-friendly walkthrough.

## Known-source CSV format

Required: `label`, `freq_mhz`.
Optional: `bandwidth_khz`, `source_type`, `operator`, `location_detail`,
`notes`, `added_by`, `site`.

The `site` column references a registered location by name. Leave it blank
(or omit the column) to mark a source as **global** — applied at every
location. Rows UPSERT on `(site, label, freq_mhz)` so re-importing updates
in place. Safe to commit the CSV.

## Python API

```python
from tracktune_signals_db import (
    init_db, add_location, Location,
    ingest_capture,
    add_source, KnownSource,
    classify_channels, list_interferers,
)

init_db(db_path="tracktune_signals.db")
add_location(Location(name="Kern Raceway", lat=35.272, lon=-118.954))
add_source(KnownSource(
    label="Race Control", freq_mhz=461.0375, source_type="race_control",
    site="Kern Raceway",
))
ingest_capture("capture.sigmf-meta", site="Kern Raceway")
classify_channels(site="Kern Raceway", tolerance_khz=7.5)
for row in list_interferers(site="Kern Raceway"):
    print(row["capture_id"], row["rf_freq_mhz"])
```

## GUI

For users who prefer not to touch the CLI, a small Tkinter GUI covers the two
most common workflows — ingesting SigMF captures and browsing what's in the
database.

```bash
# Linux only (Tk isn't bundled with system python):
sudo apt install -y python3-tk

tracktune-db-gui                  # uses $TRACKTUNE_DB_PATH or ./tracktune_signals.db
tracktune-db-gui --db path/to.db  # explicit
```

The window has two tabs:

- **Ingest** — pick a racetrack, add a file or folder, watch each SigMF
  meta/data pair move from `⋯ queued` → `⟳ scanning` → `✓ N channels`.
  Scan parameters live in a collapsible "Advanced" pane.
- **Browse** — filter by racetrack; click a capture to see its detected
  channels. Refreshes automatically when an ingest batch finishes.

The GUI is a thin layer over the same `ingest_capture()` / `list_locations()`
API the CLI uses — every ingest is identical to `tracktune-db ingest …`.

## Contributing

1. Fork / clone.
2. Add or correct entries in `data/known_sources.csv` and open a PR. The CSV
   is the primary collaborative surface — schema changes go through a review.
3. Database files (`*.db`, `*.db-wal`, `*.db-shm`) and IQ data files are
   `.gitignore`d — the repo is for code + shared known-source data only.
