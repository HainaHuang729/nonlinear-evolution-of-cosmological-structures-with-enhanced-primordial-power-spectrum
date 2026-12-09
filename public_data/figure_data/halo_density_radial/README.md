# Direct Radial Halo Density Profiles

This directory supports `halo-density-radial-mb-corrected.png` (and the earlier COM-centered `halo-density-radial-n100-power.png`).

- `cache_mb/` holds the 12 most-bound-particle (MB) stacked profiles used by `bt_plot_halo_density_radial_trial_png.py` to generate `halo-density-radial-mb-corrected.png`. Each `.npz` stores the median profile (`rho_med`), the 16th--84th percentile halo-to-halo scatter (`rho_lo`, `rho_hi`) plotted in the upper panels and propagated by asymmetric quadrature into the lower `BT/PL` ratio panels, and the archival 16th--84th percentile bounds of 160 bootstrap medians (`rho_boot_lo`, `rho_boot_hi`).
- `radial_density_profiles_mb_n100_power03.csv` gives the MB-centered particle-count radial density profiles (including both halo-to-halo 16th--84th percentile scatter and archival 160-resample bootstrap-median bounds).
- `radial_density_ratios_mb_n100_power03.csv` gives the MB-centered `BT/PL` ratios and asymmetric quadrature-propagated upper-panel 16th--84th percentile halo-to-halo scatter bounds plotted in the lower panels of `halo-density-radial-mb-corrected.png`.
- `radial_density_profiles_n100_power03.csv` and `radial_density_ratios_n100_power03.csv` preserve the earlier COM-centered tables for `halo-density-radial-n100-power.png`.

The profiles use target masses \(\log_{10}(M_{200m}/M_\odot)=10.0,10.5,11.0,\) and \(11.5\), with at most \(N=100\) halos per model and mass bin (98 for `BT_deep` at \(10^{11.5}\,M_\odot\)). The convergence marker uses the Power03 criterion with \(\kappa=0.6\), matching the figure label. The dashed NFW curves in the figure are reference profiles, not fits to the particle stacks.

The provenance plotting script is `public_data/scripts/bt_plot_halo_density_radial_trial_png.py`. The Slurm wrapper `public_data/scripts/bt_submit_halo_density_radial_n100_power.sh` records the settings used for the radial particle binning.
