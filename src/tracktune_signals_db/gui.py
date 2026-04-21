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


def main() -> None:
    parser = argparse.ArgumentParser(prog="tracktune-db-gui")
    parser.add_argument("--db", help="Path to tracktune_signals.db")
    args = parser.parse_args()
    raise NotImplementedError("GUI not yet wired — implementation in progress.")


if __name__ == "__main__":
    main()
