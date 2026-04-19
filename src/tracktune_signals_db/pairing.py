"""Resolve and validate SigMF (.sigmf-meta / .sigmf-data) file pairs.

A SigMF capture is always two files:
  * ``*.sigmf-meta``  — JSON metadata describing the capture
  * ``*.sigmf-data``  — the raw IQ samples (name overridable via
                        ``global.core:dataset`` in the meta)

Every ingest call must validate that *both* files exist and that the meta
is a real SigMF document (has a ``global`` section) before the scanner
touches the samples. This module centralizes that check so it stays
consistent across single-file ingest, directory ingest, and any future
callers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class SigMFPairingError(ValueError):
    """Raised when a meta/data pair cannot be resolved or validated."""


@dataclass(frozen=True)
class SigMFPair:
    meta_path: Path
    data_path: Path
    meta: dict


def _resolve_data_path(
    meta_path: Path, meta: dict, override: Path | str | None
) -> Path:
    """Mirror of ``scan_iq._resolve_sigmf_data_path`` — kept in sync so the
    ingest layer and the scanner never disagree about which data file
    belongs to a given meta.
    """
    if override:
        return Path(override).expanduser().resolve()

    global_node = meta.get("global") or {}
    if isinstance(global_node, dict):
        dataset = global_node.get("core:dataset")
        if isinstance(dataset, str) and dataset.strip():
            dataset_path = Path(dataset.strip())
            if dataset_path.is_absolute():
                return dataset_path
            return (meta_path.parent / dataset_path).resolve()

    return meta_path.with_suffix(".sigmf-data").resolve()


def resolve_pair(
    meta_path: Path | str,
    *,
    iq_data_override: Path | str | None = None,
) -> SigMFPair:
    """Validate that ``meta_path`` points at a real SigMF meta, find its
    paired data file, and return both paths plus the parsed meta dict.
    """
    meta_path = Path(meta_path).expanduser().resolve()
    if not meta_path.is_file():
        raise SigMFPairingError(f"SigMF meta not found: {meta_path}")

    try:
        with meta_path.open("r") as fh:
            meta = json.load(fh)
    except json.JSONDecodeError as exc:
        raise SigMFPairingError(f"{meta_path} is not valid JSON: {exc}") from exc

    if not isinstance(meta, dict) or "global" not in meta:
        raise SigMFPairingError(
            f"{meta_path} is not a SigMF metadata file (missing 'global' "
            f"section). The custom TrackTune JSON format (.json + .ci16_le) "
            f"is not supported yet — provide a '.sigmf-meta' / '.sigmf-data' "
            f"pair."
        )

    data_path = _resolve_data_path(meta_path, meta, iq_data_override)
    if not data_path.is_file():
        raise SigMFPairingError(
            f"Paired SigMF data file not found: {data_path} "
            f"(expected alongside {meta_path.name}; check 'global.core:dataset' "
            f"in the meta if the data file is elsewhere)."
        )

    return SigMFPair(meta_path=meta_path, data_path=data_path, meta=meta)


def iter_meta_files(root: Path | str) -> list[Path]:
    """Return every ``*.sigmf-meta`` under ``root`` (recursive, deduped)."""
    root = Path(root).expanduser().resolve()
    matches: set[Path] = set()
    for pat in ("*.sigmf-meta", "*.sigmf-meta.json"):
        matches.update(root.rglob(pat))
    return sorted(matches)
