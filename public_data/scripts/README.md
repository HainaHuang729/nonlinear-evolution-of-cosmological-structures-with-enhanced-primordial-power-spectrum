# Article Script Guide

This directory contains 35 scripts retained with the article (plus
`../ps25-kp10-z0-20261026/plot_ps25_btpl.py`, 36 scripts total). It stays flat
because several scripts import the shared plotting module or call neighboring
scripts by filename. Classification is recorded here and in
`SCRIPT_MANIFEST.csv` without changing those stable paths.

## Reproduce the manuscript figures

From the root of the release, run:

```bash
python public_data/scripts/reproduce_all_figures.py
```

This command uses the released reduced data and regenerates all 13 active
manuscript figures (12 PNGs + 1 PDF). It does not read the full SWIFT snapshots
or complete halo catalogs.

## Current portable figure scripts

- `reproduce_all_figures.py`: runs and validates the complete 13-figure set.
- `plot_input_power_spectrum.py`: input linear matter spectra.
- `plot_projection_public.py`: projected-density mosaic labels and `5 h^-1 Mpc` scale bar.
- `plot_hmf_public_ratio.py`: FOF halo mass function.
- `plot_bocquet16_m200c_hmf.py`: M200c halo mass function.
- `plot_halo_bias.py`: distinct-SO M200m halo--matter bias figure (`halo-bias-soap-tinker10.pdf`).
- `plot_same_trackid_no_envelope_allmodels.py`: half-mass redshift.
- `plot_mass_assembly_history_correa.py`: median mass-assembly histories with Planck 2018 Neistein--Dekel EPS ODE comparison (`q=3.0`).
- `bt_plot_halo_density_radial_trial_png.py`: direct particle radial density profiles (`halo-density-radial-mb-corrected.png`).
- `plot_concentration_relaxation.py`: three relaxation-split and full-sample concentration figures (`concentration-qc-{d19,i21-relaxed-fit,l16}-relaxation.png`).
- `../ps25-kp10-z0-20261026/plot_ps25_btpl.py`: current interlaced PCS phase-pair nonlinear matter power spectrum and BT/PL ratios. The older `plot_power_spectrum_public_ratio.py` and `concentration_qc_kp10.py` are retained for provenance.
- `plot_fof_hmf_resolution.py`: FOF resolution and volume appendix.

## Upstream cluster reductions

These scripts require project simulation products or complete catalogs. Run
them through Slurm in the project workspace; they are not part of the portable
one-command path.

- `halomass_fof_reed07.py`: derives FOF mass-function measurements.
- `measure_bias_paired_jackknife.py`: cluster-ready distinct-SO halo-bias and 8-octant paired jackknife estimator.
- `compute_sim_power_spectrum.py`: measures simulation power spectra (using `power_spectrum_estimators.py` and `hdf5_unit_utils.py`).
- `compute_eps_ode_mah_curves.py`: integrates Planck 2018 Neistein--Dekel EPS ODE curves (`q=3.0` and `q=2.2`) on released tables.
- `plot_power_spectrum_bt_over_pl.py`: builds the nonlinear power-spectrum
  comparison tables and project figure.
- `extract_article_halo_catalog.py`: builds the compact per-halo release.

## Validation, shared helpers, and release workflow

- `validate_article_halo_catalog.py`: validates the compact catalog against
  released figure tables.
- `summarize_concentration_metrics.py`: regenerates concentration summaries.
- `build_reproducibility_release.py`: assembles the self-contained archive.
- `submit_extract_article_halo_catalog.sbatch`: catalog-extraction Slurm job.
- `bt_submit_halo_density_radial_n100_power.sh`: radial-profile Slurm job.
- `plot_mass_assembly_history_correa.sbatch`: MAH plotting Slurm job.
- `cosmology_plot_style.py`: shared plotting style.
- `power_spectrum_estimators.py`: interlaced PCS/CIC/NGP mesh assignment and window-deconvolved estimator.
- `hdf5_unit_utils.py`: shared HDF5 unit-conversion helpers.

## Archived revision scripts

These files document analyses or figures that were replaced during revision.
They are retained for provenance and are not called by
`reproduce_all_figures.py`.

- `bt_plot_halo_density_profile_png.py`
- `bt_plot_mass_fraction_trackid_png.py`
- `compute_m200c_main_branch_accretion.py`
- `plot_m200c_main_branch_accretion.py`
- `plot_fof_gamma_appendix.py`
- `plot_power_spectrum_halofit.py`
- `test_fof_gap_stitching_halfmass.py`

## Execution labels

- `portable`: uses released inputs and can run outside the cluster.
- `cluster`: expects full project data and must run through Slurm.
- `current`: supports a current figure or release workflow.
- `archived`: retained only for provenance.

Temporary diagnostics, failed release copies, version snapshots, and legacy
power-spectrum scripts are intentionally excluded because they do not produce
the current manuscript results.

## Sparse measurement display (2026-10-29)

The FOF HMF, half-mass redshift, and mass-assembly history plots use the shared
`sparse_errorbar` helper. Every original measured centre is shown as a small dot,
with larger model symbols spaced every two samples. All original uncertainty
segments remain plotted at every sample; caps are removed and strokes lightened.
The MAH lower comparison spaces its large symbols every three samples while
retaining small dots at all original centres. Continuous lines retain all their
values. This changes display density only, without rebinning, fitting, changing
interval definitions, or selecting by value. The FOF image is now exported at
600 dpi. See `../FIGURE_SPARSITY_20261029.md` for the verification record.
