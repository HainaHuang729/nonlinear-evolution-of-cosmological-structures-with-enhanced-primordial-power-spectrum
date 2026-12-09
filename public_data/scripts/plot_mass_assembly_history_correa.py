#!/usr/bin/env python
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-codex")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import NullLocator
import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
PUBLIC_DATA_DIR = SCRIPT_DIR.parent
DATA_DIR = PUBLIC_DATA_DIR / "figure_data" / "mass_assembly_history"
ARTICLE_DIR = PUBLIC_DATA_DIR.parent
BT_OVER_PL_OUTPUT = DATA_DIR / "bt_over_pl_mass_fraction_ratio.csv"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from cosmology_plot_style import apply_journal_style, format_axes, save_publication_figure  # noqa: E402


apply_journal_style(base_fontsize=10.6)

Z_MAX = 8.0
TARGETS = [1.0e9, 3.0e9, 1.0e10, 3.0e10, 1.0e11, 3.0e11]


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _col_float(rows: list[dict[str, str]], key: str) -> np.ndarray:
    return np.array([float(r[key]) for r in rows], dtype=float)


def _col_int(rows: list[dict[str, str]], key: str) -> np.ndarray:
    return np.array([int(float(r[key])) for r in rows], dtype=int)


def row_for_target(summary: list[dict[str, str]], target: float) -> dict[str, str]:
    values = _col_float(summary, "target_M0_msun")
    return summary[int(np.argmin(np.abs(np.log10(values / target))))]


def direct_for_target(data: list[dict[str, str]], target: float) -> dict[str, np.ndarray]:
    values = _col_float(data, "target_M0_msun")
    nearest = values[int(np.argmin(np.abs(np.log10(values / target))))]
    sub = [r for r in data if float(r["target_M0_msun"]) == nearest and float(r["z"]) <= Z_MAX]
    sub.sort(key=lambda r: float(r["z"]))
    return {
        "z": _col_float(sub, "z"),
        "median_M_msun": _col_float(sub, "median_M_msun"),
        "p16_M_msun": _col_float(sub, "p16_M_msun"),
        "p84_M_msun": _col_float(sub, "p84_M_msun"),
        "n_halos": _col_int(sub, "n_halos"),
        "n_positive_mass": _col_int(sub, "n_positive_mass"),
    }


def reference_curve(curves: list[dict[str, str]], mass: float) -> dict[str, np.ndarray]:
    sub = [r for r in curves if np.isclose(float(r["M0_msun"]), mass, rtol=1.0e-10, atol=0.0)]
    sub.sort(key=lambda r: float(r["z"]))
    return {
        "z": _col_float(sub, "z"),
        "M_msun": _col_float(sub, "M_msun"),
    }


def simulation_to_reference_ratio(
    direct: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x_direct = np.log10(1.0 + direct["z"])
    x_reference = np.log10(1.0 + reference["z"])
    log_reference_mass = np.log10(reference["M_msun"])
    reference_mass = 10.0 ** np.interp(x_direct, x_reference, log_reference_mass)
    ratio = direct["median_M_msun"] / reference_mass
    return x_direct, ratio, reference_mass


def mass_interval_errors(
    errorbars: list[dict[str, str]],
    model: str,
    target: float,
    redshifts: np.ndarray,
    interval_kind: str,
) -> np.ndarray:
    interval_columns = {
        "bootstrap": (
            "bootstrap_p16_median_M_msun",
            "bootstrap_p84_median_M_msun",
        ),
        "halo": ("halo_p16_M_msun", "halo_p84_M_msun"),
    }
    lower_column, upper_column = interval_columns[interval_kind]
    model_rows = [r for r in errorbars if r["model"] == model]
    available_targets = _col_float(model_rows, "target_M0_msun")
    nearest = available_targets[
        int(np.argmin(np.abs(np.log10(available_targets / target))))
    ]
    model_rows = [r for r in model_rows if float(r["target_M0_msun"]) == nearest]
    lower = []
    upper = []
    for redshift in redshifts:
        matches = [r for r in model_rows if np.isclose(float(r["z"]), redshift, rtol=0.0, atol=1.0e-8)]
        if not matches:
            lower.append(np.nan)
            upper.append(np.nan)
            continue
        entry = matches[0]
        median = float(entry["median_M_msun"])
        lower.append(median - float(entry[lower_column]))
        upper.append(float(entry[upper_column]) - median)
    return np.vstack([lower, upper])


def direct_halo_interval_errors(direct: dict[str, np.ndarray]) -> np.ndarray:
    median = direct["median_M_msun"]
    lower = median - direct["p16_M_msun"]
    upper = direct["p84_M_msun"] - median
    return np.vstack([lower, upper])


def normalized_bt_to_pl_ratio(
    bt_direct: dict[str, np.ndarray], pl_direct: dict[str, np.ndarray]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x_bt = np.log10(1.0 + bt_direct["z"])
    x_pl = np.log10(1.0 + pl_direct["z"])
    pl_mass = 10.0 ** np.interp(
        x_bt,
        x_pl,
        np.log10(pl_direct["median_M_msun"]),
    )
    bt_mass = bt_direct["median_M_msun"]
    pl_fraction = pl_mass / pl_mass[0]
    bt_fraction = bt_mass / bt_mass[0]
    return x_bt, bt_fraction / pl_fraction, pl_mass, pl_fraction, bt_fraction


def make_figure(
    output: Path,
    errorbar_table: Path | None = None,
    interval_kind: str = "track-bootstrap",
) -> None:
    pl_curves = _read_csv_rows(DATA_DIR / "pl_eps_ode_q3_warren_curves.csv")
    bt_curves = _read_csv_rows(DATA_DIR / "bt_eps_ode_q3_warren_curves.csv")
    pl_data = _read_csv_rows(DATA_DIR / "pl_warren_median_mah.csv")
    bt_data = _read_csv_rows(DATA_DIR / "bt_soft_warren_median_mah.csv")
    pl_summary = _read_csv_rows(DATA_DIR / "pl_warren_selection_summary.csv")
    bt_summary = _read_csv_rows(DATA_DIR / "bt_soft_warren_selection_summary.csv")
    errorbars = _read_csv_rows(errorbar_table) if errorbar_table is not None else None

    if interval_kind == "track-bootstrap":
        table = DATA_DIR / "mah_track_bootstrap.csv" if errorbar_table is None else errorbar_table
        errorbars = _read_csv_rows(table)

    fig, (ax, ratio_ax, bt_pl_ax) = plt.subplots(
        3,
        1,
        figsize=(3.58, 4.48),
        sharex=True,
        gridspec_kw={"height_ratios": [3.85, 1.35, 1.90], "hspace": 0.09},
    )
    colors = plt.get_cmap("magma")(np.linspace(0.13, 0.76, len(TARGETS)))
    bt_over_pl_rows = []

    for target, color in zip(TARGETS, colors):
        pl_row = row_for_target(pl_summary, target)
        bt_row = row_for_target(bt_summary, target)
        pl_direct = direct_for_target(pl_data, target)
        bt_direct = direct_for_target(bt_data, target)
        pl_solved = reference_curve(pl_curves, float(pl_row["median_M0_Msun"]))
        bt_solved = reference_curve(bt_curves, float(bt_row["median_M0_Msun"]))
        ax.plot(np.log10(1.0 + pl_solved["z"]), pl_solved["M_msun"], color=color, lw=1.15, ls="--", alpha=0.90)
        ax.plot(np.log10(1.0 + bt_solved["z"]), bt_solved["M_msun"], color=color, lw=1.15, ls=":", alpha=0.95)
        if interval_kind == "halo":
            pl_mass_errors = direct_halo_interval_errors(pl_direct)
            bt_mass_errors = direct_halo_interval_errors(bt_direct)
        elif interval_kind == "track-bootstrap":
            def track_errors(model: str, direct: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
                sub = [
                    r for r in errorbars
                    if r["model"] == model and float(r["target_M0_msun"]) == target
                ]
                sub.sort(key=lambda r: float(r["z"]))
                subset = {
                    "z": _col_float(sub, "z"),
                    "median_M_msun": _col_float(sub, "median_M_msun"),
                    "n_halos": _col_int(sub, "n_halos"),
                    "n_positive_mass": _col_int(sub, "n_positive_mass"),
                    "median_bootstrap_se": _col_float(sub, "median_bootstrap_se"),
                    "normalized_bt_over_pl": np.array(
                        [float(r["normalized_bt_over_pl"]) if r["normalized_bt_over_pl"] != "" else np.nan for r in sub],
                        dtype=float,
                    ),
                    "ratio_bootstrap_se": np.array(
                        [float(r["ratio_bootstrap_se"]) if r["ratio_bootstrap_se"] != "" else np.nan for r in sub],
                        dtype=float,
                    ),
                }
                np.testing.assert_allclose(subset["z"], direct["z"], atol=1e-8)
                np.testing.assert_allclose(subset["median_M_msun"], direct["median_M_msun"])
                for count in ("n_halos", "n_positive_mass"):
                    np.testing.assert_array_equal(subset[count], direct[count])
                ax.fill_between(np.log10(1 + direct["z"]),
                                direct["p16_M_msun"], direct["p84_M_msun"],
                                facecolor=color, alpha=0.11, linewidth=0, zorder=0.8)
                return subset

            pl_stats = track_errors("PL", pl_direct)
            bt_stats = track_errors("BT_kp1", bt_direct)
            pl_mass_errors = pl_stats["median_bootstrap_se"]
            bt_mass_errors = bt_stats["median_bootstrap_se"]
        elif errorbars is not None:
            pl_mass_errors = mass_interval_errors(
                errorbars,
                "PL",
                target,
                pl_direct["z"],
                interval_kind,
            )
            bt_mass_errors = mass_interval_errors(
                errorbars,
                "BT_kp1",
                target,
                bt_direct["z"],
                interval_kind,
            )
        else:
            raise ValueError("--errorbar-table is required for bootstrap intervals")
        ax.errorbar(
            np.log10(1.0 + pl_direct["z"]),
            pl_direct["median_M_msun"],
            yerr=pl_mass_errors,
            color=color,
            ls="none",
            marker="o", markerfacecolor="none",
            markersize=3.0,
            elinewidth=0.65,
            capsize=0,
            capthick=0.65,
        )
        ax.errorbar(
            np.log10(1.0 + bt_direct["z"]),
            bt_direct["median_M_msun"],
            yerr=bt_mass_errors,
            color=color,
            ls="none",
            marker="^", markerfacecolor="none",
            markersize=3.2,
            elinewidth=0.65,
            capsize=0,
            capthick=0.65,
            alpha=0.95,
        )

        pl_ratio_x, pl_ratio, pl_reference_mass = simulation_to_reference_ratio(
            pl_direct, pl_solved
        )
        bt_ratio_x, bt_ratio, bt_reference_mass = simulation_to_reference_ratio(
            bt_direct, bt_solved
        )
        pl_ratio_errors = (
            pl_mass_errors / pl_reference_mass if pl_mass_errors is not None else None
        )
        bt_ratio_errors = (
            bt_mass_errors / bt_reference_mass if bt_mass_errors is not None else None
        )
        ratio_ax.errorbar(
            pl_ratio_x,
            pl_ratio,
            yerr=pl_ratio_errors,
            color=color,
            ls="none",
            marker="o", markerfacecolor="none",
            markersize=2.8,
            elinewidth=0.45,
            capsize=0,
            capthick=0.45,
            alpha=0.95,
        )
        ratio_ax.errorbar(
            bt_ratio_x,
            bt_ratio,
            yerr=bt_ratio_errors,
            color=color,
            ls="none",
            marker="^", markerfacecolor="none",
            markersize=3.0,
            elinewidth=0.45,
            capsize=0,
            capthick=0.45,
            alpha=0.95,
        )

        bt_pl_x, bt_pl_ratio, pl_mass, pl_fraction, bt_fraction = normalized_bt_to_pl_ratio(
            bt_direct, pl_direct
        )
        if interval_kind == "track-bootstrap":
            np.testing.assert_allclose(bt_pl_ratio, bt_stats["normalized_bt_over_pl"])
            bt_pl_ax.errorbar(bt_pl_x, bt_pl_ratio, yerr=bt_stats["ratio_bootstrap_se"],
                              fmt="none", ecolor=color, elinewidth=0.5, capsize=0, alpha=0.85)
        bt_pl_ax.plot(
            bt_pl_x,
            bt_pl_ratio,
            color=color,
            ls="none",
            marker="o",
            markersize=2.6,
            alpha=0.95,
        )
        for index, z_val in enumerate(bt_direct["z"]):
            bt_over_pl_rows.append(
                {
                    "target_M0_msun": target,
                    "z": float(z_val),
                    "log10_1_plus_z": float(bt_pl_x[index]),
                    "pl_median_M_msun_interpolated": float(pl_mass[index]),
                    "bt_median_M_msun": float(bt_direct["median_M_msun"][index]),
                    "pl_mass_fraction": float(pl_fraction[index]),
                    "bt_mass_fraction": float(bt_fraction[index]),
                    "bt_over_pl_mass_fraction": float(bt_pl_ratio[index]),
                }
            )

    fieldnames = [
        "target_M0_msun",
        "z",
        "log10_1_plus_z",
        "pl_median_M_msun_interpolated",
        "bt_median_M_msun",
        "pl_mass_fraction",
        "bt_mass_fraction",
        "bt_over_pl_mass_fraction",
    ]
    with BT_OVER_PL_OUTPUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(bt_over_pl_rows)

    ax.set_yscale("log")
    ax.set_xlim(0.0, np.log10(1.0 + Z_MAX))
    ax.set_ylim(3.5e6, 7.0e11)
    ax.set_ylabel(r"Median $M(z)\,[M_\odot]$", labelpad=8)
    format_axes(ax, grid=True)
    ax.tick_params(axis="x", top=False)

    top_ax = ax.twiny()
    top_ax.set_xlim(ax.get_xlim())
    z_ticks = (0, 1, 2, 4, 6, 8)
    top_ax.set_xticks([np.log10(1.0 + z) for z in z_ticks])
    top_ax.set_xticklabels([str(z) for z in z_ticks])
    top_ax.xaxis.set_minor_locator(NullLocator())
    top_ax.set_xlabel(r"$z$", labelpad=4)
    top_ax.tick_params(axis="x", direction="in", which="major", length=3.8, pad=3, top=True, bottom=False)

    ratio_ax.axhline(1.0, color="0.25", lw=0.75, zorder=1)
    ratio_ax.set_yscale("log")
    ratio_ax.set_ylim(0.76, 2.05)
    ratio_ax.set_yticks([0.8, 1.0, 1.5, 2.0], labels=["0.8", "1", "1.5", "2"])
    ratio_ax.yaxis.set_minor_locator(NullLocator())
    ratio_ax.set_ylabel(r"$M_{\rm sim}/M_{\rm EPS}$", labelpad=7)
    format_axes(ratio_ax, grid=True)
    plt.setp(ratio_ax.get_xticklabels(), visible=False)

    bt_pl_ax.axhline(1.0, color="0.25", lw=0.75, zorder=1)
    bt_pl_ax.set_ylim(0.68, 5.0)
    bt_pl_ax.set_yticks([1.0, 3.0, 5.0])
    bt_pl_ax.set_xlabel(r"$\log_{10}(1+z)$", labelpad=7)
    bt_pl_ax.set_ylabel(r"$f_{\rm BT}/f_{\rm PL}$", labelpad=7)
    format_axes(bt_pl_ax, grid=True)
    bt_pl_ax.tick_params(axis="x", pad=7)

    x_z6 = np.log10(1.0 + 6.0)
    for panel_ax in (ax, ratio_ax, bt_pl_ax):
        panel_ax.axvline(x_z6, color="0.45", ls="--", lw=0.8, zorder=1)
    ax.text(
        x_z6 - 0.015,
        4.2e11,
        r"$z=6$",
        ha="right",
        va="top",
        fontsize=9.0,
        color="0.35",
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 0.5},
    )

    style_handles = [
        plt.Line2D([], [], color="0.25", ls="none", marker="o", markerfacecolor="none", markersize=3.0, label="PL median"),
        plt.Line2D([], [], color="0.25", ls="none", marker="^", markerfacecolor="none", markersize=3.2, label=r"BT $k_p=1$ median"),
        plt.Line2D([], [], color="0.25", lw=1.1, ls="--", label="PL EPS ODE"),
        plt.Line2D([], [], color="0.25", lw=1.1, ls=":", label=r"BT $k_p=1$ EPS ODE"),
    ]
    bt_pl_ax.legend(
        handles=style_handles,
        loc="upper left",
        fontsize=9.2,
        labelspacing=0.24,
        handletextpad=0.42,
        handlelength=1.4,
        borderaxespad=0.38,
        frameon=True,
        framealpha=1,
        facecolor="white",
        edgecolor="none",
    )

    mass_handles = []
    for target, color in zip(TARGETS, colors):
        exponent = int(np.floor(np.log10(target)))
        coefficient = round(target / 10**exponent)
        power = "10^{%d}" % exponent
        label = "$" + (rf"{coefficient}\times" if coefficient != 1 else "") + power + "$"
        mass_handles.append(plt.Line2D([], [], color=color, lw=1.8, label=label))
    ax.legend(
        handles=mass_handles,
        title=r"$M_0\,[M_\odot]$",
        loc="lower left",
        ncol=2,
        fontsize=9.5,
        title_fontsize=10.2,
        handlelength=1.4,
        handletextpad=0.38,
        columnspacing=0.68,
        labelspacing=0.18,
        borderpad=0.18,
        borderaxespad=0.41,
        frameon=True,
        framealpha=1,
        facecolor="white",
        edgecolor="none",
    )
    fig.subplots_adjust(left=0.20, right=0.98, bottom=0.115, top=0.905)
    save_publication_figure(fig, output)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=ARTICLE_DIR / "mass-assembly-history-correa.png",
    )
    parser.add_argument(
        "--errorbar-table",
        type=Path,
        default=None,
        help="Bootstrap table; only required when --interval-kind=bootstrap.",
    )
    parser.add_argument(
        "--interval-kind",
        choices=["track-bootstrap", "bootstrap", "halo"],
        default="track-bootstrap",
        help="Show bootstrap uncertainty of the median or halo-to-halo percentiles.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    make_figure(args.output, args.errorbar_table, args.interval_kind)
    print(args.output)
