'''
Where elementbench keeps its own files (not your data): the NIST database and its page cache.

The folder is the per-user application data folder, or `$ELEMENTBENCH_DATA` if that is set:
    Windows  %LOCALAPPDATA%\\elementbench
    macOS    ~/Library/Application Support/elementbench
    Linux    ~/.local/share/elementbench

For backward compatibility with pre-rename `libs_viewer` installs, if `$ELEMENTBENCH_DATA` is
unset and no database exists in `%LOCALAPPDATA%\\elementbench` yet, `$LIBS_VIEWER_DATA` or an
existing `%LOCALAPPDATA%\\libs_viewer\\nist_handbook.sqlite` folder is reused automatically.

Nothing here creates folders; the code that writes (the NIST builder) does that.
'''

import os
from pathlib import Path
from platformdirs import user_data_dir

APP_NAME = 'elementbench'
LEGACY_APP_NAME = 'libs_viewer'
ENV_DATA_DIR = 'ELEMENTBENCH_DATA'
LEGACY_ENV_DATA_DIR = 'LIBS_VIEWER_DATA'


def data_dir() -> Path:
    '''The elementbench data folder ($ELEMENTBENCH_DATA, else legacy fallback or per-user default).'''
    override = os.environ.get(ENV_DATA_DIR)
    if override:
        return Path(override).expanduser()
    legacy_override = os.environ.get(LEGACY_ENV_DATA_DIR)
    if legacy_override:
        return Path(legacy_override).expanduser()

    primary = Path(user_data_dir(APP_NAME, appauthor=False))
    if (primary / 'nist_handbook.sqlite').is_file():
        return primary
    legacy = Path(user_data_dir(LEGACY_APP_NAME, appauthor=False))
    if (legacy / 'nist_handbook.sqlite').is_file():
        return legacy
    return primary


def resolve_inside(path: str | Path, root: str | Path, what: str = 'allowed') -> Path:
    '''
    `path` as an absolute path, checked to be `root` or something under it. Relative paths are
    taken from `root`; `..` and links are followed before checking.

    Raises:
        PermissionError: the path is outside `root`. `what` names the folder in the message.
    '''
    base = Path(root).expanduser().resolve()
    full = (base / Path(path).expanduser()).resolve()
    if not full.is_relative_to(base):
        raise PermissionError(f'path is outside the {what} folder: {full}')
    return full


def nist_db_path() -> Path:
    '''Default location of the NIST Handbook SQLite database.'''
    return data_dir() / 'nist_handbook.sqlite'


def nist_cache_dir() -> Path:
    '''Default folder for the raw NIST pages kept by the builder (lets rebuilds skip the network).'''
    return data_dir() / 'nist_cache'
