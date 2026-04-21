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
