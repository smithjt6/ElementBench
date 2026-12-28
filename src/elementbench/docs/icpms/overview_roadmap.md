# ICP-MS overview and roadmap (Planned)

Planned architecture for Agilent 7000 ICP-MS data loading, isotope reference tables, internal-standard drift correction, and calibration workflows built on the shared `elementbench.core` foundation.

> **Status — Placeholder (Phase 6 Roadmap):** ICP-MS loading and analysis are not yet implemented. The `elementbench.icpms` package and `/api/icpms` API namespace are reserved so ICP-MS plugs cleanly into the same desktop workspace, session store, job runner, and MCP tool registry used by LIBS.

## Planned architecture

ICP-MS will mirror the exact layered structure proven in the LIBS module:

| Layer | Module / Route | Responsibility |
|---|---|---|
| Core (shared) | `elementbench.core` | `SessionStore`, `JobRunner`, `tools.py`, `tables.py`, `docs.py`, `paths.py` |
| Data loading | `elementbench.icpms.loading` | Read-only loader for Agilent 7000 `.xlsx` / `.csv` exports (strict layout validation, no silent guessing) |
| Reference data | Shared SQLite DB + Periodic Table | Isotope masses, natural abundances, and common polyatomic interferences alongside NIST atomic weights |
| Processing | `elementbench.icpms.processing` | Blank subtraction, internal standard (IS) normalization, and time-series drift correction |
| Calibration & metrics | `elementbench.icpms.analysis` | Weighted linear calibration curves, $R^2$, LOD / LOQ, recovery checks, and dilution factors |
| Study / provenance | `elementbench.icpms.study` | Typed `ICPMSRecipe` (Pydantic), reproducible `settings.json`, CSV/XLSX/zip exports |
| Local API | `/api/icpms/...` | Thin FastAPI routes mirroring `/api/libs/...` (`GET /api/icpms/status` is already reserved) |
| Desktop UI | Topbar `ICP-MS` instrument switcher | Dedicated ICP-MS pages and custom themeable CSS tokens |

## Key design principles carried over from LIBS

1. **Raw instrument exports are strictly read-only.** Nothing ever modifies raw `.xlsx` / `.csv` batch files.
2. **Explicit sample roles.** Blanks, calibration standards, QC check standards, internal standards, and unknowns are declared explicitly rather than guessed from messy sample IDs.
3. **One code path across UI, CLI, notebooks, and MCP.** All analysis functions live in `elementbench.icpms` with zero UI/FastAPI/MCP imports, and every result records full provenance.

## Planned math & calibration compendium

Once Agilent 7000 loading lands, an ICP-MS math compendium will live alongside this guide (mirroring [LIBS math compendium](../libs/math_compendium.md)) covering:

- Internal-standard response ratio and drift correction
- Weighted least-squares calibration ($1/c$ and $1/c^2$)
- Method detection limit (LOD) and limit of quantification (LOQ) from replicate blanks
- Polyatomic and isobaric interference corrections (He / $\text{H}_2$ collision/reaction cell modes)

> **Lab contributor note:** Add representative anonymized Agilent 7000 batch exports and desired QC/calibration equations here as the ICP-MS specification is finalized.
