# Running and saving a study

How to run a temperature study, what the recipe settings do, what is saved, and how to repeat a
study later.

## Before you start

You need the [NIST database](nist_handbook_and_asd.md), an
[element, sample and temperature](loading_and_manifests.md) for every file, and a file at the
reference temperature for every sample.

## Running it

1. **Load** the folder or manifest.
2. On **Inspect**, choose a [baseline](baselines_and_metrics.md) and check it on a few files. Label
   the files if you did not load a manifest.
3. On **Study**, check the settings and press **Run study**.
4. Read the **notes** first, then the ratios.

The notes list every decision made for you: spectra that were dropped, lines that were skipped,
and results that may mislead.

## The recipe

The recipe is the set of choices that define the analysis.

| On the Study page | Recipe field | Default | Meaning |
|---|---|---|---|
| Baseline (set on Inspect) | `baseline`, `baseline_params` | `snip`, 40 pixels | How the continuum is removed for the totals |
| Ref temp (°C) | `ref` | 300 | The temperature everything is divided by |
| Lines / element | `n_lines` | 4 | How many lines to pick |
| Min prominence | `min_prominence` | 0.25 | How far a peak must stand out, as a multiple of the spectrum's median |
| Extra interferents | `interferents` | none | Other elements whose lines to avoid |
| Use lines marked on Inspect | `lines` | automatic | Measure your lines, not the automatic choice |
| Compute location / shot scatter | `scatter` | on | Turn off for a faster run |
| (Python only) | `total_row` | `Total (excl. sat.)` | The total used in `R_rel` |

## Saving the results

**Download results (.zip)** on the Study page, `result.save(folder)` in Python and `--out` on the
command line all write the same files:

| File | Contents |
|---|---|
| `summary.txt` | Readable overview: lines, `R_rel` and notes |
| `R_rel.csv`, `R_direct.csv` | The [ratios](baselines_and_metrics.md) |
| `areas.csv` | Line and total areas, in counts·nm per shot |
| `scatter.csv` | Location and shot scatter |
| `lines_Ce.csv`, ... | Every line considered for each element, and why it was picked or not |
| `plan.csv` | Which file was which, and the spectra used |
| `overview.csv` | How each file was acquired |
| `settings.json` | The recipe, data folder, software version, date, lines measured and notes |

Results held only in the app are lost when it closes, so download the ones you want to keep.
ElementBench refuses to save results inside the raw data folder.

## Repeating a study

Keep the whole results folder with any figure or number you report. Two of its files are enough
to repeat the work on the same raw data:

- `plan.csv` is a valid manifest. Copy it into the data folder and load it, and the files are
  labelled as before.
- `settings.json` holds the recipe.

```python
import json
from pathlib import Path
from elementbench.libs import LIBSRecipe, run_study

old = Path("output/run1")
settings = json.loads((old / "settings.json").read_text(encoding="utf-8"))

result = run_study("data/end_to_end", manifest=old / "plan.csv",
                   recipe=LIBSRecipe.from_settings(settings))
result.save("output/run1_repeat")
```

The numbers should match. If they do not, compare `elementbench` (the software version) in the two
`settings.json` files, and check that the raw files and the NIST database are the same.

## In Python and on the command line

```python
from elementbench.libs import LIBSRecipe, run_study

recipe = LIBSRecipe(baseline="airpls", baseline_params={"lam": 1e6}, n_lines=3)
result = run_study("data/end_to_end", recipe=recipe,
                   pattern="{element}/{sample}/*{temperature}*",
                   temperatures=[300, 350, 400])
print(result.summary())
result.save("output/run1")
```

```powershell
elementbench analyze data/end_to_end --pattern "{element}/{sample}/*{temperature}*" `
    --temperatures 300 350 400 --baseline airpls --baseline-param lam=1e6 --lines 3 `
    --out output/run1
```
