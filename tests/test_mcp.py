'''Tests for Milestone 6: ElementBench MCP 2.0 server (Tools, Resources, Prompts, Skills, Security).'''

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from conftest import gaussian, write_tdms
from elementbench.core import SessionStore
from elementbench.core.docs import TOPICS
from elementbench.mcp.security import sanitize_error
from elementbench.mcp.skills import SKILL_NAMES, list_skills, read_skill

WL = np.round(np.arange(390.0, 420.0, 0.02), 4)
CE_LINES = [395.2545, 399.9237, 418.6596]


class TestMCPSecurity:
    def test_sanitize_error_relativizes_allowed_roots_and_redacts_external_paths(self, tmp_path):
        data_root = tmp_path / 'lab_data'
        data_root.mkdir()
        inside = data_root / 'Ce' / 'Ce_350.tdms'
        outside_win = r'C:\Users\SecretUser\.ssh\id_rsa'
        outside_posix = '/home/secret/private.key'

        msg = f'Missing {inside} (not {outside_win} or {outside_posix})'
        cleaned = sanitize_error(msg, allowed_roots=[data_root])

        assert 'SecretUser' not in cleaned
        assert 'private.key' not in cleaned
        assert str(data_root) not in cleaned
        assert 'Ce_350.tdms' in cleaned
        assert cleaned.count('[REDACTED]') >= 2

    def test_sanitize_error_preserves_urls_and_ratios(self):
        msg = 'See https://physics.nist.gov/PhysRefData and ratio 1/2 = 0.5'
        assert sanitize_error(msg) == msg


class TestBundledSkills:
    def test_all_skills_parse_with_frontmatter(self):
        skills = list_skills()
        assert [s.name for s in skills] == list(SKILL_NAMES)
        for skill in skills:
            assert skill.description
            assert skill.uri == f'skill://{skill.name}/SKILL.md'
            assert skill.raw_markdown.startswith('---')
            assert '#' in skill.body

    def test_unknown_skill_raises_key_error(self):
        with pytest.raises(KeyError):
            read_skill('../etc/passwd')


class TestImportBoundary:
    def test_non_mcp_packages_do_not_import_mcp(self):
        code = (
            "import sys, elementbench, elementbench.core, elementbench.nist, "
            "elementbench.libs, elementbench.icpms, elementbench.api\n"
            "assert 'mcp' not in sys.modules\n"
        )
        proc = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr


class TestMCPServerProtocol:
    def test_tools_tier_isolation_and_guide_tools(self, nist_db):
        mcp = pytest.importorskip('mcp')
        from elementbench.mcp import create_mcp_server

        async def _run():
            server = create_mcp_server(store=SessionStore(), db_path=nist_db)
            async with mcp.Client(server) as client:
                listed = await client.list_tools()
                names = {t.name for t in listed.tools}

                # Tier 0-2 tools exposed (including core doc guides)
                assert 'nist_status' in names
                assert 'nist_strong_lines' in names
                assert 'libs_load_dataset' in names
                assert 'libs_run_study' in names
                assert 'core_list_guides' in names
                assert 'core_get_guide' in names

                # Tier 3 MUST be completely hidden
                assert 'nist_build' not in names
                assert 'nist.build' not in names

                # Calling Tier 3 directly fails closed
                blocked = await client.call_tool('nist_build', {})
                assert blocked.is_error is True
                assert 'Unknown tool' in blocked.content[0].text

                # Core guide tools return structured content
                guides_res = await client.call_tool('core_list_guides', {})
                assert not guides_res.is_error
                guide_ids = [g['id'] for g in guides_res.structured_content['guides']]
                assert guide_ids == list(TOPICS)

                doc_res = await client.call_tool('core_get_guide', {'topic': TOPICS[0]})
                assert not doc_res.is_error
                assert doc_res.structured_content['id'] == TOPICS[0]
                assert doc_res.structured_content['content'].startswith('# ')

                # NIST query works against synthetic fixture
                lines_res = await client.call_tool(
                    'nist_strong_lines',
                    {'element': 'Ce', 'wl_min': 390.0, 'wl_max': 420.0},
                )
                assert not lines_res.is_error
                assert lines_res.structured_content['element'] == 'Ce'
                assert len(lines_res.structured_content['lines']) > 0

        asyncio.run(_run())

    def test_skill_calls_match_tool_schemas(self, nist_db):
        '''Every `tool(arg, arg=...)` written in a skill names a real tool and real arguments.'''
        mcp = pytest.importorskip('mcp')
        from elementbench.mcp import create_mcp_server

        async def _schemas():
            server = create_mcp_server(store=SessionStore(), db_path=nist_db)
            async with mcp.Client(server) as client:
                return {t.name: t.input_schema for t in (await client.list_tools()).tools}

        schemas = asyncio.run(_schemas())
        calls = [(s.name, tool, args) for s in list_skills()
                 for tool, args in re.findall(r'`((?:core|nist|libs)_\w+)\(([^`]*)\)`', s.body)]
        assert calls
        for skill, tool, args in calls:
            assert tool in schemas, f'{skill}: unknown tool {tool}'
            flat = re.sub(r'\[[^\]]*\]|\{[^}]*\}|\'[^\']*\'', '', args)   # drop list/dict/str values
            names = {a.partition('=')[0].strip() for a in flat.split(',')} - {'', '...'}
            unknown = names - set(schemas[tool].get('properties', {}))
            assert not unknown, f'{skill}: {tool} has no argument(s) {sorted(unknown)}'

    def test_resources_skills_and_prompts(self, nist_db):
        mcp = pytest.importorskip('mcp')
        from elementbench.mcp import create_mcp_server

        async def _run():
            server = create_mcp_server(store=SessionStore(), db_path=nist_db)
            async with mcp.Client(server) as client:
                resources = await client.list_resources()
                uris = {str(r.uri) for r in resources.resources}

                for skill_name in SKILL_NAMES:
                    skill_uri = f'skill://{skill_name}/SKILL.md'
                    assert skill_uri in uris
                    content = await client.read_resource(skill_uri)
                    assert f'name: {skill_name}' in content.contents[0].text

                for topic in TOPICS:
                    doc_uri = f'elementbench://docs/{topic}'
                    assert doc_uri in uris

                doc_content = await client.read_resource(f'elementbench://docs/{TOPICS[0]}')
                assert doc_content.contents[0].text.startswith('# ')

                prompts = await client.list_prompts()
                prompt_names = [p.name for p in prompts.prompts]
                assert prompt_names == list(SKILL_NAMES)

                prompt_res = await client.get_prompt(
                    'libs-inspect-spectrum',
                    {'context': 'Check Ce_350.tdms for saturation'},
                )
                msg_text = prompt_res.messages[0].content.text
                assert 'libs_load_dataset' in msg_text
                assert 'Check Ce_350.tdms for saturation' in msg_text

        asyncio.run(_run())

    def test_libs_session_persistence_and_error_redaction(self, nist_db, tmp_path):
        mcp = pytest.importorskip('mcp')
        from elementbench.mcp import create_mcp_server

        data_dir = tmp_path / 'sample_data'
        y = 100.0 + sum(gaussian(WL, c, 50.0, sigma=0.03) for c in CE_LINES)
        tdms_path = data_dir / 'Ce_300C.tdms'
        write_tdms(tdms_path, y, wl=WL)

        async def _run():
            server = create_mcp_server(
                store=SessionStore(),
                db_path=nist_db,
                data_root=data_dir,
            )
            async with mcp.Client(server) as client:
                # 1. Load dataset -> get persistent handle
                loaded = await client.call_tool('libs_load_dataset', {'path': str(tdms_path)})
                assert not loaded.is_error
                ds_id = loaded.structured_content['dataset_id']
                file_key = loaded.structured_content['files'][0]

                # 2. Reuse dataset_id across calls (proves SessionStore persists!)
                summary = await client.call_tool(
                    'libs_file_summary',
                    {'dataset_id': ds_id, 'file_key': file_key},
                )
                assert not summary.is_error
                assert summary.structured_content['n_pixels'] == len(WL)

                peaks = await client.call_tool(
                    'libs_detect_peaks',
                    {'dataset_id': ds_id, 'file_key': file_key},
                )
                assert not peaks.is_error
                assert len(peaks.structured_content['peaks']) >= 3

                # 3. Unload dataset cleanly
                unloaded = await client.call_tool('libs_unload_dataset', {'dataset_id': ds_id})
                assert not unloaded.is_error
                assert unloaded.structured_content['unloaded'] is True

                # 4. External missing path is redacted in MCP error output
                bad_path = tmp_path / 'outside_secret_folder' / 'nope.tdms'
                err = await client.call_tool('libs_load_dataset', {'path': str(bad_path)})
                assert err.is_error is True
                assert 'outside_secret_folder' not in err.content[0].text
                assert '[REDACTED]' in err.content[0].text

                # 5. Missing path inside allowed_roots keeps relative filename, hides host prefix
                missing_inside = data_dir / 'missing_shot.tdms'
                err_in = await client.call_tool('libs_load_dataset', {'path': str(missing_inside)})
                assert err_in.is_error is True
                assert 'missing_shot.tdms' in err_in.content[0].text
                assert str(data_dir) not in err_in.content[0].text

        asyncio.run(_run())


def test_tool_schemas_guide_the_model(nist_db, tmp_path):
    '''IDs say where they come from, and only the tool that writes files is not read-only.'''
    mcp = pytest.importorskip('mcp')
    from elementbench.mcp import create_mcp_server

    async def _list():
        server = create_mcp_server(store=SessionStore(), db_path=nist_db, data_root=tmp_path)
        async with mcp.Client(server) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(_list())
    assert {t.name for t in tools if not t.annotations.read_only_hint} == {'libs_save_study'}
    assert {t.name for t in tools if t.annotations.destructive_hint} == {'libs_save_study'}
    for tool in tools:
        for name, source in {'dataset_id': 'libs_load_dataset', 'file_key': 'libs_load_dataset',
                             'study_id': 'libs_run_study'}.items():
            field = tool.input_schema.get('properties', {}).get(name)
            assert field is None or source in field['description'], (tool.name, name)
