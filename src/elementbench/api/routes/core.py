'''Instrument-agnostic /api/core/... routes (status, background jobs and user guides).'''

from __future__ import annotations

import asyncio
import importlib.util
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Any, TypeVar

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from ... import __version__
from ...core.docs import doc_info, list_docs, read_doc
from ...core.jobs import TERMINAL_STATES, JobExpired, JobInfo, JobRunner
from ...core.paths import data_dir, nist_cache_dir, nist_db_path
from ...core.tools import MCP_MAX_TIER, ToolNamespace, ToolTier
from ...core.updates import check_for_update
from ..schemas import (
    CoreStatusResponse,
    DocListResponse,
    DocResponse,
    DocTopicInfo,
    JobListResponse,
    JobStatusResponse,
    MCPInfoResponse,
    MCPTestRequest,
    MCPTestResponse,
    PathsInfo,
    ToolListResponse,
    ToolSchemaInfo,
    UpdateCheckResponse,
)

router = APIRouter(prefix='/core', tags=['core'])

_T = TypeVar('_T')


def _job_lookup(fn: Callable[[str], _T], job_id: str) -> _T:
    '''Call a JobRunner method for `job_id`, mapping its KeyErrors to 404 / 410 explicitly.'''
    try:
        return fn(job_id)
    except JobExpired:
        raise HTTPException(status.HTTP_410_GONE, f'Job expired from history: {job_id}') from None
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f'Not found: {job_id}') from None


def _json_safe(value: Any) -> tuple[Any, str | None]:
    '''(value, None) if it survives strict JSON, else (None, reason). Jobs should return small
    JSON handles; if one returns an ndarray / object / NaN we still report the job's state.'''
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError) as exc:
        return None, f'result is not JSON-serialisable ({type(exc).__name__}: {exc})'
    return value, None


def _job_response(info: JobInfo, runner: JobRunner, *, include_result: bool = True) -> JobStatusResponse:
    data: dict[str, Any] = info.to_dict()
    if include_result and info.state == 'succeeded':
        try:
            data['result'], data['result_error'] = _json_safe(runner.result(info.job_id))
        except (KeyError, RuntimeError):
            data['result'] = None
    return JobStatusResponse(**data)


@router.get('/status', response_model=CoreStatusResponse)
def core_status(request: Request) -> CoreStatusResponse:
    '''App version, per-user data paths, and active SessionStore memory stats.'''
    db_path = request.app.state.db_path or nist_db_path()
    cache_dir = request.app.state.cache_dir or nist_cache_dir()
    return CoreStatusResponse(
        version=__version__,
        paths=PathsInfo(
            data_dir=str(data_dir()),
            nist_db=str(db_path),
            nist_cache=str(cache_dir),
        ),
        session=request.app.state.store.stats(),
    )


@router.get('/update-check', response_model=UpdateCheckResponse)
def core_update_check() -> UpdateCheckResponse:
    '''Check GitHub Releases for a newer ElementBench version (UI-only, fails softly offline).'''
    return UpdateCheckResponse(**asdict(check_for_update(__version__)))


def _detect_mcp_command() -> tuple[bool, str, list[str], str | None]:
    '''Detect the best command/args to launch `elementbench mcp` on this machine.'''
    if getattr(sys, 'frozen', False):
        exe_name = 'elementbench-mcp.exe' if sys.platform == 'win32' else 'elementbench-mcp'
        bundled = Path(sys.executable).resolve().with_name(exe_name)
        if bundled.is_file():
            return True, str(bundled), [], None
        return (
            False,
            str(bundled),
            [],
            'This packaged build does not include elementbench-mcp.exe; upgrade to the latest installer.',
        )

    has_mcp = importlib.util.find_spec('mcp') is not None
    hint = None if has_mcp else 'Install the MCP extra with: pip install "elementbench[mcp]"'

    # Prefer the sibling console script inside the active Python environment.
    scripts_dir = Path(sys.executable).resolve().parent
    candidates = [
        scripts_dir / ('elementbench.exe' if sys.platform == 'win32' else 'elementbench'),
        scripts_dir / 'Scripts' / 'elementbench.exe',
    ]
    for cand in candidates:
        if cand.is_file():
            return has_mcp, str(cand), ['mcp'], hint

    found = shutil.which('elementbench')
    if found:
        return has_mcp, str(Path(found).resolve()), ['mcp'], hint

    return has_mcp, str(Path(sys.executable).resolve()), ['-m', 'elementbench.cli', 'mcp'], hint


def _probe_mcp_subprocess(
    command: str,
    args: list[str],
    *,
    timeout: float = 10.0,
) -> MCPTestResponse:
    '''Verify a frozen `elementbench-mcp.exe` binary over real JSON-RPC stdio.'''
    creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if sys.platform == 'win32' else 0
    proc = subprocess.Popen(
        [command, *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        creationflags=creationflags,
    )
    requests_payload = '\n'.join([
        json.dumps({
            'jsonrpc': '2.0',
            'id': 1,
            'method': 'initialize',
            'params': {
                'protocolVersion': '2025-03-26',
                'capabilities': {},
                'clientInfo': {'name': 'elementbench-settings-test', 'version': __version__},
            },
        }),
        json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}),
        json.dumps({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}}),
        json.dumps({'jsonrpc': '2.0', 'id': 3, 'method': 'resources/list', 'params': {}}),
        json.dumps({'jsonrpc': '2.0', 'id': 4, 'method': 'prompts/list', 'params': {}}),
        json.dumps({
            'jsonrpc': '2.0',
            'id': 5,
            'method': 'tools/call',
            'params': {'name': 'nist_status', 'arguments': {}},
        }),
    ]) + '\n'
    try:
        stdout, stderr = proc.communicate(requests_payload, timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return MCPTestResponse(ok=False, error=f'MCP server timed out after {timeout:.0f}s')

    replies: dict[int, dict[str, Any]] = {}
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(msg, dict) and isinstance(msg.get('id'), int):
            replies[msg['id']] = msg

    if 2 not in replies:
        err = stderr.strip() or f'Process exited with code {proc.returncode}'
        return MCPTestResponse(ok=False, error=f'MCP handshake failed: {err}')

    init_res = replies.get(1, {}).get('result', {})
    server_ver = (init_res.get('serverInfo') or {}).get('version') or __version__
    tools = (replies.get(2, {}).get('result') or {}).get('tools') or []
    resources = (replies.get(3, {}).get('result') or {}).get('resources') or []
    prompts = (replies.get(4, {}).get('result') or {}).get('prompts') or []
    nist_res = replies.get(5, {}).get('result') or {}
    nist_sc = nist_res.get('structuredContent') or {}
    nist_ready = bool((nist_sc.get('handbook') or {}).get('exists')) and not (
        (nist_sc.get('handbook') or {}).get('error')
    )
    return MCPTestResponse(
        ok=True,
        server_version=str(server_ver),
        tool_count=len(tools),
        resource_count=len(resources),
        prompt_count=len(prompts),
        sample_tools=[str(t.get('name', '')) for t in tools[:6]],
        nist_ready=nist_ready,
    )


@router.get('/mcp-info', response_model=MCPInfoResponse)
def core_mcp_info() -> MCPInfoResponse:
    '''Return the detected local MCP command/args and default folders for the Settings UI.'''
    available, command, base_args, hint = _detect_mcp_command()
    default_dir = str(data_dir())
    return MCPInfoResponse(
        available=available,
        command=command,
        base_args=base_args,
        default_data_dir=default_dir,
        default_output_dir=default_dir,
        install_hint=hint,
    )


@router.post('/mcp-test', response_model=MCPTestResponse)
def core_mcp_test(body: MCPTestRequest, request: Request) -> MCPTestResponse:
    '''Run a live smoke check of the local ElementBench MCP 2.0 server (plain `def`, thread pool).'''
    if body.data_dir and not Path(body.data_dir).expanduser().is_dir():
        return MCPTestResponse(ok=False, error=f'Data folder does not exist: {body.data_dir}')

    available, command, base_args, hint = _detect_mcp_command()
    if not available:
        return MCPTestResponse(ok=False, error=hint or 'MCP server is not available in this installation.')

    db_path = request.app.state.db_path
    if getattr(sys, 'frozen', False):
        args = list(base_args)
        if body.data_dir:
            args += ['--data-dir', body.data_dir]
        if body.output_dir:
            args += ['--output-dir', body.output_dir]
        if db_path:
            args += ['--db', str(db_path)]
        return _probe_mcp_subprocess(command, args)

    try:
        import mcp

        from ...core.session import SessionStore
        from ...mcp import create_mcp_server

        async def _probe() -> MCPTestResponse:
            server = create_mcp_server(
                store=SessionStore(),
                db_path=db_path,
                data_root=body.data_dir,
                output_root=body.output_dir,
            )
            async with mcp.Client(server) as client:
                tools = (await client.list_tools()).tools
                resources = (await client.list_resources()).resources
                prompts = (await client.list_prompts()).prompts
                nist = await client.call_tool('nist_status', {})
                hb = (nist.structured_content or {}).get('handbook') or {}
                nist_ready = bool(hb.get('exists')) and not hb.get('error')
                return MCPTestResponse(
                    ok=True,
                    server_version=__version__,
                    tool_count=len(tools),
                    resource_count=len(resources),
                    prompt_count=len(prompts),
                    sample_tools=[t.name for t in tools[:6]],
                    nist_ready=nist_ready,
                )

        return asyncio.run(_probe())
    except Exception as exc:
        return MCPTestResponse(ok=False, error=f'{type(exc).__name__}: {exc}')


@router.get('/jobs', response_model=JobListResponse)
def list_jobs(request: Request) -> JobListResponse:
    '''List all tracked background jobs in submission order.'''
    runner: JobRunner = request.app.state.runner
    return JobListResponse(
        jobs=[_job_response(info, runner, include_result=False) for info in runner.list_jobs()]
    )


@router.get('/jobs/{job_id}', response_model=JobStatusResponse)
def get_job(job_id: str, request: Request) -> JobStatusResponse:
    '''Status snapshot (and lightweight result handle once succeeded) for one job.'''
    runner: JobRunner = request.app.state.runner
    return _job_response(_job_lookup(runner.status, job_id), runner, include_result=True)


@router.get('/jobs/{job_id}/events')
def stream_job_events(job_id: str, request: Request) -> StreamingResponse:
    '''
    Stream job progress updates as NDJSON (`application/x-ndjson`, one JSON object per line)
    until the job reaches a terminal state (`succeeded`, `failed`, or `cancelled`).

    Consumed via `fetch()` with `X-Session-Token` (never EventSource / query tokens).
    '''
    runner: JobRunner = request.app.state.runner
    # Validate existence up front so unknown/expired IDs return 404/410 before streaming starts.
    first = _job_lookup(runner.status, job_id)

    def _generate() -> Iterator[bytes]:
        snap = first
        yield (
            json.dumps(
                _job_response(snap, runner, include_result=snap.state == 'succeeded').model_dump(),
                allow_nan=False,
            ) + '\n'
        ).encode('utf-8')

        while snap.state not in TERMINAL_STATES:
            try:
                nxt = runner.wait_for_update(job_id, after_seq=snap.seq, timeout=1.0)
            except KeyError:        # JobExpired included: trimmed from history mid-stream
                break
            if nxt.seq == snap.seq and nxt.state not in TERMINAL_STATES:
                continue
            snap = nxt
            yield (
                json.dumps(
                    _job_response(snap, runner, include_result=snap.state == 'succeeded').model_dump(),
                    allow_nan=False,
                ) + '\n'
            ).encode('utf-8')

    return StreamingResponse(
        _generate(),
        media_type='application/x-ndjson',
        headers={'Cache-Control': 'no-cache'},
    )


@router.delete('/jobs/{job_id}', response_model=JobStatusResponse)
def cancel_job(job_id: str, request: Request) -> JobStatusResponse:
    '''Request cooperative cancellation of a queued or running background job.'''
    runner: JobRunner = request.app.state.runner
    _job_lookup(runner.cancel, job_id)
    return _job_response(_job_lookup(runner.status, job_id), runner, include_result=False)


@router.get('/docs', response_model=DocListResponse)
def list_doc_topics() -> DocListResponse:
    '''Index of the bundled user guides, in reading order.'''
    return DocListResponse(docs=[DocTopicInfo(**asdict(d)) for d in list_docs()])


@router.get('/docs/{topic:path}', response_model=DocResponse)
def get_doc(topic: str) -> DocResponse:
    '''One user guide as Markdown. `topic` is an `id` from the index, e.g. `libs/loading_and_manifests`.'''
    try:
        return DocResponse(**asdict(doc_info(topic)), markdown=read_doc(topic))
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f'No such guide: {topic}') from None


@router.get('/tools', response_model=ToolListResponse)
def list_tools(
    request: Request,
    mcp_only: bool = Query(default=False, description='True = Tiers 0-2 only (hides Tier 3)'),
    namespace: ToolNamespace | None = Query(default=None, description='Filter by namespace'),
) -> ToolListResponse:
    '''List registered tool schemas (useful for UI/debugging and inspecting the MCP surface).'''
    max_tier = MCP_MAX_TIER if mcp_only else ToolTier.USER_ONLY
    schemas = request.app.state.tools.schemas(max_tier=max_tier, namespace=namespace)
    return ToolListResponse(tools=[ToolSchemaInfo(**s) for s in schemas])
