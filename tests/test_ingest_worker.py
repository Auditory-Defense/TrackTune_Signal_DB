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
