'''Every process must resolve the same data folder, whatever environment it was started with.'''

import sys

import pytest

from elementbench.core import paths


@pytest.fixture
def folders(monkeypatch, tmp_path):
    '''Per-user folders under tmp_path, with no environment variables or saved settings.'''
    for name in (paths.ENV_DATA_DIR, paths.LEGACY_ENV_DATA_DIR):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(paths, 'user_data_dir', lambda app, appauthor: str(tmp_path / app))
    if sys.platform == 'win32':
        import winreg

        def missing(*_args):
            raise FileNotFoundError

        monkeypatch.setattr(winreg, 'QueryValueEx', missing)
    return tmp_path


def _add_db(folder):
    folder.mkdir()
    (folder / 'nist_handbook.sqlite').touch()


def test_new_folder_beats_legacy_ones(folders, monkeypatch):
    _add_db(folders / 'libs_viewer')
    assert paths.data_dir() == folders / 'libs_viewer'
    _add_db(folders / 'elementbench')
    monkeypatch.setenv(paths.LEGACY_ENV_DATA_DIR, str(folders / 'old'))
    assert paths.data_dir() == folders / 'elementbench'


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows registry')
def test_saved_setting_used_when_env_is_stripped(folders, monkeypatch):
    import winreg

    saved = {paths.ENV_DATA_DIR: r'%EB_TEST_ROOT%\nist'}
    monkeypatch.setenv('EB_TEST_ROOT', str(folders))
    monkeypatch.setattr(winreg, 'QueryValueEx', lambda _key, name: (saved[name], winreg.REG_EXPAND_SZ))
    assert paths.data_dir() == folders / 'nist'
    monkeypatch.setenv(paths.ENV_DATA_DIR, str(folders / 'from_env'))
    assert paths.data_dir() == folders / 'from_env'
