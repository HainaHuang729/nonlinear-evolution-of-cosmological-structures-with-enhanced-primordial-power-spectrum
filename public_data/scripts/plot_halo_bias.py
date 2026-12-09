"""Plot the manuscript halo–matter bias comparison from the reduced tables."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FormatStrFormatter, MaxNLocator, NullLocator
import numpy as np
from scipy.integrate import quad
try:
    from colossus.cosmology import cosmology
    from colossus.lss import bias, peaks
    HAS_COLOSSUS = True
except ImportError:
    HAS_COLOSSUS = False

from cosmology_plot_style import MODEL_COLORS, apply_journal_style, format_axes, format_redshift, mark_pivot_masses, panel_label

ARTICLE = Path(__file__).resolve().parents[2]
DATA = ARTICLE / "public_data" / "figure_data"
MODELS = {"PL": "PL", "BT1": "BT_soft", "BT10": "BT_deep"}
SNAPS = (56, 48, 40, 32)
H = 0.6736
SIGMA8 = 0.8111
DELTA_C = 1.686
SAMPLES = (
    ("FOF", 256, "o", r"FOF ($256\,h^{-1}{\rm Mpc}$)"),
    ("FOF", 25, "^", r"FOF ($25\,h^{-1}{\rm Mpc}$)"),
    ("M200m", 256, "o", r"Distinct-SO $M_{200m}$ ($256\,h^{-1}{\rm Mpc}$)"),
    ("M200m", 25, "^", r"Distinct-SO $M_{200m}$ ($25\,h^{-1}{\rm Mpc}$)"),
)


def variance(radius, k, power):
    x = np.multiply.outer(np.atleast_1d(radius), k)
    window = 3 * (np.sin(x) - x * np.cos(x)) / x**3
    small = x < 0.01
    window[small] = 1 - x[small]**2 / 10 + x[small]**4 / 280
    integrate = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
    return integrate(k**3 * power * window**2 / (2 * np.pi**2), np.log(k), axis=-1)


def _growth_factor_flat_lcdm(z, om0=0.3153, ol0=0.6847):
    def _unnorm(zz):
        e = np.sqrt(om0 * (1.0 + zz) ** 3 + ol0)
        val, _ = quad(lambda zp: (1.0 + zp) / (om0 * (1.0 + zp) ** 3 + ol0) ** 1.5, zz, np.inf, epsrel=1e-10)
        return e * val
    return _unnorm(float(z)) / _unnorm(0.0)


def _tinker10_bias_200m(nu, delta_c=1.686):
    y = np.log10(200.0)
    fy = np.exp(-((4.0 / y) ** 4))
    A = 1.0 + 0.24 * y * fy
    a = 0.44 * y - 0.88
    B = 0.183
    b = 1.5
    C = 0.019 + 0.107 * y + 0.19 * fy
    c = 2.4
    nu_a = nu ** a
    return 1.0 - A * (nu_a / (nu_a + delta_c ** a)) + B * (nu ** b) + C * (nu ** c)


def theory_bias(mass_msun_h, z, spectrum, growth):
    k, power = spectrum
    if HAS_COLOSSUS:
        r_lag = peaks.lagrangianR(mass_msun_h)
    else:
        rho_m0 = 2.77536627e11 * 0.3153
        r_lag = (3.0 * np.asarray(mass_msun_h, dtype=float) / (4.0 * np.pi * rho_m0)) ** (1.0 / 3.0)
    sigma = np.sqrt(variance(r_lag, k, power)) * growth
    nu = DELTA_C / sigma
    anu2 = 0.707 * nu**2
    st = 1 + (anu2 - 1) / DELTA_C + 0.6 / (DELTA_C * (1 + anu2**0.3))
    t10 = bias.modelTinker10(nu, z, "200m") if HAS_COLOSSUS else _tinker10_bias_200m(nu, DELTA_C)
    return t10, st


def paired_bias_ratio(bt, pl, paired_lookup=None, kind=None, bt_model=None, box=None, snap=None):
    edges = ["mass_lo", "mass_hi"]
    # Independent CSV reductions can differ in the last digits of the same edge.
    bt_edges = np.rec.fromarrays([np.round(np.log10(bt[edge]), 8) for edge in edges])
    pl_edges = np.rec.fromarrays([np.round(np.log10(pl[edge]), 8) for edge in edges])
    _, bt_index, pl_index = np.intersect1d(bt_edges, pl_edges, return_indices=True)
    mass = np.sqrt(bt["mass_lo"][bt_index] * bt["mass_hi"][bt_index]) / H
    ratio = bt["bias"][bt_index] / pl["bias"][pl_index]
    if paired_lookup is None:
        return mass, ratio, None
    ratio_err = []
    for lo_val, hi_val, r_val in zip(bt["mass_lo"][bt_index], bt["mass_hi"][bt_index], ratio):
        key = (
            kind,
            bt_model,
            int(box),
            int(snap),
            round(float(np.log10(lo_val)), 8),
            round(float(np.log10(hi_val)), 8),
        )
        if key not in paired_lookup:
            raise KeyError(f"Missing paired bias uncertainty for {key}")
        p_ratio, p_err = paired_lookup[key]
        if not np.isclose(r_val, p_ratio, rtol=1e-3):
            raise ValueError(f"Paired bias ratio mismatch for {key}: {r_val} vs {p_ratio}")
        ratio_err.append(p_err)
    return mass, ratio, np.asarray(ratio_err, dtype=float)


def main(output, *, split=False):
    if HAS_COLOSSUS:
        sim = cosmology.setCosmology("paper_halo_bias", dict(
            flat=True, H0=100 * H, Om0=0.3153, Ob0=0.0493, ns=0.9649,
            sigma8=SIGMA8, relspecies=False,
        ))
    else:
        sim = None
    read = dict(delimiter=",", names=True, dtype=None, encoding="utf-8")
    points = np.genfromtxt(DATA / "halo_bias" / "halo_bias_measurements.csv", **read)
    paired_rows = np.genfromtxt(DATA / "halo_bias" / "halo_bias_paired_ratios.csv", **read)
    paired_lookup = {}
    for row in paired_rows:
        box_val = int(row["box_hMpc"])
        expected_win = "large_scale" if box_val == 256 else "matched"
        if row["window"] != expected_win:
            continue
        key = (
            str(row["mass_definition"]),
            str(row["bt_model"]),
            box_val,
            int(row["snap"]),
            round(float(np.log10(row["mass_lo"])), 8),
            round(float(np.log10(row["mass_hi"])), 8),
        )
        paired_lookup[key] = (float(row["ratio_bt_over_pl"]), float(row["ratio_err_paired_octant"]))
    spectra = np.genfromtxt(DATA / "input_power_spectra" / "input_power_spectra.csv", **read)
    linear_power = {}
    for model, spectrum in MODELS.items():
        rows = np.sort(spectra[spectra["model"] == spectrum], order="k_hMpc")
        k, p = rows["k_hMpc"], rows["P_k_Mpc_over_h_cubed"]
        # The common Fourier-convention factor cancels when normalizing each shape.
        linear_power[model] = (k, p * SIGMA8**2 / variance(8, k, p)[0])

    apply_journal_style(base_fontsize=10.6)
    if split:
        fig, _ = draw_figure(points, linear_power, sim, "M200m", paired_lookup=paired_lookup)
        save_figure(fig, output.with_stem(f"{output.stem}-soap-tinker10"))
    else:
        fig, _ = draw_figure(points, linear_power, sim, paired_lookup=paired_lookup)
        save_figure(fig, output)


def draw_figure(points, linear_power, sim, sample_kind=None, paired_lookup=None):
    samples_to_plot = [sample for sample in SAMPLES if sample_kind in (None, sample[0])]
    model_labels = {"PL": "PL", "BT1": r"BT $k_p=1$", "BT10": r"BT $k_p=10$"}
    model_rows = points if sample_kind is None else points[points["mass_definition"] == sample_kind]
    active_models = [model for model in MODELS if model in model_rows["model"]]
    predictions = ((0, "-", "Tinker10"), (1, "--", "ST99"))
    if sample_kind == "M200m":
        predictions = predictions[:1]
    elif sample_kind == "FOF":
        predictions = predictions[1:]

    fig = plt.figure(figsize=(7.4, 7.05))
    layout = fig.add_gridspec(7, 2, left=.105, right=.985, bottom=.098, top=.895,
                              height_ratios=[3.15, 1.1, 1, .28, 3.15, 1.1, 1],
                              wspace=.085, hspace=.13)
    xmin = points["mass_lo"].min() / 1.12
    xmax = points["mass_hi"].max() * 1.12
    first_decade = int(np.ceil(np.log10(xmin / H)))
    last_decade = int(np.floor(np.log10(xmax / H)))
    mass_ticks = 10.0 ** np.arange(first_decade, last_decade + 1, 2)
    shared_x = None
    main_axes, ratio_axes, residual_axes = [], [], []
    for i, snap in enumerate(SNAPS):
        panel = points[points["snap"] == snap]
        z = max(0.0, panel["redshift"][0])
        if not np.allclose(panel["redshift"], z, atol=1e-5):
            raise ValueError(f"Inconsistent redshift for snapshot {snap}")
        row, col = divmod(i, 2)
        start = 4 * row
        ax = fig.add_subplot(layout[start, col], sharex=shared_x,
                             sharey=main_axes[2 * row] if col else None)
        if col == 0:
            ax.set_yscale("log")
        shared_x = ax
        ratio_ax = fig.add_subplot(layout[start + 1, col], sharex=ax,
                                   sharey=ratio_axes[2 * row] if col else None)
        residual_ax = fig.add_subplot(layout[start + 2, col], sharex=ax,
                                      sharey=residual_axes[0] if residual_axes else None)
        main_axes.append(ax)
        ratio_axes.append(ratio_ax)
        residual_axes.append(residual_ax)
        # Draw theory over the mass range covered by the selected catalog at this epoch.
        extent = panel if sample_kind is None else panel[panel["mass_definition"] == sample_kind]
        if not len(extent):
            extent = panel
        grid = np.geomspace(extent["mass_lo"].min() / 1.12,
                            extent["mass_hi"].max() * 1.12, 230)
        growth = sim.growthFactor(z) if sim is not None else _growth_factor_flat_lcdm(z)
        curves = {model: theory_bias(grid, z, spectrum, growth) for model, spectrum in linear_power.items()}
        for model in active_models:
            color = MODEL_COLORS[model]
            for index, ls, _ in predictions:
                pred = curves[model][index]
                ax.plot(grid / H, pred, color=color, ls=ls, lw=1.1)
                if model != "PL":
                    ratio_ax.plot(grid / H, pred / curves["PL"][index], color=color, ls=ls, lw=1)
            for kind, box, marker, _ in samples_to_plot:
                sample = panel[(panel["box_hMpc"] == box) & (panel["mass_definition"] == kind)]
                rows = sample[sample["model"] == model]
                if not len(rows):
                    continue
                mass = rows["mass_median"] / H
                x_jitter = {"PL": 0.965, "BT1": 1.0, "BT10": 1.035}
                mass_plot = mass * x_jitter.get(model, 1.0)
                face = color if sample_kind is None and kind == "FOF" else "white"
                size = 3.1 if sample_kind is None and kind == "FOF" else 3.2
                marker_layer = 4 if kind == "FOF" else 3
                err_col = "bias_err_octant_jk" if "bias_err_octant_jk" in rows.dtype.names else "bias_err"
                yerr = np.asarray(rows[err_col], dtype=float)
                if not np.all(np.isfinite(yerr) & (yerr > 0) & (rows["bias"] - yerr > 0)):
                    raise ValueError(f"Invalid {err_col} in {kind} box={box} snap={snap} model={model}")
                ax.errorbar(mass_plot, rows["bias"], yerr=yerr, fmt=marker, color=color,
                            mfc=face, ms=size, mew=.65, elinewidth=.6, capsize=1, zorder=marker_layer)
                if sample_kind is not None or kind == "FOF":
                    index = 0 if kind == "M200m" else 1
                    reference = theory_bias(rows["mass_median"], z, linear_power[model], growth)[index]
                    residual_ax.errorbar(mass_plot, rows["bias"] / reference - 1, yerr=yerr / reference,
                                         fmt=marker, color=color, mfc=face,
                                         ms=2.9 if sample_kind is None else 2.8, mew=.65,
                                         elinewidth=.55, capsize=.8, zorder=3)
                if model != "PL":
                    x, ratio, ratio_err = paired_bias_ratio(
                        rows, sample[sample["model"] == "PL"],
                        paired_lookup=paired_lookup, kind=kind, bt_model=model, box=box, snap=snap,
                    )
                    ratio_ax.errorbar(
                        x, ratio, yerr=ratio_err, fmt=marker, color=color, mfc=face,
                        ms=size, mew=.65, elinewidth=.58, capsize=.9, zorder=marker_layer,
                    )
        ax.set(xscale="log", xlim=(xmin / H, xmax / H))
        ax.xaxis.set_major_locator(FixedLocator(mass_ticks))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_major_locator(FixedLocator((0.5, 1, 2, 4, 8)))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%g"))
        ax.yaxis.set_minor_locator(NullLocator())
        for panel_ax in (ax, ratio_ax, residual_ax):
            format_axes(panel_ax, grid=True)
            panel_ax.set_axisbelow(True)
            panel_ax.tick_params(which="major", length=3.8, labelbottom=False,
                                 labelleft=(col == 0))
            mark_pivot_masses(
                panel_ax,
                annotate=(panel_ax is ax),
                fontsize=9.2,
                label_overrides={"BT10": (0.91, "left"), "BT1": (0.91, "right")},
            )
        panel_label(ax, rf"$z={format_redshift(z)}$", loc=(.11, .92), fontsize=11.4)
        ratio_ax.axhline(1, color=".52", lw=.7, zorder=0)
        residual_ax.axhline(0, color=".52", lw=.7, zorder=0)
        if col == 0:
            ax.set_ylabel(r"$b_{\rm hm}$")
            ratio_ax.set_ylabel("BT/PL")
            res_denom = {"M200m": "T10", "FOF": "ST99"}.get(sample_kind, "th")
            residual_ax.set_ylabel(rf"$\Delta b/b_{{\rm {res_denom}}}$")
            for panel_ax in (ax, ratio_ax, residual_ax):
                panel_ax.yaxis.set_label_coords(-.16, .5)
        residual_ax.tick_params(labelbottom=(row == 1), labelsize=10.2)

    for r in (0, 1):
        ax_m = main_axes[2 * r]
        lo_m, hi_m = ax_m.get_ylim()
        if r == 0:
            ax_m.set_ylim(max(min(lo_m, 0.45), 0.43), max(hi_m, 5.8))
            ax_m.yaxis.set_major_locator(FixedLocator((0.5, 1, 2, 4)))
        else:
            ax_m.set_ylim(max(min(lo_m, 0.60), 0.55), max(hi_m * 1.08, 14.0))
            ax_m.yaxis.set_major_locator(FixedLocator((1, 2, 4, 8)))

        ax_r = ratio_axes[2 * r]
        lo_r, hi_r = ax_r.get_ylim()
        if r == 0:
            ax_r.set_ylim(min(lo_r, 0.64), max(hi_r, 1.18))
            ax_r.yaxis.set_major_locator(FixedLocator((0.8, 1.0)))
        else:
            ax_r.set_ylim(min(lo_r, 0.38), max(hi_r, 1.16))
            ax_r.yaxis.set_major_locator(FixedLocator((0.6, 0.8, 1.0)))

    lo_res, hi_res = residual_axes[0].get_ylim()
    residual_axes[0].set_ylim(lo_res, hi_res)
    residual_axes[0].yaxis.set_major_locator(MaxNLocator(nbins=3))
    mass_label = {None: r"M_{\rm h}", "FOF": r"M_{\rm FOF}", "M200m": r"M_{200m}"}[sample_kind]
    fig.supxlabel(rf"${mass_label}\ [M_\odot]$", x=.545, y=.032, fontsize=12.6)
    models = [Line2D([], [], color=MODEL_COLORS[m], label=model_labels[m]) for m in active_models]
    samples = [Line2D([], [], color="0.25", ls="none", marker=marker,
                      mfc="0.25" if sample_kind is None and kind == "FOF" else "white", label=label)
               for kind, _, marker, label in samples_to_plot]
    curves = [Line2D([], [], color="0.25", ls=ls, label=label)
              for _, ls, label in predictions]
    all_handles = models + curves + samples
    fig.legend(handles=all_handles, loc="upper center", bbox_to_anchor=(0.54, 0.992),
               ncol=3, fontsize=9.2, handlelength=1.8, handletextpad=.45,
               columnspacing=1.2, labelspacing=.35, frameon=False)
    return fig, (main_axes, ratio_axes, residual_axes)


def save_figure(fig, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, bbox_inches=None)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ARTICLE / "halo-bias.pdf")
    parser.add_argument("--split", action="store_true", help="Write the distinct-SO M200m comparison to <stem>-soap-tinker10.<ext>.")
    args = parser.parse_args()
    main(args.output, split=args.split)
