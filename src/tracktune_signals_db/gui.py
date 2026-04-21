"""Tkinter GUI for TrackTune Signals DB — ingest + browse."""
from __future__ import annotations

import argparse
import queue
import threading
import tkinter as tk
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable

from tkinter import filedialog, messagebox

from .db import DEFAULT_DB_PATH, get_connection, init_db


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
            # Yield briefly before each item so cancels from other threads can land.
            if self._cancel.wait(timeout=0.001):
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


def main() -> None:
    parser = argparse.ArgumentParser(prog="tracktune-db-gui")
    parser.add_argument("--db", help="Path to tracktune_signals.db")
    args = parser.parse_args()
    app = App(db_path=args.db)
    app.mainloop()


if __name__ == "__main__":
    main()
