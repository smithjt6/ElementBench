'''
This module contains security-related functions for the ElementBench project MCP server.
'''

import re
from pathlib import Path
from typing import Sequence


_ABSOLUTE_HOST_PATH = re.compile(
    r"(?<![A-Za-z0-9:/\\])(?:"
    r"[A-Za-z]:[\\/][^\r\n\s\"'<>|*?:,;)\]}]*"
    r"|\\\\[^\\/:*?\"<>|\r\n]+\\[^\\/:*?\"<>|\r\n]+"
    r"(?:\\[^\\/:*?\"<>|\r\n]+)*"
    r"|/[^\s\"'<>|:,;)\]}]*"
    r")"
)


def sanitize_error(
    message: str,
    allowed_roots: Sequence[Path] = (),
) -> str:
    """
    Replace allowed roots and remaining absolute host paths with "[REDACTED]".

    Args:
        message: The error message to sanitize.
        allowed_roots: Sequence of allowed root paths.

    Returns:
        The sanitized error message.
    """
    roots = sorted({Path(r).resolve() for r in allowed_roots}, key=lambda p: len(str(p)), reverse=True)

    for root in roots:
        escaped = re.escape(str(root)).replace(r'\\', r'[\\/]')                                                 # Match either backslash or forward-slash versions of the root path
        message = re.sub(escaped + r'[\\/]', '', message, flags=re.IGNORECASE)                                  # Case 1: file inside the root -> strip "C:\...\root\" leaving the relative path
        message = re.sub(escaped + r'(?![A-Za-z0-9_])', root.name or '<root>', message, flags=re.IGNORECASE)    # Case 2: bare root folder itself -> replace with "<root>" (or root.name)
        
    return _ABSOLUTE_HOST_PATH.sub('[REDACTED]', message)

