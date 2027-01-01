'''
elementbench: loading, processing and comparing Applied Spectra LIBS spectra.

Subpackages:
    core   shared helpers (paths, SessionStore, JobRunner, typed tool registry, user guides)
    nist   NIST Handbook line database: builder (user only) and read-only queries
    libs   LIBS loading, processing, metrics, line selection, analysis, recipes, and plotting
    icpms  ICP-MS (Agilent 7000) placeholder namespace
    api    local-only FastAPI backend (behind `[api]` extra)
    app    native pywebview desktop launcher (behind `[desktop]` extra)
    mcp    local MCP 2.0 server over stdio with bundled skills (behind `[mcp]` extra)
'''

__version__ = '0.4.0'
