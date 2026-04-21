"""Ingest SigMF IQ captures into the signals database.

Channel detection is delegated to ``scan_iq.py`` (imported dynamically from
the TrackTune project root). Each capture row is keyed by its SigMF
metadata file path so re-ingesting the same capture updates rather than
duplicates.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .db import get_connection, init_db
from .locations import resolve_location_id
from .pairing import SigMFPair, iter_meta_files, resolve_pair


# ---------------------------------------------------------------------------
# scan_iq.py loader
# ---------------------------------------------------------------------------

_SCAN_IQ_ENV_VAR = "TRACKTUNE_SCAN_IQ_PATH"


def _locate_scan_iq() -> Path:
    override = os.environ.get(_SCAN_IQ_ENV_VAR)
    if override:
        p = Path(override).expanduser().resolve()
        if p.is_file():
            return p
        raise FileNotFoundError(f"{_SCAN_IQ_ENV_VAR}={override!r} is not a file")

    here = Path(__file__).resolve()
    bundled = here.parent / "scan_iq.py"
    if bundled.is_file():
        return bundled

    for parent in here.parents:
        candidate = parent / "scan_iq.py"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "Could not locate scan_iq.py. Set TRACKTUNE_SCAN_IQ_PATH to its absolute path."
    )


def _load_scan_iq():
    path = _locate_scan_iq()
    spec = importlib.util.spec_from_file_location("tracktune_scan_iq", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not build import spec for {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["tracktune_scan_iq"] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Scan parameters
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ScanParams:
    scan_window_sec: float = 0.25
    scan_windows: int = 0  # 0 = auto: tile the entire file (1 window per window-sized chunk)
    scan_threshold_dbfs: float = -60
    scan_min_separation_hz: float = 10_000.0
    scan_min_hits: int = 2
    max_channels: int = 16
    channel_prefix: str = "ch"


# ---------------------------------------------------------------------------
# Capture-row extraction
# ---------------------------------------------------------------------------


def _capture_id(pair: SigMFPair) -> str:
    digest = hashlib.sha1(str(pair.meta_path).encode("utf-8")).hexdigest()[:12]
    return f"{pair.meta_path.stem}-{digest}"


def _capture_row(pair: SigMFPair, scan_iq_mod: Any) -> dict:
    meta = pair.meta
    global_node = meta.get("global", {}) or {}
    captures = meta.get("captures") or []
    first_cap = captures[0] if captures and isinstance(captures[0], dict) else {}

    center_hz = scan_iq_mod._extract_center_freq_hz(meta)
    sample_rate = global_node.get("core:sample_rate")

    timestamp = (
        first_cap.get("core:datetime")
        or global_node.get("core:datetime")
        or global_node.get("da_demod:capture_started_utc")
    )
    label = global_node.get("core:description") or pair.meta_path.stem

    # Duration: prefer the explicit da_demod vendor field, else derive from
    # complex_samples / sample_rate. Leaves None if neither is computable.
    duration_sec = global_node.get("da_demod:duration_sec")
    if duration_sec is None:
        complex_samples = global_node.get("da_demod:complex_samples")
        if complex_samples and sample_rate:
            duration_sec = float(complex_samples) / float(sample_rate)

    return {
        "id": _capture_id(pair),
        "timestamp": timestamp,
        "center_freq_mhz": center_hz / 1_000_000.0 if center_hz else None,
        "sample_rate_msps": (float(sample_rate) / 1_000_000.0) if sample_rate else None,
        "duration_sec": duration_sec,
        "rx_gain_db": global_node.get("da_demod:rx_gain_db"),
        "label": label,
        "iq_file": str(pair.data_path),
        "meta_file": str(pair.meta_path),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def ingest_capture(
    meta_path: Path | str,
    *,
    site: str | None = None,
    conn: sqlite3.Connection | None = None,
    db_path: Path | str | None = None,
    scan: ScanParams | None = None,
    iq_data_override: Path | str | None = None,
) -> dict:
    """Ingest one SigMF capture, running scan_iq to detect channels.

    Args:
      meta_path: path to the ``.sigmf-meta`` file.
      site: name of a pre-registered location (``tracktune-db add-location``).
            Optional — captures without a site are still accepted.
      iq_data_override: explicit path to the paired ``.sigmf-data`` file,
            used when the file is in a non-standard location.

    Returns a summary dict with capture id, channel count, resolved data
    file path, and the raw scan metadata produced by scan_iq.
    """
    pair = resolve_pair(meta_path, iq_data_override=iq_data_override)

    scan = scan or ScanParams()
    scan_iq_mod = _load_scan_iq()

    channels, scan_info = scan_iq_mod._scan_sigmf_iq_channels(
        meta_path=pair.meta_path,
        meta=pair.meta,
        iq_data_override=str(pair.data_path),
        scan_window_sec=scan.scan_window_sec,
        scan_windows=scan.scan_windows,
        scan_threshold_dbfs=scan.scan_threshold_dbfs,
        scan_min_separation_hz=scan.scan_min_separation_hz,
        scan_min_hits=scan.scan_min_hits,
        max_channels=scan.max_channels,
        channel_prefix=scan.channel_prefix,
    )

    cap = _capture_row(pair, scan_iq_mod)

    close = False
    if conn is None:
        conn = get_connection(db_path)
        close = True

    try:
        init_db(conn)
        location_id = resolve_location_id(conn, site)

        conn.execute(
            """
            INSERT INTO captures (
                id, location_id, timestamp, label, center_freq_mhz,
                sample_rate_msps, duration_sec, rx_gain_db, iq_file, meta_file
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                location_id      = excluded.location_id,
                timestamp        = excluded.timestamp,
                label            = excluded.label,
                center_freq_mhz  = excluded.center_freq_mhz,
                sample_rate_msps = excluded.sample_rate_msps,
                duration_sec     = excluded.duration_sec,
                rx_gain_db       = excluded.rx_gain_db,
                iq_file          = excluded.iq_file,
                meta_file        = excluded.meta_file
            """,
            (
                cap["id"], location_id, cap["timestamp"], cap["label"],
                cap["center_freq_mhz"], cap["sample_rate_msps"],
                cap["duration_sec"], cap["rx_gain_db"],
                cap["iq_file"], cap["meta_file"],
            ),
        )

        conn.execute("DELETE FROM channels WHERE capture_id = ?", (cap["id"],))
        for ch in channels:
            conn.execute(
                """
                INSERT INTO channels (capture_id, channel_id, rf_freq_hz, label, source)
                VALUES (?, ?, ?, ?, 'scan_iq')
                """,
                (
                    cap["id"],
                    ch.get("label") or ch.get("id"),
                    int(ch["rf_freq_hz"]),
                    ch.get("label"),
                ),
            )
        conn.commit()
    finally:
        if close:
            conn.close()

    return {
        "capture_id": cap["id"],
        "site": site,
        "channels_detected": len(channels),
        "meta_file": str(pair.meta_path),
        "iq_file": str(pair.data_path),
        "scan_info": scan_info,
    }


def ingest_directory(
    root: Path | str,
    *,
    site: str | None = None,
    db_path: Path | str | None = None,
    scan: ScanParams | None = None,
) -> list[dict]:
    """Ingest every ``*.sigmf-meta`` under ``root``."""
    metas = iter_meta_files(root)
    results = []
    for meta in metas:
        try:
            res = ingest_capture(meta, site=site, db_path=db_path, scan=scan)
            results.append({"meta": str(meta), **res})
        except Exception as exc:  # pragma: no cover - best-effort batch
            results.append({"meta": str(meta), "error": str(exc)})
    return results
