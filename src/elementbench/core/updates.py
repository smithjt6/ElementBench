'''
Lightweight, non-blocking GitHub Releases update check (Tier 3 — UI/CLI only, never MCP).

Uses only Python stdlib (`urllib.request`, `json`) with a short timeout so offline lab PCs
fail softly without delaying startup.
'''

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass

GITHUB_REPO = 'smithjt6/ElementBench'
RELEASES_API_URL = f'https://api.github.com/repos/{GITHUB_REPO}/releases/latest'
RELEASES_PAGE_URL = f'https://github.com/{GITHUB_REPO}/releases'

_SEMVER_RE = re.compile(r'^\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?')


@dataclass(frozen=True)
class UpdateStatus:
    current_version: str
    latest_version: str | None
    update_available: bool
    release_url: str
    release_notes_url: str
    error: str | None = None


def parse_version_tuple(version: str) -> tuple[int, int, int] | None:
    '''Parse `'v0.3.1'` or `'0.3.0'` into `(0, 3, 1)`, or `None` if not semver-like.'''
    m = _SEMVER_RE.match(version)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0))


def is_newer_version(latest: str, current: str) -> bool:
    '''Return True when `latest` is strictly greater than `current`.'''
    lat = parse_version_tuple(latest)
    cur = parse_version_tuple(current)
    if lat is None or cur is None:
        return False
    return lat > cur


def _ssl_context() -> ssl.SSLContext:
    '''Prefer certifi's CA bundle when available so frozen PyInstaller builds validate HTTPS cleanly.'''
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def check_for_update(
    current_version: str,
    *,
    api_url: str = RELEASES_API_URL,
    timeout: float = 3.0,
) -> UpdateStatus:
    '''Query GitHub Releases for a newer version; degrades cleanly when offline.'''
    req = urllib.request.Request(
        api_url,
        headers={
            'Accept': 'application/vnd.github+json',
            'User-Agent': f'ElementBench/{current_version}',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # Repo has no published releases yet — treat cleanly as up-to-date.
            return UpdateStatus(
                current_version=current_version,
                latest_version=None,
                update_available=False,
                release_url=RELEASES_PAGE_URL,
                release_notes_url=RELEASES_PAGE_URL,
                error=None,
            )
        return UpdateStatus(
            current_version=current_version,
            latest_version=None,
            update_available=False,
            release_url=RELEASES_PAGE_URL,
            release_notes_url=RELEASES_PAGE_URL,
            error=f'GitHub returned HTTP {exc.code}',
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        detail = getattr(exc, 'reason', None) or str(exc) or type(exc).__name__
        return UpdateStatus(
            current_version=current_version,
            latest_version=None,
            update_available=False,
            release_url=RELEASES_PAGE_URL,
            release_notes_url=RELEASES_PAGE_URL,
            error=f'Could not check for updates ({type(exc).__name__}: {detail})',
        )

    tag = str(payload.get('tag_name') or '').strip()
    latest = tag.lstrip('vV') if tag else None
    html_url = str(payload.get('html_url') or RELEASES_PAGE_URL)

    # Prefer direct link to the Windows Setup.exe asset if present, falling back to release page.
    download_url = html_url
    for asset in payload.get('assets') or []:
        name = str(asset.get('name') or '')
        if name.endswith('-Setup.exe') and asset.get('browser_download_url'):
            download_url = str(asset['browser_download_url'])
            break

    available = bool(latest) and is_newer_version(latest, current_version)
    return UpdateStatus(
        current_version=current_version,
        latest_version=latest,
        update_available=available,
        release_url=download_url,
        release_notes_url=html_url,
        error=None,
    )
