# PS25 with the new kp10 z=0 phase pair (2026-10-26)

Measurement: phase_supplement_kp10_0056_job2288271 (Slurm 2288271), native 1024^3 NGP,
one V/N shot subtraction, no window deconvolution, exact-epoch arithmetic phase mean.
Snapshots: kp_10_ms_1.5_25_1024_0056.hdf5 vs kp10_inv_lowz_0001.hdf5 (a=1.0, z=0).

Plot: ps25_paper_format_job2289693 (Slurm 2289693), five phase supplements
(kp1_0040, kp10_0048, pl_0048, kp1_0056, kp10_0056), compact + original layout.

Files: figure, spectra.csv, ratios.csv, plot summary, measurement phase_pair.npz and summary.
No simulation snapshots are included.

## BT/PL variant (no HMcode, no Sim/HM row)

power-spectrum-25-btpl_20261026.png is drawn by plot_ps25_btpl.py: same colours/markers as the original
style module, BT/PL ratio row kept on the right-hand axis of each panel, HMcode curves and the
Sim/HM residual row removed. Text-overlap check reports 0 overlapping labels.

## Current manuscript figure (updated 2026-12-02)

All 24 phase-pair `1024^3` SWIFT snapshots (`z = 0, 1.07, 3.44, 8.52`, original + phase-inverted pairs across PL, `BT_kp1`, `BT_kp10`) were re-measured on CHPC (Job `2423030`, `run_ps25_pcs_phasepair.py` + `ps_deposit_omp.c`) using fourth-order piecewise cubic spline (PCS) mass assignment on a `1024^3` grid with two-grid Fourier interlacing, exact per-axis `sinc^-4` window deconvolution, exact R2C Hermitian multiplicity weights, and equal-mass Poisson shot-noise subtraction `V/N`. Direct-DFT checks match this estimator to `<= 0.05%` up to `0.90 k_Ny`, eliminating the un-deconvolved NGP window suppression (`~2%` at `k=20`, `~5%` at `k=32 h/Mpc`) and extending the displayed wavenumber interval to `10 k_f <= k <= 0.50 k_Ny` (`2.51 <= k <= 64.3 h/Mpc`, 246 shells per curve; `P_shot / P_PL < 3%` even at `z = 8.52`). Parity with single-phase Job `2422613` (`issue01_ps_audit_20261202`) holds to `< 6.5e-15`. Full provenance and headline metrics are recorded in `summary_ps25_pcs_phasepair.json`.

The manuscript uses `power-spectrum-btpl.png` at the repository root. Regenerate it from the released tables with:

```bash
python public_data/ps25-kp10-z0-20261026/plot_ps25_btpl.py
```

Use `--output PATH` for another destination. The default `--ratio-scale symlog-difference` reproduces the adopted B version; `--ratio-scale linear` and `--ratio-scale log` retain the alternative BT/PL displays. The layout uses a compact 2-by-2 arrangement (`10 k_f <= k <= 0.50 k_Ny`), connecting lines with log-spaced open markers, the original black/blue/teal model colours (PL #000000, BT kp=1 #0072B2, BT kp=10 #009E73), and separate lower-panel ranges for each redshift. The symlog lower panels show `100*(BT/PL - 1)` as a percentage on symmetric logarithmic axes, with a linear interval from -1% to +1% and a dotted zero line, plus 12% headroom in the transformed axis range. Every displayed CSV sample is retained in the lines; no smoothing is applied.

The figure imports `JOURNAL_COLORS`, `apply_journal_style`, `format_axes`, and the panel/redshift-label helpers from `../scripts/cosmology_plot_style.py`. Font sizes and weights, line and marker defaults, frame and tick widths, and 600-dpi export follow the shared journal style. The selected panel arrangement and numerical axis ranges are retained.
