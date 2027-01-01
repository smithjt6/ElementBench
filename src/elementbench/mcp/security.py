'''
This module contains security-related functions for the ElementBench project MCP server.
'''

import re
from pathlib import Path
from typing import Sequence


# Folder names may contain spaces, so an unquoted path has no certain end. When in doubt these
# patterns hide too much rather than too little: a path runs to the end of the line, a colon or
# a quote, unless it reaches a known file extension first.
_START = (r"(?:"
          r"(?<![A-Za-z0-9:/\\])(?:\\\\[?.]\\)?[A-Za-z]:[\\/]+"  # C:\ or \\?\C:\
          r"|(?<![A-Za-z0-9:/\\])\\{2,}(?=[^\\/\s?.])"           # \\server
          r"|(?<![A-Za-z0-9:/\\}\]*])/(?=[A-Za-z0-9_.~-])"       # /home (not /{sample}/)
          r")")
_CHAR = (r"(?:(?!(?<![A-Za-z0-9])[A-Za-z]:[\\/])"        # stop where another drive path starts
         r"(?:[^\\/:*?\"'<>|\r\n]|(?<=\w)'(?=\w)))")     # an apostrophe only inside a word
_FOLDERS = rf"(?:{_CHAR}+(?<!\s)[\\/]+)*"
_FILE = rf"(?:{_CHAR}*?\.(?:tdms|csv|xlsx|xlsm|json|txt|sqlite|zip|png|svg)\b|{_CHAR}*(?<!\s))"

_ABSOLUTE_HOST_PATH = re.compile(
    rf"(?<='){_START}[^'\r\n]*(?=')"                     # quoted: everything up to the closing quote
    rf'|(?<="){_START}[^"\r\n]*(?=")'
    rf"|{_START}{_FOLDERS}{_FILE}",
    re.IGNORECASE,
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
        escaped = re.escape(str(root)).replace(r'\\', r'[\\/]+')                                               # Match either backslash or forward-slash versions of the root path
        message = re.sub(escaped + r'[\\/]+', '', message, flags=re.IGNORECASE)                                  # Case 1: file inside the root -> strip "C:\...\root\" leaving the relative path
        message = re.sub(escaped + r'(?=$|["\':;)\]\r\n])', root.name or '<root>', message, flags=re.IGNORECASE)    # Case 2: bare root folder itself -> replace with "<root>" (or root.name)
        
    return _ABSOLUTE_HOST_PATH.sub('[REDACTED]', message)

