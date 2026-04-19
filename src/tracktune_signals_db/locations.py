"""CRUD helpers for the ``locations`` table."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .db import get_connection, init_db


@dataclass
class Location:
    name: str
    address: str | None = None
    lat: float | None = None
    lon: float | None = None
    notes: str | None = None


def add_location(
    loc: Location,
    *,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
) -> int:
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO locations (name, address, lat, lon, notes)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                address = excluded.address,
                lat     = excluded.lat,
                lon     = excluded.lon,
                notes   = excluded.notes
            """,
            (loc.name, loc.address, loc.lat, loc.lon, loc.notes),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM locations WHERE name = ?", (loc.name,)
        ).fetchone()
        return row["id"]
    finally:
        if close:
            conn.close()


def list_locations(
    *,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
) -> list[sqlite3.Row]:
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    try:
        init_db(conn)
        return list(conn.execute("SELECT * FROM locations ORDER BY name"))
    finally:
        if close:
            conn.close()


def resolve_location_id(
    conn: sqlite3.Connection, name: str | None
) -> int | None:
    """Return the id for a location by name, or ``None`` if ``name`` is falsy.
    Raises ``ValueError`` if the name is given but not registered.
    """
    if not name:
        return None
    row = conn.execute(
        "SELECT id FROM locations WHERE name = ?", (name,)
    ).fetchone()
    if row is None:
        raise ValueError(
            f"Unknown location: {name!r}. Register it first with "
            f"`tracktune-db add-location {name!r}`."
        )
    return row["id"]
