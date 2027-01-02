'''Offline tests for NIST ASD fetcher, SQLite schema, and TSV line parser.

All tests run offline against the 5 real NIST ASD fixtures in `tests/fixtures/nist_asd/`:
  - `lines_H_I-II_180_1100.tsv`          (no element/sp_num cols, both unc cols, (13000) & (...) energies)
  - `lines_Al_I-II_180_1100.tsv`         (mid-file vac->air repeated header, [46912.38] energies)
  - `lines_Ce_I-II_180_1100.tsv`         (+ Ritz flags, ? and &dagger; energies)
  - `lines_Gd_I-II_180_1100.tsv`         (sparse Aki ~2%, many blank cells, 1000g,a / g,a* intensities)
  - `lines_Fm_I-II_180_1100_nolines.html` (HTTP 200 HTML "No lines are available" page)
'''

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import numpy as np
import pytest

from elementbench.core import paths
from elementbench.core.jobs import JobCancelled
from elementbench.nist.asd_build import (
    ASDFetchError,
    PoliteASDFetcher,
    _split_value_flags,
    build_asd_database,
    build_asd_lines_url,
    cache_filename_lines,
    init_asd_db,
    is_asd_lines_tsv,
    parse_asd_lines,
    roman_stage,
)

ASD_FIXTURES = Path(__file__).parent / 'fixtures' / 'nist_asd'


def _read_fixture(name: str) -> str:
    return (ASD_FIXTURES / name).read_text(encoding='utf-8')


# --------------------------------------------------------------------------- #
# 1. Paths, URLs, Windows-safe cache filenames & SQLite schema
# --------------------------------------------------------------------------- #
class TestPathsAndSchema:
    def test_asd_paths_live_beside_handbook(self, monkeypatch, tmp_path):
        monkeypatch.setenv(paths.ENV_DATA_DIR, str(tmp_path))
        assert paths.nist_asd_db_path() == tmp_path / 'nist_asd.sqlite'
        assert paths.nist_asd_cache_dir() == tmp_path / 'nist_cache' / 'asd'
        assert paths.nist_asd_db_path() != paths.nist_db_path()

    def test_windows_safe_cache_filenames_and_url(self):
        fname = cache_filename_lines('Ce', stages=('I', 'II'), wl_min_nm=180.0, wl_max_nm=1100.0)
        assert fname == 'lines_Ce_I-II_180_1100.tsv'
        assert not any(bad in fname for bad in '?&*:<>"|\\/')

        url = build_asd_lines_url('Al', stages=('I', 'II'), wl_min_nm=180.0, wl_max_nm=1100.0)
        assert 'lines1.pl?' in url
        assert 'format=3' in url
        assert 'show_av=2' in url
        assert 'en_unit=0' in url
        assert 'line_out=0' in url
        assert 'bibrefs=1' in url

        assert roman_stage('1') == 'I'
        assert roman_stage('2') == 'II'
        assert roman_stage(3) == 'III'
        assert roman_stage('ii') == 'II'

    def test_init_asd_db_has_all_required_columns_and_two_indexes(self, tmp_path):
        db = tmp_path / 'nist_asd.sqlite'
        conn = init_asd_db(db)
        try:
            tables = {
                r[0]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            assert {'build_meta', 'asd_crawl_log', 'asd_lines'}.issubset(tables)

            line_cols = {r[1] for r in conn.execute('PRAGMA table_info(asd_lines)').fetchall()}
            expected_cols = {
                'id', 'element', 'species', 'ion_stage',
                'wl_obs_nm', 'unc_obs_nm', 'wl_ritz_nm', 'unc_ritz_nm', 'wl_ritz_flags',
                'wl_source', 'medium', 'wl_air_nm',
                'rel_int', 'rel_int_flags', 'aki_s1', 'has_aki', 'accuracy', 'transition_type',
                'ei_cm1', 'ei_flags', 'ek_cm1', 'ek_flags', 'gi', 'gk',
                'config_i', 'term_i', 'j_i', 'config_k', 'term_k', 'j_k',
                'line_ref_raw', 'tp_ref_raw',
            }
            assert expected_cols.issubset(line_cols)

            indexes = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='asd_lines'"
                ).fetchall()
            }
            assert {'idx_asd_lines_el_wl', 'idx_asd_lines_wl'}.issubset(indexes)
        finally:
            conn.close()


# --------------------------------------------------------------------------- #
# 2. Fetcher 3-outcome validation & Fm no-lines handling
# --------------------------------------------------------------------------- #
class TestFetcherThreeOutcomes:
    def test_valid_tsv_is_cached_and_reused_without_network(self, tmp_path, monkeypatch):
        al_tsv = _read_fixture('lines_Al_I-II_180_1100.tsv')
        assert is_asd_lines_tsv(al_tsv) is True

        calls: list[str] = []
        fetcher = PoliteASDFetcher(cache_dir=tmp_path / 'cache', min_delay=0.0)

        def fake_fetch(url: str) -> str:
            calls.append(url)
            return al_tsv

        monkeypatch.setattr(fetcher, '_fetch_raw', fake_fetch)

        first = fetcher.fetch_lines('Al')
        second = fetcher.fetch_lines('Al')
        assert first.status == 'ok' and second.status == 'ok'
        assert len(calls) == 1
        assert (tmp_path / 'cache' / 'lines_Al_I-II_180_1100.tsv').is_file()

    def test_fm_no_lines_html_returns_no_lines_and_does_not_poison_cache(self, tmp_path, monkeypatch):
        fm_html = _read_fixture('lines_Fm_I-II_180_1100_nolines.html')
        assert is_asd_lines_tsv(fm_html) is False

        fetcher = PoliteASDFetcher(cache_dir=tmp_path / 'cache', min_delay=0.0)
        monkeypatch.setattr(fetcher, '_fetch_raw', lambda _url: fm_html)

        res = fetcher.fetch_lines('Fm')
        assert res.status == 'no_lines'
        assert not (tmp_path / 'cache' / 'lines_Fm_I-II_180_1100.tsv').exists()

    def test_unexpected_error_html_raises_and_is_never_cached(self, tmp_path, monkeypatch):
        bad_html = '<!DOCTYPE html><html><body><h2>Error Message:</h2>Unknown spectrum Xx</body></html>'
        fetcher = PoliteASDFetcher(cache_dir=tmp_path / 'cache', min_delay=0.0)
        monkeypatch.setattr(fetcher, '_fetch_raw', lambda _url: bad_html)

        with pytest.raises(ASDFetchError, match='Unexpected NIST ASD response'):
            fetcher.fetch_lines('Ce')
        assert not (tmp_path / 'cache' / 'lines_Ce_I-II_180_1100.tsv').exists()


class TestBuildNoLinesAndCancel:
    def test_fm_logs_both_stages_with_zero_lines_and_skips_on_second_run(self, tmp_path, monkeypatch):
        fm_html = _read_fixture('lines_Fm_I-II_180_1100_nolines.html')
        fetcher = PoliteASDFetcher(cache_dir=tmp_path / 'cache', min_delay=0.0)
        calls = 0

        def fake_fetch(_url: str) -> str:
            nonlocal calls
            calls += 1
            return fm_html

        monkeypatch.setattr(fetcher, '_fetch_raw', fake_fetch)

        db = tmp_path / 'nist_asd.sqlite'
        out1 = build_asd_database(db_path=db, elements=['Fm'], fetcher=fetcher)
        assert out1 == {'inserted': 0, 'total_lines': 0, 'elements': 1}
        assert calls == 1

        # Both I and II were logged, so a second run skips Fm without hitting the fetcher!
        out2 = build_asd_database(db_path=db, elements=['Fm'], fetcher=fetcher)
        assert out2 == {'inserted': 0, 'total_lines': 0, 'elements': 1}
        assert calls == 1

        with sqlite3.connect(db) as con:
            logged = con.execute(
                "SELECT ion_stage, line_count FROM asd_crawl_log WHERE element='Fm' ORDER BY ion_stage"
            ).fetchall()
            assert logged == [('I', 0), ('II', 0)]
            meta = dict(con.execute('SELECT key, value FROM build_meta').fetchall())
            assert {'asd_version', 'retrieved_at', 'parser_version'}.issubset(meta)

    def test_cancel_event_stops_build_immediately(self, tmp_path):
        cancel = threading.Event()
        cancel.set()
        with pytest.raises(JobCancelled):
            build_asd_database(db_path=tmp_path / 'x.sqlite', elements=['Al'], cancel_event=cancel)


# --------------------------------------------------------------------------- #
# 3. Value/flag cell splitting (`_split_value_flags`)
# --------------------------------------------------------------------------- #
class TestSplitValueFlags:
    @pytest.mark.parametrize('cell, expected_val, expected_flags', [
        ('', None, ''),
        ('   ', None, ''),
        ('396.15200', 396.152, ''),
        ('2.04e+08', 2.04e8, ''),
        ('6.7464e+01', 67.464, ''),
        ('395.25321+', 395.25321, '+'),
        ('395.25321*', 395.25321, '*'),
        ('395.25321R', 395.25321, 'R'),
        ('395.25321?', 395.25321, '?'),
        ('[46912.38]', 46912.38, '[]'),
        ('(106632.16656761)', 106632.16656761, '()'),
        ('(13000)', 13000.0, '()'),
        ('27192.300?', 27192.3, '?'),
        ('3100.151&dagger;', 3100.151, '\u2020'),
        ('1000g,a', 1000.0, 'g,a'),
        ('g,a*', None, 'g,a*'),
    ])
    def test_splits_real_asd_cells(self, cell, expected_val, expected_flags):
        val, flags = _split_value_flags(cell)
        if expected_val is None:
            assert val is None
        else:
            assert val == pytest.approx(expected_val)
        assert flags == expected_flags


# --------------------------------------------------------------------------- #
# 4. Line parsing (`parse_asd_lines`) & offline end-to-end build
# --------------------------------------------------------------------------- #
class TestParseASDLines:
    def test_parse_hydrogen_without_element_cols_and_with_uncertainties(self):
        rows = parse_asd_lines(_read_fixture('lines_H_I-II_180_1100.tsv'), element='H', default_stage='I')
        assert len(rows) == 206
        assert all(r['element'] == 'H' and r['ion_stage'] == 'I' and r['species'] == 'H I' for r in rows)
        assert all(r['medium'] == 'air' for r in rows)
        assert any(r['unc_ritz_nm'] is not None for r in rows)
        assert any(r['unc_obs_nm'] is not None for r in rows)
        assert any(r['ek_flags'] for r in rows)
        assert any(r['rel_int_flags'] == '()' for r in rows)

    def test_parse_aluminum_handles_midfile_vacuum_to_air_header_switch(self):
        rows = parse_asd_lines(_read_fixture('lines_Al_I-II_180_1100.tsv'), element='Al', default_stage='I')
        assert len(rows) == 794
        vac_rows = [r for r in rows if r['medium'] == 'vacuum']
        air_rows = [r for r in rows if r['medium'] == 'air']
        assert len(vac_rows) == 76
        assert len(air_rows) == 718
        # Vacuum rows below 200 nm are converted to air wavelength (~0.06 nm shorter)
        first_vac = vac_rows[0]
        assert first_vac['wl_air_nm'] is not None
        assert first_vac['wl_air_nm'] < (first_vac['wl_ritz_nm'] or first_vac['wl_obs_nm'])
        # Air rows keep their air wavelength directly
        first_air = air_rows[0]
        assert first_air['wl_air_nm'] == pytest.approx(first_air['wl_ritz_nm'])
        assert any(r['ei_flags'] == '[]' or r['ek_flags'] == '[]' for r in rows)
        # Flag-only intensities such as 'g,a*' keep their flags with no number
        assert sum(1 for r in rows if r['rel_int'] is None and r['rel_int_flags']) == 49

    def test_parse_cerium_keeps_ritz_plus_flags_and_html_entity_energy_flags(self):
        rows = parse_asd_lines(_read_fixture('lines_Ce_I-II_180_1100.tsv'), element='Ce', default_stage='I')
        assert len(rows) == 769
        assert all(r['wl_ritz_flags'] == '+' for r in rows if r['wl_ritz_nm'] is not None)
        assert all(r['wl_source'] == 'ritz' for r in rows if r['wl_ritz_nm'] is not None)
        assert any('\u2020' in (r['ei_flags'] or '') or '\u2020' in (r['ek_flags'] or '') for r in rows)
        assert any('?' in (r['ei_flags'] or '') or '?' in (r['ek_flags'] or '') for r in rows)
        assert sum(r['has_aki'] for r in rows) == 350

    def test_parse_gadolinium_preserves_observed_lines_without_aki(self):
        rows = parse_asd_lines(_read_fixture('lines_Gd_I-II_180_1100.tsv'), element='Gd', default_stage='I')
        assert len(rows) == 836
        assert sum(r['has_aki'] for r in rows) == 16
        assert sum(1 for r in rows if r['wl_source'] == 'obs') > 750
        assert any(r['rel_int'] is not None and r['rel_int_flags'] == 'bl' for r in rows)

    def test_end_to_end_offline_build_inserts_all_four_fixtures(self, tmp_path, monkeypatch):
        cache = tmp_path / 'cache'
        cache.mkdir()
        for fname in (
            'lines_H_I-II_180_1100.tsv',
            'lines_Al_I-II_180_1100.tsv',
            'lines_Ce_I-II_180_1100.tsv',
            'lines_Gd_I-II_180_1100.tsv',
        ):
            (cache / fname).write_text(_read_fixture(fname), encoding='utf-8')

        fetcher = PoliteASDFetcher(cache_dir=cache, min_delay=0.0)
        monkeypatch.setattr(
            fetcher, '_fetch_raw', lambda url: (_ for _ in ()).throw(AssertionError(f'hit network: {url}'))
        )

        db = tmp_path / 'nist_asd.sqlite'
        res = build_asd_database(db_path=db, elements=['H', 'Al', 'Ce', 'Gd'], fetcher=fetcher)
        assert res['elements'] == 4
        assert res['total_lines'] == 206 + 794 + 769 + 836

        with sqlite3.connect(db) as con:
            # H II had 0 lines, yet BOTH H I and H II must be logged in asd_crawl_log
            h_stages = con.execute(
                "SELECT ion_stage, line_count FROM asd_crawl_log WHERE element='H' ORDER BY ion_stage"
            ).fetchall()
            assert h_stages == [('I', 206), ('II', 0)]


# --------------------------------------------------------------------------- #
# 5. Read-only ASD database info, elements & CLI wiring
# --------------------------------------------------------------------------- #
@pytest.fixture
def asd_db(tmp_path, monkeypatch) -> Path:
    '''Offline `nist_asd.sqlite` populated from the 4 real fixtures (H, Al, Ce, Gd).'''
    cache = tmp_path / 'asd_cache'
    cache.mkdir()
    for fname in (
        'lines_H_I-II_180_1100.tsv',
        'lines_Al_I-II_180_1100.tsv',
        'lines_Ce_I-II_180_1100.tsv',
        'lines_Gd_I-II_180_1100.tsv',
    ):
        (cache / fname).write_text(_read_fixture(fname), encoding='utf-8')
    fetcher = PoliteASDFetcher(cache_dir=cache, min_delay=0.0)
    monkeypatch.setattr(
        fetcher, '_fetch_raw', lambda url: (_ for _ in ()).throw(AssertionError(f'hit network: {url}'))
    )
    db = tmp_path / 'nist_asd.sqlite'
    build_asd_database(db_path=db, elements=['Gd', 'H', 'Ce', 'Al'], fetcher=fetcher)
    return db


class TestASDStatusAndCLI:
    def test_asd_database_info_missing_valid_and_outdated(self, asd_db, tmp_path):
        from elementbench.nist.asd_query import ASDDatabaseMissing, asd_database_info, asd_elements

        missing = asd_database_info(tmp_path / 'absent.sqlite')
        assert missing['exists'] is False

        with pytest.raises(ASDDatabaseMissing, match='nist build --source asd'):
            asd_elements(tmp_path / 'absent.sqlite')

        info = asd_database_info(asd_db)
        assert info['exists'] is True
        assert 'error' not in info
        assert info['elements'] == 4
        assert info['rows']['asd_lines'] == 206 + 794 + 769 + 836
        assert info['meta']['asd_version']
        # Elements returned in atomic-number order (H=1, Al=13, Ce=58, Gd=64), not crawl order
        assert asd_elements(asd_db) == ['H', 'Al', 'Ce', 'Gd']

        # Outdated schema (missing wl_ritz_flags) is detected cleanly
        bad_db = tmp_path / 'old_asd.sqlite'
        with sqlite3.connect(bad_db) as con:
            con.executescript('''
                CREATE TABLE build_meta (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE asd_crawl_log (element TEXT, ion_stage TEXT, dataset TEXT, wl_min_nm REAL, wl_max_nm REAL, line_count INT);
                CREATE TABLE asd_lines (element TEXT, species TEXT, ion_stage TEXT, wl_air_nm REAL);
            ''')
        bad_info = asd_database_info(bad_db)
        assert bad_info['exists'] is True
        assert 'Outdated NIST ASD schema' in bad_info['error']
        assert 'wl_ritz_flags' in bad_info['error']

    def test_cli_nist_status_and_build_asd_offline(self, asd_db, tmp_path, monkeypatch, capsys):
        from elementbench import cli

        assert cli.main(['nist', 'status', '--source', 'asd', '--db', str(asd_db)]) == 0
        out = capsys.readouterr().out
        assert 'NIST ASD' in out and '4 elements' in out

        assert cli.main(['nist', 'status', '--source', 'asd', '--db', str(tmp_path / 'none.sqlite')]) == 1

        # Offline CLI build using cached fixture
        cache = tmp_path / 'cli_cache'
        cache.mkdir()
        (cache / 'lines_Ce_I-II_180_1100.tsv').write_text(
            _read_fixture('lines_Ce_I-II_180_1100.tsv'), encoding='utf-8'
        )
        monkeypatch.setattr(
            PoliteASDFetcher, '_fetch_raw',
            lambda self, url: (_ for _ in ()).throw(AssertionError(f'hit network: {url}')),
        )
        out_db = tmp_path / 'cli_asd.sqlite'
        rc = cli.main([
            'nist', 'build', '--source', 'asd',
            '--db', str(out_db), '--cache-dir', str(cache),
            '--elements', 'Ce',
        ])
        assert rc == 0
        assert '769' in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# 6. Read-only ASD line queries (`asd_lines`, `asd_lines_near`)
# --------------------------------------------------------------------------- #

class TestASDLinesQuery:
    def test_asd_lines_filters_converts_ev_and_respects_has_aki_and_forbidden(self, asd_db):
        from elementbench.nist.asd_query import ASD_LINE_COLUMNS, CM1_PER_EV, asd_lines

        ce = asd_lines('ce', wl_range=(180.0, 1100.0), db_path=asd_db)
        assert list(ce.columns) == ASD_LINE_COLUMNS
        assert len(ce) == 769
        # Energy conversion cm^-1 -> eV matches CM1_PER_EV
        sample = ce[ce['ei_cm1'].notna()].iloc[0]
        assert sample['ei_ev'] == pytest.approx(sample['ei_cm1'] / CM1_PER_EV)

        # has_aki_only matches real NIST counts (Ce=350, Gd=16)
        assert len(asd_lines('Ce', wl_range=(180.0, 1100.0), has_aki_only=True, db_path=asd_db)) == 350
        assert len(asd_lines('Gd', wl_range=(180.0, 1100.0), has_aki_only=True, db_path=asd_db)) == 16

        # Ion stage filter and wavelength window
        ce_ii = asd_lines('Ce', species=('II',), wl_range=(390.0, 425.0), db_path=asd_db)
        assert len(ce_ii) > 0
        assert set(ce_ii['ion_stage']) == {'II'}
        assert ce_ii['wavelength_nm'].between(390.0, 425.0).all()

        # include_forbidden=False excludes non-empty transition_type rows
        al_all = asd_lines('Al', wl_range=(180.0, 1100.0), include_forbidden=True, db_path=asd_db)
        al_e1 = asd_lines('Al', wl_range=(180.0, 1100.0), include_forbidden=False, db_path=asd_db)
        assert len(al_e1) <= len(al_all)
        assert (al_e1['transition_type'].fillna('') == '').all()

        # Invalid arguments raise ValueError
        with pytest.raises(ValueError):
            asd_lines('Ce', wl_range=(500.0, 400.0), db_path=asd_db)
        with pytest.raises(ValueError):
            asd_lines('Ce', species=(), db_path=asd_db)



class TestASDLinesNearQuery:
    def test_asd_lines_near_matches_peaks_and_sorts_by_distance(self, asd_db):
        from elementbench.nist.asd_query import ASD_NEAR_COLUMNS, asd_lines_near

        empty = asd_lines_near([], db_path=asd_db)
        assert list(empty.columns) == ASD_NEAR_COLUMNS and len(empty) == 0

        hits = asd_lines_near([396.152, 418.660], tol=0.05, db_path=asd_db)
        assert list(hits.columns) == ASD_NEAR_COLUMNS
        # Al I 396.152 nm and Ce II 418.660 nm should both match closely
        al_hits = hits[np.isclose(hits['peak_nm'], 396.152) & (hits['element'] == 'Al')]
        ce_hits = hits[np.isclose(hits['peak_nm'], 418.660) & (hits['element'] == 'Ce')]
        assert len(al_hits) >= 1 and al_hits['delta_nm'].abs().min() < 0.01
        assert len(ce_hits) >= 1 and ce_hits['delta_nm'].abs().min() < 0.01

        # Element filter and has_aki_only filter work together
        only_ce = asd_lines_near(418.660, tol=0.1, elements=['ce'], has_aki_only=True, db_path=asd_db)
        assert len(only_ce) >= 1
        assert set(only_ce['element']) == {'Ce'}
        assert (only_ce['has_aki'] == 1).all()

        # Sorted by peak_nm ascending, then abs(delta_nm) ascending within each peak
        for _, grp in hits.groupby('peak_nm'):
            dists = grp['delta_nm'].abs().to_numpy()
            assert (dists[:-1] <= dists[1:] + 1e-12).all()

