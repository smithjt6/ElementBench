# LIBS math compendium

Reference equations and literature-review placeholders for the calculations behind ElementBench, from per-shot scaling and continuum estimation to line ratios, scatter, and upcoming Saha-LTE modeling.

> **Status — Lab Literature Review Stub:** Core definitions below match the current implementation in `elementbench.libs`. Sections marked **Literature review / TODO** are intentionally left as starting points for lab members to expand with full derivations, physical assumptions, and primary references.

## 1. Per-shot scaling

Every stored spectrum in an Applied Spectra `.tdms` file represents either a single laser shot ($N_j = 1$, `Accumulate = 0`) or the sum of $N_j$ accumulated shots at one grid location (`Accumulate = 1`). To compare files recorded differently on one intensity scale, `per_shot_spectrum()` computes the shot-weighted mean across all kept stored spectra $j = 1, \dots, M$:

$$
\bar{y}(\lambda) = \frac{\sum_{j=1}^{M} y_j(\lambda)}{\sum_{j=1}^{M} N_j}
$$

See [Spectra and saturation](spectra_and_saturation.md) for how `shots_summed`, `per_shot_columns()`, and `location_spectra()` handle mixed acquisitions.

> **Literature review / TODO:** Add notes on shot-to-shot plasma fluctuations, detector dark current vs. continuum offset, and when unweighted location means differ from shot-weighted means.

## 2. Continuum (baseline) estimation

LIBS spectra sit on a broad bremsstrahlung and recombination continuum $b(\lambda)$ that must be estimated before integrating total emission. The continuum-corrected spectrum is:

$$
y_{\text{corr}}(\lambda) = y(\lambda) - b(\lambda)
$$

ElementBench registers three methods in `BASELINES` (via `pybaselines`):

| Method | Key parameter(s) | Typical use |
|---|---|---|
| `snip` | `max_half_window` (pixels) | Iterative peak clipping in log-log-sqrt space; fast default for sharp peaks on broad continua |
| `airpls` | `lam` (smoothness penalty) | Adaptive iteratively reweighted penalized least squares |
| `asls` | `lam`, `p` (asymmetry) | Asymmetric least squares baseline estimator |

> **Literature review / TODO:** Fill in the objective functions and primary citations for SNIP (Ryan et al., 1988), AsLS (Eilers & Boelens, 2005), and airPLS (Zhang et al., 2010), plus notes on choosing `max_half_window` / `lam` for lanthanide-rich molten-salt spectra.

## 3. Peak windows and local-baseline line area

Total spectrum area integrates the continuum-corrected spectrum across non-excluded pixels using the trapezoidal rule (`total_area()`):

$$
A_{\text{total}} = \int_{\lambda \notin \mathcal{E}} y_{\text{corr}}(\lambda)\,d\lambda \approx \sum_{i} \frac{y_{\text{corr}}(\lambda_i) + y_{\text{corr}}(\lambda_{i+1})}{2}\,(\lambda_{i+1} - \lambda_i)
$$

Individual emission lines use a **local straight baseline** across the valley-to-valley window $[\lambda_L, \lambda_R]$ found on the reference-temperature spectrum and reused at every temperature (`integrate_local_peak()`). The two endpoint levels $b_L, b_R$ are averaged over a small edge margin (default 2 pixels each side), defining $b_{\text{loc}}(\lambda)$ linearly between them:

$$
A_{\text{line}} = \int_{\lambda_L}^{\lambda_R} \left[ y(\lambda) - b_{\text{loc}}(\lambda) \right] d\lambda
$$

See [Baselines and metrics](baselines_and_metrics.md) for saturation exclusion and window selection details.

> **Literature review / TODO:** Compare local linear-baseline integration against Voigt / Lorentzian profile fitting (Stark broadening, unresolved doublets, and self-absorbed line wings).

## 4. Intensity ratios ($R_{\text{direct}}$ and $R_{\text{rel}}$)

Relative to a reference condition $T_{\text{ref}}$ (default $300\,^\circ\text{C}$), `ratio_tables()` reports two complementary ratios:

$$
R_{\text{direct}}(T) = \frac{A(T)}{A(T_{\text{ref}})}
$$

$$
R_{\text{rel}}(T) = \frac{A_{\text{line}}(T) / A_{\text{total}}(T)}{A_{\text{line}}(T_{\text{ref}}) / A_{\text{total}}(T_{\text{ref}})} = \frac{R_{\text{direct,line}}(T)}{R_{\text{total}}(T)}
$$

Here $A_{\text{total}}$ defaults to `Total (excl. sat.)` so clipped pixels do not bias $R_{\text{total}}$ toward 1.

> **Literature review / TODO:** Document physical interpretation of $R_{\text{rel}}$ vs. internal-standard normalization (e.g. normalizing against a matrix/salt line vs. whole-spectrum continuum-subtracted emission).

## 5. Measurement scatter (CV %)

For multi-location or single-shot acquisitions, `StudyResult.scatter` reports the percentage coefficient of variation across locations or individual shots:

$$
\text{CV} = 100 \times \frac{s}{\bar{A}}
$$

where $s$ is the sample standard deviation and $\bar{A}$ is the mean area over the compared spectra.

> **Literature review / TODO:** Add guidance on minimum shot/location counts for confidence intervals, outlier rejection (laser misfires), and uncertainty propagation into $R_{\text{rel}}$.

## 6. Plasma physics and Saha-LTE scoring (planned v2 — NIST ASD)

Once the full NIST Atomic Spectra Database (`nist_asd.sqlite`) is added alongside the Handbook database, expected relative emission intensity for a transition $k \to i$ inside an optically thin plasma in Local Thermodynamic Equilibrium (LTE) scales as:

$$
I_{ki} \propto \frac{A_{ki}\, g_k}{\lambda_{ki}} \exp\!\left(-\frac{E_k}{k_B T_e}\right)
$$

where $A_{ki}$ is the Einstein transition probability ($\text{s}^{-1}$), $g_k$ is the upper-level statistical weight, $E_k$ is the upper energy level, and $T_e$ is the plasma electron temperature. Neutral (I) and singly ionized (II) stages combine via the Saha ionization equation using electron density $n_e$ and ionization energies.

See [NIST Handbook and ASD](nist_handbook_and_asd.md) for the database schema plan (including `has_aki` handling for heavy elements $Z = 29\text{--}99$ and 3-signal identification scoring).

> **Literature review / TODO:** Add the full Saha equation, Boltzmann plot temperature estimation ($\ln(I_{ki}\lambda_{ki} / A_{ki} g_k)$ vs. $E_k$), McWhirter criterion for LTE validity, and self-absorption diagnostics for resonance transitions ($E_i = 0$).

## Code examples

Runnable Python notebooks mirroring these equations live in the repository's `examples/` folder (`loading_data.ipynb`, `quick_study.ipynb`, and `end_to_end_temp_study.ipynb`). Quick snippet for computing areas and ratios directly from Python:

```python
import elementbench.libs as LV

# Build a typed recipe and inspect registered baselines
recipe = LV.LIBSRecipe(baseline='snip', baseline_params={'max_half_window': 40}, ref=300)
methods = [m['name'] for m in LV.baseline_methods_info()]
```
