'''
This module contains security-related functions for the ElementBench project MCP server.
'''

import os
import re
from pathlib import Path, PureWindowsPath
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


_WINDOWS_ROOT = re.compile(r'^(?:[A-Za-z]:[\\/]|\\\\)')


def _normalize_root(root: Path | str) -> tuple[str, str]:
    '''Return `(root_text, label)` without mangling Windows paths on POSIX hosts.'''
    text = str(root)
    if os.name != 'nt' and _WINDOWS_ROOT.match(text):
        cleaned = text.rstrip('\\/')
        return cleaned, PureWindowsPath(cleaned).name or '<root>'
    resolved = Path(root).resolve()
    return str(resolved).rstrip('\\/'), resolved.name or '<root>'


def sanitize_error(
    message: str,
    allowed_roots: Sequence[Path] = (),
) -> str:
    """
    Replace allowed roots with relative paths and remaining absolute host paths with "[REDACTED]".

    Args:
        message: The error message to sanitize.
        allowed_roots: Sequence of allowed root paths.

    Returns:
        The sanitized error message.
    """
    roots = sorted(
        {_normalize_root(r) for r in allowed_roots if str(r)},
        key=lambda item: len(item[0]),
        reverse=True,
    )

    for root_text, label in roots:
        escaped = r'[\\/]+'.join(re.escape(part) for part in re.split(r'[\\/]+', root_text))
        # Case 1: file inside the root -> strip root prefix, leaving the relative path
        message = re.sub(escaped + r'[\\/]+', '', message, flags=re.IGNORECASE)
        # Case 2: bare root folder itself -> replace with folder name (lambda avoids \ escape parsing)
        message = re.sub(
            escaped + r'(?=$|["\':;)\]\r\n])',
            lambda _m, lbl=label: lbl,
            message,
            flags=re.IGNORECASE,
        )

    return _ABSOLUTE_HOST_PATH.sub('[REDACTED]', message)

