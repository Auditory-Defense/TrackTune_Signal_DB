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

from tkinter import filedialog, font as tkfont, messagebox

from .db import DEFAULT_DB_PATH, get_connection, init_db
import uuid

from .ingest import ScanParams, ingest_capture
from .locations import Location, add_location, list_locations
from .pairing import SigMFPairingError, iter_meta_files, resolve_pair


_STATUS_QUEUED = "⋯ queued"
_STATUS_SCANNING = "⟳ scanning"
_STATUS_DONE = "✓"
_STATUS_ERROR = "✗"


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


def _show_scan_info_dialog(parent: tk.Misc, *, title: str, info: dict) -> None:
    """Render scan_info as two tables: summary scalars on top, peaks below."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.transient(parent)
    top.geometry("720x520")

    frm = ttk.Frame(top, padding=8)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(0, weight=1)
    frm.rowconfigure(0, weight=1)
    frm.rowconfigure(1, weight=2)

    # Summary table — every scalar entry except peaks.
    summary_frame = ttk.Labelframe(frm, text="Summary")
    summary_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
    summary_frame.columnconfigure(0, weight=1)
    summary_frame.rowconfigure(0, weight=1)
    summary_tree = ttk.Treeview(
        summary_frame, columns=("field", "value"), show="headings", height=8
    )
    summary_tree.heading("field", text="Field")
    summary_tree.heading("value", text="Value")
    summary_tree.column("field", width=200, anchor="w")
    summary_tree.column("value", width=480, anchor="w")
    summary_tree.grid(row=0, column=0, sticky="nsew")
    sb_sum = ttk.Scrollbar(summary_frame, orient="vertical", command=summary_tree.yview)
    sb_sum.grid(row=0, column=1, sticky="ns")
    summary_tree.configure(yscrollcommand=sb_sum.set)

    peaks = info.get("peaks") or []
    for k, v in info.items():
        if k == "peaks":
            continue
        summary_tree.insert("", "end", values=(k, str(v)))

    # Peaks table — one row per detected peak.
    peaks_frame = ttk.Labelframe(frm, text=f"Peaks ({len(peaks)})")
    peaks_frame.grid(row=1, column=0, sticky="nsew")
    peaks_frame.columnconfigure(0, weight=1)
    peaks_frame.rowconfigure(0, weight=1)
    peaks_tree = ttk.Treeview(
        peaks_frame,
        columns=("freq_mhz", "hits", "power_dbfs"),
        show="headings",
    )
    peaks_tree.heading("freq_mhz", text="Frequency (MHz)")
    peaks_tree.heading("hits", text="Hits")
    peaks_tree.heading("power_dbfs", text="Best power (dBFS)")
    peaks_tree.column("freq_mhz", width=180, anchor="e")
    peaks_tree.column("hits", width=80, anchor="e")
    peaks_tree.column("power_dbfs", width=180, anchor="e")
    peaks_tree.grid(row=0, column=0, sticky="nsew")
    sb_pk = ttk.Scrollbar(peaks_frame, orient="vertical", command=peaks_tree.yview)
    sb_pk.grid(row=0, column=1, sticky="ns")
    peaks_tree.configure(yscrollcommand=sb_pk.set)

    for peak in peaks:
        if not isinstance(peak, dict):
            continue
        freq_hz = peak.get("rf_freq_hz")
        hits = peak.get("hits")
        power = peak.get("best_power_dbfs")
        freq_mhz = (
            f"{freq_hz / 1_000_000:.4f}"
            if isinstance(freq_hz, (int, float))
            else ""
        )
        power_str = (
            f"{power:.2f}" if isinstance(power, (int, float)) else ""
        )
        peaks_tree.insert(
            "",
            "end",
            values=(freq_mhz, hits if hits is not None else "", power_str),
        )

    ttk.Button(top, text="Close", command=top.destroy).pack(pady=8)


class IngestTab(ttk.Frame):
    """Ingest tab: racetrack picker, file/folder selection, queue, advanced
    scan parameters, live log."""

    def __init__(self, parent, *, app: "App") -> None:
        super().__init__(parent)
        self.app = app
        self._advanced_visible = False
        self._worker = None  # type: ignore[var-annotated]
        self._events: queue.Queue = queue.Queue()
        # row_id -> scan_info dict (successful rows) or error-message string
        # (errored rows); the double-click handler dispatches by type.
        self._row_detail: dict[str, Any] = {}
        # row_id -> full meta-file path (Treeview shows just the basename)
        self._row_meta_paths: dict[str, str] = {}

        self._build()
        self._refresh_sites()

    # ---- construction -----------------------------------------------------

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)

        self._build_site_row()
        self._build_action_row()
        self._build_advanced_pane()

        # Queue and log share a vertical paned window so the user can drag
        # the sash to trade vertical space between them.
        self._paned = ttk.PanedWindow(self, orient="vertical")
        self._paned.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        self._build_queue_table()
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
        frame = ttk.Frame(self._paned)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        cols = ("status", "meta", "data", "site")
        self._tree = ttk.Treeview(frame, columns=cols, show="headings", height=10)
        self._tree.grid(row=0, column=0, sticky="nsew")
        self._tree.heading("status", text="Status")
        self._tree.heading("meta", text="Meta file")
        self._tree.heading("data", text="Data file")
        self._tree.heading("site", text="Site")
        self._tree.column("status", width=110, anchor="w")
        self._tree.column("meta", width=320, anchor="w")
        self._tree.column("data", width=320, anchor="w")
        self._tree.column("site", width=140, anchor="w")
        self._tree.bind("<Double-1>", self._on_row_double_click)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self._tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=sb.set)
        self._paned.add(frame, weight=3)

    def _build_advanced_pane(self) -> None:
        self._adv_toggle = ttk.Button(
            self, text="▸ Advanced scan parameters", command=self._toggle_advanced
        )
        self._adv_toggle.grid(row=2, column=0, sticky="w", pady=(8, 0))

        self._adv_frame = ttk.Labelframe(self, text="Advanced")
        # Initially hidden.
        defaults = ScanParams()
        self._adv_vars: dict[str, tk.StringVar] = {}
        specs = [
            ("scan_window_sec", "scan_window_sec", defaults.scan_window_sec),
            ("scan_windows", "scan_windows (0 = full file)", defaults.scan_windows),
            ("scan_threshold_dbfs", "scan_threshold_dbfs", defaults.scan_threshold_dbfs),
            ("scan_min_separation_hz", "scan_min_separation_hz", defaults.scan_min_separation_hz),
            ("scan_min_hits", "scan_min_hits", defaults.scan_min_hits),
            ("max_channels", "max_channels", defaults.max_channels),
        ]
        for i, (name, label, default) in enumerate(specs):
            ttk.Label(self._adv_frame, text=label).grid(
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
        frm = ttk.Labelframe(self._paned, text="Log")
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(0, weight=1)
        self._log = tk.Text(frm, height=8, state="disabled", wrap="none")
        self._log.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self._log.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._log.configure(yscrollcommand=sb.set)
        self._paned.add(frm, weight=1)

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
        queued = 0
        for p in paths:
            if self._enqueue_meta(Path(p)):
                queued += 1
        self._log_import_summary(queued, len(paths) - queued)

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
        queued = 0
        for m in metas:
            if self._enqueue_meta(m):
                queued += 1
        self._log_import_summary(queued, len(metas) - queued)

    def _enqueue_meta(self, meta_path: Path) -> bool:
        """Queue a meta/data pair. Returns True when a row was added, False
        when the meta file is an orphan (no resolvable data pair). Caller is
        responsible for emitting an import summary that counts the skips.
        """
        try:
            pair = resolve_pair(meta_path)
        except SigMFPairingError:
            return False
        site = self._site_var.get() or ""
        row_id = uuid.uuid4().hex
        self._row_meta_paths[row_id] = str(pair.meta_path)
        self._tree.insert(
            "",
            "end",
            iid=row_id,
            values=(_STATUS_QUEUED, pair.meta_path.name, pair.data_path.name, site),
        )
        return True

    def _log_import_summary(self, queued: int, skipped: int) -> None:
        if skipped:
            self._log_line(
                f"Queued {queued} capture(s); "
                f"skipped {skipped} orphan meta file(s) (no data pair)."
            )
        else:
            self._log_line(f"Queued {queued} capture(s).")

    def _on_clear(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        for iid in self._tree.get_children(""):
            self._tree.delete(iid)
        self._row_detail.clear()
        self._row_meta_paths.clear()

    # ---- ingest -----------------------------------------------------------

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

    def _on_ingest_clicked(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return

        site = self._site_var.get().strip()
        if not site:
            messagebox.showwarning("Select a racetrack", "Choose a racetrack first.")
            return

        # Pick up anything that isn't already a successful ✓ landing:
        # fresh ⋯ queued rows, any orphan ⟳ scanning rows, and ✗ error
        # rows get requeued so the Ingest button doubles as "retry errors".
        pending_iids: list[str] = []
        retried = 0
        for iid in self._tree.get_children(""):
            status = self._tree.set(iid, "status")
            if status.startswith(_STATUS_DONE):
                continue
            if status.startswith(_STATUS_ERROR):
                retried += 1
                self._row_detail.pop(iid, None)
            self._tree.set(iid, "status", _STATUS_QUEUED)
            pending_iids.append(iid)

        if not pending_iids:
            messagebox.showinfo("Empty queue", "Nothing to ingest — add files first.")
            return

        try:
            scan = self._build_scan_params()
        except ValueError as exc:
            messagebox.showerror("Invalid scan parameters", str(exc))
            return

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

        items: list[WorkItem] = []
        for iid in pending_iids:
            meta = self._row_meta_paths.get(iid)
            if meta is None:
                continue
            items.append(WorkItem(row_id=iid, meta_path=meta, site=site))

        self._set_controls_running(True)
        retry_note = f", {retried} retry" if retried else ""
        self._log_line(
            f"Ingest started: {len(items)} file(s) → {site}{retry_note} "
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
            self._row_detail[evt.row_id] = evt.scan_info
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

    # ---- row detail modal -------------------------------------------------

    def _on_row_double_click(self, _event) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        row_id = sel[0]
        detail = self._row_detail.get(row_id)
        if isinstance(detail, dict):
            _show_scan_info_dialog(self, title="Row detail", info=detail)
        elif detail:
            _show_scrollable_dialog(self, title="Row detail", body=str(detail))
        else:
            _show_scrollable_dialog(
                self, title="Row detail", body="(no details captured)"
            )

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
        self._cap_tree.bind("<Button-3>", self._on_capture_right_click)
        self._ctx_menu = tk.Menu(self, tearoff=0)
        self._ctx_menu.add_command(
            label="Copy capture ID", command=self._copy_selected_capture_id
        )
        self._ctx_menu.add_command(
            label="Open meta file location", command=self._open_selected_meta_dir
        )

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


class App(tk.Tk):
    """Root window: DB path header + notebook with Ingest / Browse tabs."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        super().__init__()
        self.title("TrackTune Signals DB")
        self.geometry("2000x1300")

        resolved = Path(db_path) if db_path else Path(DEFAULT_DB_PATH)
        self.db_path_var = tk.StringVar(value=str(resolved))

        # Ensure the DB exists and has the schema (idempotent).
        init_db(db_path=resolved)

        self._configure_style()
        self._build_header()
        self._build_notebook()

    def _configure_style(self) -> None:
        # Treeview's default rowheight is 20 px, which crops taller system fonts
        # (common on Linux with larger DPI). Size rows from the actual font.
        font = tkfont.nametofont("TkDefaultFont")
        row_height = max(20, font.metrics("linespace") + 4)
        style = ttk.Style(self)
        style.configure("Treeview", rowheight=row_height)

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
