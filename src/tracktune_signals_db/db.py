"""SQLite connection + schema for the TrackTune raceway signals catalog."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(
    os.environ.get("TRACKTUNE_DB_PATH", Path.cwd() / "tracktune_signals.db")
)


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS locations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    address     TEXT,
    lat         REAL,
    lon         REAL,
    notes       TEXT,
    created_at  TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS captures (
    id                     TEXT PRIMARY KEY,
    location_id            INTEGER REFERENCES locations(id) ON DELETE SET NULL,
    timestamp              TEXT NOT NULL,
    row                    TEXT,
    label                  TEXT,
    center_freq_mhz        REAL,
    sample_rate_msps       REAL,
    bandwidth_mhz          REAL,
    band_low_mhz           REAL,
    band_high_mhz          REAL,
    rx_gain_db             INTEGER,
    duration_sec           REAL,
    total_samples          INTEGER,
    noise_median_db        REAL,
    noise_mean_db          REAL,
    noise_std_db           REAL,
    signals_detected       INTEGER,
    detection_threshold_db REAL,
    iq_file                TEXT,
    meta_file              TEXT,
    imported_at            TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_captures_location ON captures(location_id);

CREATE TABLE IF NOT EXISTS channels (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    capture_id   TEXT NOT NULL REFERENCES captures(id) ON DELETE CASCADE,
    channel_id   TEXT,
    rf_freq_hz   INTEGER NOT NULL,
    rf_freq_mhz  REAL GENERATED ALWAYS AS (rf_freq_hz / 1000000.0) VIRTUAL,
    label        TEXT,
    source       TEXT,
    UNIQUE(capture_id, rf_freq_hz)
);
CREATE INDEX IF NOT EXISTS idx_channels_capture ON channels(capture_id);
CREATE INDEX IF NOT EXISTS idx_channels_freq    ON channels(rf_freq_hz);

-- Known-source registry. ``location_id IS NULL`` means the source applies to
-- every location (e.g. licensed broadcast / national repeater banks).
CREATE TABLE IF NOT EXISTS known_sources (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id       INTEGER REFERENCES locations(id) ON DELETE CASCADE,
    label             TEXT NOT NULL,
    freq_mhz          REAL NOT NULL,
    bandwidth_khz     REAL,
    source_type       TEXT,
    operator          TEXT,
    location_detail   TEXT,
    notes             TEXT,
    added_by          TEXT,
    added_at          TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(location_id, label, freq_mhz)
);
CREATE INDEX IF NOT EXISTS idx_known_sources_freq     ON known_sources(freq_mhz);
CREATE INDEX IF NOT EXISTS idx_known_sources_location ON known_sources(location_id);

CREATE TABLE IF NOT EXISTS interferer_matches (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_row_id     INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    matched_source_id  INTEGER REFERENCES known_sources(id) ON DELETE SET NULL,
    delta_khz          REAL,
    is_interferer      INTEGER NOT NULL,
    evaluated_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(channel_row_id)
);
CREATE INDEX IF NOT EXISTS idx_interferer_channel ON interferer_matches(channel_row_id);
"""


def init_db(conn: sqlite3.Connection | None = None, db_path: Path | str | None = None) -> None:
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    if close:
        conn.close()
