# TrackTune Signals DB

A SQLite catalog of narrowband FM signals captured at the raceway, plus an
interferer-identification workflow that cross-references detected channels
against a registry of known transmitters (race control, pit, safety, trackside
services, nearby broadcast, etc.).

Two ways to drive it: a Tkinter **GUI** for quick per-session use, or a
**CLI** (`tracktune-db`) for scripting and batch ingest. Both share the same
storage + scan engine.

---

## What you'll need

- **Python 3.10 or newer** (`python3 --version`).
- **Tkinter** — bundled with Python on macOS and Windows; install separately
  on Linux:
  ```bash
  sudo apt install -y python3-tk      # Debian / Ubuntu
  sudo dnf install -y python3-tkinter # Fedora / RHEL
  ```
- **SigMF captures** — paired `.sigmf-meta` (JSON) + `.sigmf-data` (raw I/Q) files.
  This package currently understands `ci16_le` sample format (what BladeRF's
  `libbladeRF sync_rx` produces).

No separate `scan_iq.py` setup is needed — the offline scanner is bundled
inside the package as of v0.1.

---

## Install

From a clone of this repo:

```bash
cd tracktune_signals_db
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

That registers two console scripts:

- `tracktune-db` — CLI (init DB, register sites, ingest, classify, research).
- `tracktune-db-gui` — Tkinter GUI (ingest + browse).

---

## First 5 minutes — GUI

```bash
tracktune-db-gui --db /tmp/my_signals.db
```

A window opens with a DB-path header and two tabs: **Ingest** and **Browse**.

1. On **Ingest**, click **+ Add racetrack…** and enter a name (e.g.
   `Kern Raceway`). Leave lat/lon/notes blank for now — you can backfill later.
2. Click **Add Folder…** and pick a directory of `.sigmf-meta` files. Only
   files with a paired `.sigmf-data` get queued; orphans are counted and
   summarised in the log pane.
3. Click **▶ Ingest**.
   - Rows transition `⋯ queued` → `⟳ scanning` → `✓ N ch`.
   - The log pane records per-file start / finish.
   - Hit **Cancel remaining** to stop between files; the current file finishes
     first. Click **▶ Ingest** again to resume.
   - Scan parameters default to "full file" (`scan_windows = 0` auto-tiles
     the entire recording). Expand **▸ Advanced** to tune threshold /
     min-hits / max-channels.
4. Double-click a `✓` row to inspect the raw `scan_info`: summary stats
   plus a table of every detected peak (freq / hits / power).
5. Switch to **Browse**. Your ingested captures appear with timestamp, site,
   center freq, sample rate, duration, and channel count. Click a row to
   populate the lower Channels table with that capture's channels. The site
   filter lets you narrow by racetrack.
6. Right-click a capture in Browse for a quick menu: **Copy capture ID** or
   **Open meta file location**.

The DB at `/tmp/my_signals.db` now holds real data. Close the window to exit.

---

## First 5 minutes — CLI

Same tool, scripted. Useful for overnight ingests or CI-driven batch work.

```bash
# 1. Create the database.
tracktune-db init --db tracktune_signals.db

# 2. Register your raceway sites.
tracktune-db add-location "Kern Raceway"     --lat 35.272 --lon -118.954
tracktune-db add-location "Tri-City Raceway" --lat 46.234 --lon -119.184

# 3. Ingest a directory of SigMF captures, tagging each file with the site
#    it was recorded at.
tracktune-db ingest-dir ./path/to/captures --site "Kern Raceway"

# 4. Bulk-import your team's known-source registry (optional — needed before
#    interferer classification).
cp data/known_sources.example.csv data/known_sources.csv
# …edit rows to match what you know about each site's transmitters…
tracktune-db import-sources data/known_sources.csv

# 5. Flag detected channels that don't match any registered known source.
tracktune-db find-interferers --site "Kern Raceway" --tolerance-khz 7.5
tracktune-db list-interferers --site "Kern Raceway"

# 6. Look up a suspicious frequency in FCC ULS / RadioReference.
tracktune-db research 462.1625 --state CA --county Kern --open
```

See [USAGE.md](USAGE.md) for every flag, plus a longer walkthrough of the
interferer workflow.

---

## How the data flows

```
SigMF meta + data  ──▶  ingest_capture()  ──▶  captures row
                              │
                              ▼
                        scan_iq (FFT peak detection)
                              │
                              ▼
                         channels rows  ──▶  classify_channels()
                                                   │
                                                   ▼
                                         interferer_matches
                                 (channel vs. known_sources within site)
```

- **captures** — one row per SigMF file. Timestamp, site, center freq,
  sample rate, duration, meta/data paths.
- **channels** — one row per detected peak inside a capture. Tagged with
  `source='scan_iq'` so you can tell auto-detections apart from any
  future manual entries.
- **interferer_matches** — a channel that *didn't* match any known source
  within its capture's site (plus global sources). Scoped by location:
  a Kern capture is only checked against Kern + global sources.

---

## Known-source CSV format

Bulk-import a CSV of expected transmitters — this is the collaborative
"registry" your team edits over time and commits to the repo.

Required: `label`, `freq_mhz`.
Optional: `bandwidth_khz`, `source_type`, `operator`, `location_detail`,
`notes`, `added_by`, `site`.

The `site` column references a registered location by name. Leave it blank
to mark a source as **global** — applied at every location. Rows UPSERT on
`(site, label, freq_mhz)` so re-importing updates in place. Safe to commit.

Seed file: `data/known_sources.example.csv`.

---

## Python API

For programmatic use inside other scripts or notebooks:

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
    label="Race Control",
    freq_mhz=461.0375,
    source_type="race_control",
    site="Kern Raceway",
))

ingest_capture("capture.sigmf-meta", site="Kern Raceway")

classify_channels(site="Kern Raceway", tolerance_khz=7.5)

for row in list_interferers(site="Kern Raceway"):
    print(row["capture_id"], row["rf_freq_mhz"])
```

---

## Schema

| Table                | Purpose |
| -------------------- | ------- |
| `locations`          | Registered capture sites (Kern Raceway, Tri-City Raceway, …). |
| `captures`           | One row per SigMF capture, tagged with a `location_id`. |
| `channels`           | One row per channel detected by `scan_iq` inside a capture. |
| `known_sources`      | Per-location registry of expected transmitters. `location_id IS NULL` = global. |
| `interferer_matches` | Per-channel classification. Matching is **scoped by location**. |

Full DDL: `src/tracktune_signals_db/db.py`.

---

## Project layout

```
tracktune_signals_db/
├── pyproject.toml
├── README.md                              ← this file
├── USAGE.md                               ← per-subcommand reference
├── data/
│   └── known_sources.example.csv
├── src/tracktune_signals_db/
│   ├── db.py           # SQLite schema + connection helpers
│   ├── locations.py    # registered raceway sites
│   ├── pairing.py      # resolves + validates .sigmf-meta / .sigmf-data pairs
│   ├── ingest.py       # SigMF → DB, calls scan_iq._scan_sigmf_iq_channels
│   ├── scan_iq.py      # bundled offline FFT channel scanner
│   ├── sources.py      # add / list / bulk-import known sources (per-location)
│   ├── interferers.py  # location-scoped classification
│   ├── research.py     # FCC ULS / RadioReference lookup URLs
│   ├── cli.py          # tracktune-db command line
│   └── gui.py          # tracktune-db-gui Tkinter UI
└── tests/              # pytest suite (pip install -e '.[test]')
```

---

## Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `ModuleNotFoundError: No module named 'tkinter'` | Install the OS package — see "What you'll need". |
| GUI opens but no captures after ingest | Scan threshold too strict for your signal levels. Try the Advanced pane: `scan_threshold_dbfs = -60` (or lower). |
| `ValueError: offline IQ scan found no candidate channels` | Same as above — expand the scan threshold via the Advanced pane or `--scan-threshold-dbfs` on the CLI. |
| `Paired SigMF data file not found` | The `.sigmf-meta` exists but its `.sigmf-data` is missing. Either restore the data file or skip the orphan (the GUI does this automatically). |
| `captures.timestamp NOT NULL constraint failed` | Your SigMF meta has no `core:datetime` on global *or* capture level. Add one to the meta file, or record a new capture with a compliant writer. |
| Right-click on Browse does nothing (macOS) | Tk uses `<Button-3>` for right-click; macOS trackpads may emit `<Button-2>`. A future tweak will bind both. |

---

## Contributing

1. Fork / clone.
2. Add or correct entries in `data/known_sources.csv` and open a PR. The CSV
   is the primary collaborative surface — schema changes go through review.
3. Database files (`*.db`, `*.db-wal`, `*.db-shm`) and IQ data files are
   `.gitignore`d — the repo is for code + shared known-source data only.

### Running tests

```bash
pip install -e '.[test]'
pytest
```
