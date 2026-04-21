# Usage

Reference for the `tracktune-db` CLI. See `README.md` for overview and
`--help` on any subcommand for full flags.

---

## Install

```bash
cd tracktune_signals_db
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

If `scan_iq.py` isn't in a parent directory of this repo:

```bash
export TRACKTUNE_SCAN_IQ_PATH=/abs/path/to/scan_iq.py
```

Set a default DB path so you can drop `--db` from every command:

```bash
export TRACKTUNE_DB_PATH=$PWD/tracktune_signals.db
```

**Do not put the DB file on a cloud-synced folder (Google Drive, Dropbox,
iCloud).** SQLite's incremental writes and cloud sync race each other and
cause corruption.

---

## Initialize

```bash
tracktune-db init
```

Creates the schema. Delete the `.db` file and rerun to reset.

---

## Locations

Every capture and every known source is tagged with a location. Register
each site once.

```bash
tracktune-db add-location "Kern Raceway"     --lat 35.2720 --lon -118.9544
tracktune-db add-location "Tri-City Raceway" --lat 46.2336 --lon -119.1838
tracktune-db list-locations
```

Flags: `--address`, `--lat`, `--lon`, `--notes`. Re-running updates in
place.

---

## Known sources

The team-maintained list of expected frequencies at each track. Drives
interferer classification.

### CSV format

| Column            | Required | Notes |
| ----------------- | -------- | ----- |
| `label`           | ✅ | e.g. "Race Control". |
| `freq_mhz`        | ✅ | Center frequency. |
| `bandwidth_khz`   |   | Usually 12.5 or 25. |
| `source_type`     |   | race_control / safety / pit / race_car / broadcast / gmrs / ham / other. |
| `operator`        |   | Team or agency. |
| `location_detail` |   | Physical spot within the site. |
| `notes`           |   | |
| `added_by`        |   | Initials. |
| `site`            |   | Registered location name. Blank = global (applies everywhere). |

Rows UPSERT on `(site, label, freq_mhz)`.

### Commands

```bash
tracktune-db import-sources data/known_sources.csv
tracktune-db import-sources data/kern_only.csv --site "Kern Raceway"  # default site

tracktune-db add-source "Turn 5 Safety" 462.1625 --site "Kern Raceway" \
    --bandwidth-khz 12.5 --source-type safety --added-by cb

tracktune-db list-sources                       # everything
tracktune-db list-sources --site "Kern Raceway" # site + globals
```

---

## Ingest

Every SigMF capture is a `.sigmf-meta` + paired `.sigmf-data` file. Both
must exist; the ingester validates pairing before scanning.

```bash
tracktune-db ingest path/to/capture.sigmf-meta --site "Kern Raceway"
tracktune-db ingest-dir path/to/capture_dir    --site "Kern Raceway"
tracktune-db list-captures [--site "Kern Raceway"]
```

Override a non-standard data-file location with `--iq-data`.

### Scanner flags

`--scan-window-sec`, `--scan-windows`, `--scan-threshold-dbfs`,
`--scan-min-separation-hz`, `--scan-min-hits`, `--max-channels`,
`--channel-prefix`. Defaults match `scan_iq.py`.

For weak captures try `--scan-threshold-dbfs -55 --scan-min-hits 3`.

### GUI

Alternative to `ingest` / `ingest-dir`:

```bash
tracktune-db-gui --db $TRACKTUNE_DB_PATH
```

1. Pick a racetrack from the dropdown (use **+ Add racetrack…** if empty).
2. Click **Add File…** or **Add Folder…** to queue SigMF pairs.
3. Optionally expand **Advanced scan parameters** to tune `threshold_dbfs`
   or `min_hits` — same defaults as the CLI.
4. Click **▶ Ingest**. Rows show live status; `✓` rows store their
   `scan_info` (double-click to inspect), `✗` rows store the traceback.

Switch to the **Browse** tab to verify what was ingested. The list refreshes
automatically after each ingest batch.

---

## Interferers

Channels are matched against known sources at the capture's location
plus any global sources. Delta > `--tolerance-khz` ⇒ interferer.

```bash
tracktune-db find-interferers --tolerance-khz 7.5
tracktune-db find-interferers --site "Kern Raceway"
tracktune-db find-interferers --capture-id <id>

tracktune-db list-interferers [--site] [--capture-id]
```

Tolerance guide: 3 kHz for strict adjacent-channel checks, 7.5 kHz
default, 12.5 kHz for rough frequency estimates.

---

## Research

Pre-filled FCC ULS + RadioReference lookup URLs for a frequency.

```bash
tracktune-db research 462.1625 --state CA --county Kern
tracktune-db research 462.1625 --state CA --county Kern --open
```

Flags: `--window-khz` (ULS lower/upper bound width), `--state`,
`--county`, `--open`.

---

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

---

## Team workflow

1. `git pull`
2. `tracktune-db import-sources data/known_sources.csv`
3. `tracktune-db ingest-dir <path> --site <track>`
4. `tracktune-db find-interferers --site <track>`
5. Research unknowns → add to `data/known_sources.csv` → commit + PR.

The `.db` file is local; the CSV is the shared artifact. `.gitignore`
blocks `*.db`, `*.sigmf-data`, and `*.ci16_le`.

---

## Troubleshooting

| Symptom | Fix |
| ------- | --- |
| `command not found: tracktune-db` | `source .venv/bin/activate` or `pip install -e .`. |
| `Unknown location: …` | Register it with `add-location` first. |
| `Could not locate scan_iq.py` | Set `TRACKTUNE_SCAN_IQ_PATH`. |
| `not a SigMF metadata file (missing 'global' section)` | Custom flat-JSON captures aren't supported; use `.sigmf-meta`/`.sigmf-data`. |
| `Paired SigMF data file not found` | Place data next to meta, or use `--iq-data`. |
| `offline IQ scan found no candidate channels` | Lower `--scan-threshold-dbfs`, reduce `--scan-min-hits`. |
| Empty interferer list | Check `--site` matches capture's site; captures with no site only match globals. |
| `database is locked` / corruption | DB on cloud-synced folder — move to local disk, reinit. |

---

## Quick reference

```text
tracktune-db init
tracktune-db add-location <name> [--lat] [--lon] [--address] [--notes]
tracktune-db list-locations
tracktune-db ingest <meta> --site <name> [--iq-data] [scanner flags]
tracktune-db ingest-dir <dir> --site <name> [scanner flags]
tracktune-db list-captures [--site]
tracktune-db add-source <label> <freq_mhz> [--site] [flags]
tracktune-db import-sources <csv> [--site]
tracktune-db list-sources [--site]
tracktune-db find-interferers [--site] [--capture-id] [--tolerance-khz]
tracktune-db list-interferers [--site] [--capture-id]
tracktune-db research <freq_mhz> [--state] [--county] [--window-khz] [--open]
```
