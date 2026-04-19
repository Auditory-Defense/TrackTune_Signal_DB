"""Command-line interface for the TrackTune signals database."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .db import DEFAULT_DB_PATH, get_connection, init_db
from .ingest import ScanParams, ingest_capture, ingest_directory
from .interferers import DEFAULT_TOLERANCE_KHZ, classify_channels, list_interferers
from .locations import Location, add_location, list_locations
from .research import build_links, open_links
from .sources import KnownSource, add_source, import_csv, list_sources


def _common_db_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help=f"Path to SQLite database file (default: {DEFAULT_DB_PATH}).",
    )


def _scan_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--scan-window-sec", type=float, default=0.25)
    p.add_argument("--scan-windows", type=int, default=6)
    p.add_argument("--scan-threshold-dbfs", type=float, default=-45.0)
    p.add_argument("--scan-min-separation-hz", type=float, default=10_000.0)
    p.add_argument("--scan-min-hits", type=int, default=2)
    p.add_argument("--max-channels", type=int, default=16)
    p.add_argument("--channel-prefix", default="ch")


def _scan_params_from_args(args: argparse.Namespace) -> ScanParams:
    return ScanParams(
        scan_window_sec=args.scan_window_sec,
        scan_windows=args.scan_windows,
        scan_threshold_dbfs=args.scan_threshold_dbfs,
        scan_min_separation_hz=args.scan_min_separation_hz,
        scan_min_hits=args.scan_min_hits,
        max_channels=args.max_channels,
        channel_prefix=args.channel_prefix,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tracktune-db",
        description="Catalog raceway NFM captures and flag interferer candidates.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Create the database schema.")
    _common_db_args(p_init)

    # -- Locations -----------------------------------------------------------
    p_addloc = sub.add_parser(
        "add-location", help="Register a raceway or capture site."
    )
    _common_db_args(p_addloc)
    p_addloc.add_argument("name", help='Location name (e.g. "Kern Raceway").')
    p_addloc.add_argument("--address")
    p_addloc.add_argument("--lat", type=float)
    p_addloc.add_argument("--lon", type=float)
    p_addloc.add_argument("--notes")

    p_lsloc = sub.add_parser("list-locations", help="List registered locations.")
    _common_db_args(p_lsloc)

    # -- Ingest --------------------------------------------------------------
    p_ing = sub.add_parser("ingest", help="Ingest a SigMF capture.")
    _common_db_args(p_ing)
    _scan_args(p_ing)
    p_ing.add_argument("meta", help="Path to the .sigmf-meta file.")
    p_ing.add_argument("--iq-data", help="Optional .sigmf-data override.")
    p_ing.add_argument("--site", help="Registered location name.")

    p_bulk = sub.add_parser("ingest-dir", help="Ingest every SigMF capture under a directory.")
    _common_db_args(p_bulk)
    _scan_args(p_bulk)
    p_bulk.add_argument("root", help="Directory to recurse into.")
    p_bulk.add_argument("--site", help="Registered location name (applies to all captures found).")

    p_caps = sub.add_parser("list-captures", help="List captures in the DB.")
    _common_db_args(p_caps)
    p_caps.add_argument("--site", help="Filter by location name.")

    # -- Known sources -------------------------------------------------------
    p_add = sub.add_parser("add-source", help="Add one known source.")
    _common_db_args(p_add)
    p_add.add_argument("label")
    p_add.add_argument("freq_mhz", type=float)
    p_add.add_argument("--site", help="Location name (omit for global source).")
    p_add.add_argument("--bandwidth-khz", type=float)
    p_add.add_argument("--source-type")
    p_add.add_argument("--operator")
    p_add.add_argument("--location-detail")
    p_add.add_argument("--notes")
    p_add.add_argument("--added-by")

    p_imp = sub.add_parser("import-sources", help="Bulk import known sources from CSV.")
    _common_db_args(p_imp)
    p_imp.add_argument("csv_path")
    p_imp.add_argument(
        "--site",
        help="Default location for rows that have no 'site' column or leave it blank.",
    )

    p_ls = sub.add_parser("list-sources", help="List known sources.")
    _common_db_args(p_ls)
    p_ls.add_argument("--site", help="Filter by location (plus globals).")

    # -- Interferers ---------------------------------------------------------
    p_class = sub.add_parser(
        "find-interferers",
        help="Classify detected channels vs known sources (scoped by location).",
    )
    _common_db_args(p_class)
    p_class.add_argument("--capture-id", help="Limit to a single capture id.")
    p_class.add_argument("--site", help="Limit to captures at this location.")
    p_class.add_argument(
        "--tolerance-khz",
        type=float,
        default=DEFAULT_TOLERANCE_KHZ,
        help="Match window around a known source (±kHz).",
    )

    p_show = sub.add_parser(
        "list-interferers",
        help="Show channels classified as interferer candidates.",
    )
    _common_db_args(p_show)
    p_show.add_argument("--capture-id")
    p_show.add_argument("--site", help="Filter by location.")

    # -- Research ------------------------------------------------------------
    p_res = sub.add_parser(
        "research",
        help="Print FCC ULS / RadioReference lookup URLs for a frequency.",
    )
    p_res.add_argument("freq_mhz", type=float, help="Center frequency in MHz.")
    p_res.add_argument("--window-khz", type=float, default=12.5)
    p_res.add_argument("--state", help="Two-letter US state (e.g. NC).")
    p_res.add_argument("--county", help="County name for ULS filter.")
    p_res.add_argument("--open", action="store_true", help="Open URLs in browser.")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db = getattr(args, "db", None)

    if args.cmd == "init":
        init_db(db_path=db)
        print(f"Initialized database at {db}")
        return 0

    if args.cmd == "add-location":
        add_location(
            Location(
                name=args.name,
                address=args.address,
                lat=args.lat,
                lon=args.lon,
                notes=args.notes,
            ),
            db_path=db,
        )
        print(f"Saved location: {args.name}")
        return 0

    if args.cmd == "list-locations":
        for r in list_locations(db_path=db):
            coords = (
                f"({r['lat']}, {r['lon']})"
                if r["lat"] is not None and r["lon"] is not None
                else ""
            )
            addr = f" {r['address']}" if r["address"] else ""
            print(f"{r['name']}{addr} {coords}".rstrip())
        return 0

    if args.cmd == "ingest":
        result = ingest_capture(
            args.meta,
            site=args.site,
            db_path=db,
            scan=_scan_params_from_args(args),
            iq_data_override=args.iq_data,
        )
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.cmd == "ingest-dir":
        results = ingest_directory(
            args.root,
            site=args.site,
            db_path=db,
            scan=_scan_params_from_args(args),
        )
        ok = sum(1 for r in results if "error" not in r)
        print(f"Ingested {ok}/{len(results)} captures")
        for r in results:
            if "error" in r:
                print(f"  [FAIL] {r['meta']}: {r['error']}", file=sys.stderr)
        return 0

    if args.cmd == "list-captures":
        with get_connection(db) as conn:
            init_db(conn)
            query = """
                SELECT c.id, c.timestamp, c.label, c.center_freq_mhz,
                       l.name AS site,
                       (SELECT COUNT(*) FROM channels ch WHERE ch.capture_id = c.id) AS n_channels
                FROM captures c
                LEFT JOIN locations l ON l.id = c.location_id
            """
            params: tuple = ()
            if args.site:
                query += " WHERE l.name = ?"
                params = (args.site,)
            query += " ORDER BY c.timestamp DESC"
            rows = conn.execute(query, params).fetchall()
        for r in rows:
            site = r["site"] or "-"
            print(
                f"{r['id']}  {r['timestamp']}  site={site}  "
                f"center={r['center_freq_mhz']} MHz  channels={r['n_channels']}  "
                f"label={r['label']}"
            )
        return 0

    if args.cmd == "add-source":
        add_source(
            KnownSource(
                label=args.label,
                freq_mhz=args.freq_mhz,
                bandwidth_khz=args.bandwidth_khz,
                source_type=args.source_type,
                operator=args.operator,
                location_detail=args.location_detail,
                notes=args.notes,
                added_by=args.added_by,
                site=args.site,
            ),
            db_path=db,
        )
        scope = f"@ {args.site}" if args.site else "(global)"
        print(f"Saved: {args.label} @ {args.freq_mhz} MHz {scope}")
        return 0

    if args.cmd == "import-sources":
        n = import_csv(args.csv_path, default_site=args.site, db_path=db)
        print(f"Imported {n} known sources from {args.csv_path}")
        return 0

    if args.cmd == "list-sources":
        for r in list_sources(site=args.site, db_path=db):
            scope = f"@ {r['location_name']}" if r["location_name"] else "(global)"
            bw = f" bw={r['bandwidth_khz']} kHz" if r["bandwidth_khz"] else ""
            typ = f" [{r['source_type']}]" if r["source_type"] else ""
            print(f"{r['freq_mhz']:10.4f} MHz  {r['label']}  {scope}{typ}{bw}")
        return 0

    if args.cmd == "find-interferers":
        results = classify_channels(
            capture_id=args.capture_id,
            site=args.site,
            tolerance_khz=args.tolerance_khz,
            db_path=db,
        )
        n_int = sum(1 for r in results if r.is_interferer)
        print(f"Evaluated {len(results)} channels; {n_int} flagged as interferer candidates.")
        return 0

    if args.cmd == "research":
        links = build_links(
            args.freq_mhz,
            window_khz=args.window_khz,
            state=args.state,
            county=args.county,
        )
        if args.open:
            n = open_links(links)
            print(f"Opened {n} URLs in browser for {args.freq_mhz} MHz")
        else:
            print(
                f"Research links for {args.freq_mhz} MHz "
                f"(±{args.window_khz / 2.0} kHz, state={args.state}, county={args.county}):"
            )
            for name, url in links.as_list():
                print(f"  {name}: {url}")
        return 0

    if args.cmd == "list-interferers":
        for r in list_interferers(
            capture_id=args.capture_id, site=args.site, db_path=db
        ):
            near = (
                f"nearest={r['nearest_known_label']} @ {r['nearest_known_freq_mhz']:.4f} "
                f"(Δ={r['delta_khz']:.1f} kHz)"
                if r["nearest_known_label"]
                else "nearest=<none>"
            )
            site = r["site"] or "-"
            print(
                f"{site}  {r['capture_id']}  ch={r['channel_label']}  "
                f"{r['rf_freq_mhz']:.4f} MHz  {near}"
            )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
