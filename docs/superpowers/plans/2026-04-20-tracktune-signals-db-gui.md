# TrackTune Signals DB — Ingest GUI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a small Tkinter GUI (`tracktune-db-gui`) that lets a user ingest SigMF IQ captures into `tracktune_signals.db`, tagged per racetrack, and browse what was ingested — without touching the CLI.

**Architecture:** Single new module `src/tracktune_signals_db/gui.py` using `tk.Tk` + `ttk.Notebook` with two tabs (Ingest / Browse). A background `IngestWorker` thread serially calls the existing `ingest_capture()` API and posts progress events to a `queue.Queue` drained by `root.after(...)` on the main thread. No schema changes; no changes to `ingest.py`, `pairing.py`, `db.py`, `locations.py`, `scan_iq.py`.

**Tech Stack:** Python 3.10+, Tkinter (stdlib), `threading` + `queue` (stdlib), `pytest` (new dev dep). Package being modified: `tracktune_signals_db` at `/home/apexia/Documents/TrackTune/tracktune_signals_db/`.

**Spec:** `docs/superpowers/specs/2026-04-20-tracktune-signals-db-gui-design.md`

**Prerequisite (one-time, done manually before Task 1):**

```bash
cd /home/apexia/Documents/TrackTune/tracktune_signals_db
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
# Linux only — Tk is usually not bundled with system python:
sudo apt install -y python3-tk    # Debian/Ubuntu
```

All file paths below are relative to `/home/apexia/Documents/TrackTune/tracktune_signals_db/`.

---

## File Structure

| File | Responsibility | Status |
|---|---|---|
| `src/tracktune_signals_db/gui.py` | Entire GUI module: `App`, `IngestTab`, `BrowseTab`, `AddLocationDialog`, `IngestWorker`, `main()` | NEW |
| `pyproject.toml` | Add `tracktune-db-gui` console script + `[project.optional-dependencies] test = ["pytest"]` | MODIFY |
| `tests/__init__.py` | Empty — marks tests as a package | NEW |
| `tests/conftest.py` | Shared pytest fixtures: temp DB, seeded locations | NEW |
| `tests/test_ingest_worker.py` | Unit tests for `IngestWorker` with injected `ingest_fn` | NEW |
| `tests/test_add_location_dialog.py` | Unit tests for `AddLocationDialog.validate()` class method | NEW |
| `tests/test_gui_smoke.py` | Headless `import tracktune_signals_db.gui` check | NEW |
| `README.md` | Append "GUI" section pointing at `tracktune-db-gui` | MODIFY |
| `USAGE.md` | Append GUI subsection under Ingest | MODIFY |

---

## Task 1: Scaffold test infrastructure

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Modify: `pyproject.toml`

- [x] **Step 1: Create the empty tests package marker**

File: `tests/__init__.py`

```python
```

(Empty file — zero bytes.)

- [x] **Step 2: Add pytest as an optional-dependencies group and confirm test discovery**

Modify `pyproject.toml`. Full new contents:

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "tracktune-signals-db"
version = "0.1.0"
description = "Catalog NFM signals captured at the raceway and flag interferer candidates."
requires-python = ">=3.10"
dependencies = ["numpy>=1.23"]

[project.optional-dependencies]
test = ["pytest>=7"]

[project.scripts]
tracktune-db     = "tracktune_signals_db.cli:main"
tracktune-db-gui = "tracktune_signals_db.gui:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [x] **Step 3: Create shared test fixtures**

File: `tests/conftest.py`

```python
"""Shared pytest fixtures for tracktune_signals_db tests."""
from __future__ import annotations

import pytest

from tracktune_signals_db import (
    Location,
    add_location,
    get_connection,
    init_db,
)


@pytest.fixture
def db_path(tmp_path):
    """Return a path to a fresh, initialized SQLite database."""
    path = tmp_path / "tracktune_signals.db"
    init_db(db_path=path)
    return path


@pytest.fixture
def seeded_db_path(db_path):
    """A DB with two racetracks pre-registered."""
    add_location(Location(name="Tri-City Raceway"), db_path=db_path)
    add_location(Location(name="Kern Raceway"), db_path=db_path)
    return db_path
```

- [x] **Step 4: Install test deps and confirm pytest discovers zero tests**

```bash
pip install -e ".[test]"
pytest -q
```

Expected output: `no tests ran` (exit 5 is OK — no tests exist yet).

- [x] **Step 5: Commit**

```bash
git add tests/__init__.py tests/conftest.py pyproject.toml
git commit -m "test: scaffold pytest infra with shared DB fixtures"
```

---

## Task 2: Create import-safe empty `gui.py` skeleton

**Files:**
- Create: `src/tracktune_signals_db/gui.py`
- Create: `tests/test_gui_smoke.py`

- [x] **Step 1: Write the failing smoke test**

File: `tests/test_gui_smoke.py`

```python
"""Headless sanity check — the GUI module must be importable without a display."""
from __future__ import annotations


def test_gui_module_imports():
    """Importing must not instantiate any Tk widget (no DISPLAY needed)."""
    import tracktune_signals_db.gui as gui  # noqa: F401

    assert hasattr(gui, "main")
```

- [x] **Step 2: Run the test to verify it fails**

```bash
pytest tests/test_gui_smoke.py -v
```

Expected: `ModuleNotFoundError: No module named 'tracktune_signals_db.gui'`.

- [x] **Step 3: Create the minimal module that passes**

File: `src/tracktune_signals_db/gui.py`

```python
"""Tkinter GUI for TrackTune Signals DB — ingest + browse."""
from __future__ import annotations

import argparse
import tkinter as tk
from tkinter import ttk


def main() -> None:
    parser = argparse.ArgumentParser(prog="tracktune-db-gui")
    parser.add_argument("--db", help="Path to tracktune_signals.db")
    args = parser.parse_args()
    # App wiring comes in later tasks.
    raise NotImplementedError("GUI not yet wired — implementation in progress.")


if __name__ == "__main__":
    main()
```

- [x] **Step 4: Run the smoke test to verify it passes**

```bash
pytest tests/test_gui_smoke.py -v
```

Expected: `1 passed`.

- [x] **Step 5: Commit**

```bash
git add src/tracktune_signals_db/gui.py tests/test_gui_smoke.py
git commit -m "feat(gui): add import-safe gui.py skeleton with main() stub"
```

---

## Task 3: Progress-event value classes

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`
- Create: `tests/test_ingest_worker.py`

These are pure data classes consumed by `IngestWorker` and `IngestTab`. Defining them first lets later tests reference them.

- [x] **Step 1: Write the failing test for event construction**

File: `tests/test_ingest_worker.py`

```python
"""Unit tests for IngestWorker + progress events."""
from __future__ import annotations

import pytest

from tracktune_signals_db.gui import (
    ItemDone,
    ItemError,
    ItemStarted,
    QueueFinished,
)


def test_item_started_holds_row_id():
    evt = ItemStarted(row_id="r1")
    assert evt.row_id == "r1"


def test_item_done_holds_channels_and_scan_info():
    evt = ItemDone(row_id="r1", channels_detected=6, scan_info={"peaks": 12})
    assert evt.channels_detected == 6
    assert evt.scan_info == {"peaks": 12}


def test_item_error_holds_message():
    evt = ItemError(row_id="r1", message="boom")
    assert evt.message == "boom"


def test_queue_finished_holds_totals():
    evt = QueueFinished(total=3, ok=2, errors=1)
    assert (evt.total, evt.ok, evt.errors) == (3, 2, 1)
```

- [x] **Step 2: Run the test to verify it fails**

```bash
pytest tests/test_ingest_worker.py -v
```

Expected: `ImportError: cannot import name 'ItemStarted'`.

- [x] **Step 3: Add event dataclasses to `gui.py`**

In `src/tracktune_signals_db/gui.py`, replace the current contents with:

```python
"""Tkinter GUI for TrackTune Signals DB — ingest + browse."""
from __future__ import annotations

import argparse
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk


# ---------------------------------------------------------------------------
# Progress events — emitted by IngestWorker, consumed by IngestTab.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ItemStarted:
    row_id: str


@dataclass(frozen=True)
class ItemDone:
    row_id: str
    channels_detected: int
    scan_info: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ItemError:
    row_id: str
    message: str


@dataclass(frozen=True)
class QueueFinished:
    total: int
    ok: int
    errors: int


def main() -> None:
    parser = argparse.ArgumentParser(prog="tracktune-db-gui")
    parser.add_argument("--db", help="Path to tracktune_signals.db")
    args = parser.parse_args()
    raise NotImplementedError("GUI not yet wired — implementation in progress.")


if __name__ == "__main__":
    main()
```

- [x] **Step 4: Run the tests to verify they pass**

```bash
pytest tests/test_ingest_worker.py -v
```

Expected: `4 passed`.

- [x] **Step 5: Commit**

```bash
git add src/tracktune_signals_db/gui.py tests/test_ingest_worker.py
git commit -m "feat(gui): add progress event dataclasses"
```

---

## Task 4: `IngestWorker` — serial drain with injected `ingest_fn`

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`
- Modify: `tests/test_ingest_worker.py`

This is the most-testable piece of the GUI: a threaded serial drain that calls `ingest_capture()` per item and emits events. Injecting `ingest_fn` through the constructor means tests never need real SigMF files.

- [x] **Step 1: Append three worker tests**

Append to `tests/test_ingest_worker.py`:

```python
import queue
import threading
import time

from tracktune_signals_db.gui import (
    IngestWorker,
    WorkItem,
)


def _drain(evt_queue, expected_count, timeout=5.0):
    """Pull ``expected_count`` events (or fewer if the worker finishes)."""
    events = []
    deadline = time.monotonic() + timeout
    while len(events) < expected_count and time.monotonic() < deadline:
        try:
            events.append(evt_queue.get(timeout=0.1))
        except queue.Empty:
            continue
    return events


def test_worker_drains_items_serially_and_emits_events():
    evt_queue: queue.Queue = queue.Queue()
    items = [
        WorkItem(row_id=f"r{i}", meta_path=f"/fake/m{i}.sigmf-meta", site="Kern")
        for i in range(3)
    ]

    def fake_ingest(meta_path, *, site, scan):  # matches ingest_capture signature subset
        return {"channels_detected": 2, "scan_info": {"peaks": 5}}

    worker = IngestWorker(items=items, ingest_fn=fake_ingest, event_queue=evt_queue)
    worker.start()
    worker.join(timeout=5.0)

    evts = _drain(evt_queue, expected_count=7)  # 3 Started + 3 Done + 1 Finished
    assert [type(e).__name__ for e in evts] == [
        "ItemStarted", "ItemDone",
        "ItemStarted", "ItemDone",
        "ItemStarted", "ItemDone",
        "QueueFinished",
    ]
    assert evts[-1].total == 3
    assert evts[-1].ok == 3
    assert evts[-1].errors == 0


def test_worker_continues_past_errors():
    evt_queue: queue.Queue = queue.Queue()
    items = [
        WorkItem(row_id="r0", meta_path="/fake/a", site="K"),
        WorkItem(row_id="r1", meta_path="/fake/b", site="K"),
        WorkItem(row_id="r2", meta_path="/fake/c", site="K"),
    ]

    def fake_ingest(meta_path, *, site, scan):
        if meta_path == "/fake/b":
            raise RuntimeError("boom")
        return {"channels_detected": 1, "scan_info": {}}

    worker = IngestWorker(items=items, ingest_fn=fake_ingest, event_queue=evt_queue)
    worker.start()
    worker.join(timeout=5.0)

    evts = _drain(evt_queue, expected_count=7)
    kinds = [type(e).__name__ for e in evts]
    assert kinds == [
        "ItemStarted", "ItemDone",
        "ItemStarted", "ItemError",
        "ItemStarted", "ItemDone",
        "QueueFinished",
    ]
    assert evts[-1].ok == 2
    assert evts[-1].errors == 1


def test_worker_respects_cancel_between_items():
    evt_queue: queue.Queue = queue.Queue()
    items = [
        WorkItem(row_id=f"r{i}", meta_path=f"/fake/{i}", site="K") for i in range(5)
    ]
    cancel_after = threading.Event()

    def fake_ingest(meta_path, *, site, scan):
        # Signal cancel after the first item finishes — subsequent items must be skipped.
        if meta_path == "/fake/0":
            cancel_after.set()
        return {"channels_detected": 0, "scan_info": {}}

    worker = IngestWorker(items=items, ingest_fn=fake_ingest, event_queue=evt_queue)

    def watch_and_cancel():
        cancel_after.wait(timeout=2.0)
        worker.cancel()

    threading.Thread(target=watch_and_cancel, daemon=True).start()

    worker.start()
    worker.join(timeout=5.0)

    evts = _drain(evt_queue, expected_count=3)  # Started + Done + Finished
    kinds = [type(e).__name__ for e in evts]
    assert kinds == ["ItemStarted", "ItemDone", "QueueFinished"]
    assert evts[-1].total == 1  # only one completed before cancel
```

- [x] **Step 2: Run the new tests to verify they fail**

```bash
pytest tests/test_ingest_worker.py -v
```

Expected: `ImportError: cannot import name 'IngestWorker'`.

- [x] **Step 3: Implement `WorkItem` and `IngestWorker`**

In `src/tracktune_signals_db/gui.py`, add these imports to the existing import block:

```python
import queue
import threading
import traceback
from pathlib import Path
from typing import Any, Callable
```

Then append the following classes *before* the `main()` function:

```python
@dataclass(frozen=True)
class WorkItem:
    """One queued ingest job — a row in the Ingest tab's queue table."""

    row_id: str
    meta_path: str
    site: str | None
    iq_data_override: str | None = None


IngestFn = Callable[..., dict[str, Any]]


class IngestWorker(threading.Thread):
    """Serial drain over a list of WorkItems; emits events for UI feedback.

    Parameters
    ----------
    items:
        Snapshot of work. The worker will not observe later mutations to this
        list — callers should pass a fresh list each run.
    ingest_fn:
        Callable matching ``ingest_capture(meta_path, *, site, scan, db_path)``
        (db_path is optional). Returns a dict with at least
        ``channels_detected`` and ``scan_info``. Injected so tests can swap
        in a fake.
    event_queue:
        A ``queue.Queue`` the main thread drains via ``root.after``.
    scan:
        ``ScanParams`` instance forwarded to ``ingest_fn``. Optional.
    db_path:
        Optional DB override forwarded to ``ingest_fn``.
    """

    def __init__(
        self,
        *,
        items: list[WorkItem],
        ingest_fn: IngestFn,
        event_queue: queue.Queue,
        scan: Any = None,
        db_path: Path | str | None = None,
    ) -> None:
        super().__init__(daemon=True)
        self._items = list(items)
        self._ingest_fn = ingest_fn
        self._events = event_queue
        self._scan = scan
        self._db_path = db_path
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        total = 0
        ok = 0
        errors = 0
        for item in self._items:
            if self._cancel.is_set():
                break
            total += 1
            self._events.put(ItemStarted(row_id=item.row_id))
            try:
                kwargs: dict[str, Any] = {"site": item.site, "scan": self._scan}
                if self._db_path is not None:
                    kwargs["db_path"] = self._db_path
                if item.iq_data_override:
                    kwargs["iq_data_override"] = item.iq_data_override
                result = self._ingest_fn(item.meta_path, **kwargs)
                self._events.put(
                    ItemDone(
                        row_id=item.row_id,
                        channels_detected=int(result.get("channels_detected", 0)),
                        scan_info=result.get("scan_info") or {},
                    )
                )
                ok += 1
            except Exception as exc:  # noqa: BLE001 — we surface any failure
                self._events.put(
                    ItemError(
                        row_id=item.row_id,
                        message=f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}",
                    )
                )
                errors += 1

        self._events.put(QueueFinished(total=total, ok=ok, errors=errors))
```

- [x] **Step 4: Run the worker tests to verify they pass**

```bash
pytest tests/test_ingest_worker.py -v
```

Expected: `7 passed`.

- [x] **Step 5: Commit**

```bash
git add src/tracktune_signals_db/gui.py tests/test_ingest_worker.py
git commit -m "feat(gui): add IngestWorker background drain with injectable ingest_fn"
```

---

## Task 5: `AddLocationDialog.validate()` — pure validation

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`
- Create: `tests/test_add_location_dialog.py`

Separate the validation rules from the Tk dialog itself so they can be unit tested without opening a window.

- [x] **Step 1: Write the failing validation tests**

File: `tests/test_add_location_dialog.py`

```python
"""Unit tests for AddLocationDialog.validate — the pure validation seam."""
from __future__ import annotations

from tracktune_signals_db.gui import AddLocationDialog


def test_name_required():
    ok, msg = AddLocationDialog.validate(name="", lat=None, lon=None, notes=None)
    assert not ok
    assert "name" in msg.lower()


def test_valid_name_only_accepted():
    ok, msg = AddLocationDialog.validate(
        name="Tri-City Raceway", lat=None, lon=None, notes=None
    )
    assert ok, msg
    assert msg == ""


def test_lat_out_of_range_rejected():
    ok, msg = AddLocationDialog.validate(
        name="X", lat=95.0, lon=0.0, notes=None
    )
    assert not ok
    assert "lat" in msg.lower()


def test_lon_out_of_range_rejected():
    ok, msg = AddLocationDialog.validate(
        name="X", lat=0.0, lon=-200.0, notes=None
    )
    assert not ok
    assert "lon" in msg.lower()


def test_valid_with_all_fields_accepted():
    ok, msg = AddLocationDialog.validate(
        name="Kern Raceway", lat=35.272, lon=-118.954, notes="test track"
    )
    assert ok, msg
```

- [x] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_add_location_dialog.py -v
```

Expected: `ImportError: cannot import name 'AddLocationDialog'`.

- [x] **Step 3: Add `AddLocationDialog` skeleton with `validate()` classmethod**

Append to `src/tracktune_signals_db/gui.py` (before `main()`):

```python
class AddLocationDialog(tk.Toplevel):
    """Modal for adding a new racetrack (locations table entry).

    The window is built in ``__init__``; the ``validate`` classmethod is the
    pure rule engine and is intentionally independent of the widget so tests
    can exercise it without a display.
    """

    def __init__(self, parent: tk.Misc, *, on_submit):
        super().__init__(parent)
        self.title("Add Racetrack")
        self.transient(parent)
        self.grab_set()
        self._on_submit = on_submit
        self._build()

    def _build(self) -> None:
        frm = ttk.Frame(self, padding=12)
        frm.grid(sticky="nsew")
        self.columnconfigure(0, weight=1)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Name *").grid(row=0, column=0, sticky="e", padx=4, pady=4)
        self._name = ttk.Entry(frm)
        self._name.grid(row=0, column=1, sticky="ew", padx=4, pady=4)
        self._name.focus_set()

        ttk.Label(frm, text="Latitude").grid(row=1, column=0, sticky="e", padx=4, pady=4)
        self._lat = ttk.Entry(frm)
        self._lat.grid(row=1, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(frm, text="Longitude").grid(row=2, column=0, sticky="e", padx=4, pady=4)
        self._lon = ttk.Entry(frm)
        self._lon.grid(row=2, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(frm, text="Notes").grid(row=3, column=0, sticky="ne", padx=4, pady=4)
        self._notes = tk.Text(frm, height=3, width=32)
        self._notes.grid(row=3, column=1, sticky="ew", padx=4, pady=4)

        self._error = ttk.Label(frm, foreground="red")
        self._error.grid(row=4, column=0, columnspan=2, sticky="w", padx=4)

        btns = ttk.Frame(frm)
        btns.grid(row=5, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btns, text="Add", command=self._submit).pack(side="right")

    @classmethod
    def validate(
        cls,
        *,
        name: str | None,
        lat: float | None,
        lon: float | None,
        notes: str | None,
    ) -> tuple[bool, str]:
        if not name or not name.strip():
            return False, "Name is required."
        if lat is not None and not (-90.0 <= lat <= 90.0):
            return False, "Latitude must be between -90 and 90."
        if lon is not None and not (-180.0 <= lon <= 180.0):
            return False, "Longitude must be between -180 and 180."
        return True, ""

    @staticmethod
    def _parse_float(raw: str) -> float | None:
        raw = raw.strip()
        if not raw:
            return None
        return float(raw)

    def _submit(self) -> None:
        name = self._name.get().strip()
        try:
            lat = self._parse_float(self._lat.get())
            lon = self._parse_float(self._lon.get())
        except ValueError:
            self._error.configure(text="Latitude and Longitude must be numeric.")
            return
        notes = self._notes.get("1.0", "end").strip() or None

        ok, msg = self.validate(name=name, lat=lat, lon=lon, notes=notes)
        if not ok:
            self._error.configure(text=msg)
            return

        self._on_submit(name=name, lat=lat, lon=lon, notes=notes)
        self.destroy()
```

- [x] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_add_location_dialog.py -v
```

Expected: `5 passed`.

- [x] **Step 5: Commit**

```bash
git add src/tracktune_signals_db/gui.py tests/test_add_location_dialog.py
git commit -m "feat(gui): add AddLocationDialog with pure validate() classmethod"
```

---

## Task 6: `App` root window + DB header

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`

No test — this is a pure Tk widget assembly that only makes sense visually. The smoke test in Task 2 keeps verifying the module imports cleanly.

- [x] **Step 1: Implement the `App` class**

Append to `src/tracktune_signals_db/gui.py` (before `main()`):

```python
from tkinter import filedialog, messagebox

from .db import DEFAULT_DB_PATH, get_connection, init_db


class App(tk.Tk):
    """Root window: DB path header + notebook with Ingest / Browse tabs."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        super().__init__()
        self.title("TrackTune Signals DB")
        self.geometry("1000x650")

        resolved = Path(db_path) if db_path else Path(DEFAULT_DB_PATH)
        self.db_path_var = tk.StringVar(value=str(resolved))

        # Ensure the DB exists and has the schema (idempotent).
        init_db(db_path=resolved)

        self._build_header()
        self._build_notebook()

    # --- widget construction ------------------------------------------------

    def _build_header(self) -> None:
        header = ttk.Frame(self, padding=(12, 8))
        header.pack(side="top", fill="x")
        ttk.Label(header, text="DB:").pack(side="left")
        ttk.Label(header, textvariable=self.db_path_var, foreground="#444").pack(
            side="left", padx=6
        )
        ttk.Button(header, text="Change DB…", command=self._on_change_db).pack(
            side="right"
        )
        ttk.Separator(self, orient="horizontal").pack(side="top", fill="x")

    def _build_notebook(self) -> None:
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill="both", expand=True, padx=12, pady=12)

        self.ingest_tab = IngestTab(self._notebook, app=self)
        self.browse_tab = BrowseTab(self._notebook, app=self)
        self._notebook.add(self.ingest_tab, text="Ingest")
        self._notebook.add(self.browse_tab, text="Browse")

    # --- actions ------------------------------------------------------------

    def _on_change_db(self) -> None:
        initial = Path(self.db_path_var.get()).parent
        chosen = filedialog.asksaveasfilename(
            title="Select or create a tracktune_signals.db",
            initialdir=str(initial),
            initialfile="tracktune_signals.db",
            defaultextension=".db",
            confirmoverwrite=False,
        )
        if not chosen:
            return
        try:
            init_db(db_path=chosen)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Invalid DB", f"Could not open {chosen}:\n{exc}")
            return
        self.db_path_var.set(chosen)
        self.ingest_tab.on_db_changed()
        self.browse_tab.on_db_changed()

    # --- cross-tab signals --------------------------------------------------

    def on_ingest_finished(self, summary: QueueFinished) -> None:
        """Called by IngestTab when a batch completes — refreshes Browse."""
        self.browse_tab.refresh()
```

- [x] **Step 2: Update `main()` to launch the window**

Replace the existing `main()` at the bottom of the file with:

```python
def main() -> None:
    parser = argparse.ArgumentParser(prog="tracktune-db-gui")
    parser.add_argument("--db", help="Path to tracktune_signals.db")
    args = parser.parse_args()
    app = App(db_path=args.db)
    app.mainloop()


if __name__ == "__main__":
    main()
```

Note: `IngestTab` and `BrowseTab` are referenced but not yet defined — Tasks 7 and 10 implement them. Temporarily stub them so the smoke test keeps passing.

Also append, *before* the `App` class definition:

```python
class IngestTab(ttk.Frame):
    """Ingest tab — stub, filled in by Task 7."""

    def __init__(self, parent, *, app: "App") -> None:
        super().__init__(parent)
        self.app = app

    def on_db_changed(self) -> None:
        pass


class BrowseTab(ttk.Frame):
    """Browse tab — stub, filled in by Task 10."""

    def __init__(self, parent, *, app: "App") -> None:
        super().__init__(parent)
        self.app = app

    def on_db_changed(self) -> None:
        pass

    def refresh(self) -> None:
        pass
```

- [x] **Step 3: Verify smoke test still passes and module imports cleanly**

```bash
pytest tests/test_gui_smoke.py tests/test_ingest_worker.py tests/test_add_location_dialog.py -v
```

Expected: all prior tests still pass (1 + 7 + 5 = 13 passed).

- [x] **Step 4: Visually confirm the window opens (manual)**

```bash
tracktune-db-gui --db /tmp/tt_gui_smoke.db
```

Expected: a window titled "TrackTune Signals DB" opens with a header row showing the DB path and two empty tabs labelled "Ingest" and "Browse". Close the window (× button) to exit.

- [x] **Step 5: Commit**

```bash
git add src/tracktune_signals_db/gui.py
git commit -m "feat(gui): add App root window with DB header and notebook shell"
```

---

## Task 7: `IngestTab` — widgets and pickers (no worker yet)

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`

Build the full UI but wire the "Ingest" button to a no-op stub. The worker wiring lands in Task 8.

- [x] **Step 1: Replace the `IngestTab` stub with the full implementation**

In `src/tracktune_signals_db/gui.py`, remove the `IngestTab` stub class and replace it with:

```python
import uuid

from .ingest import ScanParams
from .locations import Location, add_location, list_locations
from .pairing import SigMFPairingError, iter_meta_files, resolve_pair


_STATUS_QUEUED = "⋯ queued"
_STATUS_SCANNING = "⟳ scanning"
_STATUS_DONE = "✓"
_STATUS_ERROR = "✗"


class IngestTab(ttk.Frame):
    """Ingest tab: racetrack picker, file/folder selection, queue, advanced
    scan parameters, live log."""

    def __init__(self, parent, *, app: "App") -> None:
        super().__init__(parent)
        self.app = app
        self._advanced_visible = False
        self._worker = None  # type: ignore[var-annotated]
        self._events: queue.Queue = queue.Queue()
        # row_id -> raw scan_info / error traceback for the detail modal
        self._row_detail: dict[str, str] = {}

        self._build()
        self._refresh_sites()

    # ---- construction -----------------------------------------------------

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self.rowconfigure(4, weight=1)

        self._build_site_row()
        self._build_action_row()
        self._build_queue_table()
        self._build_advanced_pane()
        self._build_log_pane()

    def _build_site_row(self) -> None:
        row = ttk.Frame(self)
        row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(row, text="Racetrack:").pack(side="left")
        self._site_var = tk.StringVar()
        self._site_combo = ttk.Combobox(
            row, textvariable=self._site_var, state="readonly", width=30
        )
        self._site_combo.pack(side="left", padx=6)
        ttk.Button(row, text="+ Add racetrack…", command=self._on_add_racetrack).pack(
            side="left", padx=6
        )

    def _build_action_row(self) -> None:
        row = ttk.Frame(self)
        row.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(row, text="Add File…", command=self._on_add_file).pack(side="left")
        ttk.Button(row, text="Add Folder…", command=self._on_add_folder).pack(
            side="left", padx=6
        )
        self._clear_btn = ttk.Button(row, text="Clear queue", command=self._on_clear)
        self._clear_btn.pack(side="left", padx=6)

        self._ingest_btn = ttk.Button(
            row, text="▶ Ingest", command=self._on_ingest_clicked
        )
        self._ingest_btn.pack(side="right")

    def _build_queue_table(self) -> None:
        cols = ("status", "meta", "data", "site")
        self._tree = ttk.Treeview(self, columns=cols, show="headings", height=10)
        self._tree.grid(row=2, column=0, sticky="nsew")
        self._tree.heading("status", text="Status")
        self._tree.heading("meta", text="Meta file")
        self._tree.heading("data", text="Data file")
        self._tree.heading("site", text="Site")
        self._tree.column("status", width=110, anchor="w")
        self._tree.column("meta", width=320, anchor="w")
        self._tree.column("data", width=320, anchor="w")
        self._tree.column("site", width=140, anchor="w")
        self._tree.bind("<Double-1>", self._on_row_double_click)

    def _build_advanced_pane(self) -> None:
        self._adv_toggle = ttk.Button(
            self, text="▸ Advanced scan parameters", command=self._toggle_advanced
        )
        self._adv_toggle.grid(row=3, column=0, sticky="w", pady=(8, 0))

        self._adv_frame = ttk.Labelframe(self, text="Advanced")
        # Initially hidden.
        defaults = ScanParams()
        self._adv_vars: dict[str, tk.StringVar] = {}
        specs = [
            ("scan_window_sec", defaults.scan_window_sec),
            ("scan_windows", defaults.scan_windows),
            ("scan_threshold_dbfs", defaults.scan_threshold_dbfs),
            ("scan_min_separation_hz", defaults.scan_min_separation_hz),
            ("scan_min_hits", defaults.scan_min_hits),
            ("max_channels", defaults.max_channels),
        ]
        for i, (name, default) in enumerate(specs):
            ttk.Label(self._adv_frame, text=name).grid(
                row=i, column=0, sticky="e", padx=4, pady=2
            )
            var = tk.StringVar(value=str(default))
            ttk.Entry(self._adv_frame, textvariable=var, width=16).grid(
                row=i, column=1, sticky="w", padx=4, pady=2
            )
            self._adv_vars[name] = var
        ttk.Button(
            self._adv_frame, text="Reset defaults", command=self._reset_advanced
        ).grid(row=len(specs), column=1, sticky="w", padx=4, pady=4)

    def _build_log_pane(self) -> None:
        frm = ttk.Labelframe(self, text="Log")
        frm.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(0, weight=1)
        self._log = tk.Text(frm, height=8, state="disabled", wrap="none")
        self._log.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self._log.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._log.configure(yscrollcommand=sb.set)

    # ---- state helpers ----------------------------------------------------

    def on_db_changed(self) -> None:
        self._refresh_sites()

    def _refresh_sites(self) -> None:
        rows = list_locations(db_path=self.app.db_path_var.get())
        names = [r["name"] for r in rows]
        self._site_combo["values"] = names
        if names and not self._site_var.get():
            self._site_var.set(names[0])
        elif not names:
            self._site_var.set("")

    def _toggle_advanced(self) -> None:
        if self._advanced_visible:
            self._adv_frame.grid_remove()
            self._adv_toggle.configure(text="▸ Advanced scan parameters")
        else:
            self._adv_frame.grid(row=3, column=0, sticky="ew", pady=(4, 0))
            self._adv_toggle.configure(text="▾ Advanced scan parameters")
        self._advanced_visible = not self._advanced_visible

    def _reset_advanced(self) -> None:
        defaults = ScanParams()
        for name, var in self._adv_vars.items():
            var.set(str(getattr(defaults, name)))

    # ---- picker actions ---------------------------------------------------

    def _on_add_file(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Select SigMF meta file(s)",
            filetypes=[("SigMF metadata", "*.sigmf-meta"), ("All files", "*.*")],
        )
        if not paths:
            return
        for p in paths:
            self._enqueue_meta(Path(p))

    def _on_add_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select folder containing SigMF files")
        if not folder:
            return
        metas = iter_meta_files(folder)
        if not metas:
            messagebox.showinfo(
                "No captures found", f"No *.sigmf-meta files under {folder}."
            )
            return
        for m in metas:
            self._enqueue_meta(m)

    def _enqueue_meta(self, meta_path: Path) -> None:
        site = self._site_var.get() or ""
        row_id = uuid.uuid4().hex
        try:
            pair = resolve_pair(meta_path)
            self._tree.insert(
                "",
                "end",
                iid=row_id,
                values=(_STATUS_QUEUED, str(pair.meta_path), str(pair.data_path), site),
            )
        except SigMFPairingError as exc:
            self._tree.insert(
                "",
                "end",
                iid=row_id,
                values=(f"{_STATUS_ERROR} {exc}", str(meta_path), "(missing)", site),
            )
            self._row_detail[row_id] = str(exc)

    def _on_clear(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        for iid in self._tree.get_children(""):
            self._tree.delete(iid)
        self._row_detail.clear()

    # ---- ingest (stub until Task 8) ---------------------------------------

    def _on_ingest_clicked(self) -> None:
        messagebox.showinfo("Not yet wired", "Worker wiring lands in Task 8.")

    # ---- row detail modal -------------------------------------------------

    def _on_row_double_click(self, _event) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        row_id = sel[0]
        body = self._row_detail.get(row_id, "(no details captured)")
        _show_scrollable_dialog(self, title="Row detail", body=body)

    # ---- add racetrack ----------------------------------------------------

    def _on_add_racetrack(self) -> None:
        def on_submit(*, name, lat, lon, notes):
            try:
                add_location(
                    Location(name=name, lat=lat, lon=lon, notes=notes),
                    db_path=self.app.db_path_var.get(),
                )
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Could not add racetrack", str(exc))
                return
            self._refresh_sites()
            self._site_var.set(name)

        AddLocationDialog(self, on_submit=on_submit)
```

Also append a small helper function near the top-level of the file (after the dataclasses):

```python
def _show_scrollable_dialog(parent: tk.Misc, *, title: str, body: str) -> None:
    top = tk.Toplevel(parent)
    top.title(title)
    top.transient(parent)
    top.geometry("720x420")
    frm = ttk.Frame(top, padding=8)
    frm.pack(fill="both", expand=True)
    txt = tk.Text(frm, wrap="none")
    txt.insert("1.0", body)
    txt.configure(state="disabled")
    txt.pack(side="left", fill="both", expand=True)
    sb = ttk.Scrollbar(frm, orient="vertical", command=txt.yview)
    sb.pack(side="right", fill="y")
    txt.configure(yscrollcommand=sb.set)
    ttk.Button(top, text="Close", command=top.destroy).pack(pady=8)
```

- [x] **Step 2: Verify smoke test still passes**

```bash
pytest -v
```

Expected: all previous tests still pass (13 passed).

- [ ] **Step 3: Manual check — pickers and queue display**

```bash
tracktune-db-gui --db /tmp/tt_gui_smoke.db
```

1. Click **+ Add racetrack…** → enter `Tri-City Raceway` → Add → dropdown auto-selects it.
2. Click **Add Folder…** → pick `/home/apexia/Documents/TrackTune/TrackTune_iq/` → queue populates with 9 rows (one per paired `.sigmf-meta`/`.sigmf-data`), all `⋯ queued`.
3. Click **▸ Advanced scan parameters** → pane expands with 6 fields pre-filled. Click **Reset defaults** → values don't change (they already match). Close pane with the `▾` toggle.
4. Click **▶ Ingest** → see the "Not yet wired" messagebox.

- [x] **Step 4: Commit**

```bash
git add src/tracktune_signals_db/gui.py
git commit -m "feat(gui): build IngestTab widgets (pickers, queue, advanced, log)"
```

---

## Task 8: Wire `IngestTab` → `IngestWorker` → live progress

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`

- [x] **Step 1: Add `ingest_capture` import and a `_build_scan_params` helper**

Near the other `from .` imports in `gui.py`, add:

```python
from .ingest import ingest_capture
```

In `IngestTab`, add this helper method:

```python
    def _build_scan_params(self) -> ScanParams:
        defaults = ScanParams()
        kwargs = {}
        for name, var in self._adv_vars.items():
            raw = var.get().strip()
            if not raw:
                kwargs[name] = getattr(defaults, name)
                continue
            target_type = type(getattr(defaults, name))
            try:
                kwargs[name] = target_type(raw)
            except ValueError as exc:
                raise ValueError(f"Invalid {name}: {raw!r} ({exc})") from exc
        return ScanParams(**kwargs)
```

- [x] **Step 2: Replace `_on_ingest_clicked` with the real implementation**

In `IngestTab`, replace the stub:

```python
    def _on_ingest_clicked(self) -> None:
        messagebox.showinfo("Not yet wired", "Worker wiring lands in Task 8.")
```

with:

```python
    def _on_ingest_clicked(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return

        site = self._site_var.get().strip()
        if not site:
            messagebox.showwarning("Select a racetrack", "Choose a racetrack first.")
            return

        queued_rows = [
            iid
            for iid in self._tree.get_children("")
            if self._tree.set(iid, "status") == _STATUS_QUEUED
        ]
        if not queued_rows:
            messagebox.showinfo("Empty queue", "Nothing to ingest — add files first.")
            return

        try:
            scan = self._build_scan_params()
        except ValueError as exc:
            messagebox.showerror("Invalid scan parameters", str(exc))
            return

        items: list[WorkItem] = []
        for iid in queued_rows:
            meta = self._tree.set(iid, "meta")
            items.append(WorkItem(row_id=iid, meta_path=meta, site=site))

        self._set_controls_running(True)
        self._log_line(
            f"Ingest started: {len(items)} file(s) → {site} "
            f"(threshold={scan.scan_threshold_dbfs}, min_hits={scan.scan_min_hits})"
        )

        self._events = queue.Queue()
        self._worker = IngestWorker(
            items=items,
            ingest_fn=ingest_capture,
            event_queue=self._events,
            scan=scan,
            db_path=self.app.db_path_var.get(),
        )
        self._worker.start()
        self.after(100, self._drain_events)
```

- [x] **Step 3: Add the event-drain and helpers**

Append to `IngestTab`:

```python
    def _set_controls_running(self, running: bool) -> None:
        state = ("disabled" if running else "!disabled",)
        self._clear_btn.state(state)
        if running:
            self._ingest_btn.configure(text="Cancel remaining", command=self._on_cancel)
        else:
            self._ingest_btn.configure(text="▶ Ingest", command=self._on_ingest_clicked)

    def _on_cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._log_line("Cancel requested — current file will finish first.")

    def _drain_events(self) -> None:
        try:
            while True:
                evt = self._events.get_nowait()
                self._apply_event(evt)
        except queue.Empty:
            pass

        if self._worker is not None and self._worker.is_alive():
            self.after(100, self._drain_events)
        else:
            # Final drain after the thread exits (events may still be in the queue).
            try:
                while True:
                    self._apply_event(self._events.get_nowait())
            except queue.Empty:
                pass

    def _apply_event(self, evt) -> None:
        if isinstance(evt, ItemStarted):
            self._tree.set(evt.row_id, "status", _STATUS_SCANNING)
            meta = self._tree.set(evt.row_id, "meta")
            self._log_line(f"scanning {Path(meta).name}")
        elif isinstance(evt, ItemDone):
            label = f"{_STATUS_DONE} {evt.channels_detected} ch"
            self._tree.set(evt.row_id, "status", label)
            self._row_detail[evt.row_id] = _format_scan_info(evt.scan_info)
            meta = self._tree.set(evt.row_id, "meta")
            self._log_line(
                f"{Path(meta).name}: {evt.channels_detected} channels"
            )
        elif isinstance(evt, ItemError):
            short = evt.message.splitlines()[0] if evt.message else "error"
            self._tree.set(evt.row_id, "status", f"{_STATUS_ERROR} {short[:60]}")
            self._row_detail[evt.row_id] = evt.message
            meta = self._tree.set(evt.row_id, "meta")
            self._log_line(f"ERROR {Path(meta).name}: {short}")
        elif isinstance(evt, QueueFinished):
            self._log_line(
                f"Finished: {evt.ok} ok, {evt.errors} errors, "
                f"{evt.total} processed."
            )
            self._set_controls_running(False)
            self._worker = None
            self.app.on_ingest_finished(evt)

    def _log_line(self, text: str) -> None:
        import datetime as _dt

        ts = _dt.datetime.now().strftime("%H:%M:%S")
        self._log.configure(state="normal")
        self._log.insert("end", f"[{ts}] {text}\n")
        self._log.see("end")
        self._log.configure(state="disabled")
```

Add this helper at module scope (near `_show_scrollable_dialog`):

```python
def _format_scan_info(info: dict) -> str:
    if not info:
        return "(no scan_info)"
    lines = []
    for k, v in info.items():
        lines.append(f"{k}: {v}")
    return "\n".join(lines)
```

- [x] **Step 4: Verify all existing tests still pass**

```bash
pytest -v
```

Expected: 13 passed.

- [ ] **Step 5: Manual end-to-end ingest check**

```bash
tracktune-db-gui --db /tmp/tt_gui_manual.db
```

1. Add racetrack `Tri-City Raceway`.
2. Add Folder → `/home/apexia/Documents/TrackTune/TrackTune_iq/` → 9 queued rows appear.
3. Click **▶ Ingest** → button flips to "Cancel remaining". Rows transition `⋯ → ⟳ → ✓ N ch`. Log populates per file.
4. After ~1 minute, click "Cancel remaining" → current file finishes, remaining rows stay `⋯`. Button flips back.
5. Click **▶ Ingest** again → remaining rows process.
6. Double-click a `✓` row → detail modal with scan_info.

- [x] **Step 6: Commit**

```bash
git add src/tracktune_signals_db/gui.py
git commit -m "feat(gui): wire IngestTab to IngestWorker with live progress"
```

---

## Task 9: Scan-IQ-not-found error handling

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`

The worker catches all exceptions per-item, but `ingest_capture` calls `_load_scan_iq()` at module import which raises `FileNotFoundError` if `scan_iq.py` isn't on disk. That's a global failure — every item errors with the same message. Detect and short-circuit with a clear dialog.

- [x] **Step 1: Pre-flight scan_iq check before dispatching the worker**

In `_on_ingest_clicked`, immediately after the `scan = self._build_scan_params()` block and before building `items`, insert:

```python
        try:
            from .ingest import _locate_scan_iq  # private helper; dry-run the lookup
            _locate_scan_iq()
        except FileNotFoundError as exc:
            messagebox.showerror(
                "scan_iq.py not found",
                f"{exc}\n\nSet the TRACKTUNE_SCAN_IQ_PATH environment variable "
                f"to the absolute path of scan_iq.py, then restart the GUI.",
            )
            return
```

- [x] **Step 2: Manual check — unset the env var and temporarily move `scan_iq.py` if needed**

Run the GUI, queue a file, click Ingest. Confirm the error dialog appears with the path hint and the queue rows stay `⋯ queued`. Restore `scan_iq.py` when done.

- [x] **Step 3: Run all tests**

```bash
pytest -v
```

Expected: 13 passed.

- [x] **Step 4: Commit**

```bash
git add src/tracktune_signals_db/gui.py
git commit -m "feat(gui): pre-flight scan_iq.py lookup before dispatching worker"
```

---

## Task 10: `BrowseTab` — captures + channels

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`

- [x] **Step 1: Replace the `BrowseTab` stub with the full implementation**

In `src/tracktune_signals_db/gui.py`, remove the `BrowseTab` stub and replace it with:

```python
class BrowseTab(ttk.Frame):
    """Browse tab: racetrack filter → captures table → channels table."""

    _ALL_SITES = "All"

    def __init__(self, parent, *, app: "App") -> None:
        super().__init__(parent)
        self.app = app
        self._build()
        self.refresh()

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=2)
        self.rowconfigure(2, weight=1)

        self._build_filter_row()
        self._build_captures_table()
        self._build_channels_table()

    def _build_filter_row(self) -> None:
        row = ttk.Frame(self)
        row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(row, text="Racetrack:").pack(side="left")
        self._site_var = tk.StringVar(value=self._ALL_SITES)
        self._site_combo = ttk.Combobox(
            row, textvariable=self._site_var, state="readonly", width=30
        )
        self._site_combo.pack(side="left", padx=6)
        self._site_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Button(row, text="↻ Refresh", command=self.refresh).pack(side="left", padx=6)
        self._count_lbl = ttk.Label(row, text="")
        self._count_lbl.pack(side="right")

    def _build_captures_table(self) -> None:
        frame = ttk.Labelframe(self, text="Captures")
        frame.grid(row=1, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        cols = ("timestamp", "label", "site", "center_mhz", "sr_msps", "duration", "ch")
        self._cap_tree = ttk.Treeview(frame, columns=cols, show="headings")
        self._cap_tree.grid(row=0, column=0, sticky="nsew")
        headings = {
            "timestamp": "Timestamp",
            "label": "Label",
            "site": "Site",
            "center_mhz": "Center (MHz)",
            "sr_msps": "SR (MSPS)",
            "duration": "Dur (s)",
            "ch": "Ch",
        }
        widths = {
            "timestamp": 180, "label": 260, "site": 140,
            "center_mhz": 100, "sr_msps": 90, "duration": 80, "ch": 50,
        }
        for c in cols:
            self._cap_tree.heading(c, text=headings[c])
            self._cap_tree.column(c, width=widths[c], anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self._cap_tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._cap_tree.configure(yscrollcommand=sb.set)
        self._cap_tree.bind("<<TreeviewSelect>>", self._on_capture_selected)

    def _build_channels_table(self) -> None:
        frame = ttk.Labelframe(self, text="Channels")
        frame.grid(row=2, column=0, sticky="nsew", pady=(8, 0))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        cols = ("channel_id", "freq_mhz", "label", "source")
        self._ch_tree = ttk.Treeview(frame, columns=cols, show="headings")
        self._ch_tree.grid(row=0, column=0, sticky="nsew")
        for c, text, width in [
            ("channel_id", "Channel", 100),
            ("freq_mhz", "Freq (MHz)", 120),
            ("label", "Label", 200),
            ("source", "Source", 140),
        ]:
            self._ch_tree.heading(c, text=text)
            self._ch_tree.column(c, width=width, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self._ch_tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._ch_tree.configure(yscrollcommand=sb.set)

    # ---- data loading -----------------------------------------------------

    def on_db_changed(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self._refresh_site_choices()
        self._refresh_captures()
        self._clear_channels()

    def _refresh_site_choices(self) -> None:
        with get_connection(self.app.db_path_var.get()) as conn:
            names = [r["name"] for r in conn.execute(
                "SELECT name FROM locations ORDER BY name"
            )]
        self._site_combo["values"] = [self._ALL_SITES, *names]
        if self._site_var.get() not in (self._ALL_SITES, *names):
            self._site_var.set(self._ALL_SITES)

    def _refresh_captures(self) -> None:
        for iid in self._cap_tree.get_children(""):
            self._cap_tree.delete(iid)
        site = self._site_var.get()
        with get_connection(self.app.db_path_var.get()) as conn:
            if site == self._ALL_SITES:
                rows = conn.execute("""
                    SELECT c.id, c.timestamp, c.label, l.name AS site,
                           c.center_freq_mhz, c.sample_rate_msps, c.duration_sec,
                           (SELECT COUNT(*) FROM channels ch WHERE ch.capture_id = c.id) AS channel_count
                    FROM captures c
                    LEFT JOIN locations l ON l.id = c.location_id
                    ORDER BY c.timestamp DESC
                """).fetchall()
            else:
                rows = conn.execute("""
                    SELECT c.id, c.timestamp, c.label, l.name AS site,
                           c.center_freq_mhz, c.sample_rate_msps, c.duration_sec,
                           (SELECT COUNT(*) FROM channels ch WHERE ch.capture_id = c.id) AS channel_count
                    FROM captures c
                    LEFT JOIN locations l ON l.id = c.location_id
                    WHERE l.name = ?
                    ORDER BY c.timestamp DESC
                """, (site,)).fetchall()
        for r in rows:
            self._cap_tree.insert(
                "",
                "end",
                iid=r["id"],
                values=(
                    r["timestamp"] or "",
                    r["label"] or "",
                    r["site"] or "",
                    f"{r['center_freq_mhz']:.3f}" if r["center_freq_mhz"] is not None else "",
                    f"{r['sample_rate_msps']:.2f}" if r["sample_rate_msps"] is not None else "",
                    f"{r['duration_sec']:.1f}" if r["duration_sec"] is not None else "",
                    r["channel_count"],
                ),
            )
        self._count_lbl.configure(text=f"Rows: {len(rows)}")

    def _on_capture_selected(self, _event) -> None:
        sel = self._cap_tree.selection()
        if not sel:
            return
        self._load_channels_for(sel[0])

    def _load_channels_for(self, capture_id: str) -> None:
        self._clear_channels()
        with get_connection(self.app.db_path_var.get()) as conn:
            rows = conn.execute("""
                SELECT channel_id, rf_freq_mhz, label, source
                FROM channels WHERE capture_id = ? ORDER BY rf_freq_hz
            """, (capture_id,)).fetchall()
        for r in rows:
            self._ch_tree.insert(
                "",
                "end",
                values=(
                    r["channel_id"] or "",
                    f"{r['rf_freq_mhz']:.4f}" if r["rf_freq_mhz"] is not None else "",
                    r["label"] or "",
                    r["source"] or "",
                ),
            )

    def _clear_channels(self) -> None:
        for iid in self._ch_tree.get_children(""):
            self._ch_tree.delete(iid)
```

- [x] **Step 2: Verify all existing tests still pass**

```bash
pytest -v
```

Expected: 13 passed.

- [ ] **Step 3: Manual check — browse shows what was ingested**

```bash
tracktune-db-gui --db /tmp/tt_gui_manual.db  # same DB from Task 8
```

1. Switch to **Browse** tab → captures table shows the rows ingested in Task 8. `Rows: N` appears top-right.
2. Filter dropdown — switch to `Tri-City Raceway` → same rows. Switch to `Kern Raceway` → empty table.
3. Click a capture row → Channels table populates with the detected channels (sorted by frequency).
4. Switch back to Ingest, ingest one more file, switch back to Browse → the new capture appears automatically (no refresh click needed — `on_ingest_finished` wired up in Task 6).

- [x] **Step 4: Commit**

```bash
git add src/tracktune_signals_db/gui.py
git commit -m "feat(gui): implement BrowseTab with captures and channels tables"
```

---

## Task 11: Right-click context menu on capture rows

**Files:**
- Modify: `src/tracktune_signals_db/gui.py`

- [x] **Step 1: Add the platform-agnostic "open folder" helper**

Append at module scope (near `_show_scrollable_dialog`):

```python
import subprocess
import sys


def _open_folder(path: Path) -> None:
    """Open the OS file manager at ``path`` (cross-platform)."""
    target = path if path.is_dir() else path.parent
    if sys.platform.startswith("win"):
        import os
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])
```

- [x] **Step 2: Add the context menu to `BrowseTab`**

Inside `BrowseTab._build_captures_table`, after `self._cap_tree.bind("<<TreeviewSelect>>", ...)`, add:

```python
        self._cap_tree.bind("<Button-3>", self._on_capture_right_click)
        self._ctx_menu = tk.Menu(self, tearoff=0)
        self._ctx_menu.add_command(
            label="Copy capture ID", command=self._copy_selected_capture_id
        )
        self._ctx_menu.add_command(
            label="Open meta file location", command=self._open_selected_meta_dir
        )
```

Then add the handlers to `BrowseTab`:

```python
    def _on_capture_right_click(self, event) -> None:
        iid = self._cap_tree.identify_row(event.y)
        if not iid:
            return
        self._cap_tree.selection_set(iid)
        self._ctx_menu.tk_popup(event.x_root, event.y_root)

    def _copy_selected_capture_id(self) -> None:
        sel = self._cap_tree.selection()
        if not sel:
            return
        self.clipboard_clear()
        self.clipboard_append(sel[0])

    def _open_selected_meta_dir(self) -> None:
        sel = self._cap_tree.selection()
        if not sel:
            return
        with get_connection(self.app.db_path_var.get()) as conn:
            row = conn.execute(
                "SELECT meta_file FROM captures WHERE id = ?", (sel[0],)
            ).fetchone()
        if row is None or not row["meta_file"]:
            messagebox.showinfo("No meta path", "Capture has no meta file on record.")
            return
        _open_folder(Path(row["meta_file"]))
```

- [x] **Step 3: Verify tests still pass**

```bash
pytest -v
```

Expected: 13 passed.

- [ ] **Step 4: Manual check**

Launch the GUI, right-click a capture row → menu appears. "Copy capture ID" → paste in a terminal to confirm. "Open meta file location" → file manager opens at the capture's folder.

- [x] **Step 5: Commit**

```bash
git add src/tracktune_signals_db/gui.py
git commit -m "feat(gui): add right-click context menu on capture rows"
```

---

## Task 12: Manual acceptance sweep + docs

**Files:**
- Modify: `README.md`
- Modify: `USAGE.md`

- [ ] **Step 1: Run the full manual acceptance checklist (spec §Testing)**

Use a fresh DB path (`/tmp/tt_accept.db`) so the run is hermetic.

```bash
rm -f /tmp/tt_accept.db /tmp/tt_accept.db-wal /tmp/tt_accept.db-shm
tracktune-db-gui --db /tmp/tt_accept.db
```

Verify each of:

1. **Add racetrack** → "+ Add racetrack…" → `Tri-City Raceway` → appears and auto-selects.
2. **Folder ingest** → Add Folder → `~/Documents/TrackTune/TrackTune_iq/` → 9 rows queued, all paired (no ✗ on the add step).
3. **Ingest run** → ▶ Ingest → rows `⋯ → ⟳ → ✓ N channels`; log populates. Click "Cancel remaining" halfway → remaining stay `⋯`. Click ▶ Ingest again → resumes.
4. **Browse filter** → Browse tab → 9 captures; `Tri-City Raceway` → 9; `Kern Raceway` → 0. Click a row → channels appear.
5. **Idempotency** → back to Ingest → clear queue → Add Folder same path → ▶ Ingest → all rows `✓` → Browse still shows 9 captures (no duplicates).
6. **Row double-click** → scan_info modal opens on ✓ rows; traceback modal on any ✗ rows.
7. **Right-click** → Copy capture ID, Open meta file location both work.

- [x] **Step 2: Append a GUI section to `README.md`**

Append to `README.md` (right before `## Contributing`):

````markdown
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
````

- [x] **Step 3: Append a GUI subsection to `USAGE.md`**

In `USAGE.md`, inside the `## Ingest` section (right after the `### Scanner flags` subsection), append:

````markdown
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
````

- [x] **Step 4: Run the full test suite one last time**

```bash
pytest -v
```

Expected: 13 passed.

- [x] **Step 5: Commit and tag**

```bash
git add README.md USAGE.md
git commit -m "docs: document the tracktune-db-gui workflow in README and USAGE"
```

---

## Self-Review Notes (author verification)

**Spec coverage:**

- ✅ §Architecture — Task 2 (module), Task 6 (App), Tasks 7–10 (tabs)
- ✅ §Ingest Tab UI — Task 7 (widgets), Task 8 (worker wiring), Task 9 (scan_iq error)
- ✅ §Browse Tab — Task 10 (tables), Task 11 (context menu)
- ✅ §Threading Model — Task 4 (worker unit-tested), Task 8 (drain via `after`)
- ✅ §Error Handling — Task 7 (pairing errors at enqueue), Task 8 (per-item try/except in worker), Task 9 (scan_iq pre-flight), Task 6 (DB path)
- ✅ §Testing — Tasks 2, 4, 5 land the three unit-test files; Task 12 runs the manual acceptance checklist

**Type consistency:**

- `WorkItem.row_id: str` consistent across worker, tests, and tree `iid` (which Tk returns as str).
- `ItemDone.channels_detected: int`, `scan_info: dict` match everywhere.
- `ScanParams` fields reused verbatim in the Advanced pane spec list and `_build_scan_params()`.
- `AddLocationDialog.validate` takes keyword-only args everywhere (tests, `_submit`).
- `App.on_ingest_finished(summary: QueueFinished)` matches the caller in `_apply_event`.

**Scope:** Single plan, single module, ≤ 13 tasks. Fits one implementation pass.
