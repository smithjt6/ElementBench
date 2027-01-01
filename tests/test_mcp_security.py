import asyncio
import os
from pathlib import Path

import numpy as np
import pytest

from conftest import gaussian, write_tdms
from elementbench.cli import main
from elementbench.core import SessionStore
from elementbench.core.paths import resolve_inside
from elementbench.mcp.security import sanitize_error
from elementbench.tools import build_tool_registry


def test_sanitize_error_redacts_absolute_paths_without_allowed_roots():
    message = (
        "failed to read C:\\Users\\Jack\\data\\sample.tdms; "
        "also checked /tmp/missing.tdms"
    )

    assert sanitize_error(message) == (
        "failed to read [REDACTED]; "
        "also checked [REDACTED]"
    )


def test_sanitize_error_redacts_unc_paths_and_relativizes_allowed_roots():
    root = Path("C:\\Users\\Jack\\LIBS_Viewer")
    message = (
        r"C:\Users\Jack\LIBS_Viewer\output.csv "
        r"or \\server\share\data.tdms"
    )

    assert sanitize_error(message, (root,)) == (
        "output.csv or [REDACTED]"      # inside an allowed root: relative name; outside: hidden
    )


@pytest.mark.parametrize('message, expected', [
    (r'outside: C:\Users\Jane Doe\My Alloys - 2024\a b.tdms', 'outside: [REDACTED]'),
    (r'No such folder: C:\Users\Jane Doe\My Alloys', 'No such folder: [REDACTED]'),
    (r'Could not read C:\Jane Doe\run 1.tdms: bad header', 'Could not read [REDACTED]: bad header'),
    (r'C:\Jane Doe\run 1.tdms is not readable', '[REDACTED] is not readable'),
    (r"C:\Jane's data (old), v2\x y", '[REDACTED]'),
    (r"no file 'C:\\Users\\Jane Doe\\My Alloys' here", "no file '[REDACTED]' here"),
    (r'no file "C:\\Jane' + "'" + r's data\\x y" here', 'no file "[REDACTED]" here'),
    (r'\\lab server\Jane Doe\a b.tdms failed', '[REDACTED] failed'),
    ('/home/Jane Doe/my data/a b.csv failed', '[REDACTED] failed'),
    (r'\\?\C:\Users\Jane Doe\a.tdms failed', '[REDACTED] failed'),
    (r'C:\Jane Doe\a b, D:\John Roe\c d', '[REDACTED] [REDACTED]'),
])
def test_sanitize_error_redacts_paths_with_spaces(message, expected):
    assert sanitize_error(message) == expected


def test_sanitize_error_allowed_root_with_spaces():
    root = Path(r'C:\Jane Doe\My Alloys')
    assert sanitize_error(rf'missing {root}\Ce 1\a b.tdms', [root]) == r'missing Ce 1\a b.tdms'
    assert sanitize_error(f'missing {str(root / "a b.tdms")!r}', [root]) == "missing 'a b.tdms'"
    assert sanitize_error(f'empty: {root}', [root]) == 'empty: My Alloys'
    # a sibling folder whose name starts with the root's name is still outside
    assert sanitize_error(rf'missing {root} private\x.tdms', [root]) == 'missing [REDACTED]'


# --------------------------------------------------------------------------- #
# Folder limits (--data-dir / --output-dir)
# --------------------------------------------------------------------------- #
WL = np.round(np.arange(390.0, 420.0, 0.02), 4)
PATTERN = '{element}/{sample}/*{temperature}*'


def _write_study(folder):
    for t in (300, 350):
        y = 100.0 + sum(gaussian(WL, c, 20.0, sigma=0.03) for c in (395.2545, 399.9237, 418.6596))
        write_tdms(folder / 'Ce' / '1' / f'Ce_1_{t}C.tdms', y, wl=WL)
    return folder


@pytest.fixture
def folders(tmp_path):
    # 'data_private' shares a prefix with 'data': a plain string comparison would let it in
    return _write_study(tmp_path / 'data'), _write_study(tmp_path / 'data_private'), tmp_path / 'out'


@pytest.fixture
def reg(folders, nist_db):
    data, _, out = folders
    return build_tool_registry(store=SessionStore(), db_path=nist_db, data_root=data, output_root=out)


def _load(reg, path, **kw):
    return reg.invoke('libs.load_dataset', {'path': str(path), **kw})


def test_resolve_inside(tmp_path):
    root = tmp_path / 'data'
    assert resolve_inside('a/b.tdms', root) == (root / 'a' / 'b.tdms').resolve()
    assert resolve_inside(root, root) == root.resolve()
    for bad in ('../x', tmp_path, tmp_path / 'data_private', 'a/../../x'):
        with pytest.raises(PermissionError, match='outside'):
            resolve_inside(bad, root)


def test_load_only_inside_data_root(reg, folders):
    data, private, _ = folders
    assert len(_load(reg, data, recursive=True).files) == 2
    assert _load(reg, 'Ce/1/Ce_1_300C.tdms').files == ['Ce_1_300C.tdms']     # relative to data_root
    for bad in (private, private / 'Ce/1/Ce_1_300C.tdms', '../data_private', data.parent):
        with pytest.raises(PermissionError, match='data folder'):
            _load(reg, bad, recursive=True)


def test_manifest_cannot_reach_outside_data_root(reg, folders):
    data, private, _ = folders
    manifest = data / 'm.csv'
    manifest.write_text('file\nCe/1/Ce_1_300C.tdms\n')
    assert len(_load(reg, manifest).files) == 1
    with pytest.raises(PermissionError):
        _load(reg, manifest, folder=str(private))
    for listed in ('../data_private/Ce/1/Ce_1_300C.tdms', (private / 'Ce/1/Ce_1_300C.tdms').as_posix()):
        manifest.write_text(f'file\n{listed}\n')
        with pytest.raises(PermissionError):
            _load(reg, manifest)


def test_study_rows_and_save_stay_inside_roots(reg, folders):
    data, private, out = folders
    ds = _load(reg, data, recursive=True).dataset_id
    row = {'file': '../data_private/Ce/1/Ce_1_300C.tdms', 'element': 'Ce', 'sample': 'Ce 1', 'temperature': 300}
    with pytest.raises(PermissionError):
        reg.invoke('libs.run_study', {'dataset_id': ds, 'manifest_rows': [row]})

    study = reg.invoke('libs.run_study', {'dataset_id': ds, 'pattern': PATTERN}).study_id
    for bad in (out.parent / 'elsewhere', '../elsewhere', private):
        with pytest.raises(PermissionError, match='output folder'):
            reg.invoke('libs.save_study', {'study_id': study, 'out_dir': str(bad)})
    assert not (out.parent / 'elsewhere').exists()
    reg.invoke('libs.save_study', {'study_id': study, 'out_dir': 'run1'})
    assert (out / 'run1' / 'settings.json').is_file()


def test_link_inside_data_root_cannot_reach_outside(reg, folders):
    data, private, _ = folders
    try:
        os.symlink(private / 'Ce/1/Ce_1_300C.tdms', data / 'link.tdms')
    except OSError:
        pytest.skip('creating links is not allowed for this user')
    for path in (data / 'link.tdms', data):
        with pytest.raises(PermissionError):
            _load(reg, path)


def test_registry_without_roots_is_unrestricted(folders, nist_db):
    reg = build_tool_registry(store=SessionStore(), db_path=nist_db)     # the desktop app
    assert len(_load(reg, folders[1], recursive=True).files) == 2


def test_server_without_folders_uses_the_elementbench_folder(folders, nist_db, tmp_path, monkeypatch):
    mcp = pytest.importorskip('mcp')
    from elementbench.mcp import create_mcp_server
    monkeypatch.setenv('ELEMENTBENCH_DATA', str(tmp_path / 'appdata'))

    async def _run():
        async with mcp.Client(create_mcp_server(store=SessionStore(), db_path=nist_db)) as client:
            return await client.call_tool('libs_load_dataset', {'path': str(folders[0]), 'recursive': True})

    result = asyncio.run(_run())
    assert result.is_error and 'outside the data folder' in result.content[0].text


def test_sanitize_error_preserves_study_patterns():
    msg = "No files matched pattern '{element}/{sample}/*{temperature}*' in C:\\Users\\Jane\\data"
    assert sanitize_error(msg) == "No files matched pattern '{element}/{sample}/*{temperature}*' in [REDACTED]"


def test_cli_rejects_missing_data_dir(tmp_path, capsys):
    pytest.importorskip('mcp')
    assert main(['mcp', '--data-dir', str(tmp_path / 'nope')]) == 2
    assert '--data-dir' in capsys.readouterr().err
