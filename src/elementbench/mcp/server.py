'''
MCP server entry point.
'''

import asyncio
import contextlib
import json
import sys

from mcp import stdio_server, types
from mcp.server import Server
from typing import Sequence
from .. import __version__
from pathlib import Path
from elementbench.tools import build_tool_registry
from elementbench.core.tools import ToolRegistry, MCP_MAX_TIER
from .security import sanitize_error 


def create_mcp_server(*, store=None, db_path=None, cache_dir=None, allowed_roots=()) -> Server:
    registry = build_tool_registry(store=store, db_path=db_path, cache_dir=cache_dir)
    handlers = _MCPHandlers(registry, allowed_roots=allowed_roots)

    return Server(
        'elementbench',
        version=__version__,
        instructions='ElementBench spectroscopy analysis server (read-only raw data; Tiers 0-2).',
        on_list_tools=handlers.list_tools,
        on_call_tool=handlers.call_tool,
    )

class _MCPHandlers:
    def __init__(self, registry: ToolRegistry, allowed_roots: Sequence[Path] = ()) -> None:
        self.registry = registry
        self.allowed_roots = tuple(allowed_roots)
        self.specs = registry.mcp_tools()
        self.name_map = {_to_mcp_name(spec.name): spec.name for spec in self.specs}

    async def list_tools(self, _ctx, _params) -> types.ListToolsResult:
        '''
        Handle the "list_tools" request from the MCP client.
        '''
        tools = []
        for spec in self.specs:
            schema = spec.json_schema()
            tools.append(
                types.Tool(
                    name=_to_mcp_name(spec.name),
                    description=spec.description,
                    input_schema=schema['input_schema'],
                    output_schema=schema['output_schema'],
                )
            )
        return types.ListToolsResult(tools=tools)

    async def call_tool(self, _ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
        '''
        Handle the "call_tool" request from the MCP client.
        '''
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

def _to_mcp_name(name: str) -> str:
    """
    Convert a name to the MCP naming convention.

    Args:
        name (str): The name to convert.

    Returns:
        str: The converted name.
    """
    return name.replace('.', '_').replace('-', '_').lower()

async def _serve_stdio(server: Server) -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())

def run_stdio(**kwargs) -> None:
    asyncio.run(_serve_stdio(create_mcp_server(**kwargs)))

if __name__ == "__main__":
    run_stdio()