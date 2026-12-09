#!/usr/bin/env python3
from __future__ import annotations

import csv
import gc
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-codex")

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
try:
    import pandas as pd
except ImportError:
    pd = None


REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = Path("/project/tkcastrosim/HNHuang")
PROJECT = WORKSPACE / "project_big_sim"
PAPERPLOT = PROJECT / "analysis/_used_by_article_nonlinear_evolution_pps/paperplot"
HM_DIR = PAPERPLOT / "halfmass_redshift"
PAPER_DIR = PROJECT / "papers/article_nonlinear_evolution_pps"
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))
TOOLS_DIR = WORKSPACE / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from cosmology_plot_style import (  # noqa: E402
    MODEL_COLORS,
    apply_journal_style,
    sparse_errorbar,
    format_axes,
    mark_pivot_masses,
    save_publication_figure,
)


DATA_DIR = HM_DIR / "data/same_trackid_no_envelope"
FIG_DIR = HM_DIR / "figures"
PAPERPLOT_FIG_DIR = PAPERPLOT / "figures"
OUT_POINTS = DATA_DIR / "same_trackid_no_envelope_points.csv"
OUT_SUMMARY = DATA_DIR / "same_trackid_no_envelope_summary.csv"
OUT_FIG = FIG_DIR / "halfmass-redshift-trackid-no-envelope.png"
OUT_CANONICAL = PAPERPLOT_FIG_DIR / "halfmass-redshift-trackid-no-envelope.png"
OUT_PAPER = PAPER_DIR / "halfmass-redshift-trackid-no-envelope.png"
LOCAL_PUBLIC_POINTS = REPO_ROOT / "public_data/figure_data/halfmass_redshift/same_trackid_no_envelope_points.csv"
LOCAL_PUBLIC_SUMMARY = REPO_ROOT / "public_data/figure_data/halfmass_redshift/same_trackid_no_envelope_summary.csv"
LOCAL_OUT_FIG = REPO_ROOT / "halfmass-redshift-trackid-no-envelope.png"
PORTABLE_OUTPUT_PATH = Path(os.environ.get("HALFMASS_OUTPUT_PATH", LOCAL_OUT_FIG))

SNAPS = [f"{i:04d}" for i in range(21, 57)]
MASS_EDGES_CODE = np.logspace(-2.0, 2.0, 21)
MASS_UNIT_MSUN = 1.0e10
MAIN_PARTICLE_MASS_MSUN = 1.89e6
N20_MASS_MSUN = 20.0 * MAIN_PARTICLE_MASS_MSUN
N100_MASS_MSUN = 100.0 * MAIN_PARTICLE_MASS_MSUN
MIN_HALOS = 20

MODELS = {
    "PL": {
        "label": "PL",
        "color": MODEL_COLORS["PL"],
        "marker": "o",
        "dir": PROJECT / "data/PL/PL_25_1024/SOAP_full_000_056/simulation_test/SOAP_uncompressed/HBTplus",
    },
    "BT_soft": {
        "label": r"BT $k_p=1$",
        "color": MODEL_COLORS["BT1"],
        "marker": "^",
        "dir": PROJECT
        / "data/bluetilted/kp_1_ms_1.5_25_1024/SOAP_full_000_056/simulation_test/SOAP_uncompressed/HBTplus",
    },
    "BT_deep": {
        "label": r"BT $k_p=10$",
        "color": MODEL_COLORS["BT10"],
        "marker": "s",
        "dir": PROJECT
        / "data/bluetilted/kp_10_ms_1.5_25_1024/SOAP_full_000_056/simulation_test/SOAP_uncompressed/HBTplus",
    },
}


def literature_zhalf(m_msun: np.ndarray, *, a0: float, beta: float, h_fit: float) -> np.ndarray:
    return a0 * (np.asarray(m_msun, dtype=float) * h_fit / 1.0e10) ** beta - 1.0


def bk09_original(m_msun: np.ndarray) -> np.ndarray:
    return literature_zhalf(m_msun, a0=2.89, beta=-0.0563, h_fit=0.73)


def coco_hellwing16(m_msun: np.ndarray) -> np.ndarray:
    return literature_zhalf(m_msun, a0=2.77, beta=-0.0765, h_fit=0.704)


def read_catalog(model_dir: Path, snap: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with h5py.File(model_dir / f"halo_properties_{snap}.hdf5", "r") as handle:
        track = handle["InputHalos/HBTplus/TrackId"][...].astype(np.uint64)
        mass = handle["InputHalos/FOF/Masses"][...].astype(np.float64)
        size = handle["InputHalos/FOF/Sizes"][...].astype(np.float64)
    return track, mass, size


def load_redshift(model_dir: Path) -> np.ndarray:
    redshift = []
    for snap in SNAPS:
        with h5py.File(model_dir / f"halo_properties_{snap}.hdf5", "r") as handle:
            z = float(np.asarray(handle["Header"].attrs["Redshift"]).reshape(-1)[0])
        redshift.append(0.0 if abs(z) < 1.0e-12 else z)
    return np.array(redshift, dtype=np.float64)


def estimate_particle_mass(mass: np.ndarray, size: np.ndarray) -> float:
    ok = np.isfinite(mass) & np.isfinite(size) & (mass > 0.0) & (size > 0.0)
    return float(np.median(mass[ok] / size[ok]))


def correct_mass(mass: np.ndarray, particle_mass: float) -> np.ndarray:
    corrected = np.full_like(mass, np.nan, dtype=np.float64)
    ok = np.isfinite(mass) & (mass > 0.0)
    corrected[ok] = mass[ok] - mass[ok] * (mass[ok] / particle_mass) ** (-0.6)
    return corrected


def zhalf_raw_adjacent(history: np.ndarray, final_mass: np.ndarray, redshift: np.ndarray) -> np.ndarray:
    """Half-mass redshift from raw adjacent same-TrackId FOF detections.

    No gap filling and no cumulative envelope are applied. A halo is measurable
    only when two adjacent snapshots both have finite FOF masses and bracket
    M0/2 with an increasing mass step.
    """

    out = np.full(history.shape[0], np.nan, dtype=np.float64)
    threshold = final_mass / 2.0
    finite_threshold = np.isfinite(threshold) & (threshold > 0.0)
    left = history[:, :-1]
    right = history[:, 1:]
    adjacent = np.isfinite(left) & np.isfinite(right)
    crosses = (
        finite_threshold[:, None]
        & adjacent
        & (left <= threshold[:, None])
        & (threshold[:, None] <= right)
        & (right > left)
    )
    rows = np.nonzero(crosses.any(axis=1))[0]
    if len(rows) == 0:
        return out
    idx = np.argmax(crosses, axis=1)[rows]
    z0 = redshift[idx]
    z1 = redshift[idx + 1]
    m0 = left[rows, idx]
    m1 = right[rows, idx]
    out[rows] = z0 + (z1 - z0) * (threshold[rows] - m0) / (m1 - m0)
    return out


def model_points(model: str, info: dict) -> pd.DataFrame:
    cache = DATA_DIR / f"{model}_same_trackid_no_envelope_points.csv"
    if cache.exists():
        print(model, "using cache", cache, flush=True)
        return pd.read_csv(cache)

    model_dir = info["dir"]
    redshift = load_redshift(model_dir)
    track56, mass56_raw, size56 = read_catalog(model_dir, "0056")
    particle_mass = estimate_particle_mass(mass56_raw, size56)
    mass56 = correct_mass(mass56_raw, particle_mass)
    final_ok = (
        np.isfinite(mass56)
        & (mass56 >= MASS_EDGES_CODE[0])
        & (mass56 <= MASS_EDGES_CODE[-1])
        & np.isfinite(size56)
        & (size56 > 0.0)
    )
    selected_track = track56[final_ok]
    selected_mass = mass56[final_ok]
    selected_size = size56[final_ok]
    n_final = len(selected_track)
    print(model, "selected", n_final, "particle_mass", f"{particle_mass:.6e}", flush=True)

    order = np.argsort(selected_track)
    keys = selected_track[order]
    history = np.full((n_final, len(SNAPS)), np.nan, dtype=np.float32)
    present = np.zeros((n_final, len(SNAPS)), dtype=bool)

    for col, snap in enumerate(SNAPS):
        track, mass_raw, _ = read_catalog(model_dir, snap)
        mass = correct_mass(mass_raw, particle_mass)
        pos = np.searchsorted(keys, track)
        in_range = pos < len(keys)
        hit = np.zeros(len(track), dtype=bool)
        hit[in_range] = keys[pos[in_range]] == track[in_range]
        if np.any(hit):
            rows = order[pos[hit]]
            values = mass[hit]
            finite = np.isfinite(values)
            history[rows[finite], col] = values[finite].astype(np.float32)
            present[rows[finite], col] = True
        print(model, snap, int(present[:, col].sum()), flush=True)

    zhalf = zhalf_raw_adjacent(history.astype(np.float64), selected_mass, redshift)
    finite = np.isfinite(zhalf)
    bin_index = np.digitize(selected_mass, MASS_EDGES_CODE) - 1

    rows = []
    for bin_id, (left, right) in enumerate(zip(MASS_EDGES_CODE[:-1], MASS_EDGES_CODE[1:]), start=1):
        in_bin = bin_index == bin_id - 1
        use = finite & in_bin
        if np.count_nonzero(use) < MIN_HALOS:
            continue
        zvals = zhalf[use]
        mvals = selected_mass[use] * MASS_UNIT_MSUN
        rows.append(
            {
                "model": model,
                "label": info["label"],
                "method": "sameTrackId_rawAdjacent_noGap_noEnvelope_warrenFOF",
                "mass_bin": bin_id,
                "left_msun": left * MASS_UNIT_MSUN,
                "right_msun": right * MASS_UNIT_MSUN,
                "M0_mean_msun": float(np.mean(mvals)),
                "M0_geomean_msun": float(10.0 ** np.mean(np.log10(mvals))),
                "n_halos_total": int(np.count_nonzero(in_bin)),
                "n_halos": int(np.count_nonzero(use)),
                "selected_fraction": float(np.count_nonzero(use) / np.count_nonzero(in_bin)),
                "zhalf": float(np.mean(zvals)),
                "zhalf_median": float(np.median(zvals)),
                "zhalf_q16": float(np.nanpercentile(zvals, 16)),
                "zhalf_q84": float(np.nanpercentile(zvals, 84)),
                "size0_median": float(np.median(selected_size[use])),
                "particle_mass_code": particle_mass,
            }
        )

    points = pd.DataFrame(rows)
    points["z_bk09_original"] = bk09_original(points["M0_mean_msun"].to_numpy())
    points["z_coco_hellwing16"] = coco_hellwing16(points["M0_mean_msun"].to_numpy())
    points["dz_bk09_original"] = points["zhalf"] - points["z_bk09_original"]
    points["dz_coco_hellwing16"] = points["zhalf"] - points["z_coco_hellwing16"]
    points.to_csv(cache, index=False)
    del history, present
    gc.collect()
    print(model, "wrote cache", cache, flush=True)
    return points


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def summarize_rows(rows_in: list[dict[str, str]]) -> list[dict[str, object]]:
    by_model: dict[str, list[dict[str, str]]] = {}
    for row in rows_in:
        by_model.setdefault(row["model"], []).append(row)
    summary_rows: list[dict[str, object]] = []
    for model, sub in by_model.items():
        m0 = np.array([float(r["M0_mean_msun"]) for r in sub], dtype=float)
        n_halos = np.array([int(float(r["n_halos"])) for r in sub], dtype=int)
        n_total = np.array([int(float(r["n_halos_total"])) for r in sub], dtype=int)
        low_mask = m0 < 1.0e9
        res_mask = m0 >= 1.0e9
        for fit, col in [
            ("BK09 original", "dz_bk09_original"),
            ("COCO/Hellwing16", "dz_coco_hellwing16"),
        ]:
            vals = np.array([float(r[col]) for r in sub], dtype=float)
            summary_rows.append(
                {
                    "model": model,
                    "dataset": "sameTrackId_rawAdjacent_noGap_noEnvelope_warrenFOF",
                    "fit": fit,
                    "n_bins": len(sub),
                    "n_halos": int(n_halos.sum()),
                    "n_halos_total": int(n_total.sum()),
                    "selected_fraction": float(n_halos.sum() / n_total.sum()),
                    "mean_dz": float(vals.mean()),
                    "mae_dz": float(np.abs(vals).mean()),
                    "rms_dz": float(np.sqrt(np.mean(vals**2))),
                    "low_mass_n_bins_M_lt_1e9": int(low_mask.sum()),
                    "low_mass_mean_dz_M_lt_1e9": float(vals[low_mask].mean()) if np.any(low_mask) else np.nan,
                    "low_mass_mae_dz_M_lt_1e9": float(np.abs(vals[low_mask]).mean()) if np.any(low_mask) else np.nan,
                    "resolved_n_bins_M_ge_1e9": int(res_mask.sum()),
                    "resolved_mean_dz_M_ge_1e9": float(vals[res_mask].mean()) if np.any(res_mask) else np.nan,
                    "resolved_mae_dz_M_ge_1e9": float(np.abs(vals[res_mask]).mean()) if np.any(res_mask) else np.nan,
                    "resolved_max_abs_dz_M_ge_1e9": float(np.abs(vals[res_mask]).max()) if np.any(res_mask) else np.nan,
                }
            )
    return summary_rows


def summarize(points: "pd.DataFrame"):
    return pd.DataFrame(summarize_rows(points.to_dict(orient="records")))


def plot_from_rows(point_rows: list[dict[str, str]], output_path: Path = OUT_FIG) -> None:
    apply_journal_style(base_fontsize=8.8)
    fig, (ax, ratio_ax) = plt.subplots(
        2, 1, figsize=(3.55, 3.12), sharex=True,
        gridspec_kw={"height_ratios": [3.05, 1.0], "hspace": 0.08},
    )
    mgrid = np.logspace(8, 12, 300)
    for axis in (ax, ratio_ax):
        axis.axvspan(N20_MASS_MSUN, N100_MASS_MSUN, color="0.82", alpha=0.24, lw=0, zorder=0)
        axis.axvline(N100_MASS_MSUN, color="0.45", ls="--", lw=0.8, zorder=1)
    ratio_ax.axhline(1.0, color="0.45", lw=0.8, ls=":", zorder=1)
    bk09, = ax.plot(mgrid, bk09_original(mgrid), color="0.38", lw=1.3, ls="-.", label="BK09")
    coco, = ax.plot(mgrid, coco_hellwing16(mgrid), color="0.58", lw=1.3, ls="--", label="COCO/H16")

    error_rows = _read_csv_rows(LOCAL_PUBLIC_POINTS.with_name("same_trackid_bootstrap.csv"))
    handles = []
    pl_by_bin = {
        int(float(r["mass_bin"])): r
        for r in point_rows
        if r["model"] == "PL"
    }
    for model, info in MODELS.items():
        sub = sorted(
            (r for r in point_rows if r["model"] == model),
            key=lambda r: float(r["M0_mean_msun"]),
        )
        model_errors = {
            int(float(r["mass_bin"])): r
            for r in error_rows
            if r["model"] == model
        }
        if len(model_errors) != sum(1 for r in error_rows if r["model"] == model):
            raise ValueError(f"{model}: duplicate mass_bin in bootstrap table")
        mass_bins = [int(float(r["mass_bin"])) for r in sub]
        m0_mean = np.array([float(r["M0_mean_msun"]) for r in sub], dtype=float)
        zhalf = np.array([float(r["zhalf"]) for r in sub], dtype=float)
        q16 = np.array([float(r["zhalf_q16"]) for r in sub], dtype=float)
        q84 = np.array([float(r["zhalf_q84"]) for r in sub], dtype=float)
        n_halos = np.array([int(float(r["n_halos"])) for r in sub], dtype=int)
        matched_mean = np.array([float(model_errors[b]["mean_zhalf"]) for b in mass_bins], dtype=float)
        matched_nh = np.array([int(float(model_errors[b]["n_halos"])) for b in mass_bins], dtype=int)
        matched_se = np.array([float(model_errors[b]["mean_se"]) for b in mass_bins], dtype=float)
        if not np.allclose(zhalf, matched_mean, rtol=1e-10, atol=0) or not np.array_equal(n_halos, matched_nh):
            raise ValueError(f"{model}: bootstrap sample does not match the plotted means")
        ax.fill_between(m0_mean, q16, q84, facecolor=info["color"],
                        alpha=0.14, edgecolor="none", zorder=0.8)
        handle = sparse_errorbar(
            ax,
            m0_mean,
            zhalf,
            yerr=matched_se,
            show_caps=True,
            capsize=1.25,
            fmt=info["marker"] + "-",
            color=info["color"],
            alpha=0.95,
            markerfacecolor="white",
            markeredgewidth=0.75,
            linewidth=1.15,
            label=info["label"],
            zorder=3,
        )
        handles.append(handle)
        if model != "PL":
            common = []
            for r in sub:
                b = int(float(r["mass_bin"]))
                if b not in pl_by_bin:
                    continue
                pr = pl_by_bin[b]
                for edge in ("left_msun", "right_msun"):
                    if not np.isclose(float(r[edge]), float(pr[edge]), rtol=1e-12, atol=0):
                        raise ValueError(f"{model} and PL have different half-mass bin edges")
                z_bt = float(r["zhalf"])
                z_pl = float(pr["zhalf"])
                if np.isfinite(z_bt) and np.isfinite(z_pl) and z_pl > 0:
                    common.append((b, float(r["left_msun"]), float(r["right_msun"]), z_bt, z_pl))
            cbins = [c[0] for c in common]
            bin_centres = np.array([np.sqrt(c[1] * c[2]) for c in common], dtype=float)
            ratio = np.array([c[3] / c[4] for c in common], dtype=float)
            matched_ratio = np.array([float(model_errors[b]["ratio"]) for b in cbins], dtype=float)
            matched_rse = np.array([float(model_errors[b]["ratio_se"]) for b in cbins], dtype=float)
            if not np.allclose(ratio, matched_ratio, rtol=1e-10, atol=0):
                raise ValueError(f"{model}: bootstrap measurements do not match the plotted ratios")
            ratio_ax.errorbar(bin_centres, ratio, yerr=matched_rse,
                              fmt=info["marker"] + "-", color=info["color"], lw=1.1,
                              ms=2.8, mfc="white", mew=0.75,
                              elinewidth=0.55, capsize=1.25, label=info["label"])

    ax.set(xscale="log", xlim=(9.0e7, 1.2e12), ylabel=r"$z_{1/2}$")
    ax.set_ylim(bottom=0)
    ax.tick_params(labelbottom=False)
    ratio_ax.set(xlabel=r"$M_{\rm FOF}(z=0)\,[M_\odot]$", ylabel="BT/PL")
    ratio_ax.set_yticks([1.0, 1.5, 2.0])
    for axis in (ax, ratio_ax):
        format_axes(axis, grid=True)
        axis.set_axisbelow(True)
    mark_pivot_masses(ax, annotate=True, label_y=0.92, fontsize=7.8)
    mark_pivot_masses(ratio_ax, annotate=False)
    ax.legend(handles=handles + [bk09, coco], loc="upper right", fontsize=7.2,
              labelspacing=0.25, handletextpad=0.45)
    save_publication_figure(fig, output_path)


def plot(points: "pd.DataFrame", output_path: Path = OUT_FIG) -> None:
    plot_from_rows(points.to_dict(orient="records"), output_path)


def main() -> None:
    if LOCAL_PUBLIC_POINTS.exists() and os.environ.get("HALFMASS_USE_CATALOG", "0") != "1":
        point_rows = _read_csv_rows(LOCAL_PUBLIC_POINTS)
        summary_rows = summarize_rows(point_rows)
        with LOCAL_PUBLIC_SUMMARY.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0].keys()))
            writer.writeheader()
            writer.writerows(summary_rows)
        plot_from_rows(point_rows, PORTABLE_OUTPUT_PATH)
        print(PORTABLE_OUTPUT_PATH)
        print(LOCAL_PUBLIC_SUMMARY)
        return

    if not all(info["dir"].exists() for info in MODELS.values()):
        if not LOCAL_PUBLIC_POINTS.exists():
            raise FileNotFoundError(
                "Neither the original HDF5 catalogs nor the public half-mass CSV are available."
            )
        points = pd.read_csv(LOCAL_PUBLIC_POINTS)
        plot(points, LOCAL_OUT_FIG)
        print(LOCAL_OUT_FIG)
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    PAPERPLOT_FIG_DIR.mkdir(parents=True, exist_ok=True)
    all_points = []
    for model, info in MODELS.items():
        all_points.append(model_points(model, info))
        gc.collect()
    points = pd.concat(all_points, ignore_index=True)
    summary = summarize(points)
    points.to_csv(OUT_POINTS, index=False)
    summary.to_csv(OUT_SUMMARY, index=False)
    plot(points)
    shutil.copyfile(OUT_FIG, OUT_CANONICAL)
    shutil.copyfile(OUT_FIG, OUT_PAPER)
    print(OUT_FIG)
    print(OUT_CANONICAL)
    print(OUT_PAPER)
    print(OUT_POINTS)
    print(OUT_SUMMARY)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
