---
name: libs-run-study
description: Standard workflow for running a reproducible LIBS temperature study via an explicit manifest or pattern, checking line selection notes and scatter, and saving provenance-tracked outputs.
---

# Running a Reproducible LIBS Temperature Study

Follow this procedure when running a multi-temperature LIBS study:

1. **Read the recipe & manifest rules if unsure**
   - Read `elementbench://docs/libs/study_recipes_and_provenance` (or call `core_get_guide(topic='libs/study_recipes_and_provenance')`).

2. **Load and verify labels explicitly (no silent guessing)**
   - Call `libs_load_dataset` on the study folder or `.csv`/`.xlsx` manifest.
   - If the folder does not yet have a manifest, use `libs_fill_draft_manifest` with an explicit pattern (for example `"{element}/{sample}/*{temperature}*"`) and review any unlabelled rows with the user before running.

3. **Run the study with an explicit recipe**
   - Call `libs_run_study` with the dataset/folder, `elements`, `baseline` (default `'snip'`), `ref` temperature, `n_lines`, `min_prominence`, and any known `interferents`.
   - Always inspect the returned `study_id`, `notes`, `skipped_lines`, `r_rel`, `r_direct`, `scatter`, and `lines_used`.

4. **Report quality flags alongside numbers**
   - Surface any `notes` (dropped spectra with mismatched gate delay/energy, saturated lines, skipped lines) and location-to-location / shot-to-shot CV from `scatter` so conclusions account for experimental variance.

5. **Save reports only to an output folder**
   - Call `libs_save_study(study_id, out_dir)` only when the user asks to write CSV tables, `settings.json`, and `summary.txt`.
   - Never write output inside the raw data folder (`libs_save_study` enforces this boundary).
   - Call `libs_unload_study(study_id)` when finished.
