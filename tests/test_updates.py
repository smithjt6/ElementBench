'''Tests for core.updates & GET /api/core/update-check (all offline / mocked, no network).'''

from __future__ import annotations

import io
import json
import urllib.error
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from elementbench.api import SESSION_TOKEN_HEADER, create_app
from elementbench.core.updates import (
    RELEASES_PAGE_URL,
    UpdateStatus,
    check_for_update,
    is_newer_version,
    parse_version_tuple,
)


class _FakeResponse:
    def __init__(self, payload: dict):
        self._bytes = json.dumps(payload).encode('utf-8')

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_version_parsing_and_comparison():
    assert parse_version_tuple('0.3.0') == (0, 3, 0)
    assert parse_version_tuple('v0.10.2') == (0, 10, 2)
    assert parse_version_tuple('not-a-version') is None

    assert is_newer_version('v0.3.1', '0.3.0') is True
    assert is_newer_version('v0.10.0', '0.3.9') is True
    assert is_newer_version('v0.3.0', '0.3.0') is False
    assert is_newer_version('v0.2.0', '0.3.0') is False
    assert is_newer_version('dev', '0.3.0') is False


def test_check_for_update_detects_newer_release_and_installer_asset():
    payload = {
        'tag_name': 'v0.4.0',
        'html_url': 'https://github.com/smithjt6/ElementBench/releases/tag/v0.4.0',
        'assets': [
            {
                'name': 'ElementBench-0.4.0-Setup.exe',
                'browser_download_url': 'https://example.invalid/ElementBench-0.4.0-Setup.exe',
            },
        ],
    }
    with patch('urllib.request.urlopen', return_value=_FakeResponse(payload)):
        res = check_for_update('0.3.0')

    assert res.update_available is True
    assert res.latest_version == '0.4.0'
    assert res.release_url == 'https://example.invalid/ElementBench-0.4.0-Setup.exe'
    assert res.release_notes_url == payload['html_url']
    assert res.error is None


def test_check_for_update_handles_404_and_offline_gracefully():
    err_404 = urllib.error.HTTPError(
        'https://api.github.com/repos/smithjt6/ElementBench/releases/latest',
        404, 'Not Found', hdrs=None, fp=io.BytesIO(b'{}'),  # type: ignore[arg-type]
    )
    with patch('urllib.request.urlopen', side_effect=err_404):
        res = check_for_update('0.3.0')
    assert res.update_available is False
    assert res.error is None
    assert res.release_url == RELEASES_PAGE_URL

    with patch('urllib.request.urlopen', side_effect=urllib.error.URLError('offline')):
        res = check_for_update('0.3.0')
    assert res.update_available is False
    assert res.error is not None


def test_api_update_check_route_requires_token_and_returns_status():
    app = create_app(session_token='upd-tok', port=8765)
    fake = UpdateStatus(
        current_version='0.3.0',
        latest_version='0.3.1',
        update_available=True,
        release_url='https://example.invalid/setup.exe',
        release_notes_url='https://example.invalid/release',
        error=None,
    )
    with TestClient(app, base_url='http://127.0.0.1:8765') as client:
        assert client.get('/api/core/update-check').status_code == 401
        with patch('elementbench.api.routes.core.check_for_update', return_value=fake):
            r = client.get('/api/core/update-check', headers={SESSION_TOKEN_HEADER: 'upd-tok'})
        assert r.status_code == 200
        body = r.json()
        assert body['update_available'] is True
        assert body['latest_version'] == '0.3.1'
