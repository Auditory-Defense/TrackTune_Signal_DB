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
