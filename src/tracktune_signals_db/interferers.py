"""Cross-reference detected channels against the known-source registry.

A detected channel matches a known source when its center frequency is
within ``tolerance_khz`` of the source. Matching is **scoped by location**:
a channel in a capture recorded at Kern Raceway is only matched against
known sources tagged with that location (plus any global sources with
``location_id IS NULL``). Anything further than ``tolerance_khz`` from the
closest in-scope known source is flagged as an interferer candidate.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .db import get_connection, init_db
from .locations import resolve_location_id


DEFAULT_TOLERANCE_KHZ = 7.5  # ~half an NFM channel bandwidth


@dataclass
class InterfererRow:
    capture_id: str
    channel_row_id: int
    channel_label: str | None
    rf_freq_mhz: float
    nearest_source_label: str | None
    nearest_source_freq_mhz: float | None
    delta_khz: float | None
    is_interferer: bool


def _nearest_source(
    conn: sqlite3.Connection,
    freq_mhz: float,
    capture_location_id: int | None,
) -> tuple[int | None, str | None, float | None, float | None]:
    """Nearest known source restricted to the capture's location (plus any
    global sources). If the capture has no location, only global sources
    are consulted.
    """
    if capture_location_id is None:
        query = """
            SELECT id, label, freq_mhz,
                   ABS(freq_mhz - ?) * 1000.0 AS delta_khz
            FROM known_sources
            WHERE location_id IS NULL
            ORDER BY ABS(freq_mhz - ?)
            LIMIT 1
        """
        params: tuple = (freq_mhz, freq_mhz)
    else:
        query = """
            SELECT id, label, freq_mhz,
                   ABS(freq_mhz - ?) * 1000.0 AS delta_khz
            FROM known_sources
            WHERE location_id = ? OR location_id IS NULL
            ORDER BY ABS(freq_mhz - ?)
            LIMIT 1
        """
        params = (freq_mhz, capture_location_id, freq_mhz)

    row = conn.execute(query, params).fetchone()
    if row is None:
        return None, None, None, None
    return row["id"], row["label"], row["freq_mhz"], row["delta_khz"]


def classify_channels(
    *,
    capture_id: str | None = None,
    site: str | None = None,
    tolerance_khz: float = DEFAULT_TOLERANCE_KHZ,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
) -> list[InterfererRow]:
    """Match every channel against known sources (scoped by location) and
    persist the result to ``interferer_matches``.

    ``capture_id`` limits classification to a single capture.
    ``site`` limits classification to all captures recorded at that location.
    """
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    results: list[InterfererRow] = []
    try:
        init_db(conn)
        filter_location_id = resolve_location_id(conn, site) if site else None

        query = """
            SELECT c.id AS channel_row_id, c.capture_id, c.channel_id,
                   c.rf_freq_hz, c.label, cap.location_id AS capture_location_id
            FROM channels c
            JOIN captures cap ON cap.id = c.capture_id
        """
        where: list[str] = []
        params: list = []
        if capture_id:
            where.append("c.capture_id = ?")
            params.append(capture_id)
        if filter_location_id is not None:
            where.append("cap.location_id = ?")
            params.append(filter_location_id)
        if where:
            query += " WHERE " + " AND ".join(where)

        channel_rows = conn.execute(query, params).fetchall()

        for ch in channel_rows:
            freq_mhz = ch["rf_freq_hz"] / 1_000_000.0
            src_id, src_label, src_freq_mhz, delta_khz = _nearest_source(
                conn, freq_mhz, ch["capture_location_id"]
            )
            is_interferer = delta_khz is None or delta_khz > tolerance_khz

            conn.execute(
                """
                INSERT INTO interferer_matches
                    (channel_row_id, matched_source_id, delta_khz, is_interferer)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(channel_row_id) DO UPDATE SET
                    matched_source_id = excluded.matched_source_id,
                    delta_khz         = excluded.delta_khz,
                    is_interferer     = excluded.is_interferer,
                    evaluated_at      = CURRENT_TIMESTAMP
                """,
                (ch["channel_row_id"], None if is_interferer else src_id, delta_khz, int(is_interferer)),
            )

            results.append(
                InterfererRow(
                    capture_id=ch["capture_id"],
                    channel_row_id=ch["channel_row_id"],
                    channel_label=ch["label"],
                    rf_freq_mhz=freq_mhz,
                    nearest_source_label=src_label,
                    nearest_source_freq_mhz=src_freq_mhz,
                    delta_khz=delta_khz,
                    is_interferer=is_interferer,
                )
            )
        conn.commit()
        return results
    finally:
        if close:
            conn.close()


def list_interferers(
    *,
    capture_id: str | None = None,
    site: str | None = None,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
) -> list[sqlite3.Row]:
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    try:
        init_db(conn)
        filter_location_id = resolve_location_id(conn, site) if site else None

        query = """
            SELECT
                c.capture_id,
                l.name AS site,
                c.id AS channel_row_id,
                c.label AS channel_label,
                c.rf_freq_hz / 1000000.0 AS rf_freq_mhz,
                m.delta_khz,
                ks.label AS nearest_known_label,
                ks.freq_mhz AS nearest_known_freq_mhz
            FROM channels c
            JOIN interferer_matches m ON m.channel_row_id = c.id
            JOIN captures cap ON cap.id = c.capture_id
            LEFT JOIN locations l ON l.id = cap.location_id
            LEFT JOIN known_sources ks ON ks.id = m.matched_source_id
            WHERE m.is_interferer = 1
        """
        params: list = []
        if capture_id:
            query += " AND c.capture_id = ?"
            params.append(capture_id)
        if filter_location_id is not None:
            query += " AND cap.location_id = ?"
            params.append(filter_location_id)
        query += " ORDER BY l.name, c.capture_id, rf_freq_mhz"
        return list(conn.execute(query, params))
    finally:
        if close:
            conn.close()
