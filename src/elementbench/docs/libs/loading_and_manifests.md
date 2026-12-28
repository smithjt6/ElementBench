# Loading data and manifests

How to open Applied Spectra `.tdms` files, and how to tell ElementBench which file belongs to
which element, sample and temperature.

Raw files are only ever read. ElementBench never writes to, moves or deletes a `.tdms` file.

## Three ways to load

| You have | On the Load page | In Python |
|---|---|---|
| One file | Enter or browse to the `.tdms` file | `LoadLIBSData("run1.tdms")` |
| A folder | Enter the folder; tick **Include subfolders** if files are nested | `LoadLIBSData("data/Ce", recursive=True)` |
| A manifest | Enter the `.csv` or `.xlsx` file | `LoadLIBSData(manifest="data/Ce/manifest.csv")` |

Loading a folder skips a file it cannot read and warns you. Loading a manifest does not skip:
you listed those files on purpose, so a missing or unreadable one is an error.

## What a study needs

Looking at spectra needs no labels. Running a study needs three for every file:

- **element**: the chemical symbol, such as `Ce`
- **sample**: any name; files with the same name are compared with each other
- **temperature**: in °C

ElementBench does not guess these. You supply them with a manifest, by filling in the label editor,
or with a file-name pattern.

## Option 1: a manifest

A manifest is a table with one row per file:

```csv
file,element,sample,temperature,use_columns
Ce/Ce_1/Ce_Sample1_300C.tdms,Ce,Ce 1 wt%,300,
Ce/Ce_1/Ce_Sample1_350C.tdms,Ce,Ce 1 wt%,350,
Ce/Ce_1/Ce_Sample1_400C.tdms,Ce,Ce 1 wt%,400,Grid Location # 1-1;Grid Location # 2-1
```

- `file` is relative to the manifest's own folder. To keep the manifest somewhere else, set
  **Data folder** on the Load page (`path=` in Python).
- `use_columns` is optional. It limits a file to certain stored spectra, separated by `;`. Leave
  it empty to let the study choose.
- Any other columns, such as operator or notes, are kept as labels when loading and ignored by
  the study.
- Capital letters and spaces around the column names above do not matter.

For an Excel file, only the first sheet is read.

## Option 2: the label editor

If you loaded a file or folder without a manifest, open **Inspect** and find **Label files for
Study** below the plot. Type the labels, or enter a pattern and press **Fill** to take them from
the file names, then check the result. Rows left completely blank are left out of the study.

**Download manifest.csv** saves your labels. Put that file in the data folder and load it next
time instead of labelling again.

## Option 3: a file-name pattern

A pattern describes how your files are named. For `Ce/1_wt%/Ce1_300C.tdms`:

```text
{element}/{sample}/*{temperature}*
```

| Part | Matches |
|---|---|
| `{element}` | A chemical symbol. Required. |
| `{temperature}` | A stand-alone 3-digit number, or one of the temperatures you list. Required. |
| `{sample}` | Any text within one folder or file name. Optional. |
| `*` | Any text within one folder or file name |

List the temperatures (`300, 350, 400`) when one is joined to other digits, as in
`Ce1400.tdms`. Listing them tells ElementBench to read that as 400.

When a study runs directly from a pattern, **every** `.tdms` file under the folder must match.
The **Fill** button is more forgiving and leaves files that do not match blank.

## Common errors

| Message | What to do |
|---|---|
| `file(s) do not match the pattern` | Fix the pattern, list the temperatures, or use a manifest |
| `more than one temperature in ...` | The name contains two possible temperatures; use a manifest |
| `more than one file for the same sample and temperature` | Give repeats different sample names, or leave one out |
| `sample(s) with more than one element` | A sample can have only one element; use separate sample names |
| `sample(s) without a file at the reference temperature` | Add that file, or change the reference temperature |
| `manifest file(s) not found` | Check the paths and the **Data folder** they are relative to |

Next: [Spectra, shots and saturation](spectra_and_saturation.md)
