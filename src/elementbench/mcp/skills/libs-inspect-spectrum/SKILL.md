---
name: libs-inspect-spectrum
description: Standard workflow for loading Applied Spectra LIBS .tdms files, checking acquisition settings and saturation, detecting emission peaks, and matching candidate NIST lines.
---

# Inspecting LIBS Spectra with ElementBench

Follow this sequence whenever asked to inspect a `.tdms` file or folder of LIBS spectra:

1. **Load without modifying raw data**
   - Call `libs_load_dataset` with the `.tdms` file, folder, or manifest path.
   - Note the returned `dataset_id`, `files`, and any `warnings` (such as mixed gate delays, varying laser energies, or dropped spectra).
   - Never assume raw `.tdms` files can be edited — ElementBench treats all raw measurements as strictly read-only.

2. **Check acquisition settings & saturation first**
   - Call `libs_file_summary(dataset_id, file_key)` for the target file(s).
   - Inspect `storage` (single-shot vs averaged), `n_locations`, `shots_per_location`, `varying_params`, and `saturated_ranges_nm`.
   - Flag any saturated wavelength regions before interpreting peak heights or ratios — saturated peaks clip intensity and invalidate quantitative areas.

3. **Detect peaks on baseline-subtracted spectra**
   - Call `libs_list_baselines` if you need available continuum methods (`snip` default, `airpls`, `asls`) and parameter names.
   - Call `libs_detect_peaks(dataset_id, file_key, baseline='snip', ...)` to get compact peak wavelengths and prominences.

4. **Identify candidate NIST emission lines**
   - First check `nist_status` to confirm the local NIST Handbook database exists.
   - If the database is missing, **stop and ask the user** to build it locally (`elementbench nist build` or Settings in the desktop app) — database builds are Tier 3 (user-only).
   - Call `nist_lines_near(wavelengths=[...], tol=0.1, elements=...)` using air wavelengths in nm.
   - Be cautious in dense transition-metal or lanthanide spectra: a single wavelength coincidence is weak evidence on its own; verify whether companion strong lines for that element also appear.

5. **Clean up memory when finished**
   - Call `libs_unload_dataset(dataset_id)` once done with large datasets so the session store stays within its memory budget.
