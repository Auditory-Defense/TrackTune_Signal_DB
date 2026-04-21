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
