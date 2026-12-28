# Baselines, areas and ratios

How the plasma continuum is removed, how line and total areas are measured, and what the
`R_direct` and `R_rel` ratios mean.

## The baseline

A LIBS spectrum is narrow emission lines on top of a broad background, the plasma continuum. The
baseline is an estimate of that background. Subtracting it leaves the lines.

| Method | How it works | Settings (default) |
|---|---|---|
| `snip` (default) | Repeatedly clips peaks narrower than a window | `max_half_window` (40 pixels) |
| `airpls` | Fits a smooth curve pushed down wherever peaks rise above it | `lam` (1e6) |
| `asls` | Fits a smooth curve that favours the lowest points | `lam` (1e6), `p` (0.01) |

- `max_half_window`: 40 pixels is about 2.8 nm at roughly 0.07 nm per pixel. Too small, and the
  baseline climbs into the bases of broad lines. Too large, and it misses real bends in the
  background.
- `lam`: smoothness. Larger is stiffer. For `airpls`, 1e5 to 1e7 is typical.
- `p`: how closely `asls` follows the bottom of the spectrum. Smaller stays lower.

### Checking a baseline

On **Inspect**, tick **Show baseline** and zoom in. A good baseline passes under the lines, meets
the spectrum between them, and does not rise into the peaks. Check a crowded region as well as a
quiet one, and check the lowest and highest temperatures.

The method and settings you choose there are the ones the Study page uses. Use the same baseline
for everything you intend to compare.

## Line area

The area of one line is measured in three steps:

1. **Window.** From the top of the peak, walk down each side until the signal starts to rise
   again, up to 0.35 nm.
2. **Local baseline.** Draw a straight line across the bottom of the window, using the average of
   2 pixels at each end.
3. **Area.** Add up everything above that line, in counts·nm per shot.

The window is found once, at the reference temperature, and the same pixels are used at every
other temperature. A change in area then comes from the light and not from a moving window.

Line areas use this straight local baseline, not `snip`, `airpls` or `asls`. Changing the baseline
method therefore changes the **totals** and `R_rel`, but not the line areas or their `R_direct`.

## Total area

The total is the area of the whole spectrum after the baseline is removed. There are two:

- `Total (excl. sat.)` leaves saturated pixels out. This is the default for `R_rel`.
- `Total` includes them. It is kept for reference only.

## The two ratios

Both compare a temperature T with the reference temperature, 300 °C by default. Both equal 1 at
the reference.

```text
R_direct = area(T) / area(ref)

R_rel    = [line(T) / total(T)] / [line(ref) / total(ref)]
```

- **`R_direct`** asks: did this line get brighter?
- **`R_rel`** asks: did this line change *more than the spectrum as a whole*?

For example, a line's area rises from 100 to 150 while the total rises from 1000 to 1250:

- `R_direct` = 150 / 100 = 1.50. The line is 50% brighter.
- `R_rel` = (150 / 1250) / (100 / 1000) = 1.20. Its share of the light grew by 20%.

Anything that scales the whole spectrum equally, such as more ablated material or better light
collection, changes `R_direct` and largely cancels in `R_rel`.

Neither ratio is a concentration. Plasma temperature, electron density and self-absorption also
change line intensities.

## Scatter: is a change real?

The Scatter table gives the coefficient of variation (standard deviation divided by mean, in %):

- **Location CV**: spread between locations. Needs at least 2 locations.
- **Shot CV**: spread between single shots at one location. Needs at least 2 stored single shots.

Compare a ratio's distance from 1 with this spread before drawing a conclusion. If the location CV
is 15%, a ratio of 1.05 is not evidence of a change.

Next: [NIST line data](nist_handbook_and_asd.md)
