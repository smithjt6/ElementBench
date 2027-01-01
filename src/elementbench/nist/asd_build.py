'''
NIST Atomic Spectra Database (ASD) -> Local SQLite Builder (`nist_asd.sqlite`).

USER-ONLY (Tier 3): this module uses the network and writes the shared `nist_asd.sqlite`
database beside `nist_handbook.sqlite` (never touching the Handbook DB). It is run from
the CLI or Settings UI, and is NEVER exposed to MCP / LLMs.

Raw TSV responses are cached under `core.paths.nist_asd_cache_dir()` with Windows-safe
filenames so re-parsing needs no network.
'''

from __future__ import annotations

import csv
import html as html_lib
import io
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.robotparser
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import requests

from .. import __version__
from ..core.jobs import JobCancelled
from ..core.paths import nist_asd_cache_dir, nist_asd_db_path
from .build import NIST_ELEMENTS, ROBOTS_URL, air_wavelength, insert_rows

ASD_LINES_URL = 'https://physics.nist.gov/cgi-bin/ASD/lines1.pl'
ASD_USER_AGENT = f'ElementBench/{__version__} (Academic Spectroscopy Research; NIST ASD Cacher)'
ASD_VERSION_DEFAULT = '5.12'
PARSER_VERSION = 1
REQUEST_TIMEOUT = 60.0        # Fe I-II can take ~5s and ~2.6 MB; leave generous headroom
DEFAULT_STAGES: tuple[str, ...] = ('I', 'II')
DEFAULT_WL_RANGE_NM: tuple[float, float] = (180.0, 1100.0)
PAIRS = {"(": ")", "[": "]", "{": "}", "'": "'", '"': '"'}
NUM_RE = re.compile(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')


# ASD covers Z=1..118 (Handbook stops at Es, Z=99). Default build fetches Z=1..99;
# Z=100..118 can also be requested explicitly (e.g. elements=['Fm']).
ASD_ELEMENTS: dict[str, str] = {
    **NIST_ELEMENTS,
    'Fm': 'fermium', 'Md': 'mendelevium', 'No': 'nobelium', 'Lr': 'lawrencium',
    'Rf': 'rutherfordium', 'Db': 'dubnium', 'Sg': 'seaborgium', 'Bh': 'bohrium',
    'Hs': 'hassium', 'Mt': 'meitnerium', 'Ds': 'darmstadtium', 'Rg': 'roentgenium',
    'Cn': 'copernicium', 'Nh': 'nihonium', 'Fl': 'flerovium', 'Mc': 'moscovium',
    'Lv': 'livermorium', 'Ts': 'tennessine', 'Og': 'oganesson',
}

# Substring NIST returns inside an HTTP 200 HTML "Input Error" page when a valid query has 0 lines
# (e.g. Fm I-II in 180-1100 nm). Distinguished from misspelled elements / server errors.
_NO_LINES_MARKER = 'No lines are available'

_ROMAN_STAGES: tuple[str, ...] = (
    'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X',
)


class ASDFetchError(RuntimeError):
    '''Raised when NIST ASD returns an unexpected HTML error page, non-200 HTTP, or bad TSV.'''


@dataclass(frozen=True)
class ASDFetchResult:
    '''Outcome of fetching one ASD TSV query (`ok` = valid TSV cached; `no_lines` = 0 lines).'''

    status: Literal['ok', 'no_lines']
    text: str


# =====================================================================
# 1. URL, STAGE & HEADER HELPERS
# =====================================================================

def roman_stage(sp_num: str | int) -> str:
    '''Convert NIST ASD `sp_num` ('1' -> 'I', '2' -> 'II', '3' -> 'III', ...).'''
    text = str(sp_num).strip()
    if text.upper() in _ROMAN_STAGES:
        return text.upper()
    try:
        idx = int(text)
    except ValueError as exc:
        raise ValueError(f'Invalid ASD spectrum number: {sp_num!r}') from exc
    if not 1 <= idx <= len(_ROMAN_STAGES):
        raise ValueError(f'Unsupported ASD ion stage number: {idx}')
    return _ROMAN_STAGES[idx - 1]


def build_asd_lines_params(
    element: str,
    *,
    stages: Sequence[str] = DEFAULT_STAGES,
    wl_min_nm: float = DEFAULT_WL_RANGE_NM[0],
    wl_max_nm: float = DEFAULT_WL_RANGE_NM[1],
) -> dict[str, str]:
    '''Query parameters for `physics.nist.gov/cgi-bin/ASD/lines1.pl` (`format=3` TSV).'''
    clean_stages = [roman_stage(s) for s in stages]
    if not clean_stages:
        raise ValueError('stages must be non-empty')
    spectra = (
        f'{element} {clean_stages[0]}'
        if len(clean_stages) == 1
        else f'{element} {clean_stages[0]}-{clean_stages[-1]}'
    )
    return {
        'spectra': spectra,
        'low_w': f'{wl_min_nm:g}',
        'upp_w': f'{wl_max_nm:g}',
        'unit': '1',           # nm
        'en_unit': '0',        # cm^-1 (matches Handbook; convert to eV on query)
        'format': '3',         # Tab-delimited (TSV)
        'output': '0',         # Entire output (no pagination)
        'line_out': '0',       # All lines (keep lines without Aki, crucial for Gd/lanthanides)
        'bibrefs': '1',        # Include tp_ref & line_ref columns
        'show_obs_wl': '1',    # Observed wavelength
        'show_calc_wl': '1',   # Ritz wavelength
        'unc_out': '1',        # Uncertainties (present for H/At, omitted by NIST for Al/Ce/Gd)
        'show_av': '2',        # Vacuum < 200 nm, Air 200-2000 nm
        'A_out': '0',          # Transition probability A_ki (s^-1)
        'intens_out': 'on',    # Relative intensity
        'allowed_out': '1',    # Allowed (E1) transitions
        'forbid_out': '1',     # Forbidden (M1, E2, ...) transitions (tagged in Type column)
        'conf_out': 'on',
        'term_out': 'on',
        'enrg_out': 'on',
        'J_out': 'on',
        'g_out': 'on',
        'remove_js': 'on',
    }


def build_asd_lines_url(
    element: str,
    *,
    stages: Sequence[str] = DEFAULT_STAGES,
    wl_min_nm: float = DEFAULT_WL_RANGE_NM[0],
    wl_max_nm: float = DEFAULT_WL_RANGE_NM[1],
) -> str:
    '''Full URL for one NIST ASD `lines1.pl` TSV request.'''
    params = build_asd_lines_params(
        element, stages=stages, wl_min_nm=wl_min_nm, wl_max_nm=wl_max_nm
    )
    return f'{ASD_LINES_URL}?{urllib.parse.urlencode(params)}'


def cache_filename_lines(
    element: str,
    stages: Sequence[str] = DEFAULT_STAGES,
    wl_min_nm: float = DEFAULT_WL_RANGE_NM[0],
    wl_max_nm: float = DEFAULT_WL_RANGE_NM[1],
) -> str:
    '''Windows-safe cache filename (never uses `?` or `&` from query strings).'''
    clean = [roman_stage(s) for s in stages]
    stage_slug = clean[0] if len(clean) == 1 else f'{clean[0]}-{clean[-1]}'
    lo = f'{wl_min_nm:g}'.replace('.', 'p')
    hi = f'{wl_max_nm:g}'.replace('.', 'p')
    return f'lines_{element}_{stage_slug}_{lo}_{hi}.tsv'


def is_asd_lines_tsv(text: str) -> bool:
    '''True if `text` starts with a recognized NIST ASD lines TSV header row.'''
    first_line = text.lstrip('\ufeff').splitlines()[0] if text.strip() else ''
    cols = {c.strip() for c in first_line.split('\t')}
    has_wl = bool(
        cols & {'obs_wl_air(nm)', 'ritz_wl_air(nm)', 'obs_wl_vac(nm)', 'ritz_wl_vac(nm)'}
    )
    return has_wl and ('Aki(s^-1)' in cols or 'intens' in cols)


def _header_medium(header_cols: Sequence[str]) -> Literal['air', 'vacuum'] | None:
    '''Detect `'vacuum'` or `'air'` from a TSV header row (`obs_wl_vac(nm)` vs `obs_wl_air(nm)`).'''
    cols = {c.strip() for c in header_cols}
    if cols & {'obs_wl_vac(nm)', 'ritz_wl_vac(nm)'}:
        return 'vacuum'
    if cols & {'obs_wl_air(nm)', 'ritz_wl_air(nm)'}:
        return 'air'
    return None


# =====================================================================
# 2. TSV LINE PARSING
# =====================================================================

def _split_value_flags(cell: str) -> tuple[float | None, str]:
    '''
    Split one NIST ASD numeric cell into `(value, flags)`.

    Decodes HTML entities (e.g. `&dagger;` -> `†`), unwraps paired qualifiers (`[...]`, `(...)`),
    and separates a leading numeric value (including scientific notation) from any trailing
    uncertainty or intensity flags (`+`, `*`, `R`, `?`, `g,a`). Returns `(None, '')` for blank
    cells and `(None, flags)` for flag-only cells such as `'g,a*'`.
    '''
    text = html_lib.unescape(cell).strip()
    if not text:
        return None, ''

    # Unwrap outer pairs first (handles "[46912.38]" and "[46912.38*]")
    text, wrapper_flags = _unwrap_all(text)
    if not text:
        return None, wrapper_flags

    # Handle wrappers with trailing flags outside (e.g., "[46912.38]*")
    outside_flags = ''
    if text[0] in PAIRS:
        close_char = PAIRS[text[0]]
        close_idx = text.find(close_char)
        if close_idx != -1:
            wrapper_flags += text[0] + close_char
            outside_flags = text[close_idx + 1:].strip()
            text = text[1:close_idx].strip()

    # Match optional leading number and collect leftover flags
    match = NUM_RE.match(text)
    if not match:
        return None, text + outside_flags + wrapper_flags

    number = float(match.group(0))
    inside_flags = text[match.end():].strip()

    return number, inside_flags + outside_flags + wrapper_flags


def _unwrap_all(text: str) -> tuple[str, str]:
    text = text.strip()
    flags = ''
    while len(text) >= 2 and text[0] in PAIRS and text[-1] == PAIRS[text[0]]:
        flags += text[0] + text[-1]
        text = text[1:-1].strip()
    return text, flags

def parse_asd_lines(
    text: str,
    element: str,
    default_stage: str = 'I',
) -> list[dict[str, Any]]:
    '''
    Parse a NIST ASD `format=3` tab-delimited lines response into `asd_lines` row dicts.

    Maps columns dynamically by header name (handling mid-file vacuum-to-air header repeats and
    optional `element`, `sp_num`, and uncertainty columns), prefers Ritz wavelengths over
    observed wavelengths (converting vacuum wavelengths to standard air via Morton 2000), and
    preserves all qualifier flags and raw bibliographic reference strings.
    '''
    reader = csv.reader(io.StringIO(text.lstrip('\ufeff')), delimiter='\t')
    records: list[dict[str, Any]] = []
    col_map: dict[str, int] = {}
    medium: Literal['air', 'vacuum'] | None = None
    fallback_stage = roman_stage(default_stage)

    def _cell(row: list[str], name: str) -> str:
        idx = col_map.get(name)
        if idx is None or idx >= len(row):
            return ''
        return html_lib.unescape(row[idx]).strip()

    for row in reader:
        if not row or not any(c.strip() for c in row):
            continue  # skip empty rows

        hdr_medium = _header_medium(row)
        if hdr_medium is not None:
            medium = hdr_medium
            col_map = {c.strip(): i for i, c in enumerate(row)}
            continue
        if medium is None:
            continue

        suffix = 'vac' if medium == 'vacuum' else 'air'

        wl_obs_nm, _ = _split_value_flags(_cell(row, f'obs_wl_{suffix}(nm)'))
        wl_ritz_nm, wl_ritz_flags = _split_value_flags(_cell(row, f'ritz_wl_{suffix}(nm)'))
        unc_obs_nm, _ = _split_value_flags(_cell(row, f'unc_obs_wl'))
        unc_ritz_nm, _ = _split_value_flags(_cell(row, f'unc_ritz_wl'))

        if wl_obs_nm is None and wl_ritz_nm is None:
            continue  # skip rows with no wavelength info

        if wl_ritz_nm is not None:
            primary_wl_nm = wl_ritz_nm
            wl_source = 'ritz'
        else:
            primary_wl_nm = wl_obs_nm
            wl_source = 'obs'

        if medium == 'air':
            wl_air_nm = primary_wl_nm
        else:
            if primary_wl_nm is None:
                raise ValueError('Cannot compute wl_air_nm from vacuum medium with no primary wavelength')
            wl_air_nm = air_wavelength(primary_wl_nm * 10.0, 'vacuum')
            if wl_air_nm is not None:
                wl_air_nm /= 10.0      #NOTE: We divide by 10 to convert back to nm from Angstroms

        el = _cell(row, 'element') or element
        sp_raw = _cell(row, 'sp_num')
        stage = roman_stage(sp_raw) if sp_raw else fallback_stage

        rel_int, rel_int_flag = _split_value_flags(_cell(row, 'intens'))
        aki_s1, _ = _split_value_flags(_cell(row, 'Aki(s^-1)'))
        ei_cm1, ei_flags = _split_value_flags(_cell(row, 'Ei(cm-1)'))
        ek_cm1, ek_flags = _split_value_flags(_cell(row, 'Ek(cm-1)'))
        g_i, _ = _split_value_flags(_cell(row, 'g_i'))
        g_k, _ = _split_value_flags(_cell(row, 'g_k'))

        records.append({
            'element': el,
            'species': f'{el} {stage}',
            'ion_stage': stage,
            'wl_obs_nm': wl_obs_nm,
            'unc_obs_nm': unc_obs_nm,
            'wl_ritz_nm': wl_ritz_nm,
            'unc_ritz_nm': unc_ritz_nm,
            'wl_ritz_flags': wl_ritz_flags,
            'wl_source': wl_source,
            'medium': medium,
            'wl_air_nm': wl_air_nm,
            'rel_int': rel_int,
            'rel_int_flags': rel_int_flag,
            'aki_s1': aki_s1,
            'ei_cm1': ei_cm1,
            'ei_flags': ei_flags,
            'ek_cm1': ek_cm1,
            'ek_flags': ek_flags,
            'gi': g_i,
            'gk': g_k,
            'has_aki': 1 if aki_s1 is not None else 0,
            'accuracy': _cell(row, 'Acc'),
            'transition_type': _cell(row, 'Type'),
            'config_i': _cell(row, 'conf_i'),
            'term_i': _cell(row, 'term_i'),
            'j_i': _cell(row, 'J_i'),
            'config_k': _cell(row, 'conf_k'),
            'term_k': _cell(row, 'term_k'),
            'j_k': _cell(row, 'J_k'),
            'line_ref_raw': _cell(row, 'line_ref'),
            'tp_ref_raw': _cell(row, 'tp_ref'),
        })

    return records



# =====================================================================
# 3. ROBOTS.TXT-COMPLIANT FETCHER WITH 3-OUTCOME VALIDATION
# =====================================================================

class PoliteASDFetcher:
    '''
    Polite, cached NIST ASD TSV fetcher with strict 3-outcome response validation:
      1. Valid TSV header  -> cache to `cache_dir/<safe_name>.tsv` and return `ASDFetchResult('ok', text)`.
      2. HTML containing "No lines are available" -> return `ASDFetchResult('no_lines', text)`
         (do NOT cache HTML as a `.tsv`; caller logs crawled stages with 0 lines).
      3. Anything else (misspelled element, HTTP error, unknown HTML) -> raise `ASDFetchError`
         (do NOT cache and do NOT log as crawled).
    '''

    def __init__(
        self,
        *,
        user_agent: str = ASD_USER_AGENT,
        min_delay: float = 1.0,
        timeout: float = REQUEST_TIMEOUT,
        cache_dir: str | Path | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.user_agent = user_agent
        self.min_delay = min_delay
        self.delay = min_delay
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': self.user_agent})
        self.rp = urllib.robotparser.RobotFileParser()
        self.rp.set_url(ROBOTS_URL)
        self.has_robots = False
        self._robots_checked = False

    def _load_robots(self) -> None:
        self._robots_checked = True
        try:
            resp = self.session.get(ROBOTS_URL, timeout=5)
            if resp.status_code == 200:
                self.rp.parse(resp.text.splitlines())
                self.has_robots = True
                robots_delay = self.rp.crawl_delay('*') or 0.0
                self.delay = max(self.min_delay, float(robots_delay))
        except Exception:
            pass

    def _fetch_raw(self, url: str) -> str:
        if not self._robots_checked:
            self._load_robots()
        if self.has_robots and not self.rp.can_fetch(self.user_agent, url):
            raise ASDFetchError(f'Blocked by robots.txt: {url}')
        try:
            resp = self.session.get(url, timeout=self.timeout)
            time.sleep(self.delay)
        except requests.RequestException as exc:
            raise ASDFetchError(f'Network error fetching {url}: {exc}') from exc
        if resp.status_code != 200:
            raise ASDFetchError(f'HTTP {resp.status_code} fetching {url}')
        return resp.text

    def fetch_lines(
        self,
        element: str,
        *,
        stages: Sequence[str] = DEFAULT_STAGES,
        wl_min_nm: float = DEFAULT_WL_RANGE_NM[0],
        wl_max_nm: float = DEFAULT_WL_RANGE_NM[1],
        force_download: bool = False,
    ) -> ASDFetchResult:
        '''Fetch (or read from cache) one ASD `lines1.pl` TSV response with 3-outcome validation.'''
        fname = cache_filename_lines(element, stages=stages, wl_min_nm=wl_min_nm, wl_max_nm=wl_max_nm)
        cached = self.cache_dir / fname if self.cache_dir else None

        if cached and not force_download and cached.is_file():
            text = cached.read_text(encoding='utf-8')
            if is_asd_lines_tsv(text):
                return ASDFetchResult(status='ok', text=text)
            # Corrupt/unexpected cached file: ignore and re-fetch cleanly.

        url = build_asd_lines_url(element, stages=stages, wl_min_nm=wl_min_nm, wl_max_nm=wl_max_nm)
        text = self._fetch_raw(url)

        if is_asd_lines_tsv(text):
            if cached:
                cached.write_text(text, encoding='utf-8')
            return ASDFetchResult(status='ok', text=text)

        if _NO_LINES_MARKER in text:
            return ASDFetchResult(status='no_lines', text=text)

        snippet = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', text)).strip()[:180]
        raise ASDFetchError(
            f'Unexpected NIST ASD response for {element} {list(stages)} '
            f'(neither TSV nor "No lines are available"): {snippet!r}'
        )


# =====================================================================
# 4. SQLITE SCHEMA & BUILDER
# =====================================================================

def init_asd_db(db_path: str | Path) -> sqlite3.Connection:
    '''Create (or open) `nist_asd.sqlite` with the Commit-1 tables and initial indexes.'''
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS build_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS asd_crawl_log (
            element TEXT NOT NULL,
            ion_stage TEXT NOT NULL,
            dataset TEXT NOT NULL,          -- 'lines' or 'levels'
            wl_min_nm REAL,                 -- NULL for levels (never wavelength-filtered)
            wl_max_nm REAL,
            line_count INTEGER NOT NULL DEFAULT 0,
            crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (element, ion_stage, dataset)
        );

        CREATE TABLE IF NOT EXISTS asd_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            element TEXT NOT NULL,
            species TEXT NOT NULL,
            ion_stage TEXT NOT NULL,
            wl_obs_nm REAL,
            unc_obs_nm REAL,
            wl_ritz_nm REAL,
            unc_ritz_nm REAL,
            wl_ritz_flags TEXT,
            wl_source TEXT,                 -- 'ritz' or 'obs'
            medium TEXT,                    -- 'air' or 'vacuum' (from active TSV header)
            wl_air_nm REAL,                 -- air wavelength (nm); vacuum < 200 nm converted
            rel_int REAL,
            rel_int_flags TEXT,
            aki_s1 REAL,
            has_aki INTEGER NOT NULL,       -- 1 if aki_s1 IS NOT NULL else 0
            accuracy TEXT,
            transition_type TEXT,           -- '' (allowed E1) or 'M1', 'E2', etc.
            ei_cm1 REAL,
            ei_flags TEXT,
            ek_cm1 REAL,
            ek_flags TEXT,
            gi REAL,
            gk REAL,
            config_i TEXT,
            term_i TEXT,
            j_i TEXT,
            config_k TEXT,
            term_k TEXT,
            j_k TEXT,
            line_ref_raw TEXT,
            tp_ref_raw TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_asd_lines_el_wl ON asd_lines(element, wl_air_nm);
        CREATE INDEX IF NOT EXISTS idx_asd_lines_wl ON asd_lines(wl_air_nm);
    ''')
    return conn


def _write_build_meta(conn: sqlite3.Connection, *, asd_version: str = ASD_VERSION_DEFAULT) -> None:
    now_iso = datetime.now(timezone.utc).isoformat(timespec='seconds')
    meta = {
        'asd_version': asd_version,
        'retrieved_at': now_iso,
        'parser_version': str(PARSER_VERSION),
        'elementbench_version': __version__,
    }
    conn.executemany(
        'INSERT OR REPLACE INTO build_meta (key, value) VALUES (?, ?)',
        list(meta.items()),
    )


def build_asd_database(
    *,
    db_path: str | Path | None = None,
    elements: Sequence[str] | None = None,
    stages: Sequence[str] = DEFAULT_STAGES,
    wl_min_nm: float = DEFAULT_WL_RANGE_NM[0],
    wl_max_nm: float = DEFAULT_WL_RANGE_NM[1],
    force_refresh: bool = False,
    cache_dir: str | Path | None = None,
    use_cache: bool = True,
    progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
    fetcher: PoliteASDFetcher | None = None,
) -> dict[str, int]:
    '''
    Build (or top up) `nist_asd.sqlite` lines for `elements` and `stages` (Tier 3 user-only).

    Logs EVERY requested stage in `asd_crawl_log` after a successful fetch — including stages
    with 0 lines (e.g. `H II` or `Fm I-II`) so they are not re-fetched on subsequent runs.
    '''
    if cancel_event is not None and cancel_event.is_set():
        raise JobCancelled('NIST ASD build cancelled')

    clean_stages = tuple(roman_stage(s) for s in stages)
    target_elements = list(NIST_ELEMENTS.keys()) if elements is None else list(elements)
    unknown = [el for el in target_elements if el not in ASD_ELEMENTS]
    if unknown:
        raise ValueError(f'Unknown element symbol(s): {unknown}')

    resolved_db = Path(db_path) if db_path else nist_asd_db_path()
    resolved_cache = (
        Path(cache_dir) if cache_dir else nist_asd_cache_dir()
    ) if use_cache else None

    active_fetcher = fetcher or PoliteASDFetcher(cache_dir=resolved_cache)
    conn = init_asd_db(resolved_db)
    inserted_total = 0
    try:
        cur = conn.cursor()
        total = len(target_elements)

        for idx, sym in enumerate(target_elements, 1):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelled('NIST ASD build cancelled')

            if not force_refresh:
                already = {
                    row[0]
                    for row in cur.execute(
                        "SELECT ion_stage FROM asd_crawl_log "
                        "WHERE element = ? AND dataset = 'lines' "
                        "AND wl_min_nm <= ? AND wl_max_nm >= ?",
                        (sym, wl_min_nm, wl_max_nm),
                    ).fetchall()
                }
                if set(clean_stages).issubset(already):
                    if progress is not None:
                        progress(idx - 1, total, f'{sym} already in ASD DB (skipping)')
                    continue

            if progress is not None:
                progress(idx - 1, total, f'Fetching ASD lines for {sym} ({"-".join(clean_stages)})')

            result = active_fetcher.fetch_lines(
                sym,
                stages=clean_stages,
                wl_min_nm=wl_min_nm,
                wl_max_nm=wl_max_nm,
            )

            rows = (
                []
                if result.status == 'no_lines'
                else parse_asd_lines(result.text, element=sym, default_stage=clean_stages[0])
            )

            # Replace lines only for the requested stages of this element
            stage_placeholders = ','.join('?' * len(clean_stages))
            cur.execute(
                f'DELETE FROM asd_lines WHERE element = ? AND ion_stage IN ({stage_placeholders})',
                (sym, *clean_stages),
            )
            if rows:
                insert_rows(cur, 'asd_lines', rows)
                inserted_total += len(rows)

            counts_by_stage = {st: 0 for st in clean_stages}
            for row in rows:
                st = row['ion_stage']
                if st in counts_by_stage:
                    counts_by_stage[st] += 1

            for st in clean_stages:
                cur.execute(
                    'INSERT OR REPLACE INTO asd_crawl_log '
                    '(element, ion_stage, dataset, wl_min_nm, wl_max_nm, line_count) '
                    "VALUES (?, ?, 'lines', ?, ?, ?)",
                    (sym, st, wl_min_nm, wl_max_nm, counts_by_stage[st]),
                )

            _write_build_meta(conn)
            conn.commit()

        if cancel_event is not None and cancel_event.is_set():
            raise JobCancelled('NIST ASD build cancelled')
        if progress is not None:
            progress(total, total, 'Done')

        total_rows = cur.execute('SELECT COUNT(*) FROM asd_lines').fetchone()[0]
        total_elements = cur.execute(
            "SELECT COUNT(DISTINCT element) FROM asd_crawl_log WHERE dataset = 'lines'"
        ).fetchone()[0]
        return {'inserted': inserted_total, 'total_lines': total_rows, 'elements': total_elements}
    finally:
        conn.close()
