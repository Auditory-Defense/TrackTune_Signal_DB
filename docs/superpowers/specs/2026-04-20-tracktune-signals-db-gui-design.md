# TrackTune Signals DB — Ingest GUI

**Date:** 2026-04-20
**Owner:** connerbiedenstein@gmail.com
**Status:** Design approved; awaiting implementation plan.

## Summary

Add a small Tkinter GUI to the existing `tracktune_signals_db` package that lets
a user ingest SigMF IQ captures into the signals database and browse what was
ingested, without using the CLI. All backend logic (SigMF pairing, NFM channel
detection via `scan_iq.py`, SQLite schema, racetrack tagging) already exists.
This spec covers only the GUI layer and the small additions needed to expose it.

## Goals

- Launch a desktop window with one command (`tracktune-db-gui`) and ingest
  all SigMF files in a folder into `tracktune_signals.db`, tagged to the
  correct racetrack (Tri-City Raceway or Kern Raceway today; extensible).
- See, in the same window, which captures are in the database for a given
  racetrack and which channels were detected in each capture.
- No separate server, no browser, no extra runtime dependencies beyond what
  the package already uses.

## Non-Goals

- Editing or deleting captures, channels, or locations from the GUI (beyond
  adding new racetracks).
- Replacing the `tracktune-db` CLI — the CLI remains the primary interface
  for interferer classification, research links, known-source CSV import, etc.
- Rewriting the Streamlit dashboard at `~/Documents/TrackTune/dashboard/`.
- Live capture control (that remains with the `da_demod` tooling).

## Architecture

### Module and entry point

A single new module `src/tracktune_signals_db/gui.py` plus a console-script
entry in `pyproject.toml`:

```toml
[project.scripts]
tracktune-db     = "tracktune_signals_db.cli:main"
tracktune-db-gui = "tracktune_signals_db.gui:main"
```

Launch:

```bash
tracktune-db-gui                    # uses $TRACKTUNE_DB_PATH or ./tracktune_signals.db
tracktune-db-gui --db path/to.db    # explicit
```

The GUI imports the existing Python API directly — no subprocess/CLI wrapping:

- `init_db`, `get_connection` from `.db`
- `ingest_capture`, `ingest_directory`, `ScanParams` from `.ingest`
- `Location`, `list_locations`, `add_location` from `.locations` (already exported)
- `resolve_pair`, `iter_meta_files` from `.pairing`

### Window layout

A single `Tk()` root with a header row (DB path + Change DB… button) and a
`ttk.Notebook` holding two tabs: **Ingest** and **Browse**.

```
┌─ TrackTune Signals DB ─────────────────────────────────┐
│  DB: /path/to/tracktune_signals.db       [Change DB…]  │
│  ┌─[Ingest]─[Browse]──────────────────────────────────┐│
│  │   (tab contents)                                   ││
│  └────────────────────────────────────────────────────┘│
└────────────────────────────────────────────────────────┘
```

### Class shape inside `gui.py`

- `App(tk.Tk)` — root window; owns `db_path: tk.StringVar`, builds notebook,
  wires the "ingest finished" → "browse refresh" signal.
- `IngestTab(ttk.Frame)` — file/folder pickers, racetrack dropdown +
  "+ Add racetrack", advanced-params pane, queue `Treeview`, log `Text`.
- `BrowseTab(ttk.Frame)` — racetrack filter, captures `Treeview`, channels
  `Treeview` below it.
- `AddLocationDialog(tk.Toplevel)` — tiny modal: name (required), optional
  lat / lon / notes. Exposes `AddLocationDialog.validate(...) -> (ok, msg)`
  as a class method for unit testing.
- `IngestWorker` — `threading.Thread` subclass; drains a work list,
  calls `ingest_capture()` per item, emits `ProgressEvent` instances into
  a `queue.Queue` consumed by the main thread via `root.after(100, ...)`.

## Ingest Tab — UI and Flow

```
┌─[Ingest]────────────────────────────────────────────────────────┐
│ Racetrack: [Tri-City Raceway  ▾]  [+ Add racetrack…]            │
│                                                                 │
│ [Add File…]  [Add Folder…]  [Clear queue]           [▶ Ingest]  │
│                                                                 │
│ ┌───────────────────────────────────────────────────────────┐   │
│ │ Status │ Meta file              │ Data file       │  Site │   │
│ ├────────┼────────────────────────┼─────────────────┼───────┤   │
│ │   ✓    │ bladerf_live_014.…-meta│ …-data (3.9 GB) │ Tri-C │   │
│ │   ⟳    │ bladerf_live_015.…-meta│ …-data (3.9 GB) │ Tri-C │   │
│ │   ⋯    │ bladerf_live_016.…-meta│ …-data (3.9 GB) │ Tri-C │   │
│ │   ✗    │ bladerf_live_017.…-meta│ (missing)       │ Tri-C │   │
│ └───────────────────────────────────────────────────────────┘   │
│                                                                 │
│ ▸ Advanced scan parameters                                      │
│                                                                 │
│ ┌─ Log ─────────────────────────────────────────────────────┐   │
│ │ [14:02:11] bladerf_live_014: 6 channels (461.0375, …)    ↑│   │
│ │ [14:02:49] bladerf_live_015: scanning 6 windows × 0.25s   │   │
│ │ [14:03:12]   scan_info: {peaks:12, kept:6, threshold:-45} │   │
│ │ [14:03:12] bladerf_live_015: 6 channels                  ↓│   │
│ └───────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

### Flow

1. **Racetrack dropdown** — populated from `SELECT id, name FROM locations ORDER BY name`.
   When empty, the dropdown shows a placeholder and Ingest is disabled.
2. **+ Add racetrack** — opens `AddLocationDialog`. On OK, inserts via
   `add_location()` and refreshes the dropdown, auto-selecting the new entry.
3. **Add File…** — `filedialog.askopenfilenames()` filtered to `*.sigmf-meta`.
   Each selection runs through `resolve_pair()` synchronously (metadata-only,
   cheap). Paired items are enqueued as `queued`; unpaired or malformed
   metadata items are enqueued as `error` with a short reason so the user
   still sees what was skipped.
4. **Add Folder…** — `filedialog.askdirectory()` → `iter_meta_files(root)`
   → same pair-validation → enqueue.
5. **Advanced pane** — a `ttk.Labelframe` collapsed by default, toggled by a
   `▸`/`▾` button (Tk has no native collapsible; pattern is ~15 lines of
   `grid` / `grid_remove`). Fields with defaults pre-filled:
   | Field | Default |
   |---|---|
   | `scan_window_sec`        | 0.25 |
   | `scan_windows`           | 6 |
   | `scan_threshold_dbfs`    | -45.0 |
   | `scan_min_separation_hz` | 10_000 |
   | `scan_min_hits`          | 2 |
   | `max_channels`           | 16 |
   Plus a "Reset defaults" button that restores the constructor defaults from
   `ScanParams`.
6. **▶ Ingest** — only enabled when queue has at least one `queued` row AND a
   racetrack is selected. Click:
   - Disables Add File / Add Folder / Clear.
   - Replaces itself with "Cancel remaining".
   - Starts `IngestWorker` against a snapshot of the current queue.
7. **Cancel remaining** — sets `IngestWorker._cancel` flag; in-flight item
   finishes to completion (IQ reads can't be safely interrupted mid-scan),
   then the worker exits. Unprocessed rows stay `queued` and the Ingest
   button returns so the user can resume.
8. **Double-click a row** — opens a modal showing:
   - For `✓` rows: the `scan_info` dict (peaks found, peaks kept, threshold
     used, windows analysed).
   - For `✗` rows: the full exception traceback.
9. **Clear queue** — removes all rows regardless of status. Disabled while
   the worker is running.

### Status column legend

| Symbol | Meaning |
|---|---|
| ⋯ | queued |
| ⟳ | scanning (animated via `root.after`) |
| ✓ | done — displays channel count |
| ✗ | error — displays short reason |

## Browse Tab — UI and Flow

```
┌─[Browse]────────────────────────────────────────────────────────┐
│ Racetrack: [All  ▾]    [↻ Refresh]              Rows: 18        │
│                                                                 │
│ ┌─ Captures ────────────────────────────────────────────────┐   │
│ │ Timestamp        │ Label         │ Site  │ Ctr │ SR │ Ch  │   │
│ ├──────────────────┼───────────────┼───────┼─────┼────┼─────┤   │
│ │ 2026-04-12 01:13 │ bladerf_live_…│ Tri-C │ 460 │ 38 │  6  │   │
│ │ 2026-04-12 01:14 │ bladerf_live_…│ Tri-C │ 460 │ 38 │  7  │   │
│ └───────────────────────────────────────────────────────────┘   │
│                                                                 │
│ ┌─ Channels for bladerf_live_015 ───────────────────────────┐   │
│ │ Channel │ Freq (MHz) │ Label       │ Source              │   │
│ ├─────────┼────────────┼─────────────┼─────────────────────┤   │
│ │ ch01    │ 461.0375   │ ch01        │ scan_iq             │   │
│ │ ch02    │ 461.5625   │ ch02        │ scan_iq             │   │
│ └───────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

### Flow

1. **Racetrack filter** — dropdown = `locations` + `All`. Changing it
   re-runs the captures query.
2. **Captures table** — columns: `timestamp`, `label`, `site`, `center_freq_mhz`,
   `sample_rate_msps`, `duration_sec`, `channel_count`. Sortable by clicking
   column headers. Selecting a row fires the channels query.
3. **Channels table** — columns: `channel_id`, `rf_freq_mhz`, `label`,
   `source`. Empty until a capture is selected.
4. **↻ Refresh** — reruns both queries. Also called automatically when
   `IngestTab` emits a `QueueFinished` event (the `App` wires this).
5. **Right-click context menu on a capture** — `Copy capture ID` and
   `Open meta file location` (opens enclosing folder via `xdg-open` on
   Linux, `os.startfile` on Windows, `open` on macOS).
6. **Read-only** — no edit, no delete. Users wanting those go to the CLI or
   `sqlite3` directly.

### Queries

```sql
-- captures list (site_id NULL = "All")
SELECT c.id, c.timestamp, c.label, l.name AS site,
       c.center_freq_mhz, c.sample_rate_msps, c.duration_sec,
       (SELECT COUNT(*) FROM channels ch WHERE ch.capture_id = c.id) AS channel_count
FROM captures c
LEFT JOIN locations l ON l.id = c.location_id
WHERE (:site_id IS NULL OR c.location_id = :site_id)
ORDER BY c.timestamp DESC;

-- channels for one capture
SELECT channel_id, rf_freq_mhz, label, source
FROM channels WHERE capture_id = :cap_id ORDER BY rf_freq_hz;
```

The channel-count subquery is per-row but with ≤ hundreds of captures and
the existing `idx_channels_capture` index it's microseconds. Pre-aggregating
into a view is unnecessary until scale changes.

## Threading Model

One background `IngestWorker` thread, owned by `IngestTab`.

- **Main thread:** every widget interaction. Never calls `ingest_capture()`.
- **Worker thread:** serial drain over the queue snapshot; one `ingest_capture()`
  call per item; emits `ProgressEvent` into `queue.Queue`.
- **Bridge:** `root.after(100, self._drain_events)` on the main thread drains
  events and updates widgets.
- **Cancel:** `threading.Event`; checked *between* items only. In-flight IQ
  scan always finishes.
- **DB connections:** the worker opens its own `sqlite3.Connection` (SQLite
  connections are not thread-safe). Main thread holds a separate connection
  for Browse queries. Existing `PRAGMA journal_mode=WAL` (in `db.py`) lets
  reader + writer coexist without locking.
- **Event types:**
  - `ItemStarted(row_id)` → flip row status to `scanning`.
  - `ItemDone(row_id, channels_detected, scan_info)` → flip to `✓`,
    append log line.
  - `ItemError(row_id, exception_text)` → flip to `✗`, append log line.
  - `QueueFinished(total, ok, errors)` → re-enable buttons, emit a summary
    log line, signal `App` to refresh `BrowseTab`.

`IngestWorker.__init__` accepts `ingest_fn=ingest_capture` so tests can
substitute a fake — this is the single most important testability seam.

## Error Handling

| Failure | Caught at | User sees |
|---|---|---|
| Meta has no paired `.sigmf-data` | enqueue (`resolve_pair`) | row `✗` reason `missing .sigmf-data` |
| Meta JSON malformed | enqueue | row `✗` reason `invalid SigMF metadata` |
| `scan_iq.py` not locatable | worker startup (`_load_scan_iq`) | blocking `messagebox.showerror` with `TRACKTUNE_SCAN_IQ_PATH` hint; Ingest button re-enabled |
| IQ scan raises mid-file | worker try/except around `ingest_capture()` | that row `✗` with `str(e)`; double-click for traceback; worker continues to next item |
| DB path invalid / unwritable | `get_connection()` at startup or Change DB | `messagebox.showerror`; app remains on previous DB |
| No racetrack selected when Ingest clicked | `_on_ingest_clicked` guard | `messagebox.showwarning("Select a racetrack first")` |
| Empty queue when Ingest clicked | button stays disabled | — |
| Duplicate re-ingest of same file | not an error — existing schema UPSERTS on capture id (SHA1 of meta path) and DELETEs + re-INSERTs channels | row goes `queued → ✓`, Browse count unchanged |

No silent failures — every error surfaces either in the row status or a
message box.

## Testing

### Unit tests (new files)

- **`tests/test_gui_smoke.py`** — `import tracktune_signals_db.gui` must
  succeed headlessly. Tk import stays inside `App.__init__` so the module
  itself is import-safe under pytest with no `DISPLAY`.
- **`tests/test_ingest_worker.py`** — exercises `IngestWorker` with a fake
  `ingest_fn`. Cases:
  - Serial drain: 3 queued items → 3 `ItemStarted` + 3 `ItemDone` events in
    order; no overlap.
  - Cancel between items: set flag after item 1 → items 2 and 3 stay queued,
    `QueueFinished` fires with `total=1`.
  - Error on one item: fake raises on item 2 → events for 1 (`Done`), 2
    (`Error`), 3 (`Done`); queue completes.
  - Every item emits exactly one terminal event.
- **`tests/test_add_location_dialog.py`** — calls `AddLocationDialog.validate`
  directly. Empty name rejected; valid name accepted; lat/lon outside ±90 /
  ±180 rejected with a message.

### Manual acceptance checklist

1. Empty DB → launch GUI → "+ Add racetrack…" → add `Tri-City Raceway` →
   appears in dropdown and is auto-selected.
2. **Add Folder** on `~/Documents/TrackTune/TrackTune_iq/` → 18 rows appear
   in the queue, all paired, all `⋯ queued`.
3. Click Ingest → rows transition `⋯ → ⟳ → ✓ N channels`; log populates
   per file. Cancel halfway → remaining rows stay `⋯`, Ingest button returns.
   Click Ingest again → resumes from the remaining rows.
4. Switch to Browse → 18 captures visible, filter `Tri-City Raceway` → 18,
   filter `Kern Raceway` → 0. Click a capture → channels table populates.
5. Re-run Ingest on the same folder → rows go `⋯ → ✓`; Browse still shows
   18 captures (no duplicates — schema idempotency verified end-to-end).

## Files Touched

| Path | Action |
|---|---|
| `src/tracktune_signals_db/gui.py` | NEW — entire GUI module |
| `pyproject.toml` | ADD — `tracktune-db-gui` console script |
| `tests/test_gui_smoke.py` | NEW |
| `tests/test_ingest_worker.py` | NEW |
| `tests/test_add_location_dialog.py` | NEW |
| `README.md` | UPDATE — short "GUI" section pointing at `tracktune-db-gui` |
| `USAGE.md` | UPDATE — mention the GUI as an alternative to steps 4–5 of the Typical Workflow |

No changes to `db.py` schema, `ingest.py`, `pairing.py`, or `scan_iq.py`.

## Open Questions / Deferred

- **Platform packaging** — not in scope. `pip install -e .` + system Tk is
  the install path (Tk ships with Python on macOS/Windows; on Linux it's
  `apt install python3-tk`).
- **Interferer classification from the GUI** — deferred (scope decision in
  Q2: Browse is read-only for the captures/channels tables).
- **Streamlit port** — not planned. If desired later, the same package API
  could be wrapped in a Streamlit page without touching the CLI or Tk GUI.
