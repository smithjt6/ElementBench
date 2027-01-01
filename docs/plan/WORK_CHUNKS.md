# LIBS Viewer — Commit-Sized Work Chunks

Companion checklist to `PLAN_API_TS_ASD.md`, broken into small, reviewable, commit-sized chunks
mapped to the 5 overarching phases.

> **Profiling habit**: As each chunk adds a new heavy stage or hot path (e.g., `JobRunner`,
> binary Float32 API serialization, NIST ASD queries, ICP-MS loaders), add a timing hook to
> `scripts/profile_pipeline.py` so Chunk 5.3's performance audit has a complete end-to-end picture.

---

## Phase 1 — Hygiene Finish & Tag `v0.2.0`
*Branch: `refactor-hygiene` -> merge to `main` -> tag `v0.2.0`*

- [x] **Chunk 1.1 — Public repo hygiene & Streamlit perf/bug pass** *(committed `9eaf347`)*
  - Added MIT `LICENSE`, GitHub Actions CI, cleaned `CLAUDE.md`/`README.md`/`processing.py`,
    removed empty legacy test files, and fixed all 8 Inspect/Study bugs & caching bottlenecks.
- [x] **Chunk 1.2 — `CHANGELOG.md`, release checks & tag `v0.2.0`** *(committed `ac741b4`, merged `73e7a0d`, tagged `v0.2.0`)*
  - [x] Add `CHANGELOG.md` covering `v0.2.0`.
  - [x] CI runs on Linux **and Windows** (Python 3.11 + 3.12); `plotly` moved into the `[dev]` extra
    (needed by `tests/test_ui_figures.py`); `.gitattributes` pins LF line endings and marks binaries.
  - [x] `CLAUDE.md` points at `docs/plan/`, describes `src/ui/`, and adds FastAPI to the import rule.
  - [x] Move this plan out of the ignored `old_scratch_work/` into tracked `docs/plan/`.
  - [x] `README.md`: say the Streamlit UI runs from a clone (`pip install -e ".[ui]"` +
    `streamlit run src/ui/app.py`) because `pip install git+...` ships only the library + CLI.
  - [x] `README.md`: replace the old Phase 1–6 roadmap with a short summary linking to
    `docs/plan/`, so the two numbering schemes don't conflict.
  - [x] Verify clean package build/editable install + `pytest` passing + `examples/` sanity check.
  - [x] Merge `refactor-hygiene` into `main`, tag `v0.2.0`, and publish GitHub Release.
  - *Done when*: CI is green on `main` and `v0.2.0` tag is pushed.

---

## Phase 2 — Refactor Into Internal APIs
*Branch: `feat/internal-api`*

- [x] **Chunk 2.1 — Library extraction & typed `Recipe` (`schema_version = 1`)** *(committed `94d9c86`, hardened `b610bc5`)*
  - Move remaining UI selection logic (`Mean` / `Locations` / `Single shot`, file summary, optional
    peak-preserving thinning) into `libs_viewer/libs/`.
  - Add `pydantic>=2` to core dependencies in `pyproject.toml`; define versioned `Recipe` model
    matching `StudyResult.settings` / `settings.json`.
  - Adopt `Recipe` in `run_study` and Streamlit (`inspect.py` / `study.py`).
  - **Backward compatibility**: a `settings.json` without `schema_version` (every `v0.2.0` study)
    loads as version 0 and is migrated to `Recipe` v1. `run_study`'s current keyword arguments
    (`baseline=`, `baseline_params=`, `lines=`, `ref=`, ...) keep working alongside `recipe=`;
    deprecate them with a warning instead of removing them.
  - *Done when*: `pytest` passes (including `Recipe` <-> `settings.json` round-trip tests and
    loading a `v0.2.0` `settings.json` fixture), `examples/*.ipynb` still run unchanged, and
    Streamlit works unchanged.

- [x] **Chunk 2.2 — Bounded `SessionStore`, `core/tools.py`, & cancellable studies**
  - Add `libs_viewer/core/session.py` (LRU-bounded dataset/study store + explicit unload). Each
    entry carries an instrument tag (`kind: 'libs' | 'icpms'`) so ICP-MS datasets (Chunk 4.2 and
    later) fit without redesigning the store.
  - Add `libs_viewer/core/tools.py` (Tier 0–3 registry with Pydantic I/O schemas; respects
    `CLAUDE.md` import rule — zero FastAPI/MCP imports in `core`, `nist`, or `libs`).
  - Add `StudyCancelled` exception + cancellation flag check inside `run_study`'s progress hook and
    a `ThreadPoolExecutor`-backed local job runner (`libs_viewer/core/jobs.py`).
  - *Done when*: unit tests pass for LRU eviction, explicit unload, `kind` tagging, tier filtering
    (0–2 vs 3), and mid-study cancellation.

- [x] **Chunk 2.3 — FastAPI skeleton, loopback security & `/api/nist` routes**
  - Create `libs_viewer/api/` (`[api]` extra in `pyproject.toml`).
  - Enforce required per-launch `X-Session-Token`, strict `Host` header check (`127.0.0.1:<port>` /
    `localhost:<port>`), and **no CORS**.
  - Implement `/api/core/status`, `/api/core/jobs/{job_id}` (status + cancel + NDJSON events), and
    `/api/nist/...` (`status`, `elements`, `lines`, Tier-3 `build` background job with
    `source: 'handbook' | 'asd'`, returning `501` for `asd` until the ASD builder lands in
    Chunk 5.3).
  - **Memory boundary**: background job wrappers store heavy outputs in `SessionStore` inside the
    worker and return only lightweight handles/summaries (e.g. `{'study_id': sid}` or NIST build
    counts), keeping `JobRunner` history out of the RAM budget.
  - *Done when*: FastAPI `TestClient` suite verifies auth/host rejection and NIST routes against
    offline fixtures.

- [x] **Chunk 2.4 — `/api/libs/...` routes, binary Float32 arrays & OpenAPI export**
  - Implement dataset load/unload (`/api/libs/datasets`), draft-manifest pattern fill,
    `/api/libs/baselines`, binary `Float32` spectrum & cached plain-`def` baseline endpoints,
    background `run_study` with streamed progress (`fetch` + `X-Session-Token`; worker stores
    `StudyResult` in `SessionStore` and returns only `{'study_id': ...}`), and `.zip` export.
  - Add script to dump OpenAPI JSON for `openapi-typescript`.
  - *Done when*: `TestClient` covers Load -> Inspect -> Baseline -> Study -> Cancel -> Export on
    synthetic `.tdms` files.

- [x] **Chunk 2.5 — Bind `core/tools.py` registry across NIST & LIBS**
  - Register all Tier 0–2 tools (NIST read-only lookups, LIBS dataset/file inspection, baselines,
    studies, exports) and Tier 3 user-only tools (`nist.build`) in `core/tools.py` with Pydantic
    I/O schemas, so FastAPI and the future MCP server share one registered tool surface.
  - *Done when*: Registry tests verify every tool's schema, Tier 0–2 vs Tier 3 isolation
    (`mcp_tools()` never includes Tier 3), and end-to-end invocation against synthetic fixtures.

---

## Phase 3 — TypeScript Frontend & Clickable `.exe` Launcher
*Branch: `feat/ts-desktop-app`*

- [x] **Chunk 3.1 — Frontend scaffold, generated TS types & Load page**
  - Scaffold `frontend/` (Vite + React + TypeScript) + `openapi-typescript` generated types +
    typed API client (`X-Session-Token`, `Float32Array` binary decoding, streamed progress).
  - Build top-level app shell (with instrument switcher: `LIBS` active, `ICP-MS (Planned)` stub)
    and the **Load** page (`overview()`, warnings, unload button).
  - **Frontend CI** (`.github/workflows/frontend.yml`): `npm ci`, `npm run build`, `tsc --noEmit`,
    plus a **type-drift check**: regenerate the OpenAPI JSON + `openapi-typescript` types and fail
    on `git diff --exit-code`, so the TS types can't silently fall behind the API.
  - *Done when*: Dev proxy loads a `.tdms` file, folder, or manifest cleanly, and frontend CI is
    green.

- [x] **Chunk 3.2 — TypeScript Inspect page (`Plotly.js scattergl`)**
  - File switcher, `Mean` / `Locations` / `Single shot` views, debounced baseline controls driven
    by `/api/libs/baselines`, saturation shading, instant client-side zoom/pan/log toggle,
    client-side NIST overlay filtering (zoom-independent `Recipe`), collapsible raw table, and
    draft manifest editor + CSV download.
  - *Done when*: Inspect reaches full feature parity with Streamlit at 60 fps.

- [x] **Chunk 3.3 — TypeScript Study, NIST & Settings pages**
  - Study runner using `Recipe`, live progress bar + Cancel button, `Plotly.js` ratio / baseline /
    measured-line plots, all 5 tables (`R_rel`, `R_direct`, `Areas`, `Scatter`, `Lines used`),
    notes/skipped-line banners, and `.zip` export.
  - Settings & NIST pages: DB paths/status, Tier-3 `nist build` progress, and interactive
    18-column Periodic Table + NIST atomic data & strong-line browser.
  - *Done when*: Every item in the Parity Checklist (`PLAN_API_TS_ASD.md` §7) passes.

- [x] **Chunk 3.4 — `pywebview` desktop launcher, bundled frontend, custom icon & `.exe` spike**
  - Add `libs-viewer app` CLI entrypoint spawning FastAPI on `127.0.0.1:<free_port>`, injecting
    `X-Session-Token`, and opening a native Windows WebView2 window with native file/folder dialogs.
  - Bundle built `frontend/dist` inside `libs_viewer` so `pip install` never requires Node.
  - Custom app icon (`icon.ico` / `icon.png` / favicons), frameless dark PyInstaller splash screen
    (`splash.png` + live `pyi_splash` startup status), and working `packaging/libs_viewer.spec` +
    `scripts/build_exe.py` producing `dist/LIBS_Viewer/LIBS_Viewer.exe` (resolved Conda `Library\bin`
    DLL precedence and Tcl braced font quoting).
  - *Done when*: `libs-viewer app` and the frozen `LIBS_Viewer.exe` both launch cleanly end-to-end.

- [x] **Chunk 3.5 — UI/UX Polish Pass, Windows Installer (`Setup.exe`), GitHub Actions CI & Retire Streamlit**
  - Completed the Chunk 3.5 UI/UX polish items (maximized launch + `shadow=False` topbar fix,
    viewport-filling 1440p plots, Plotly double-click autoscale fix, Inspect & Study 2-column
    desktop workspaces, `Raw + Corrected` / `Corrected only` view with NIST markers on both,
    All-temperatures overlay, `LineSelectionPanel` with click-to-zoom, square Periodic Table,
    first-launch NIST Setup modal, and Settings refresh/re-attach polish).
  - Built clickable **Windows Installer (`LIBS_Viewer-<ver>-Setup.exe`)** via Inno Setup 6
    (`packaging/installer.iss` with custom dark banners, optional NIST DB folder page, clean
    `_internal` upgrades, upgrade detection, and safe optional NIST cleanup on uninstall) plus
    `.github/workflows/desktop-windows.yml`.
  - Retired legacy Streamlit prototype (`src/ui/`, `tests/test_ui_*.py`, and `[ui]` extra).
  - *Done when*: A fresh Windows machine without conda/Node can download `LIBS_Viewer-Setup.exe` from
    GitHub, install with their chosen options, launch maximized, and run a complete LIBS study.

### Discovered UI Bugs & Polish Backlog (Chunk 3.5 + future UI/UX polish)
- [x] **Launch maximized by default + 1440p / HiDPI scaling & viewport-filling plots** (`maximized=True`, `shadow=False`, sticky `.topbar`, viewport-aware `SpectrumPlot` height).
- [x] **Plotly double-click autoscale fix** (`SpectrumPlot.tsx` & `RatioPlot.tsx` — `autorange: true`, `doubleClick: 'reset+autosize'`, `uirevision` keyed on `logScale` / `correctedOnly`).
- [x] **Full-width / responsive plots & layout** (Inspect & Study 2-column desktop workspace, centered Load/Settings, square Periodic Table tiles).
- [x] **Inspect & Study UI/UX clarity pass** (`Raw + Corrected` vs `Corrected only` with NIST markers on both, All-temperatures overlay, exposed `LIBSRecipe` controls, first-launch NIST Setup modal, Settings refresh/re-attach polish).
- [x] **Transparent line detection & selection explanations (v1 — Handbook)** (`LineSelectionPanel` showing chosen vs rejected lines, exact reasons, filter pills, and click-to-zoom peak inspection).
- [ ] **Future UI/UX & flexible multi-element recipes**: support customizable recipes & multi-element samples (e.g. alloys like 6061 Al / stainless steel where one sample tracks many target elements simultaneously, relaxing the single-element-per-sample study manifest rule).
- [ ] **Future high-priority spectroscopy feature — Blank matrix background & multi-file corrected comparison** (designate a blank matrix `.tdms` file/shot as a physical background spectrum to subtract from or overlay against sample shots, and compare baseline-corrected spectra across multiple files side-by-side in Inspect).

---

## Phase 4 — Chunked Documentation (LIBS + ICP-MS Placeholders)
*Branch: `docs/chunked-guides`*

- [x] **Chunk 4.1 — LIBS chunked Markdown guides (`src/libs_viewer/docs/libs/`)**
  - Write focused, self-contained Markdown chunks:
    - `loading_and_manifests.md`
    - `spectra_and_saturation.md`
    - `baselines_and_metrics.md`
    - `nist_handbook_and_asd.md`
    - `study_recipes_and_provenance.md`
  - Expose via `GET /api/core/docs` & `GET /api/core/docs/{topic}` and wire a Help drawer into the
    TypeScript UI (the exact same chunks later power MCP Resources + `get_guide`).
  - **Revise `examples/`**: update the example notebooks (`examples/loading_data.ipynb`,
    `examples/quick_study.ipynb`, `examples/end_to_end_temp_study.ipynb`) and sample manifests so
    they match the current `LIBSRecipe` / internal API patterns and link cleanly to the new docs.
  - *Done when*: All chunks render in the UI Help drawer, pass a doc-index test, and `examples/`
    are updated and verified.

- [x] **Chunk 4.1b — LIBS math compendium & dedicated Docs tab**
  - Added structured lab literature-review stub `src/libs_viewer/docs/libs/math_compendium.md`
    (verified core equations matching `libs_viewer.libs` + `Literature review / TODO` prompts for
    lab members to expand derivations and primary citations).
  - Bundled offline KaTeX math typesetting (`remark-math` + `rehype-katex` + `katex`) in `DocViewer`.
  - Added dedicated full-width **Docs** tab (`DocsPage.tsx`) grouping **LIBS** and
    **ICP-MS (Planned)** guides alongside the contextual slide-over **Help** drawer.
  - *Done when*: The compendium matches the code and its equations render cleanly in both the Help
    drawer and the full-width Docs tab.

- [x] **Chunk 4.2 — ICP-MS placeholders & roadmap docs**
  - Added `src/libs_viewer/docs/icpms/overview_roadmap.md` (Agilent 7000 `.xlsx` format contract,
    isotope tables, internal standard & drift correction plan).
  - Added `src/libs_viewer/icpms/__init__.py` stub and reserved `/api/icpms` (`GET /api/icpms/status`).
  - *Done when*: Both docs and package layout reflect the LIBS + ICP-MS structure with clear
    boundaries.

---

## Phase 5 — Refactor Pass, Version Tag (`v0.3.0`), Rename Check & Next Milestones
*Branch: `main`*

- [x] **Chunk 5.1 — Codebase consolidation & structure refactor** *(sub-branch `refactor/cleanup` off `feats`)*
  - Split monolithic `frontend/src/styles.css` into 10 modular element/feature stylesheets under
    `frontend/src/styles/` (`tokens.css` with ICP-MS theme hook, `layout.css`, `buttons.css`,
    `forms.css`, `alerts.css`, `tables.css`, `plots.css`, `modals.css`, `periodic-table.css`,
    `docs.css`).
  - Deduplicated element-symbol parsing (`parseElementSymbols` in `nistFilter.ts`, shared by
    `SettingsPage`, `NistSetupModal`, and `StudyPage`), tightened `core/__init__.py` exports and
    top-level docstrings, cleaned stale Streamlit references, and added `libs_viewer.icpms` to the
    import-boundary check.
  - *Done when*: Module layout is cohesive, no circular/boundary-violating imports exist, and the
    full test suite + frontend build stay green.

- [x] **Chunk 5.2 — Rename decision, update checker, release audit & tag `v0.3.0`**
  - Renamed repo/package/CLI/app to **ElementBench** (`elementbench`) with backward-compatible
    `core/paths.py` NIST DB fallback, `CITATION.cff`, and updated ElementBench splash art.
  - Added non-blocking **in-app update checker** (`core/updates.py` + `GET /api/core/update-check`,
    UI-only / never MCP) with a dismissible top banner and Settings **Check for updates** button.
  - Updated `CHANGELOG.md`, bumped `__version__ = '0.3.0'` (`__init__.py` & `CITATION.cff`), and
    verified full Python + frontend suites & `ElementBench-0.3.0-Setup.exe`.
  - *Done when*: `v0.3.0` is live on GitHub with downloadable Windows installer and built-in update
    notifications for future versions.

- [ ] **Chunk 5.3 — Next-milestone check-in (Post-`v0.3.0`)**
  - Choose next branch from the independent follow-ons:
    1. **MCP Server** (`libs_viewer/mcp/`, Tiers 0–2 + chunked doc resources). Sanitize/relativize
       file paths in returned errors at the MCP boundary (against the configured data/output roots)
       so absolute host paths aren't leaked to LLMs while local UI errors stay detailed.
    2. **NIST ASD + Saha-LTE + Element Identification Scoring** (`nist_asd.sqlite` + SQLite `ATTACH`):
       - **Schema**: store observed *and* Ritz wavelengths ($\lambda_{\text{obs}}, \lambda_{\text{Ritz}}$),
         ionization stage (I, II, …), Einstein transition probability ($A_{ki}$ in $\text{s}^{-1}$),
         statistical weight ($g_k$), upper/lower energies ($E_k, E_i$), NIST accuracy grade (AA–E),
         partition-function energy levels, and a **`has_aki` boolean flag** so heavy elements
         ($Z = 29\text{--}99$) never silently drop strong observed lines that lack tabulated $A_{ki}$.
       - **Saha-LTE synthetic relative intensities**:
         $I_{ki} \propto \frac{A_{ki} g_k}{\lambda_{ki}} \exp(-E_k / k_B T_e)$ within each stage,
         scaled across neutral (I) / ionic (II) stages via the Saha equation with user-adjustable
         $T_e$ (default ~1.0 eV) and $n_e$ (default ~$10^{17}\text{ cm}^{-3}$) sliders to match
         different laser energies / gate delays.
       - **3-signal element confidence score**:
         (a) *Presence/absence penalty* (sharply penalize candidates whose predicted strong lines are
         missing in-window), (b) *Convolved template matching* (convolve Saha-LTE sticks with
         spectrometer Gaussian/Voigt FWHM and compute cosine similarity / normalized cross-correlation
         against the baseline-subtracted spectrum), and (c) *Self-absorption tolerance* (down-weight
         intensity mismatches on ground-state resonance lines $E_i = 0$).
       - Building `nist_asd.sqlite` stays Tier 3 via the existing `JobRunner`, `/api/nist/build`
         (`source=asd`), and `libs-viewer nist build` — never exposed to MCP.
    3. **Auto-peak finding & labeling / autorun study** (`scipy.signal.find_peaks` matched against
       local NIST Handbook / ASD lines with wavelength tolerance + expected intensity ranking to
       auto-identify unknown peaks and seed a Study).
    4. **Baseline Benchmark** (synthetic + real sweep; old README roadmap Phase 4)
    5. **ICP-MS (Agilent 7000)** (loader + analysis + UI tab; old README roadmap Phase 6)
    6. **Optional Performance Audit — Rust / C Hotspots (Next Release)**: review accumulated timings
       from `scripts/profile_pipeline.py` (and `py-spy` / `--cprofile` on real `.tdms` workloads:
       file parsing, baseline fits, peak-window integration, `thin_minmax`, binary API encoding,
       `run_study` scatter) to see whether any Python-side bottlenecks would genuinely benefit from
       a Rust (`PyO3`/`maturin`) or C extension vs. vectorization / existing NumPy & SciPy C loops,
       while weighing Windows `.exe` / wheel packaging complexity.

---

## `v0.5.0` — Connect an AI App (Easy MCP Setup)
*Starts after `v0.4.0` ships.*

**Goal**: a researcher who never opens a config file can connect ElementBench to their AI app.
The setup lives in ElementBench, not the installer, so they can change folders or add another app later.
The installer's last page already offers to open ElementBench.

- [ ] **Chunk 6.1 — Feasibility checks (no product code)**
  - Can a Claude Desktop `.mcpb` start the installed `elementbench-mcp.exe`? The MCPB docs only show
    programs packed inside the bundle. If it can, the file stays tiny and ElementBench updates cover
    the server. If not, pack the server inside and plan how the extension gets updated.
  - Does Claude Desktop warn about unsigned `.mcpb` files, and what happens if the older manual
    `elementbench` entry is still in its config?
  - Check the current setup method for Cursor, VS Code, Codex and Gemini CLI against their own docs.
  - *Done when*: the answers and links to the docs are recorded here.

- [ ] **Chunk 6.2 — "Connect an AI app" panel in Settings**
  - Pick the spectra and results folders with the existing `pickFolder()`; remember both choices.
  - Choose an app from a list, then show its exact settings with a Copy button and short steps. Include
    an "Other app" choice for any client that runs local (stdio) servers.
  - Fill in the path of the installed `elementbench-mcp.exe` automatically, including custom install folders.
  - **Test connection** button: start the server with those folders, list its tools, and report the NIST
    database status and whether the spectra folder contains any `.tdms` files.
  - Link to the panel from the end of the first-launch NIST setup.
  - UI-only, never exposed as an MCP tool: a model must not be able to widen its own folder access.
  - *Done when*: copied settings work in Claude Desktop and one other client, with tests for paths
    containing spaces and for each settings format.

- [ ] **Chunk 6.3 — One-click Claude Desktop setup**
  - `scripts/build_exe.py` builds the `.mcpb` (version from `__version__`, two required folder pickers),
    and the panel opens it. Ship it with the installer, and build it in `desktop-windows.yml`.
  - Don't edit Claude's config file directly: it also holds the user's other MCP servers.
  - *Done when*: on a PC without Python, someone goes from `Setup.exe` to detected peaks in Claude
    Desktop without typing a path or editing JSON.

- [ ] **Chunk 6.4 — One-click Cursor and VS Code setup** *(only if researchers use them)*
  - Use their install links if Chunk 6.1 confirms them; otherwise the Copy button is enough.

- [ ] **Chunk 6.5 — Researcher guide and tag `v0.5.0`**
  - Short bundled guide: connect, first questions to ask, and how to change folders.
  - Have someone who isn't technical follow it unaided, and fix whatever stops them before tagging.

**Out of scope**: browser-only chat apps that can't start a program on the PC. They would need a hosted
server, which conflicts with the local-only design.

---

## MCP Black-Box Audit & Backlog (2026-12-29 / 2026-12-30)
*Source: Black-box MCP tests by external AI end user (`elementbench 0.3.0`, `mcp 2.4.1`). Every bug below was verified against the source before recording.*

### P1: Wrong or Broken (Source-Confirmed)
- [x] **`libs_run_study` ignored `temperatures` with a manifest dataset** *(fixed 2026-12-30: `study_plan` raises when both are given, so library, CLI, API and MCP all reject it; previously the unused values were written to `settings.json`)*
- [x] **`libs_detect_peaks` reported an edge of a saturated flat top as the peak** *(fixed 2026-12-30: `detect_peaks(saturated=)` places the peak at the middle of its clipped run; `Ce1_300C.tdms` now gives `394.372` and `396.101`. Positions are approximate, and peaks sharing one clipped run keep their own apex)*
- [x] **NIST DB folder could differ between the desktop app and MCP server** *(fixed 2026-12-30)*
  - *Cause (reproduced)*: not the `libs_viewer` fallback itself. MCP clients built on the Python SDK start servers with a trimmed environment, so the `ELEMENTBENCH_DATA` saved by the installer never reached the server.
  - *Fix*: `core/paths.py` falls back to the saved value in `HKCU\Environment`; an existing `elementbench` DB now beats `LIBS_VIEWER_DATA`; `installer.iss` clears the saved value when the user returns to the default folder.
  - *Tests*: `tests/test_paths.py` covers the registry fallback, environment variable priority, and new-over-legacy folder order.
- [x] **Installed Windows build ships `elementbench-mcp.exe`** *(done 2026-12-30: `[mcp]` installed in CI, second `console=True` exe sharing `_internal/`, skills and docs bundled, added to `installer.iss`; installed exe verified over stdin/stdout and in Claude Desktop)*

### P2: Friction (Source-Confirmed)
- [x] **Tool inputs did not tell the model where values come from** *(fixed 2026-12-30: IDs name the tool that supplies them, `species` lists `'I'` / `'II'`, and `path` explains relative and absolute paths)*
- [x] **No tool annotations** *(fixed 2026-12-30: `mcp/server.py` derives `read_only_hint` from the tier, so only `libs_save_study` is not read-only)*
- [x] **Old-schema NIST DB fails on every lookup while `nist_status` looks healthy** *(fixed: `nist/query.py` `database_info()` validates required schema columns via `PRAGMA table_info` and surfaces a rebuild prompt; Settings UI displays "Needs rebuild")*.
- [x] **Error redaction mangles study patterns** *(fixed: `mcp/security.py` POSIX `/` regex excludes `/{sample}/` placeholders while keeping Windows/UNC/POSIX path redaction intact)*.
- [x] **`nist_lines_near` has no output cap** *(fixed: `nist/tools.py` bounds `tol <= 50.0` and caps returned matches at `limit` default 100 / max 500 with `n_matches_total` & `truncated`)*.
- [x] **`nist_strong_lines` returns `[]` for `"ce"` and `"Xx"`** *(fixed: `nist/tools.py` `_normalize_element` normalizes case and rejects unknown symbols in both `nist_strong_lines` and `nist_lines_near`)*.
- [x] **Bad IDs give bare `KeyError`** *(fixed: `libs/tools.py` `_get_libs_dataset`, `_get_libs_file`, `_get_libs_study` name what is missing and list valid IDs/keys)*.
- [x] **`"No .tdms files"` on a parent folder should suggest `recursive=true`** *(fixed: `libs/tools.py` `libs_load_dataset` detects `.tdms` files in subfolders and suggests `recursive=True`)*.
- [x] **`libs_save_study` overwrites an existing folder without warning** *(fixed: `SaveStudyIn.overwrite: bool = False` raises `FileExistsError` on non-empty folders unless `overwrite=True`)*.
- [x] **`settings.json` records the manifest as `"DataFrame"`, not the filename** *(fixed: `run_study(..., manifest_name=...)` wired from `libs/tools.py` and `api/routes/libs.py` using `data.manifest`)*.
- [x] **`libs_fill_draft_manifest` returns all-null labels for `Ce1400.tdms` with no warning** *(fixed: `FillDraftManifestOut.warnings` lists unmatched files and hints to pass `temperatures=[...]`)*.
- [x] **Study responses are ~18k characters** *(fixed: `libs_run_study` and `libs_get_study` return a compact `summary` + `r_rel` by default; pass `include_tables=True` for full secondary & candidate line tables)*.

### MCP Design Rules (for every new tool)
- Design around a user's task (e.g. `identify_elements`), not one tool per library function.
- Descriptions say what the tool does, when to use it, input units/format, and which tool supplies each ID.
- Return summaries and top-N results by default, never full spectra.
- Errors say what to do next, and are returned as tool errors (`is_error=True`).
- Already in place, keep it so: explicit `dataset_id` / `study_id` handles, folder limits enforced in our own code (`resolve_inside`), no reliance on MCP roots, stray prints sent to stderr.

### MCP Model Evaluation
- [ ] Write about 10 realistic requests (load a folder, identify peaks, run a study, recover from a bad path or ID), run them through a model, and read the transcripts for wrong tools or arguments. Run before and after the P2 fixes to see whether they helped.

### P3: Features
- [ ] `identify_elements`: peaks in → score, matched lines, and missing lines out
- [ ] Spectrum data around a peak (compact window), plots, figure export, and two-file overlay
- [ ] Check all lines of a chosen element, including weak ones (not just top-N strong lines)
- [ ] File listing tool and support for more than one data folder (`--data-dir` repeatable)
- [ ] Group and rank `nist_lines_near` matches per peak, with a per-peak limit
- [ ] Acquisition/data quality warnings: gas setpoint vs argon lines, repeat position, spot scatter
- [ ] Suggest unsaturated alternative lines when a strong line is clipped
- **"Connect an AI assistant" Settings panel**: moved to the `v0.5.0` plan (Chunks 6.1–6.5)
- [ ] Skill guidance (`SKILL.md`): explicitly reinforce that one matching line is not an identification

### Science Roadmap (Post-MCP Audit Additions)
- [ ] Build the NIST ASD database (`nist_asd.sqlite`) + per-record clickable citations/attribution in UI & API
- [ ] Saha-Boltzmann element scoring / probabilities *(design session with Dr. Andrews & Dr. Phongikaroon)*
- [ ] Account for self-absorption, spectrometer response, and LTE validity checks
- [ ] Check wavelength calibration (offsets from NIST up to ~0.1 nm observed in real data)
- [ ] Blind-test / validate on certified standards (e.g. certified aluminium standard) with neutral filenames

### Open Questions (For User — Do Not Assume Answers)
- Should `Ce II 413.38` be rejected for `Gd I` interference in Ce-only samples?
- `Ce 1 wt%` and `5 wt%` use different gate delays (`1.0` vs `3.5 us`). Intended?
