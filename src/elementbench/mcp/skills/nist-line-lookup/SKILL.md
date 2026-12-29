---
name: nist-line-lookup
description: Guidance for querying the local NIST Handbook SQLite database for strong atomic emission lines and peak candidates without triggering network downloads.
---

# Querying Local NIST Atomic Spectroscopy Tables

Follow these rules when looking up atomic emission lines in ElementBench:

1. **Verify the local database first**
   - Call `nist_status` to check whether the local NIST Handbook (and, when available, ASD) SQLite database exists and how many elements are populated.
   - **Never attempt to build or download NIST tables from MCP** — `nist.build` is Tier 3 (user-only). If an element or database is missing, instruct the user to run `elementbench nist build` or use the Settings page in the ElementBench desktop app.

2. **Air wavelengths in nanometers**
   - All `nist_strong_lines` and `nist_lines_near` results are returned as **standard air wavelengths in nm** (converted from published vacuum wavelengths below 200 nm via Morton 2000), matching air-path LIBS spectrometers.

3. **Check ion stages and interference context**
   - LIBS plasmas typically produce both neutral (`I`) and singly ionized (`II`) emission lines; query `species=['I', 'II']` by default unless the user specifically restricts to one stage.
   - When explaining candidate matches from `nist_lines_near`, report `species`, `wavelength_nm`, `delta_nm`, and relative `intensity`, and note if multiple elements fall within the spectrometer's resolution window.
