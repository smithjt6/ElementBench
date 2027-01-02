'''
Read-only queries on the local NIST ASD SQLite database built by `elementbench.nist.asd_build`.

Every function opens `nist_asd.sqlite` read-only (`?mode=ro`), so nothing here can modify the
database. Energies are stored in cm^-1 (matching `nist_handbook.sqlite`) and converted to eV
(`CM1_PER_EV = 8065.543937`) when queried.
'''

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.paths import nist_asd_db_path
from .asd_build import ASD_ELEMENTS, roman_stage
from .query import NISTDatabaseMissing

# CODATA 2018 exact conversion factor: 1 eV = 8065.543937... cm^-1
CM1_PER_EV = 8065.543937

ASD_TABLES = ('asd_lines',)

REQUIRED_ASD_COLUMNS: dict[str, set[str]] = {
    'build_meta': {'key', 'value'},
    'asd_crawl_log': {'element', 'ion_stage', 'dataset', 'wl_min_nm', 'wl_max_nm', 'line_count'},
    'asd_lines': {
        'element', 'species', 'ion_stage',
        'wl_obs_nm', 'unc_obs_nm', 'wl_ritz_nm', 'unc_ritz_nm', 'wl_ritz_flags',
        'wl_source', 'medium', 'wl_air_nm',
        'rel_int', 'rel_int_flags', 'aki_s1', 'has_aki', 'accuracy', 'transition_type',
        'ei_cm1', 'ei_flags', 'ek_cm1', 'ek_flags', 'gi', 'gk',
        'line_ref_raw', 'tp_ref_raw',
    },
}

_ELEMENT_ORDER: dict[str, int] = {sym: idx for idx, sym in enumerate(ASD_ELEMENTS)}

ASD_LINE_COLUMNS: list[str] = [
    'element', 'species', 'ion_stage', 'wavelength_nm', 'wl_obs_nm', 'unc_obs_nm',
    'wl_ritz_nm', 'unc_ritz_nm', 'wl_ritz_flags', 'wl_source', 'medium',
    'rel_int', 'rel_int_flags', 'aki_s1', 'has_aki', 'accuracy', 'transition_type',
    'ei_cm1', 'ei_ev', 'ei_flags', 'ek_cm1', 'ek_ev', 'ek_flags', 'gi', 'gk',
    'config_i', 'term_i', 'j_i', 'config_k', 'term_k', 'j_k',
    'line_ref_raw', 'tp_ref_raw',
]

ASD_NEAR_COLUMNS: list[str] = [
    'peak_nm', 'element', 'species', 'wavelength_nm', 'delta_nm',
    'rel_int', 'rel_int_flags', 'aki_s1', 'has_aki', 'accuracy', 'transition_type',
    'ei_ev', 'ek_ev', 'wl_source', 'wl_ritz_flags',
]


class ASDDatabaseMissing(NISTDatabaseMissing):
    '''The NIST ASD database has not been built (or is not where it was expected).'''


def resolve_asd_db(db_path: str | Path | None = None) -> Path:
    '''The ASD database file to use: `db_path` if given, else the default location. Must exist.'''
    path = Path(db_path) if db_path else nist_asd_db_path()
    if not path.is_file():
        raise ASDDatabaseMissing(
            f'NIST ASD database not found at {path}. Build it with '
            '`elementbench nist build --source asd`, or pass db_path= to use another file.'
        )
    return path


def connect_asd(db_path: str | Path | None = None) -> sqlite3.Connection:
    '''Read-only connection to `nist_asd.sqlite`.'''
    path = resolve_asd_db(db_path)
    return sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)


def _missing_asd_columns(con: sqlite3.Connection) -> list[str]:
    missing: list[str] = []
    for table, required in REQUIRED_ASD_COLUMNS.items():
        cols = {row[1] for row in con.execute(f'PRAGMA table_info({table})').fetchall()}
        for col in sorted(required - cols):
            missing.append(f'{table}.{col}')
    return missing


def asd_database_info(db_path: str | Path | None = None) -> dict:
    '''
    Status of `nist_asd.sqlite` for the CLI, Settings UI, and `nist_status`. Never raises if missing.

    Returns a dict with 'path', 'exists', and when valid: 'size_bytes', 'elements', 'rows',
    and 'meta' (`asd_version`, `retrieved_at`, `parser_version`, ...). If the file exists but
    is unreadable or has an outdated schema, 'error' describes why and 'elements'/'rows' are omitted.
    '''
    path = Path(db_path) if db_path else nist_asd_db_path()
    info: dict = {'path': str(path), 'exists': path.is_file()}
    if not info['exists']:
        return info
    info['size_bytes'] = path.stat().st_size
    try:
        with closing(connect_asd(path)) as con:
            missing = _missing_asd_columns(con)
            if missing:
                info['error'] = (
                    f"Outdated NIST ASD schema (missing {', '.join(missing)}). "
                    'Rebuild with `elementbench nist build --source asd --force`.'
                )
                return info
            info['elements'] = con.execute(
                "SELECT COUNT(DISTINCT element) FROM asd_crawl_log WHERE dataset = 'lines'"
            ).fetchone()[0]
            info['rows'] = {
                t: con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ASD_TABLES
            }
            info['meta'] = dict(con.execute('SELECT key, value FROM build_meta').fetchall())
    except sqlite3.Error as exc:
        info.pop('elements', None)
        info.pop('rows', None)
        info['error'] = f'{type(exc).__name__}: {exc}'
    return info


def asd_elements(db_path: str | Path | None = None) -> list[str]:
    '''Symbols of every element crawled into `nist_asd.sqlite`, ordered by atomic number.'''
    with closing(connect_asd(db_path)) as con:
        rows = con.execute(
            "SELECT DISTINCT element FROM asd_crawl_log WHERE dataset = 'lines'"
        ).fetchall()
    return sorted((r[0] for r in rows), key=lambda sym: (_ELEMENT_ORDER.get(sym, 999), sym))


# =====================================================================
# LINE QUERIES
# =====================================================================

def asd_lines(
    element: str,
    *,
    species: Sequence[str] = ('I', 'II'),
    wl_range: tuple[float, float] = (186.0, 1050.0),
    has_aki_only: bool = False,
    include_forbidden: bool = True,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    '''
    Query `asd_lines` for one element, ion stages, and air wavelength range.

    Args:
        element: chemical symbol, e.g. 'Ce' (case-insensitive).
        species: ion stages to include, e.g. ('I', 'II').
        wl_range: `(lo, hi)` air wavelength bounds in nm.
        has_aki_only: if True, restrict to transitions with tabulated `aki_s1`.
        include_forbidden: if False, restrict to allowed E1 transitions.
        db_path: optional override path to `nist_asd.sqlite`.

    Returns:
        DataFrame with columns `ASD_LINE_COLUMNS` (`wl_air_nm` aliased as `wavelength_nm`,
        plus `ei_ev` and `ek_ev` converted from cm^-1), sorted by `rel_int` desc, `aki_s1`
        desc (nulls last), then `wavelength_nm` asc.
    '''
    elem = element.strip().capitalize()

    stages = [roman_stage(s) for s in species]
    if not stages:
        raise ValueError("species must be non-empty")

    lo, hi = wl_range
    if lo > hi:
        raise ValueError(f"wl_range lower bound ({lo}) must be <= upper bound ({hi})")

    placeholders = ", ".join("?" for _ in stages)
    conditions = [
        "element = ?",
        f"ion_stage IN ({placeholders})",
        "wl_air_nm BETWEEN ? AND ?",
    ]
    
    params: list[str | float] = [elem, *stages, lo, hi]

    if has_aki_only:
        conditions.append("has_aki = 1")

    if not include_forbidden:
        conditions.append("COALESCE(transition_type, '') = ''")

    sql = f"""
        SELECT *, wl_air_nm AS wavelength_nm
        FROM asd_lines
        WHERE {' AND '.join(conditions)}
    """

    with closing(connect_asd(db_path)) as conn:
        df = pd.read_sql_query(sql, conn, params=params)

    df["ei_ev"] = df["ei_cm1"] / CM1_PER_EV
    df["ek_ev"] = df["ek_cm1"] / CM1_PER_EV

    df = df.sort_values(
        by=["rel_int", "aki_s1", "wavelength_nm"],
        ascending=[False, False, True],
        na_position="last",
        kind="stable",
    )

    return df[ASD_LINE_COLUMNS].reset_index(drop=True)


def asd_lines_near(
    wavelengths,
    *,
    tol: float = 0.1,
    elements: Sequence[str] | None = None,
    species: Sequence[str] = ('I', 'II'),
    has_aki_only: bool = False,
    include_forbidden: bool = True,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    '''
    Find candidate NIST ASD lines within `tol` nm (air wavelength) of observed peak wavelengths.

    Args:
        wavelengths: single wavelength (nm) or sequence/array of peak wavelengths.
        tol: search half-window around each peak in nm.
        elements: optional list of chemical symbols to restrict matches to.
        species: ion stages to include, e.g. ('I', 'II').
        has_aki_only: if True, restrict to transitions with tabulated `aki_s1`.
        include_forbidden: if False, restrict to allowed E1 transitions.
        db_path: optional override path to `nist_asd.sqlite`.

    Returns:
        DataFrame with columns `ASD_NEAR_COLUMNS`, sorted by `peak_nm` asc, `|delta_nm|` asc,
        `rel_int` desc, and `aki_s1` desc.
    '''
    peaks = np.unique(np.atleast_1d(np.asarray(wavelengths, dtype=float)))
    cols = ASD_NEAR_COLUMNS

    if peaks.size == 0:
        return pd.DataFrame(columns=cols)

    stages = [roman_stage(s) for s in species]
    if not stages:
        raise ValueError('species must be non-empty')

    where = [
        'wl_air_nm BETWEEN ? AND ?',
        f"ion_stage IN ({','.join('?' * len(stages))})",
    ]
    params: list = [float(peaks.min() - tol), float(peaks.max() + tol), *stages]

    if elements is not None:
        els = [e.strip().capitalize() for e in elements]
        where.append(f"element IN ({','.join('?' * len(els))})")
        params.extend(els)
    if has_aki_only:
        where.append('has_aki = 1')
    if not include_forbidden:
        where.append("COALESCE(transition_type, '') = ''")

    sql = (
        'SELECT element, species, wl_air_nm AS wavelength_nm, '
        'rel_int, rel_int_flags, aki_s1, has_aki, accuracy, transition_type, '
        'ei_cm1, ek_cm1, wl_source, wl_ritz_flags '
        f"FROM asd_lines WHERE {' AND '.join(where)}"
    )
    with closing(connect_asd(db_path)) as con:
        lines = pd.read_sql_query(sql, con, params=params)

    if lines.empty:
        return pd.DataFrame(columns=cols)

    lines['ei_ev'] = lines['ei_cm1'] / CM1_PER_EV
    lines['ek_ev'] = lines['ek_cm1'] / CM1_PER_EV

    delta = lines.wavelength_nm.to_numpy()[None, :] - peaks[:, None]
    mask = np.abs(delta) <= tol
    peak_idx, line_idx = np.nonzero(mask)
    out = lines.iloc[line_idx].reset_index(drop=True)
    out.insert(0, 'peak_nm', peaks[peak_idx])
    out['delta_nm'] = delta[peak_idx, line_idx]

    out = out.assign(
        _dist=out.delta_nm.abs(),
        _neg_int=-out.rel_int.fillna(0),
        _neg_aki=-out.aki_s1.fillna(0),
    )

    out = out.sort_values(['peak_nm', '_dist', '_neg_int', '_neg_aki'], kind='stable')

    return out[cols].reset_index(drop=True)
