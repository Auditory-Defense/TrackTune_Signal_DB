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
