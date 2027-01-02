'''
`elementbench` command line.

    elementbench analyze DIR    run a whole temperature study and write the tables
    elementbench app            open the native desktop UI (pywebview + local FastAPI)
    elementbench paths          where elementbench keeps its files
    elementbench nist status    is the NIST database built, and how big is it
    elementbench nist build     build / top up the NIST database (user only, uses the network)
    elementbench mcp            run the MCP server (for remote analysis)
'''

import argparse
import sys
from pathlib import Path
from .core import paths
from .nist import asd_build, asd_query, build, query


def _key_values(items: list[str] | None) -> dict[str, float] | None:
    '''["max_half_window=60", "lam=1e7"] -> {"max_half_window": 60.0, "lam": 1e7}.'''
    if not items:
        return None
    out = {}
    for item in items:
        name, sep, value = item.partition('=')
        try:
            out[name.strip()] = float(value)
        except ValueError:
            sep = ''
        if not sep or not name.strip():
            raise ValueError(f'--baseline-param needs NAME=NUMBER, got {item!r}')
    return out


def _cmd_analyze(args):
    from .libs.study import run_study       # keeps `elementbench paths` fast
    from .nist.query import NISTDatabaseMissing
    try:
        result = run_study(args.folder, elements=args.elements, baseline=args.baseline,
                           baseline_params=_key_values(args.baseline_param),
                           pattern=args.pattern, manifest=args.manifest,
                           temperatures=args.temperatures, ref=args.ref, n_lines=args.lines,
                           min_prominence=args.min_prominence, interferents=args.interferents,
                           scatter=not args.no_scatter, db_path=args.db)
    except (ValueError, FileNotFoundError, NISTDatabaseMissing) as e:
        print(f'error: {e}', file=sys.stderr)
        return 2
    print(result.summary())
    if args.out:
        written = result.save(args.out)
        print(f'\nwrote {len(written)} files to {written[0].parent}')
    return 0


def _cmd_app(args):
    try:
        from .app.launcher import launch
        launch(port=args.port, static_dir=args.static_dir, debug=args.debug)
    except ImportError as e:
        print(
            f'error: desktop app dependencies missing ({e}). '
            'Install with: pip install "elementbench[desktop]"',
            file=sys.stderr,
        )
        return 2
    except (FileNotFoundError, RuntimeError, NotImplementedError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 2
    return 0


def _cmd_paths(_args):
    print(f'data folder    : {paths.data_dir()}   (override with ${paths.ENV_DATA_DIR})')
    print(f'NIST Handbook  : {paths.nist_db_path()}')
    print(f'Handbook cache : {paths.nist_cache_dir()}')
    print(f'NIST ASD       : {paths.nist_asd_db_path()}')
    print(f'ASD cache      : {paths.nist_asd_cache_dir()}')


def _print_db_status(label: str, info: dict, build_hint: str) -> int:
    print(f'{label}:')
    print(f"  database : {info['path']}")
    if not info['exists']:
        print(f'  status   : not built (run `{build_hint}`)')
        return 1
    if 'error' in info:
        print(f"  status   : unreadable ({info['error']}); rebuild with `{build_hint} --force`")
        return 1
    print(f"  size     : {info['size_bytes'] / 1e6:.1f} MB, {info['elements']} elements")
    meta = info.get('meta') or {}
    if meta.get('asd_version'):
        print(f"  version  : NIST ASD v{meta['asd_version']} (retrieved {meta.get('retrieved_at', '?')})")
    for table, n in info['rows'].items():
        print(f'    {table:20s} {n:>8,} rows')
    return 0


def _cmd_nist_status(args):
    if args.source == 'asd':
        return _print_db_status(
            'NIST ASD',
            asd_query.asd_database_info(args.db),
            'elementbench nist build --source asd',
        )
    hb_rc = _print_db_status(
        'NIST Handbook',
        query.database_info(args.db),
        'elementbench nist build',
    )
    if args.source == 'all' and args.db is None:
        print()
        _print_db_status(
            'NIST ASD',
            asd_query.asd_database_info(),
            'elementbench nist build --source asd',
        )
    return hb_rc


def _cmd_nist_build(args):
    if args.source == 'asd':
        summary = asd_build.build_asd_database(
            db_path=args.db,
            elements=args.elements or None,
            stages=args.stages,
            wl_min_nm=args.wl_min,
            wl_max_nm=args.wl_max,
            force_refresh=args.force,
            cache_dir=args.cache_dir,
            use_cache=not args.no_cache,
        )
        print(
            f"ASD build complete: {summary['inserted']:,} inserted, "
            f"{summary['total_lines']:,} total lines across {summary['elements']} element(s)."
        )
        return 0
    build.run(args)
    return 0

def _cmd_mcp(args):
    try:
        from .mcp.server import run_stdio
    except ImportError as e:
        print(
            f'error: MCP server dependencies missing ({e}). '
            'Install with: pip install "elementbench[mcp]"',
            file=sys.stderr,
        )
        return 2
    if args.data_dir and not Path(args.data_dir).expanduser().is_dir():
        print(f'error: --data-dir is not a folder: {args.data_dir}', file=sys.stderr)
        return 2
    run_stdio(db_path=args.db, data_root=args.data_dir, output_root=args.output_dir)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='elementbench', description='ElementBench tools.')
    sub = parser.add_subparsers(dest='command', required=True)

    a = sub.add_parser('analyze', help='run a whole temperature study on a folder of .tdms files',
                       description='Example: elementbench analyze data/end_to_end --pattern '
                                   '"{element}/{sample}/*{temperature}*" --temperatures 300 350 400 '
                                   '--elements Ce Gd --out output/run1')
    a.add_argument('folder', help='study folder')
    how = a.add_mutually_exclusive_group(required=True)
    how.add_argument('--pattern', help='file-name template, e.g. "{element}/{sample}/*{temperature}*"')
    how.add_argument('--manifest', help='CSV or XLSX with columns file, element, sample, temperature[, use_columns]')
    a.add_argument('--elements', nargs='+', help='elements to analyse (default: all in the study)')
    a.add_argument('--baseline', default='snip', help='baseline method: snip (default) or airpls')
    a.add_argument('--baseline-param', action='append', metavar='NAME=VALUE',
                   help='baseline setting, repeatable, e.g. max_half_window=60 (SNIP) or lam=1e7 (airPLS)')
    a.add_argument('--temperatures', nargs='+', type=float, help='temperatures used, e.g. 300 350 400')
    a.add_argument('--ref', type=float, default=300, help='reference temperature (default 300)')
    a.add_argument('--lines', type=int, default=4, help='lines per element (default 4)')
    a.add_argument('--min-prominence', type=float, default=0.25,
                   help='line detection threshold, x median intensity (default 0.25)')
    a.add_argument('--interferents', nargs='+', help='extra elements whose lines to avoid')
    a.add_argument('--no-scatter', action='store_true', help='skip the location-to-location scatter')
    a.add_argument('--db', help='NIST database (default: the elementbench data folder)')
    a.add_argument('--out', help='folder to write the tables, settings.json and summary.txt into')
    a.set_defaults(func=_cmd_analyze)

    sub.add_parser('paths', help='show where elementbench keeps its files').set_defaults(func=_cmd_paths)

    app_cmd = sub.add_parser('app', help='open the native desktop app (pywebview + local API)')
    app_cmd.add_argument('--port', type=int, default=None,
                         help='loopback port (default: pick a free port automatically)')
    app_cmd.add_argument('--static-dir', default=None,
                         help='override built frontend directory (default: bundled app/static)')
    app_cmd.add_argument('--debug', action='store_true',
                         help='enable WebView2 DevTools inspector (F12)')
    app_cmd.set_defaults(func=_cmd_app)

    nist = sub.add_parser('nist', help='NIST Handbook and ASD line databases')
    nist_sub = nist.add_subparsers(dest='nist_command', required=True)
    b = nist_sub.add_parser('build', help='build or top up a local NIST database (downloads from physics.nist.gov)')
    b.add_argument('--source', choices=('handbook', 'asd'), default='handbook',
                   help='which NIST database to build (default: handbook)')
    build.add_arguments(b)
    b.add_argument('--stages', nargs='+', default=list(asd_build.DEFAULT_STAGES),
                   help='ASD only: ion stages to fetch (default: I II)')
    b.add_argument('--wl-min', type=float, default=asd_build.DEFAULT_WL_RANGE_NM[0],
                   help='ASD only: lower wavelength bound in nm (default: 180)')
    b.add_argument('--wl-max', type=float, default=asd_build.DEFAULT_WL_RANGE_NM[1],
                   help='ASD only: upper wavelength bound in nm (default: 1100)')
    b.set_defaults(func=_cmd_nist_build)
    s = nist_sub.add_parser('status', help='show whether the NIST databases exist and their row counts')
    s.add_argument('--source', choices=('all', 'handbook', 'asd'), default='all',
                   help='which database status to inspect (default: all)')
    s.add_argument('--db', help='database file override (default: the elementbench data folder)')
    s.set_defaults(func=_cmd_nist_status)

    mcp = sub.add_parser('mcp', help='run the MCP server (for remote analysis)')
    mcp.add_argument('--data-dir', help='only read data inside this folder (default: the elementbench data folder)')
    mcp.add_argument('--output-dir', help='only save results inside this folder (default: the elementbench data folder)')
    mcp.add_argument('--db', help='NIST database (default: the elementbench data folder)')
    mcp.set_defaults(func=_cmd_mcp)

    args = parser.parse_args(argv)
    return args.func(args) or 0


if __name__ == '__main__':
    sys.exit(main())
