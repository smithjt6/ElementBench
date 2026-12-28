# Spectra, shots and saturation

What one stored spectrum contains, how spectra are put on the same scale, and how to recognise
and handle a saturated detector.

## Location, shot, spectrum

- A **shot** is one laser pulse.
- A **location** is one spot on the sample.
- A **spectrum** is one stored column of the file. It holds one shot or several.

Spectra are named `Grid Location # L-S`: location L, shot S. So `Grid Location # 2-7` is shot 7
at location 2.

The instrument's **Accumulate** setting decides what is stored:

| Accumulate | Stored at each location | Shown as |
|---|---|---|
| 1 | One spectrum, the sum of all its shots | `accumulated` |
| 0 | One spectrum for every shot | `single shots` |

A file can contain both, and is then shown as `mixed`.

## Counts per shot

A sum of 10 shots has about 10 times the counts of a single shot. To make them comparable, each
spectrum is divided by the number of shots it holds. Intensities in ElementBench are therefore
in **counts per shot**, whichever way the file was stored.

A file's mean spectrum is all counts divided by all shots, so every shot has equal weight.

## The three views on Inspect

| View | Shows | Use it to |
|---|---|---|
| **Mean** | One average spectrum for the file | See the overall result |
| **Locations** | One average per location | Check whether the sample is uniform |
| **Single shot** | Each stored spectrum | Find an unusual or saturated shot |

In an accumulated file the individual shots were never stored, so **Single shot** shows the
stored sums, scaled to counts per shot.

## Saturation

The detector has a maximum reading of about 65,000 counts per shot. A line that reaches it is
cut off: its true height is unknown, and it cannot appear to get brighter. An area or ratio
measured on it is not reliable.

A pixel is flagged as saturated when it reaches:

| Spectrum | Limit (counts per shot) |
|---|---|
| Single shot | 64,900 |
| Accumulated | 52,000 on average |

The accumulated limit is lower because an average hides individual shots. Shots vary a lot in
LIBS, so a pixel averaging 80% of full scale was probably cut off in some of them.

To check a file, press **File parameters** on Inspect and read the **Saturation** entry.

A study handles saturation for you:

- A pixel saturated at any temperature is excluded at every temperature of that sample, with
  2 extra pixels on each side.
- Automatic line selection avoids lines within 0.5 nm of an excluded pixel.
- The default total, `Total (excl. sat.)`, leaves the excluded pixels out.

Lines you mark yourself are still measured if they are saturated, but a warning is added to the
study's notes. The real fix is at the instrument: use less laser energy, a longer gate delay or a
lower detector gain.

## Warnings about a file

- **Settings differ between stored spectra.** Something such as laser energy changed partway
  through the file. These spectra should usually not be averaged together. A study keeps the
  spectra whose gate delay and energy match the rest of the sample, and lists the ones it dropped.
- **Spectra of one location were taken at different stage positions.** The names and the stage
  disagree, so locations are numbered by stage position instead.
- **Locations are at the same stage position.** The spread between them is not a real
  location-to-location spread.
- **A location holds several accumulated spectra.** They are treated as repeat measurements of
  one spot.

## In Python

```python
from elementbench.libs import LoadLIBSData, per_shot_spectrum, saturation_summary

data = LoadLIBSData("data/end_to_end", recursive=True)
print(data.overview())             # one row per file

f = data[0]                        # the first file
print(f.describe())                # number of locations and shots, and how they are stored
print(f.acquisitions)              # one row per stored spectrum, with every setting
mean = per_shot_spectrum(f)        # counts per shot, aligned with f.wavelengths
print(saturation_summary(f))       # peak height and saturated pixels per spectrum

part = f.subset(locations=[1])     # keep only location 1
```

Next: [Baselines, areas and ratios](baselines_and_metrics.md)
