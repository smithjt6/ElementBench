'''Local-only internal FastAPI backend for ElementBench (Chunk 2.3).

Nothing outside `elementbench/api/` imports FastAPI or Uvicorn (see CLAUDE.md).
'''

from .app import create_app
from .security import SESSION_TOKEN_HEADER, generate_session_token, loopback_hosts

__all__ = ['create_app', 'SESSION_TOKEN_HEADER', 'generate_session_token', 'loopback_hosts']
