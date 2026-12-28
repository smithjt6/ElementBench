# Changelog

All notable changes to **ElementBench** (formerly `libs_viewer`) are documented here.

## [0.3.0] - 2026-12-28

Renamed from `LIBS_Viewer` / `libs_viewer` to **ElementBench** (`elementbench`) to reflect its
multi-instrument roadmap (LIBS, ICP-MS, electrochemistry), and replaced the legacy Streamlit
prototype with a native TypeScript/React + FastAPI desktop application and Windows installer.

### Added
- **Project rename & citation (`elementbench`)**:
  - Renamed Python package, CLI (`elementbench`), desktop executable (`ElementBench.exe`), and
    installer (`ElementBench-0.3.0-Setup.exe`); preserved automatic NIST database fallback from
    existing `%LOCALAPPDATA%\libs_viewer` folders and backward-compatible `LIBSRecipe.from_settings()`.
  - Added `CITATION.cff` (Citation File Format 1.2.0) and custom ElementBench icon & splash art.
- **Typed `LIBSRecipe` & library inspection helpers (`elementbench.libs.recipe`, `inspect`)**:
  - Versioned Pydantic `LIBSRecipe` schema shared by the UI, `settings.json`, FastAPI, and future MCP.
  - Pure-library `select_spectra()`, `thin_minmax()`, `describe_file()`, and `baseline_methods_info()`.
- **Local-only FastAPI API & core infrastructure (`elementbench.core`, `elementbench.api`)**:
  - Bounded `SessionStore` with memory budgets and LRU eviction, cooperative background `JobRunner`
    with NDJSON progress streaming & cancellation, and typed Tier 0–3 `ToolRegistry` (`core.tools`).
  - Locked-down local FastAPI app (`StrictHostMiddleware`, required per-launch `X-Session-Token`,
    zero CORS, binary Float32 spectrum frames, `/api/core`, `/api/nist`, `/api/libs`, and reserved
    `/api/icpms/status`).
- **Native TypeScript/React + `Plotly.js` WebGL desktop app (`frontend/`, `elementbench.app`)**:
  - `elementbench app` native `pywebview` (Edge WebView2) window launching maximized with native OS
    file/folder pickers, first-launch NIST Database setup modal, and modular stylesheets (`frontend/src/styles/`).
  - Full 2-column desktop workspaces for **Inspect** (`Raw + Corrected` / `Corrected only` with
    synced NIST markers, double-click autoscale, viewport-filling plots) and **Study** (exposed
    `LIBSRecipe` knobs, All-temperatures overlay, and transparent **Line selection** inspector with
    click-to-zoom peak verification).
  - Interactive 18-column **Periodic Table & NIST Reference** browser (`GET /api/nist/atomic-data`).
  - Bundled chunked Markdown guides (`elementbench.docs`) with offline KaTeX math rendering in both
    a contextual **Help** drawer and dedicated **Docs** tab (LIBS guides, math compendium stub, and
    ICP-MS roadmap).
  - Lightweight non-blocking **in-app Update Checker** (`GET /api/core/update-check`, dismissible
    banner + Settings **Check for updates** button; UI-only, fails softly offline).
- **Standalone Windows Installer & CI (`packaging/`, `.github/workflows/`)**:
  - PyInstaller `--onedir` desktop build with frameless live splash screen and Conda DLL resolution.
  - Inno Setup 6 Windows installer (`ElementBench-0.3.0-Setup.exe`) with custom dark banners,
    per-user install (no admin required), optional NIST data folder step, clean `_internal` upgrades,
    upgrade detection, and safe optional NIST cleanup on uninstall.
  - GitHub Actions workflows for frontend type-drift/tests (`frontend.yml`) and Windows installer +
    portable zip releases (`desktop-windows.yml`).

### Changed
- Updated `examples/` notebooks and `examples/end_to_end_manifest.csv` to match `data/end_to_end`,
  `LIBSRecipe`, `asls` baselines, and bundled user guides.

### Removed
- Retired the legacy Streamlit prototype (`src/ui/`, `tests/test_ui_*.py`, and `[ui]` extra).

## [0.2.0] - 2026-12-23

First tagged public release of `libs_viewer`.

### Added
- **Core LIBS loading & acquisition model (`libs_viewer.libs.loading`)**:
  - `LIBSFile` and `LoadLIBSData` for Applied Spectra `.tdms` files (single file, folder/recursive,
    or CSV/XLSX manifests).
  - Full `acquisitions` table per stored spectrum (`location`, `shot`, `shots_summed`, stage
    positions, instrument parameters), `subset()`, `accumulate()`, `overview()`, and explicit
    `SettingsWarning` / `LayoutWarning` checks.
- **Study planning & temperature-series analysis (`plan`, `processing`, `metrics`, `lines`, `analysis`, `study`)**:
  - Explicit `study_plan` loading contract (manifest or file-name pattern; no silent guessing) and
    instrument-neutral draft-manifest helpers (`core.manifest`).
  - Per-shot scaling, saturation masking (`saturated_pixels`, `saturated_mask`, `saturation_summary`),
    and extensible continuum-removal registry (`BASELINES` / `@register_baseline` with `snip`,
    `airpls`, and `asls`).
  - Peak detection, fixed-window local-baseline line integration, NIST-backed line selection with
    interferent/blending/saturation screening, `R_direct` / `R_rel` ratio tables with `RatioWarning`,
    location/shot scatter, and one-call `run_study` with `save()` / `to_zip()` provenance output.
- **Local NIST Handbook database (`libs_viewer.nist`)**:
  - User-only builder (`libs-viewer nist build`) with polite raw-page caching in the per-user data
    folder (`core.paths`), plus read-only air-wavelength queries (`strong_lines`, `lines_near`,
    `elements`, `database_info`).
- **CLI (`libs-viewer`)**:
  - `libs-viewer analyze`, `libs-viewer paths`, `libs-viewer nist build`, and `libs-viewer nist status`.
- **Streamlit UI prototype (`src/ui/app.py`)**:
  - Multi-page Load, Inspect, and Study workflow with WebGL (`go.Scattergl`) interactive spectra,
    draft-manifest editing, NIST overlays, zoom preservation (`uirevision`), peak-preserving
    multi-shot thinning, and shared session caching (`ui_cache.py`).
- **Public repository infrastructure**:
  - MIT `LICENSE`, GitHub Actions `pytest` CI workflow, and offline test suite (synthetic `.tdms`
    files + cached NIST Handbook pages).

### Fixed
- Decoupled Inspect wavelength zoom (`wl_bounds`) from the Study recipe's selected NIST lines.
- Preserved interactive Plotly zoom across baseline/NIST/log control changes via `uirevision`.
- Prevented setuptools from packaging `src/ui` as a top-level `ui` namespace package.
- Fixed `inspect.py` baseline `number_input` fallback skipping parameter assignment.
