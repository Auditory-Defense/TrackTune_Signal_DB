"""Headless sanity check — the GUI module must be importable without a display."""
from __future__ import annotations


def test_gui_module_imports():
    """Importing must not instantiate any Tk widget (no DISPLAY needed)."""
    import tracktune_signals_db.gui as gui  # noqa: F401

    assert hasattr(gui, "main")
