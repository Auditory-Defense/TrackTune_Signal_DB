"""Known-source registry for localized raceway NFM transmitters.

Each raceway has its own EMI environment, so sources are keyed per-location.
A source with ``location_id = NULL`` is treated as *global* (applies to
every location) — useful for licensed national services (broadcast FM,
GMRS national frequencies, etc.) that show up everywhere.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .db import get_connection, init_db
from .locations import resolve_location_id


@dataclass
class KnownSource:
    label: str
    freq_mhz: float
    bandwidth_khz: float | None = None
    source_type: str | None = None
    operator: str | None = None
    location_detail: str | None = None
    notes: str | None = None
    added_by: str | None = None
    site: str | None = None  # location name — resolved to location_id


def add_source(
    source: KnownSource,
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
        location_id = resolve_location_id(conn, source.site)
        cur = conn.execute(
            """
            INSERT INTO known_sources
                (location_id, label, freq_mhz, bandwidth_khz, source_type,
                 operator, location_detail, notes, added_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(location_id, label, freq_mhz) DO UPDATE SET
                bandwidth_khz   = excluded.bandwidth_khz,
                source_type     = excluded.source_type,
                operator        = excluded.operator,
                location_detail = excluded.location_detail,
                notes           = excluded.notes,
                added_by        = excluded.added_by
            """,
            (
                location_id, source.label, source.freq_mhz, source.bandwidth_khz,
                source.source_type, source.operator, source.location_detail,
                source.notes, source.added_by,
            ),
        )
        conn.commit()
        return cur.lastrowid or 0
    finally:
        if close:
            conn.close()


def list_sources(
    *,
    site: str | None = None,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
) -> list[sqlite3.Row]:
    """List known sources. When ``site`` is given, returns that location's
    sources plus all global (``location_id IS NULL``) entries.
    """
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    try:
        init_db(conn)
        if site:
            location_id = resolve_location_id(conn, site)
            return list(
                conn.execute(
                    """
                    SELECT ks.*, l.name AS location_name
                    FROM known_sources ks
                    LEFT JOIN locations l ON l.id = ks.location_id
                    WHERE ks.location_id = ? OR ks.location_id IS NULL
                    ORDER BY ks.freq_mhz
                    """,
                    (location_id,),
                )
            )
        return list(
            conn.execute(
                """
                SELECT ks.*, l.name AS location_name
                FROM known_sources ks
                LEFT JOIN locations l ON l.id = ks.location_id
                ORDER BY ks.freq_mhz
                """
            )
        )
    finally:
        if close:
            conn.close()


def import_csv(
    csv_path: Path | str,
    *,
    default_site: str | None = None,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
) -> int:
    """Bulk-import known sources from a CSV.

    Required headers: ``label``, ``freq_mhz``.
    Optional headers: ``bandwidth_khz``, ``source_type``, ``operator``,
      ``location_detail``, ``notes``, ``added_by``, ``site``.

    The ``site`` column (if present) names a registered location. An empty
    ``site`` column means the row is a *global* source. If a CSV has no
    ``site`` column at all, ``default_site`` is used for every row.
    """
    csv_path = Path(csv_path).expanduser().resolve()
    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True
    inserted = 0
    try:
        init_db(conn)
        with csv_path.open("r", newline="") as fh:
            for row in csv.DictReader(fh):
                if not row.get("label") or not row.get("freq_mhz"):
                    continue
                csv_site = _opt_str(row.get("site"))
                site = csv_site or default_site
                add_source(
                    KnownSource(
                        label=row["label"].strip(),
                        freq_mhz=float(row["freq_mhz"]),
                        bandwidth_khz=_opt_float(row.get("bandwidth_khz")),
                        source_type=_opt_str(row.get("source_type")),
                        operator=_opt_str(row.get("operator")),
                        location_detail=_opt_str(row.get("location_detail")),
                        notes=_opt_str(row.get("notes")),
                        added_by=_opt_str(row.get("added_by")),
                        site=site,
                    ),
                    conn=conn,
                )
                inserted += 1
        return inserted
    finally:
        if close:
            conn.close()


def _opt_str(v: str | None) -> str | None:
    if v is None:
        return None
    s = v.strip()
    return s or None


def _opt_float(v: str | None) -> float | None:
    s = _opt_str(v)
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        return None
