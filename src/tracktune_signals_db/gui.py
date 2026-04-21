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
