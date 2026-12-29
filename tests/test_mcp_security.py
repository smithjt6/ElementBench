from pathlib import Path

from elementbench.mcp.security import sanitize_error


def test_sanitize_error_redacts_absolute_paths_without_allowed_roots():
    message = (
        "failed to read C:\\Users\\Jack\\data\\sample.tdms; "
        "also checked /tmp/missing.tdms"
    )

    assert sanitize_error(message) == (
        "failed to read [REDACTED]; "
        "also checked [REDACTED]"
    )


def test_sanitize_error_redacts_unc_paths_and_allowed_roots():
    root = Path("C:\\Users\\Jack\\LIBS_Viewer")
    message = (
        r"C:\Users\Jack\LIBS_Viewer\output.csv "
        r"or \\server\share\data.tdms"
    )

    assert sanitize_error(message, (root,)) == (
        "[REDACTED] or [REDACTED]"
    )
