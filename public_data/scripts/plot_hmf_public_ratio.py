#!/usr/bin/env python
"""Lightweight FoF HMF paper figure from public CSV products."""

from collections import defaultdict
from pathlib import Path
import csv
import os

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, FuncFormatter, LogFormatterMathtext, LogLocator, NullFormatter

from cosmology_plot_style import (
    MODEL_COLORS,
    apply_journal_style,
    format_axes,
    format_redshift,
    mark_pivot_masses,
    panel_label,
    poisson_asym_errors,
    poisson_ratio_asym_errors,
)


SCRIPT_DIR = Path(__file__).resolve().parent
ARTICLE_ROOT = next(p for p in SCRIPT_DIR.parents if (p / "main.tex").exists())
DATA_ROOT = ARTICLE_ROOT / "public_data" / "figure_data" / "fof_hmf"
POINTS_PATH = DATA_ROOT / "fof_reed07_hmf_points.csv"
RATIO_PATH = DATA_ROOT / "fof_reed07_hmf_residuals.csv"
OUTPUT_PATH = Path(os.environ.get("FOF_HMF_OUTPUT_PATH", ARTICLE_ROOT / "mass-function.png"))

SNAPS = ["0056", "0040", "0032", "0030", "0027", "0024"]
MODEL_MAP = {"PL": "PL", "BT_soft": "BTKP1", "BT_deep": "BTKP10", "BTKP1": "BTKP1", "BTKP10": "BTKP10"}
MODELS = {
    "PL": {"color": MODEL_COLORS["PL"], "marker": "o", "linestyle": "-"},
    "BTKP1": {"color": MODEL_COLORS["BT1"], "marker": "^", "linestyle": "--"},
    "BTKP10": {"color": MODEL_COLORS["BT10"], "marker": "s", "linestyle": "-."},
}
MODEL_LABELS = {
    "PL": "PL",
    "BTKP1": r"BT $k_p=1$",
    "BTKP10": r"BT $k_p=10$",
}
HMF_XMIN_MSUN = 5.0e7
HMF_XMAX_MSUN = 2.0e11
MAIN_PARTICLE_MASS_MSUN = 1.89e6
HMF_N20_MASS_MSUN = 20.0 * MAIN_PARTICLE_MASS_MSUN
HMF_CATALOG_CUT_MSUN = 1.0e8
RATIO_TICKS = np.array([0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000.0])
RATIO_LABEL_TICKS = np.array([0.1, 1, 10, 100, 1000.0])
BT_PL_LABEL_TICKS = np.array([0.1, 1, 10, 1000.0])
RESIDUAL_LINTHRESH = 0.1
RESIDUAL_TICK_POOL = np.array(
    [-100.0, -30.0, -10.0, -3.0, -1.0, -0.3, -0.1, 0.0, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]
)


def normalize_snap(value):
    return str(int(float(value))).zfill(4)


def as_float(value, default=np.nan):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def read_public_tables():
    points = defaultdict(list)
    ratios = defaultdict(list)

    with POINTS_PATH.open(newline="") as handle:
        for row in csv.DictReader(handle):
            snap = normalize_snap(row.get("snapshot", ""))
            model = MODEL_MAP.get(row.get("model", ""), row.get("model", ""))
            if snap not in SNAPS or model not in MODELS:
                continue
            points[(snap, model)].append(
                {
                    "redshift": as_float(row.get("redshift")),
                    "log10_M_FOF_Msun": as_float(row.get("log10_M_FOF_Msun")),
                    "dn_dlog10M": as_float(row.get("dn_dlog10M")),
                    "poisson_err": as_float(row.get("poisson_err")),
                }
            )

    with RATIO_PATH.open(newline="") as handle:
        for row in csv.DictReader(handle):
            snap = normalize_snap(row.get("snapshot", ""))
            model = MODEL_MAP.get(row.get("model", ""), row.get("model", ""))
            if snap not in SNAPS or model not in MODELS:
                continue
            ratios[(snap, model)].append(
                {
                    "redshift": as_float(row.get("redshift")),
                    "log10_M_FOF_Msun": as_float(row.get("log10_M_FOF_Msun")),
                    "dn_dlog10M": as_float(row.get("dn_dlog10M")),
                    "poisson_err": as_float(row.get("poisson_err")),
                    "reed07_dndlog10M_interp": as_float(row.get("reed07_dndlog10M_interp")),
                    "sim_over_reed07": as_float(row.get("sim_over_reed07")),
                    "relative_difference": as_float(
                        row.get("sim_over_reed07_minus_1"),
                        as_float(row.get("sim_over_reed07")) - 1.0,
                    ),
                    "ratio_err": as_float(row.get("ratio_err")),
                }
            )

    for table in (points, ratios):
        for rows in table.values():
            rows.sort(key=lambda item: item["log10_M_FOF_Msun"])

    return points, ratios


def values(rows, key):
    return np.asarray([row[key] for row in rows], dtype=float)


def first_redshift(points, snap):
    for model in MODELS:
        rows = points.get((snap, model), [])
        if rows:
            return float(rows[0]["redshift"])
    return np.nan


def mark_resolution(ax):
    ax.axvspan(HMF_N20_MASS_MSUN, HMF_CATALOG_CUT_MSUN, color="0.82", alpha=0.22, lw=0, zorder=0)
    ax.axvline(HMF_CATALOG_CUT_MSUN, color="0.35", linestyle="--", linewidth=0.85, alpha=0.9, zorder=1)


def ratio_tick_label(value, _pos):
    if value <= 0 or not np.isfinite(value):
        return ""
    exponent = np.log10(value)
    rounded = int(np.rint(exponent))
    if np.isclose(exponent, rounded, atol=1.0e-10):
        return rf"$10^{{{rounded}}}$"
    return f"{value:g}"


def set_log_ticks(ax, ratio=False, ratio_ticks=None):
    ax.xaxis.set_major_locator(FixedLocator(10.0 ** np.arange(8, 12)))
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.xaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10) * 0.1, numticks=80))
    ax.xaxis.set_minor_formatter(NullFormatter())
    if ratio:
        ymin, ymax = ax.get_ylim()
        if ratio_ticks is None:
            ratio_ticks = RATIO_LABEL_TICKS
        ticks = ratio_ticks[(ratio_ticks >= ymin) & (ratio_ticks <= ymax)]
        if len(ticks) >= 2:
            ax.yaxis.set_major_locator(FixedLocator(ticks))
            ax.yaxis.set_major_formatter(FuncFormatter(ratio_tick_label))
        ax.yaxis.set_minor_locator(LogLocator(base=10, subs=(2, 5), numticks=20))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.tick_params(axis="y", which="major", labelsize=8.0, pad=1.0)
        for tick_label in ax.get_yticklabels():
            tick_label.set_verticalalignment("center")
    else:
        ymin, ymax = ax.get_ylim()
        y_ticks = 10.0 ** np.arange(np.floor(np.log10(ymin)), np.ceil(np.log10(ymax)) + 1)
        y_ticks = y_ticks[(y_ticks >= ymin) & (y_ticks <= ymax)]
        if y_ticks.size > 5:
            keep = np.linspace(0, y_ticks.size - 1, 5).round().astype(int)
            y_ticks = y_ticks[np.unique(keep)]
        ax.yaxis.set_major_locator(FixedLocator(y_ticks))
        ax.yaxis.set_major_formatter(LogFormatterMathtext(base=10))
        ax.yaxis.set_minor_locator(LogLocator(base=10, subs=(2, 5), numticks=40))
        ax.yaxis.set_minor_formatter(NullFormatter())


def ratio_ylim(values, *, expand_large_range=True):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values) & (values > 0)]
    if len(values) == 0:
        return 0.5, 10.0
    ymin = max(0.08, values.min() * 0.82)
    ymax = max(2.0, values.max() * 1.18)
    if expand_large_range and ymax / ymin > 30:
        ymin = 10 ** np.floor(np.log10(ymin))
        ymax = 1.35 * 10 ** np.ceil(np.log10(ymax))
    return ymin, ymax


def residual_ylim(values):
    """Return padded symlog limits that include the residuals and errors."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) == 0:
        return -0.3, 0.3
    lower = min(-1.2 * RESIDUAL_LINTHRESH, 1.08 * float(values.min()))
    upper = max(1.2 * RESIDUAL_LINTHRESH, 1.08 * float(values.max()))
    return lower, upper


def set_residual_ticks(ax):
    ax.xaxis.set_major_locator(FixedLocator(10.0 ** np.arange(8, 12)))
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.xaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10) * 0.1, numticks=80))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ymin, ymax = ax.get_ylim()
    if ymax > 5.0:
        candidates = np.array([-1.0, -0.1, 0.0, 0.1, 1.0, 10.0])
    else:
        candidates = np.array([-1.0, -0.1, 0.0, 0.1, 1.0])
    ticks = candidates[(candidates >= ymin) & (candidates <= ymax)]
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:g}"))
    ax.tick_params(axis="y", which="major", labelsize=8.2, pad=1.2)


def main():
    apply_journal_style(base_fontsize=11.2)
    points, ratios = read_public_tables()

    n_cols = 3
    bt_pl_values_by_row = {row: [] for row in range(int(np.ceil(len(SNAPS) / n_cols)))}
    bt_pl_cache = {}
    for idx, snap in enumerate(SNAPS):
        row = idx // n_cols
        pl = points.get((snap, "PL"), [])
        pl_by_bin = {}
        for r_row in pl:
            if not (r_row["dn_dlog10M"] > 0 and r_row["poisson_err"] > 0):
                continue
            bidx = int(np.floor((r_row["log10_M_FOF_Msun"] - 8.0) * 6.0 + 1e-6))
            if bidx in pl_by_bin:
                raise ValueError(f"Duplicate PL bin_idx={bidx} in snap={snap}")
            pl_by_bin[bidx] = r_row

        for model in ["BTKP1", "BTKP10"]:
            bt = points.get((snap, model), [])
            paired = []
            seen_bt = set()
            for r_row in bt:
                if not (r_row["dn_dlog10M"] > 0 and r_row["poisson_err"] > 0):
                    continue
                bidx = int(np.floor((r_row["log10_M_FOF_Msun"] - 8.0) * 6.0 + 1e-6))
                if bidx in seen_bt:
                    raise ValueError(f"Duplicate {model} bin_idx={bidx} in snap={snap}")
                seen_bt.add(bidx)
                if bidx in pl_by_bin:
                    paired.append((bidx, r_row, pl_by_bin[bidx]))
            if not paired:
                continue
            paired.sort(key=lambda item: item[0])
            bt_dn = np.asarray([item[1]["dn_dlog10M"] for item in paired], dtype=float)
            bt_err = np.asarray([item[1]["poisson_err"] for item in paired], dtype=float)
            bt_logm = np.asarray([item[1]["log10_M_FOF_Msun"] for item in paired], dtype=float)
            pl_dn = np.asarray([item[2]["dn_dlog10M"] for item in paired], dtype=float)
            pl_err = np.asarray([item[2]["poisson_err"] for item in paired], dtype=float)
            pl_logm = np.asarray([item[2]["log10_M_FOF_Msun"] for item in paired], dtype=float)
            ratio, err_lo, err_hi = poisson_ratio_asym_errors(
                bt_dn, pl_dn, err1=bt_err, err2=pl_err
            )
            mass = 10 ** (0.5 * (bt_logm + pl_logm))
            bt_pl_cache[(snap, model)] = (mass, ratio, err_lo, err_hi)
            bt_pl_values_by_row[row].extend(np.concatenate([ratio, ratio - err_lo, ratio + err_hi]))
    bt_pl_ylims = {
        row: ratio_ylim(row_values, expand_large_range=(row > 0))
        for row, row_values in bt_pl_values_by_row.items()
    }
    sim_reed_residuals_by_row = {row: [] for row in bt_pl_values_by_row}
    for idx, snap in enumerate(SNAPS):
        row = idx // n_cols
        for model in MODELS:
            model_rows = ratios.get((snap, model), [])
            if not model_rows:
                continue
            residual = values(model_rows, "relative_difference")
            dn_r = values(model_rows, "dn_dlog10M")
            perr_r = values(model_rows, "poisson_err")
            reed_r = values(model_rows, "reed07_dndlog10M_interp")
            err_lo_dn, err_hi_dn = poisson_asym_errors(dn_r, sym_err=perr_r)
            err_lo = err_lo_dn / reed_r
            err_hi = err_hi_dn / reed_r
            sim_reed_residuals_by_row[row].extend(
                np.concatenate([residual, residual - err_lo, residual + err_hi])
            )
    sim_reed_residual_ylims = {
        row: residual_ylim(row_values)
        for row, row_values in sim_reed_residuals_by_row.items()
    }

    fig = plt.figure(figsize=(8.6, 8.25))
    outer = gridspec.GridSpec(2, 3, figure=fig, left=0.09, right=0.995, bottom=0.075, top=0.985, hspace=0.22, wspace=0.10)
    for idx, snap in enumerate(SNAPS):
        inner = gridspec.GridSpecFromSubplotSpec(3, 1, subplot_spec=outer[idx], height_ratios=[4.0, 1.15, 1.25], hspace=0.08)
        ax = fig.add_subplot(inner[0])
        ax_bt = fig.add_subplot(inner[1], sharex=ax)
        ax_model = fig.add_subplot(inner[2], sharex=ax)
        row = idx // 3
        col = idx % 3
        redshift = first_redshift(points, snap)

        for model, style in MODELS.items():
            p = points.get((snap, model), [])
            r = ratios.get((snap, model), [])
            if r:
                ax.plot(10 ** values(r, "log10_M_FOF_Msun"), values(r, "reed07_dndlog10M_interp"), style["linestyle"], color=style["color"], lw=1.15)
                dn_r = values(r, "dn_dlog10M")
                perr_r = values(r, "poisson_err")
                reed_r = values(r, "reed07_dndlog10M_interp")
                err_lo_dn, err_hi_dn = poisson_asym_errors(dn_r, sym_err=perr_r)
                ax_model.errorbar(
                    10 ** values(r, "log10_M_FOF_Msun"),
                    values(r, "relative_difference"),
                    yerr=np.vstack((err_lo_dn / reed_r, err_hi_dn / reed_r)),
                    fmt=style["marker"],
                    color=style["color"],
                    markersize=2.8,
                    capsize=1.2,
                    alpha=0.90,
                    markerfacecolor="white",
                    markeredgewidth=0.72,
                    elinewidth=0.58,
                )
            if p:
                dn_p = values(p, "dn_dlog10M")
                perr_p = values(p, "poisson_err")
                valid_p = dn_p > 0
                dn_p = dn_p[valid_p]
                perr_p = perr_p[valid_p]
                mass_p = 10 ** values(p, "log10_M_FOF_Msun")[valid_p]
                err_lo_p, err_hi_p = poisson_asym_errors(dn_p, sym_err=perr_p)
                ax.errorbar(
                    mass_p,
                    dn_p,
                    yerr=np.vstack((err_lo_p, err_hi_p)),
                    fmt=style["marker"],
                    color=style["color"],
                    markersize=3.0,
                    capsize=1.25,
                    alpha=0.90,
                    markerfacecolor="white",
                    markeredgewidth=0.72,
                    elinewidth=0.58,
                )

        for model in ["BTKP1", "BTKP10"]:
            if (snap, model) not in bt_pl_cache:
                continue
            mass, ratio, err_lo, err_hi = bt_pl_cache[(snap, model)]
            style = MODELS[model]
            ax_bt.errorbar(
                mass,
                ratio,
                yerr=np.vstack((err_lo, err_hi)),
                fmt=style["marker"],
                color=style["color"],
                markersize=2.9,
                capsize=1.2,
                alpha=0.90,
                markerfacecolor="white",
                markeredgewidth=0.72,
                elinewidth=0.58,
            )

        ax_bt.axhline(1.0, color="0.2", lw=0.7, alpha=0.65)
        ax_bt.axhline(2.0, color="0.5", ls=":", lw=0.6, alpha=0.55)
        ax_bt.axhline(5.0, color="0.5", ls=":", lw=0.6, alpha=0.55)
        ax_bt.set(xscale="log", yscale="log", xlim=(HMF_XMIN_MSUN, HMF_XMAX_MSUN))
        format_axes(ax_bt, grid=True)
        mark_resolution(ax_bt)
        mark_pivot_masses(ax_bt, annotate=False)
        ax_bt.set_ylim(*bt_pl_ylims[row])
        set_log_ticks(ax_bt, ratio=True, ratio_ticks=BT_PL_LABEL_TICKS)

        ax_model.axhspan(-0.1, 0.1, color="0.82", alpha=0.22, lw=0, zorder=0)
        ax_model.axhline(0.0, color="0.2", lw=0.7, alpha=0.75)
        ax_model.axhline(-0.1, color="0.5", ls=":", lw=0.6, alpha=0.7)
        ax_model.axhline(0.1, color="0.5", ls=":", lw=0.6, alpha=0.7)
        ax_model.set_xscale("log")
        ax_model.set_yscale("symlog", linthresh=RESIDUAL_LINTHRESH, linscale=1.0, base=10)
        ax_model.set_xlim(HMF_XMIN_MSUN, HMF_XMAX_MSUN)
        ax_model.set_ylim(*sim_reed_residual_ylims[row])
        format_axes(ax_model, grid=True)
        mark_resolution(ax_model)
        mark_pivot_masses(ax_model, annotate=False)
        set_residual_ticks(ax_model)

        ax.set(xscale="log", yscale="log", xlim=(HMF_XMIN_MSUN, HMF_XMAX_MSUN), ylim=(1e-7 if redshift >= 8 else 1e-4, 1e2))
        format_axes(ax, grid=True)
        mark_resolution(ax)
        mark_pivot_masses(ax, annotate=True, label_y=0.92, fontsize=8.5)
        set_log_ticks(ax)
        panel_label(ax, rf"$z={format_redshift(redshift, 2)}$", loc=(0.95, 0.92), ha="right", fontsize=10.5)

        if outer[idx].is_last_row():
            ax_model.set_xlabel(r"$M_{\mathrm{FOF}}\,[M_\odot]$", fontweight="bold", labelpad=5)
        else:
            ax_model.tick_params(labelbottom=False)
        ax.tick_params(labelbottom=False)
        ax_bt.tick_params(labelbottom=False)
        if col == 0:
            ax.set_ylabel(r"$dn/d\log_{10}M_{\rm FOF}\,[{\rm Mpc}^{-3}]$", fontweight="bold", labelpad=5)
            ax_bt.set_ylabel(r"$f_{\rm BT}/f_{\rm PL}$", fontweight="bold", labelpad=5)
            ax_model.set_ylabel(r"$\Delta f/f_{\rm Reed07}$", fontweight="bold", labelpad=5)
        else:
            ax.tick_params(labelleft=False)
            ax_bt.tick_params(labelleft=False)
            ax_model.tick_params(labelleft=False)

    handles = []
    labels = []
    for model, style in MODELS.items():
        line = plt.Line2D([0], [0], color=style["color"], ls=style["linestyle"], lw=1.15)
        point = plt.Line2D([0], [0], color=style["color"], marker=style["marker"], markerfacecolor="white", ls="", markersize=3.0)
        handles.append((line, point))
        labels.append(MODEL_LABELS[model])
    fig.axes[0].legend(handles, labels, loc="lower left", fontsize=8.8, frameon=True, framealpha=0.75, edgecolor="none")
    fig.savefig(OUTPUT_PATH, dpi=600, bbox_inches=None)
    plt.close(fig)
    print(f"Saved {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
