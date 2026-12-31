'''MCP 2.0 server entry point for ElementBench (Tools + Resources + Prompts + Skills).

Exposes:
  * Tools (Tiers 0-2 only) — dynamically bridged from `build_tool_registry().mcp_tools()`.
    Tier 3 tools (`nist.build`) are strictly invisible and fail closed.
  * Resources:
      - `elementbench://docs/<topic>` — bundled spectroscopy & workflow Markdown guides
      - `skill://<name>/SKILL.md`     — bundled Agent Skills (SOPs paired with the tools)
  * Prompts:
      - One user-invocable prompt per bundled skill (e.g. `libs-inspect-spectrum`),
        optionally taking a `context` argument (file path, folder, or target elements).

All stdio tool executions redirect `stdout` to `stderr` so stray prints never corrupt the
JSON-RPC transport. Files are only read inside `data_root` and written inside `output_root`
(both default to the elementbench data folder), and error messages pass through `sanitize_error()` to protect host paths.
'''

from __future__ import annotations

import asyncio
import contextlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from mcp import stdio_server, types
from mcp.server import Server

from .. import __version__
from ..core.docs import list_docs, read_doc
from ..core.paths import data_dir
from ..core.session import SessionStore
from ..core.tools import MCP_MAX_TIER, ToolRegistry, ToolTier
from ..tools import build_tool_registry
from .security import sanitize_error
from .skills import list_skills, read_skill

_DOC_URI_PREFIX = 'elementbench://docs/'
_SKILL_URI_PREFIX = 'skill://'
_SKILL_URI_SUFFIX = '/SKILL.md'


def _to_mcp_name(name: str) -> str:
    '''Convert registry dotted names (`libs.load_dataset`) to MCP-safe names (`libs_load_dataset`).'''
    return name.replace('.', '_').replace('-', '_').lower()


class _MCPHandlers:
    '''Stateless-per-request callbacks bound to one `ToolRegistry` and `allowed_roots`.'''

    def __init__(self, registry: ToolRegistry, allowed_roots: Sequence[Path] = ()) -> None:
        self.registry = registry
        self.allowed_roots = tuple(allowed_roots)
        self.specs = registry.mcp_tools()
        self.name_map = {_to_mcp_name(spec.name): spec.name for spec in self.specs}

    async def list_tools(self, _ctx, _params) -> types.ListToolsResult:
        '''Expose all Tier 0-2 tools with Pydantic-generated input & output JSON schemas.'''
        tools = []
        for spec in self.specs:
            schema = spec.json_schema()
            tools.append(
                types.Tool(
                    name=_to_mcp_name(spec.name),
                    description=spec.description,
                    input_schema=schema['input_schema'],
                    output_schema=schema['output_schema'],
                    annotations=types.ToolAnnotations(
                        read_only_hint=spec.tier < ToolTier.REPORT,     # Tier 2 writes files
                        destructive_hint=spec.tier >= ToolTier.REPORT,  # libs_save_study overwrites
                        open_world_hint=False,
                    ),
                )
            )
        return types.ListToolsResult(tools=tools)

    async def call_tool(self, _ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
        '''Validate inputs, run a Tier 0-2 tool, and return JSON + MCP 2.0 structured content.'''
        reg_name = self.name_map.get(params.name)
        if reg_name is None:
            return types.CallToolResult(
                content=[types.TextContent(type='text', text=f'Unknown tool: {params.name}')],
                is_error=True,
            )
        try:
            with contextlib.redirect_stdout(sys.stderr):
                result = self.registry.invoke(
                    reg_name,
                    params.arguments or {},
                    max_tier=MCP_MAX_TIER,
                )
            payload = result.model_dump(mode='json')
            return types.CallToolResult(
                content=[types.TextContent(type='text', text=json.dumps(payload))],
                structured_content=payload,
                is_error=False,
            )
        except Exception as exc:
            msg = sanitize_error(f'{type(exc).__name__}: {exc}', self.allowed_roots)
            return types.CallToolResult(
                content=[types.TextContent(type='text', text=msg)],
                is_error=True,
            )

    async def list_resources(self, _ctx, _params) -> types.ListResourcesResult:
        '''List bundled Agent Skills (`skill://`) and chunked Markdown guides (`elementbench://docs/`).'''
        resources: list[types.Resource] = []
        for skill in list_skills():
            resources.append(
                types.Resource(
                    name=f'skill:{skill.name}',
                    title=f'Skill: {skill.name}',
                    uri=skill.uri,
                    description=skill.description,
                    mime_type='text/markdown',
                )
            )
        for doc in list_docs():
            resources.append(
                types.Resource(
                    name=doc.id,
                    title=doc.title,
                    uri=f'{_DOC_URI_PREFIX}{doc.id}',
                    description=doc.summary,
                    mime_type='text/markdown',
                )
            )
        return types.ListResourcesResult(resources=resources)

    async def read_resource(
        self,
        _ctx,
        params: types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        '''Serve a `skill://<name>/SKILL.md` or `elementbench://docs/<topic>` Markdown document.'''
        uri = str(params.uri)
        if uri.startswith(_SKILL_URI_PREFIX) and uri.endswith(_SKILL_URI_SUFFIX):
            skill_name = uri[len(_SKILL_URI_PREFIX) : -len(_SKILL_URI_SUFFIX)]
            try:
                skill = read_skill(skill_name)
            except KeyError as exc:
                raise ValueError(f'Unknown skill resource: {uri}') from exc
            return types.ReadResourceResult(
                contents=[
                    types.TextResourceContents(
                        uri=uri,
                        mime_type='text/markdown',
                        text=skill.raw_markdown,
                    )
                ]
            )

        if uri.startswith(_DOC_URI_PREFIX):
            topic = uri[len(_DOC_URI_PREFIX) :]
            try:
                text = read_doc(topic)
            except KeyError as exc:
                raise ValueError(f'Unknown documentation resource: {uri}') from exc
            return types.ReadResourceResult(
                contents=[
                    types.TextResourceContents(
                        uri=uri,
                        mime_type='text/markdown',
                        text=text,
                    )
                ]
            )

        raise ValueError(f'Unsupported resource URI: {uri}')

    async def list_prompts(self, _ctx, _params) -> types.ListPromptsResult:
        '''Expose each bundled Agent Skill as a user-invocable MCP Prompt.'''
        prompts = [
            types.Prompt(
                name=skill.name,
                title=f'ElementBench: {skill.name}',
                description=skill.description,
                arguments=[
                    types.PromptArgument(
                        name='context',
                        description='Optional target file/folder path, elements, or goal.',
                        required=False,
                    )
                ],
            )
            for skill in list_skills()
        ]
        return types.ListPromptsResult(prompts=prompts)

    async def get_prompt(
        self,
        _ctx,
        params: types.GetPromptRequestParams,
    ) -> types.GetPromptResult:
        '''Return the skill SOP plus any user-supplied `context` as prompt messages.'''
        try:
            skill = read_skill(params.name)
        except KeyError as exc:
            raise ValueError(f'Unknown prompt: {params.name}') from exc

        extra = (params.arguments or {}).get('context', '').strip()
        text = skill.body if not extra else f'{skill.body}\n\n## User context\n{extra}'
        return types.GetPromptResult(
            description=skill.description,
            messages=[
                types.PromptMessage(
                    role='user',
                    content=types.TextContent(type='text', text=text),
                )
            ],
        )


def _server_instructions() -> str:
    skill_uris = ', '.join(s.uri for s in list_skills())
    return (
        'ElementBench spectroscopy analysis server (read-only raw data; Tiers 0-2 only; '
        'Tier 3 NIST database builds are user-only). '
        'Data is read only from the folder the user set with --data-dir and studies are saved only '
        'inside --output-dir; relative paths are taken from those folders. If a path is refused as '
        'outside them, ask the user to change the setting. '
        f'Bundled workflow skills are available as MCP Resources ({skill_uris}) and Prompts; '
        'spectroscopy reference guides are available under elementbench://docs/<topic> or via '
        'core_list_guides / core_get_guide.'
    )


def create_mcp_server(
    *,
    store: SessionStore | None = None,
    db_path: str | Path | None = None,
    cache_dir: str | Path | None = None,
    data_root: str | Path | None = None,
    output_root: str | Path | None = None,
) -> Server:
    '''
    Create an isolated ElementBench MCP 2.0 `Server` instance.

    Tools read files only inside `data_root` and save studies only inside `output_root`. Each
    defaults to the elementbench data folder, so access is never unlimited.
    '''
    data_root = Path(data_dir() if data_root is None else data_root).expanduser().resolve()
    output_root = Path(data_dir() if output_root is None else output_root).expanduser().resolve()
    registry = build_tool_registry(store=store, db_path=db_path, cache_dir=cache_dir,
                                   data_root=data_root, output_root=output_root)
    handlers = _MCPHandlers(registry, allowed_roots=(data_root, output_root))
    return Server(
        'elementbench',
        version=__version__,
        instructions=_server_instructions(),
        on_list_tools=handlers.list_tools,
        on_call_tool=handlers.call_tool,
        on_list_resources=handlers.list_resources,
        on_read_resource=handlers.read_resource,
        on_list_prompts=handlers.list_prompts,
        on_get_prompt=handlers.get_prompt,
    )


async def _serve_stdio(server: Server) -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def run_stdio(**kwargs) -> None:
    '''Run the ElementBench MCP server over standard input/output (`stdio`).'''
    asyncio.run(_serve_stdio(create_mcp_server(**kwargs)))


if __name__ == '__main__':
    run_stdio()
