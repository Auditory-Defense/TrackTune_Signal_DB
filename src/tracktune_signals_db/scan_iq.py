#!/usr/bin/env python3
"""Scan a SigMF IQ capture for likely channel center frequencies.

This is a self-contained, read-only, terminal-only utility for offline review
of SigMF recordings. It reads a ``.sigmf-meta`` JSON file plus the referenced
or paired ``.sigmf-data`` file, performs FFT-based peak detection across
multiple windows, and prints candidate channel frequencies to stdout.

Requirements:
  - Python 3 with NumPy installed.
  - SigMF metadata containing ``core:sample_rate``.
  - Center frequency present in ``captures[].core:frequency`` or one of the
    supported global fallbacks:
      - ``core:frequency``
      - ``da_demod:capture_center_freq_hz``
      - ``da_demod:requested_center_freq_hz``
  - IQ sample format ``core:datatype=ci16_le``.

Behavior:
  - The script only reads input files and never writes or edits any files.
  - If ``core:dataset`` is present, it is used to locate the IQ data file.
  - Otherwise the IQ data path defaults to a paired ``.sigmf-data`` file.
  - Results are printed as plain text key/value lines suitable for terminal
    use, copy/paste, or further scripting.

Examples:
  Show built-in help:
    python3 scan_sigmf_iq_channels.py --help

  Scan a capture using the paired ``.sigmf-data`` file:
    python3 scan_sigmf_iq_channels.py --sigmf-meta capture.sigmf-meta

  Scan with an explicit IQ data path:
    python3 scan_sigmf_iq_channels.py --sigmf-meta capture.sigmf-meta \\
        --iq-data /path/to/capture.sigmf-data

  Find fewer, stronger candidates:
    python3 scan_sigmf_iq_channels.py --sigmf-meta capture.sigmf-meta \\
        --scan-threshold-dbfs -50 --scan-min-hits 4 --max-channels 12

  Inspect more windows with wider channel spacing:
    python3 scan_sigmf_iq_channels.py --sigmf-meta capture.sigmf-meta \\
        --scan-windows 256 --scan-min-separation-hz 30000
"""

from __future__ import annotations

import argparse
import json
import textwrap
from pathlib import Path

try:
    import numpy as np
except ModuleNotFoundError as exc:
    raise SystemExit(
        "This script requires NumPy. Install it with `python3 -m pip install numpy`."
    ) from exc


def _coerce_float(value: object) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _extract_center_freq_hz(meta: dict) -> float:
    captures = meta.get("captures", [])
    if isinstance(captures, list):
        for capture in captures:
            if not isinstance(capture, dict):
                continue
            value = _coerce_float(capture.get("core:frequency"))
            if value is not None:
                return value

    global_node = meta.get("global", {})
    if isinstance(global_node, dict):
        for key in ("core:frequency", "da_demod:capture_center_freq_hz", "da_demod:requested_center_freq_hz"):
            value = _coerce_float(global_node.get(key))
            if value is not None:
                return value

    raise ValueError("SigMF meta has no usable center frequency")


def _channels_from_trigger_freqs(freqs_hz: list[float], label_prefix: str = "ch") -> list[dict]:
    unique_freqs_hz = sorted({int(round(freq_hz)) for freq_hz in freqs_hz})
    width = max(2, len(str(len(unique_freqs_hz))))
    return [
        {
            "label": f"{label_prefix}{index + 1:0{width}d}",
            "rf_freq_hz": rf_freq_hz,
        }
        for index, rf_freq_hz in enumerate(unique_freqs_hz)
    ]


def _channel_id_from_label(label: str, index: int) -> str:
    if not label:
        return f"ch{index + 1:02d}"
    cleaned = label.strip().replace("-", "_")
    if cleaned.startswith("ch_"):
        return cleaned.replace("ch_", "ch", 1)
    return cleaned


def _build_channel_list(sigmf_channels: list[dict], channel_prefix: str) -> list[dict]:
    channels_out = []
    for i, channel in enumerate(sigmf_channels):
        label = channel.get("label", "")
        channel_id = _channel_id_from_label(label, i) if label else f"{channel_prefix}{i + 1:02d}"
        rf_freq_hz = int(round(float(channel["rf_freq_hz"])))
        channels_out.append(
            {
                "id": channel_id,
                "source_id": channel_id,
                "rf_freq_hz": rf_freq_hz,
                "gain_db": 0,
            }
        )
    return channels_out


def _resolve_sigmf_data_path(meta_path: Path, meta: dict, iq_data_override: str | None) -> Path:
    if iq_data_override:
        return Path(iq_data_override)

    global_node = meta.get("global", {})
    if isinstance(global_node, dict):
        dataset = global_node.get("core:dataset")
        if isinstance(dataset, str) and dataset.strip():
            dataset_path = Path(dataset.strip())
            if dataset_path.is_absolute():
                return dataset_path
            return meta_path.parent / dataset_path

    return meta_path.with_suffix(".sigmf-data")


def _ci16le_to_complex64(raw_iq: np.ndarray) -> np.ndarray:
    i_samples = raw_iq[0::2].astype(np.float32, copy=False)
    q_samples = raw_iq[1::2].astype(np.float32, copy=False)
    return (i_samples + (1j * q_samples)).astype(np.complex64, copy=False) / np.float32(2048.0)


def _detect_strong_signals(
    iq_samples: np.ndarray,
    sample_rate_sps: int,
    center_freq_hz: int,
    threshold_dbfs: float,
    min_separation_hz: float,
) -> tuple[int, list[dict[str, float]]]:
    if iq_samples.size < 1024:
        return 0, []

    nfft = 1 << (int(iq_samples.size).bit_length() - 1)
    nfft = min(nfft, 131072)
    if nfft < 1024:
        return 0, []

    block = iq_samples[:nfft].astype(np.complex64, copy=False)
    block = block - np.mean(block)

    window = np.hanning(nfft).astype(np.float32)
    coherent_gain = float(np.mean(window))
    if coherent_gain <= 0.0:
        coherent_gain = 1.0

    spectrum = np.fft.fftshift(np.fft.fft(block * window))
    magnitude = np.abs(spectrum) / (float(nfft) * coherent_gain)
    power_dbfs = 20.0 * np.log10(np.maximum(magnitude, 1.0e-12))

    left = np.empty_like(power_dbfs)
    right = np.empty_like(power_dbfs)
    left[0] = power_dbfs[0]
    left[1:] = power_dbfs[:-1]
    right[-1] = power_dbfs[-1]
    right[:-1] = power_dbfs[1:]

    local_maxima = (power_dbfs > left) & (power_dbfs >= right) & (power_dbfs >= threshold_dbfs)
    candidate_bins = np.flatnonzero(local_maxima)
    if candidate_bins.size == 0:
        return 0, []

    bin_hz = float(sample_rate_sps) / float(nfft)
    min_sep_bins = max(1, int(round(min_separation_hz / bin_hz)))

    sorted_candidates = candidate_bins[np.argsort(power_dbfs[candidate_bins])[::-1]]
    selected_bins: list[int] = []
    for candidate in sorted_candidates:
        if all(abs(int(candidate) - existing) >= min_sep_bins for existing in selected_bins):
            selected_bins.append(int(candidate))

    peaks: list[dict[str, float]] = []
    for idx in selected_bins:
        offset_hz = (float(idx) - float(nfft // 2)) * bin_hz
        peaks.append(
            {
                "offset_hz": offset_hz,
                "rf_freq_hz": float(center_freq_hz) + offset_hz,
                "power_dbfs": float(power_dbfs[idx]),
            }
        )
    peaks.sort(key=lambda item: item["power_dbfs"], reverse=True)
    return len(peaks), peaks


def _choose_window_starts(total_complex_samples: int, window_complex_samples: int, scan_windows: int) -> list[int]:
    if scan_windows < 1:
        raise ValueError("--scan-windows must be >= 1")

    if total_complex_samples <= window_complex_samples:
        return [0]

    max_start = total_complex_samples - window_complex_samples
    if scan_windows == 1:
        return [max_start // 2]

    return sorted(
        {
            int(round((float(index) * float(max_start)) / float(scan_windows - 1)))
            for index in range(scan_windows)
        }
    )


def _merge_detected_peaks(
    window_peaks: list[tuple[int, list[dict[str, float]]]],
    min_separation_hz: float,
    min_hits: int,
    max_channels: int,
    center_freq_hz: int,
) -> list[dict[str, float | int]]:
    clusters: list[dict[str, object]] = []

    for window_index, peaks in window_peaks:
        for peak in peaks:
            freq_hz = float(peak["rf_freq_hz"])
            power_dbfs = float(peak["power_dbfs"])

            best_cluster: dict[str, object] | None = None
            best_delta_hz = float("inf")
            for cluster in clusters:
                cluster_freq_hz = float(cluster["freq_sum_hz"]) / float(cluster["observations"])
                delta_hz = abs(cluster_freq_hz - freq_hz)
                if delta_hz < min_separation_hz and delta_hz < best_delta_hz:
                    best_cluster = cluster
                    best_delta_hz = delta_hz

            if best_cluster is None:
                clusters.append(
                    {
                        "freq_sum_hz": freq_hz,
                        "observations": 1,
                        "best_power_dbfs": power_dbfs,
                        "window_indices": {window_index},
                    }
                )
                continue

            best_cluster["freq_sum_hz"] = float(best_cluster["freq_sum_hz"]) + freq_hz
            best_cluster["observations"] = int(best_cluster["observations"]) + 1
            best_cluster["best_power_dbfs"] = max(float(best_cluster["best_power_dbfs"]), power_dbfs)
            window_indices = best_cluster["window_indices"]
            assert isinstance(window_indices, set)
            window_indices.add(window_index)

    merged: list[dict[str, float | int]] = []
    for cluster in clusters:
        window_indices = cluster["window_indices"]
        assert isinstance(window_indices, set)
        hits = len(window_indices)
        if hits < min_hits:
            continue

        observations = int(cluster["observations"])
        avg_freq_hz = float(cluster["freq_sum_hz"]) / float(max(1, observations))
        merged.append(
            {
                "rf_freq_hz": int(round(avg_freq_hz)),
                "hits": hits,
                "best_power_dbfs": float(cluster["best_power_dbfs"]),
            }
        )

    merged.sort(
        key=lambda item: (
            -int(item["hits"]),
            -float(item["best_power_dbfs"]),
            abs(int(item["rf_freq_hz"]) - center_freq_hz),
        )
    )
    return merged[:max_channels]


def _scan_sigmf_iq_channels(
    meta_path: Path,
    meta: dict,
    *,
    iq_data_override: str | None,
    scan_window_sec: float,
    scan_windows: int,
    scan_threshold_dbfs: float,
    scan_min_separation_hz: float,
    scan_min_hits: int,
    max_channels: int,
    channel_prefix: str,
) -> tuple[list[dict], dict[str, object]]:
    global_node = meta.get("global", {})
    if not isinstance(global_node, dict):
        raise ValueError("SigMF meta has no valid global section")

    datatype = str(global_node.get("core:datatype") or "").strip().lower()
    if datatype != "ci16_le":
        raise ValueError(
            f"offline IQ scan currently supports only core:datatype=ci16_le; got {datatype or 'unknown'}"
        )

    sample_rate = _coerce_float(global_node.get("core:sample_rate"))
    if sample_rate is None:
        raise ValueError("SigMF meta has no usable core:sample_rate")
    sample_rate_sps = int(round(sample_rate))
    if sample_rate_sps <= 0:
        raise ValueError("SigMF meta core:sample_rate must be > 0")

    center_freq_hz = int(round(_extract_center_freq_hz(meta)))
    data_path = _resolve_sigmf_data_path(meta_path, meta, iq_data_override)
    if not data_path.exists():
        raise ValueError(f"SigMF data file not found for offline scan: {data_path}")
    if not data_path.is_file():
        raise ValueError(f"SigMF data path is not a file: {data_path}")

    if scan_window_sec <= 0.0:
        raise ValueError("--scan-window-sec must be > 0")
    # scan_windows <= 0 is reinterpreted as "tile the entire file" further
    # down, once window_complex_samples and total_complex_samples are known.
    if scan_min_hits < 1:
        raise ValueError("--scan-min-hits must be >= 1")

    raw_iq = np.memmap(data_path, dtype="<i2", mode="r")
    usable_i16_count = int(raw_iq.size - (raw_iq.size % 2))
    total_complex_samples = usable_i16_count // 2
    if total_complex_samples < 1024:
        raise ValueError("SigMF data file is too short for offline scan (need at least 1024 complex samples)")

    window_complex_samples = int(round(scan_window_sec * float(sample_rate_sps)))
    if window_complex_samples < 1024:
        raise ValueError("--scan-window-sec is too small for offline scan at this sample rate")
    window_complex_samples = min(window_complex_samples, total_complex_samples, 131072)

    # scan_windows <= 0 means "tile the entire file": pick enough windows to
    # cover every sample at least once (ceil(total/W)). Users who want a
    # cheaper sparse scan pass an explicit positive integer.
    if scan_windows <= 0:
        scan_windows = max(
            1,
            (total_complex_samples + window_complex_samples - 1) // window_complex_samples,
        )

    starts = _choose_window_starts(total_complex_samples, window_complex_samples, scan_windows)
    window_peak_sets: list[tuple[int, list[dict[str, float]]]] = []
    per_window_peak_limit = max(32, max_channels * 8)

    for window_index, start_complex in enumerate(starts):
        start_i16 = start_complex * 2
        end_i16 = start_i16 + (window_complex_samples * 2)
        window_raw = np.asarray(raw_iq[start_i16:end_i16], dtype=np.int16)
        iq_samples = _ci16le_to_complex64(window_raw)
        _, peaks = _detect_strong_signals(
            iq_samples=iq_samples,
            sample_rate_sps=sample_rate_sps,
            center_freq_hz=center_freq_hz,
            threshold_dbfs=scan_threshold_dbfs,
            min_separation_hz=scan_min_separation_hz,
        )
        if peaks:
            window_peak_sets.append((window_index, peaks[:per_window_peak_limit]))

    merged_peaks = _merge_detected_peaks(
        window_peaks=window_peak_sets,
        min_separation_hz=scan_min_separation_hz,
        min_hits=scan_min_hits,
        max_channels=max_channels,
        center_freq_hz=center_freq_hz,
    )
    if not merged_peaks:
        raise ValueError("offline IQ scan found no candidate channels")

    channels = _channels_from_trigger_freqs(
        [float(peak["rf_freq_hz"]) for peak in merged_peaks],
        label_prefix=channel_prefix,
    )
    return channels, {
        "data_path": str(data_path),
        "total_complex_samples": total_complex_samples,
        "window_complex_samples": window_complex_samples,
        "windows_requested": scan_windows,
        "windows_used": len(starts),
        "threshold_dbfs": float(scan_threshold_dbfs),
        "min_separation_hz": float(scan_min_separation_hz),
        "min_hits": int(scan_min_hits),
        "peaks": merged_peaks,
    }


class _HelpFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=textwrap.dedent(__doc__ or "").strip(),
        formatter_class=_HelpFormatter,
    )
    parser.add_argument(
        "--sigmf-meta",
        required=True,
        help="Path to the input SigMF metadata file.",
    )
    parser.add_argument(
        "--iq-data",
        help=(
            "Optional override for the IQ data file. When omitted, the script "
            "uses core:dataset from metadata if present, otherwise a paired "
            ".sigmf-data file next to --sigmf-meta."
        ),
    )
    parser.add_argument(
        "--scan-window-sec",
        type=float,
        default=0.25,
        help=(
            "Length of each analysis window, in seconds, before FFT peak "
            "detection. Larger windows improve frequency resolution but can "
            "blur short transmissions."
        ),
    )
    parser.add_argument(
        "--scan-windows",
        type=int,
        default=128,
        help=(
            "Number of evenly spaced windows to inspect across the capture. "
            "Higher values improve confidence but increase scan time."
        ),
    )
    parser.add_argument(
        "--scan-threshold-dbfs",
        type=float,
        default=-60.0,
        help="Minimum FFT peak level, in dBFS, for a signal candidate to be considered.",
    )
    parser.add_argument(
        "--scan-min-separation-hz",
        type=float,
        default=25_000.0,
        help=(
            "Minimum spacing between distinct detected signals. Peaks closer "
            "than this are treated as the same channel candidate."
        ),
    )
    parser.add_argument(
        "--scan-min-hits",
        type=int,
        default=2,
        help=(
            "Minimum number of scan windows in which a frequency cluster must "
            "appear before it is reported."
        ),
    )
    parser.add_argument(
        "--channel-prefix",
        default="ch",
        help="Prefix used when generating printed channel_id/source_id values.",
    )
    parser.add_argument(
        "--max-channels",
        type=int,
        default=24,
        help="Maximum number of candidate channels to print.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    meta_path = Path(args.sigmf_meta)
    if not meta_path.exists():
        raise SystemExit(f"sigmf meta file not found: {meta_path}")
    if args.max_channels < 1:
        raise SystemExit("--max-channels must be >= 1")

    try:
        with meta_path.open("r", encoding="utf-8") as f:
            meta = json.load(f)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"failed to parse SigMF metadata {meta_path}: {exc}") from exc

    global_node = meta.get("global", {})
    if not isinstance(global_node, dict):
        raise SystemExit("SigMF meta has no valid global section")

    sample_rate = _coerce_float(global_node.get("core:sample_rate"))
    if sample_rate is None:
        raise SystemExit("SigMF meta has no usable core:sample_rate")

    try:
        center_freq = _extract_center_freq_hz(meta)
        scanned_channels, scan_summary = _scan_sigmf_iq_channels(
            meta_path,
            meta,
            iq_data_override=args.iq_data,
            scan_window_sec=args.scan_window_sec,
            scan_windows=args.scan_windows,
            scan_threshold_dbfs=args.scan_threshold_dbfs,
            scan_min_separation_hz=args.scan_min_separation_hz,
            scan_min_hits=args.scan_min_hits,
            max_channels=args.max_channels,
            channel_prefix=args.channel_prefix,
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    channels_out = _build_channel_list(scanned_channels, args.channel_prefix)

    print(
        f"input_sigmf={meta_path} channel_source=offline_iq_scan "
        f"sample_rate_sps={int(round(sample_rate))} center_freq_hz={int(round(center_freq))}"
    )
    print(
        f"scan_iq_data={scan_summary['data_path']} "
        f"total_complex_samples={scan_summary['total_complex_samples']} "
        f"window_complex_samples={scan_summary['window_complex_samples']} "
        f"windows_used={scan_summary['windows_used']}/{scan_summary['windows_requested']} "
        f"threshold_dbfs={float(scan_summary['threshold_dbfs']):.1f} "
        f"min_separation_hz={float(scan_summary['min_separation_hz']):.1f} "
        f"min_hits={scan_summary['min_hits']}"
    )

    print(f"channels_found={len(channels_out)}")
    for channel in channels_out:
        print(
            f"channel_id={channel['id']} source_id={channel['source_id']} "
            f"rf_freq_hz={channel['rf_freq_hz']}"
        )

    peaks = scan_summary.get("peaks", [])
    if isinstance(peaks, list):
        for peak in peaks:
            if not isinstance(peak, dict):
                continue
            print(
                f"scan_peak_rf_freq_hz={int(peak['rf_freq_hz'])} "
                f"hits={int(peak['hits'])} "
                f"best_power_dbfs={float(peak['best_power_dbfs']):.1f}"
            )


if __name__ == "__main__":
    main()
