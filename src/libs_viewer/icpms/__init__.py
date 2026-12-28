'''
ICP-MS subpackage placeholder (Agilent 7000, planned for Phase 6).

Reserved to keep clean boundaries between instrument modules (`libs`, `icpms`) over the
shared `libs_viewer.core` layer. Like `libs_viewer.libs`, nothing in `libs_viewer.icpms`
may import matplotlib, FastAPI, webview, or MCP.

See `src/libs_viewer/docs/icpms/overview_roadmap.md` for the planned layout and data contract.
'''

from __future__ import annotations

INSTRUMENT = 'icpms'
IMPLEMENTED = False
TARGET_INSTRUMENT = 'Agilent 7000'

__all__ = ['IMPLEMENTED', 'INSTRUMENT', 'TARGET_INSTRUMENT']
