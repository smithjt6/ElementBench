# NIST line data

Where the emission-line wavelengths come from, how to build the local database, and how a study
decides which lines to measure.

## The NIST Handbook database

ElementBench uses the
[NIST Handbook of Basic Atomic Spectroscopic Data](https://physics.nist.gov/PhysRefData/Handbook/),
which covers elements 1 to 99. It is downloaded once and stored on your computer, so lookups work
offline.

A study cannot run without it. Loading files and viewing spectra can.

### Building it

- **In the app:** open **Settings** and press **Build / refresh Handbook DB**. Leave the element
  box blank to get all 99.
- **On the command line:**

```powershell
elementbench nist build      # download and build
elementbench nist status     # check that it is there
```

The first build needs internet access. The downloaded pages are kept, so a later rebuild can work
offline. Only you can start a build; it will never be available to an AI assistant.

## Reading the line tables

Open **NIST Tables** and click an element to browse its lines.

- **Species.** `Ce I` is the neutral atom and `Ce II` is the singly charged ion.
- **Wavelength.** Shown in nm, in air, because that is what the spectrometer measures. NIST
  publishes vacuum wavelengths below 200 nm; these are converted for you.
- **Intensity.** A relative number that shows which lines of one element tend to be strong. Do
  not use it to compare different elements, or expect your spectrum to match it: your plasma is
  not NIST's light source.

## Marking lines on Inspect

Under **NIST overlays**, add an element to mark its strongest lines on the spectrum. A mark
shows where a line *should* be, not that the element is present. Before you trust an
identification, check that:

1. several strong lines of the element appear, not just one
2. each peak is close to its mark, within about 0.1 nm
3. no other element in the sample explains the peak equally well

## How a study chooses lines

For each element, the study takes the 40 strongest Handbook lines in the measured range and
checks each one at the reference temperature. The first check a line fails is shown as its
status in the **Line selection** tab.

| Status | Meaning |
|---|---|
| `picked` | Measured in the study |
| `near saturated region` | Within 0.5 nm of a saturated pixel |
| `interference: ...` | Within 0.15 nm of a line of another study element or extra interferent |
| `no peak in spectrum` | No clear peak within 0.1 nm |
| `blended (neighbour line too close)` | A neighbouring line overlaps it |
| `too close to a picked line` | Within 1 nm of a line already picked |
| `not needed` | Usable, but enough lines were already picked |

Lines that pass are ranked by how many samples show them, then by NIST intensity.

If too few lines are picked, lower **Min prominence** to accept weaker peaks. If your samples
contain other elements, such as iron from a steel holder, list them under **Extra interferents**.
The study only knows about the elements you tell it.

### Choosing the lines yourself

Lines marked on Inspect can be used in place of the automatic choice: tick **Use lines marked on
Inspect** on the Study page. They skip the checks above, so look for interference and saturation
yourself. A marked line with no clear peak at the reference temperature is left out, with a note.

## NIST ASD (planned)

The Handbook lists the main lines of each element. The larger NIST Atomic Spectra Database (ASD)
has more lines, along with transition probabilities. Support for it is planned but **not available
yet**, and the entry on the Settings page is a placeholder.

## In Python

```python
from elementbench.nist.query import lines_near, strong_lines

print(strong_lines("Ce", wl_range=(380, 450)).head(10))      # strongest first
print(lines_near(418.66, tol=0.1, elements=["Ce", "Gd"]))    # what could this peak be?
```

Next: [Running and saving a study](study_recipes_and_provenance.md)
