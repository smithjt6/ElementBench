'''PyInstaller entrypoint for `elementbench-mcp.exe` (stdio MCP server, `console=True`).'''

from __future__ import annotations

import multiprocessing
import sys

from elementbench.cli import main

if __name__ == '__main__':
    multiprocessing.freeze_support()
    sys.exit(main(['mcp', *sys.argv[1:]]))