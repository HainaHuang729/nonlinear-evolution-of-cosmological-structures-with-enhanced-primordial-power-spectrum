"""Standalone Bocquet16 M200c halo mass function plot.

This script reads SOAP SO/200_crit halo masses and compares them with the
Bocquet et al. (2016) mass function using the corresponding PL/BT power
spectra. It writes only to the HALOMASS plot directory.
"""

import csv
import os
import shutil
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
ARTICLE_ANALYSIS_ROOT = SCRIPT_DIR.parent
ARTICLE_ROOT = next((p for p in SCRIPT_DIR.parents if (p / "main.tex").exists()), SCRIPT_DIR.parents[2])


def find_project_root(script_dir):
    for parent in script_dir.parents:
        if (parent / "data").exists() and (parent / "software" / "colossus").exists():
            return parent
    return script_dir.parents[2]


PROJECT_ROOT = find_project_root(SCRIPT_DIR)
WORKSPACE_ROOT = PROJECT_ROOT
COLOSSUS_ROOT = PROJECT_ROOT / "software" / "colossus"


def colossus_has_project_models():
    try:
        from colossus.cosmology import power_spectrum as colossus_power_spectrum
    except Exception:
        return False
    required = {"eisenstein98_pl", "eisenstein98_bt", "eisenstein98_bt_soft"}
    return required.issubset(colossus_power_spectrum.models)


if not colossus_has_project_models() and COLOSSUS_ROOT.exists() and str(COLOSSUS_ROOT) not in sys.path:
    sys.path.insert(0, str(COLOSSUS_ROOT))

import h5py
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.legend_handler import HandlerTuple
from matplotlib.ticker import FixedLocator, FuncFormatter, LogFormatterMathtext, LogLocator, NullFormatter
from colossus import settings
from colossus.cosmology import cosmology
from colossus.lss import mass_function


STYLE_CANDIDATES = list(SCRIPT_DIR.parents) + [
    PROJECT_ROOT / "papers" / "article_nonlinear_evolution_pps" / "public_data" / "scripts"
]
STYLE_ROOT = next(
    (p for p in STYLE_CANDIDATES if (p / "cosmology_plot_style.py").exists()),
    WORKSPACE_ROOT,
)
if str(STYLE_ROOT) not in sys.path:
    sys.path.insert(0, str(STYLE_ROOT))

from cosmology_plot_style import (  # noqa: E402
    MODEL_COLORS,
    apply_journal_style,
    format_axes,
    format_redshift,
    mark_pivot_masses,
    panel_label,
    poisson_asym_errors,
    poisson_ratio_asym_errors,
    save_publication_figure,
)


settings.BASE_DIR = os.environ.get(
    "COLOSSUS_CACHE_DIR", str(SCRIPT_DIR / "colossus_cache_bocquet16_m200c")
)

DATA_ROOT = PROJECT_ROOT / "data"
PUBLIC_POINTS_PATH = ARTICLE_ROOT / "public_data" / "figure_data" / "m200c_hmf" / "m200c_bocquet16_hmf_points.csv"
OUTPUT_PATH = ARTICLE_ROOT / "mass-function-m200c-bocquet16.png"
PAPERPLOT_OUTPUT_PATH = OUTPUT_PATH
CACHE_DIR = SCRIPT_DIR / "output" / "m200c_bocquet16_lowhigh_cache"

H = 0.6736
MASS_UNIT_MSUN = 1.0e10
MAIN_PARTICLE_MASS_MSUN = 1.89e6
NPART_MIN = 100
M200C_COMPLETE_MIN_MSUN = 2.0e8
SNAPSHOTS = ["0056", "0040", "0032", "0030", "0027", "0024"]
PANEL_COLUMNS = 3
MASS_BINS_MSUN = 10 ** np.arange(8.0, 13.85, 0.15)
THEORY_MASS_MSUN = 10 ** np.linspace(8.0, 13.8, 400)
HMF_X_MAJOR_TICKS = 10.0 ** np.arange(8, 12)
HMF_RATIO_TICK_POOL = np.array([0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 500.0, 1000.0])
BT_PL_LABEL_TICKS = np.array([0.1, 1.0, 10.0, 1000.0])
HMF_RESIDUAL_LINTHRESH = 0.1
HMF_RESIDUAL_TICK_POOL = np.array(
    [-100.0, -30.0, -10.0, -3.0, -1.0, -0.3, -0.1, 0.0, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]
)
PUBLIC_MODEL_MAP = {"PL": "PL", "BT_soft": "BT_soft", "BT_deep": "BT_deep", "BTKP1": "BT_soft", "BTKP10": "BT_deep"}

MODELS = {
    "PL": {
        "label": "PL",
        "template": DATA_ROOT
        / "PL/PL_25_1024/SOAP_full_000_056/simulation_test/SOAP_uncompressed/HBTplus/halo_properties_{snap}.hdf5",
        "ps_model": "eisenstein98_pl",
        "color": MODEL_COLORS["PL"],
        "marker": "o",
        "linestyle": "-",
    },
    "BT_soft": {
        "label": r"BT $k_p=1$",
        "template": DATA_ROOT
        / "bluetilted/kp_1_ms_1.5_25_1024/SOAP_full_000_056/simulation_test/SOAP_uncompressed/HBTplus/halo_properties_{snap}.hdf5",
        "ps_model": "eisenstein98_bt",
        "color": MODEL_COLORS["BT1"],
        "marker": "^",
        "linestyle": "--",
    },
    "BT_deep": {
        "label": r"BT $k_p=10$",
        "template": DATA_ROOT
        / "bluetilted/kp_10_ms_1.5_25_1024/SOAP_full_000_056/simulation_test/SOAP_uncompressed/HBTplus/halo_properties_{snap}.hdf5",
        "ps_model": "eisenstein98_bt_soft",
        "color": MODEL_COLORS["BT10"],
        "marker": "s",
        "linestyle": "-.",
    },
}


def setup_cosmology():
    cosmo = cosmology.setCosmology(
        "bocquet16_m200c_hmf",
        {
            "flat": True,
            "H0": 100.0 * H,
            "Om0": 0.3153,
            "Ob0": 0.0493,
            "sigma8": 0.8111,
            "ns": 0.9649,
            "relspecies": False,
            "persistence": "",
        },
    )
    cosmo.k_Pk_Nbins = [10, 30, 60, 600, 10]
    return cosmo


def _load_tabulated_ps_for_b16():
    """Load public input linear spectra normalized to SIGMA8 for portable B16 fallback."""
    ps_csv = ARTICLE_ROOT / "public_data" / "figure_data" / "input_power_spectra" / "input_power_spectra.csv"
    with ps_csv.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    tabs = {}
    for ps_key, csv_mod in (("eisenstein98_pl", "PL"), ("eisenstein98_bt", "BT_soft"), ("eisenstein98_bt_soft", "BT_deep")):
        pts = sorted((float(r["k_hMpc"]), float(r["P_k_Mpc_over_h_cubed"])) for r in rows if r["model"] == csv_mod)
        k = np.array([p[0] for p in pts], dtype=np.float64)
        p = np.array([p[1] for p in pts], dtype=np.float64)
        x8 = 8.0 * k
        w8 = np.where(x8 < 1e-4, 1.0 - x8**2 / 10.0, 3.0 * (np.sin(x8) - x8 * np.cos(x8)) / x8**3)
        trapz = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
        s8_2 = float(trapz(k**3 * p * w8**2 / (2.0 * np.pi**2), np.log(k)))
        tabs[ps_key] = (k, p * (0.8111**2 / s8_2))
    return tabs


_B16_PS_TABS = None


def _flat_lcdm_growth(z):
    from scipy.integrate import quad
    om0, ol0 = 0.3153, 0.6847
    def _u(zz):
        e = np.sqrt(om0 * (1.0 + zz) ** 3 + ol0)
        val, _ = quad(lambda zp: (1.0 + zp) / (om0 * (1.0 + zp) ** 3 + ol0) ** 1.5, zz, np.inf, epsrel=1e-10)
        return e * val
    return _u(float(z)) / _u(0.0)


def _fallback_bocquet16_theory(redshift, ps_model):
    global _B16_PS_TABS
    if _B16_PS_TABS is None:
        _B16_PS_TABS = _load_tabulated_ps_for_b16()
    k, p = _B16_PS_TABS[ps_model]
    d_z = _flat_lcdm_growth(redshift)
    om0, ol0 = 0.3153, 0.6847
    rho_m0_h2 = 2.77536627e11 * om0
    m_msun = THEORY_MASS_MSUN
    r_hmpc = (3.0 * (m_msun * H) / (4.0 * np.pi * rho_m0_h2)) ** (1.0 / 3.0)
    x = np.outer(r_hmpc, k)
    w = np.where(x < 1e-3, 1.0 - x**2 / 10.0 + x**4 / 280.0, 3.0 * (np.sin(x) - x * np.cos(x)) / x**3)
    trapz = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
    sigma = np.sqrt(trapz(k**3 * p * w**2 / (2.0 * np.pi**2), np.log(k), axis=-1)) * d_z
    dlnsinv_dlnm = -np.gradient(np.log(sigma), np.log(r_hmpc)) / 3.0

    zp1 = redshift + 1.0
    a_amp = 0.222 * zp1**0.269
    a_slope = 1.71 * zp1**0.321
    b_scale = 2.24 * zp1 ** (-0.621)
    c_cut = 1.46 * zp1 ** (-0.153)
    f_b16 = a_amp * ((sigma / b_scale) ** (-a_slope) + 1.0) * np.exp(-c_cut / sigma**2)

    om_z = om0 * zp1**3 / (om0 * zp1**3 + ol0)
    gamma0 = 3.54e-2 + om_z**0.09
    gamma1 = 4.56e-2 + 2.68e-2 / om_z
    gamma2 = 0.721 + 3.50e-2 / om_z
    gamma3 = 0.628 + 0.164 / om_z
    delta0 = -1.67e-2 + 2.18e-2 * om_z
    delta1 = 6.52e-3 - 6.86e-3 * om_z
    gamma = gamma0 + gamma1 * np.exp(-((gamma2 - redshift) / gamma3) ** 2)
    delta = delta0 + delta1 * redshift
    f_b16 = f_b16 * (gamma + delta * np.log(m_msun))
    return m_msun, (rho_m0_h2 * H**2 / m_msun) * f_b16 * np.abs(dlnsinv_dlnm)


def set_hmf_x_ticks(ax):
    ax.xaxis.set_major_locator(FixedLocator(HMF_X_MAJOR_TICKS))
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.xaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10) * 0.1, numticks=100))
    ax.xaxis.set_minor_formatter(NullFormatter())


def set_hmf_log_ticks(ax, *, y_decades):
    set_hmf_x_ticks(ax)
    y_ticks = 10.0 ** np.arange(y_decades[0], y_decades[1] + 1)
    if y_ticks.size > 5:
        keep = np.linspace(0, y_ticks.size - 1, 5).round().astype(int)
        y_ticks = y_ticks[np.unique(keep)]
    ax.yaxis.set_major_locator(FixedLocator(y_ticks))
    ax.yaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.yaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10) * 0.1, numticks=100))
    ax.yaxis.set_minor_formatter(NullFormatter())


def ratio_tick_label(value, _pos):
    if value <= 0 or not np.isfinite(value):
        return ""
    exponent = np.log10(value)
    rounded = int(np.rint(exponent))
    if np.isclose(exponent, rounded, atol=1.0e-10):
        return rf"$10^{{{rounded}}}$"
    return f"{value:g}"


def set_hmf_ratio_ticks(ax, *, ratio_ticks=None):
    set_hmf_x_ticks(ax)
    ymin, ymax = ax.get_ylim()
    if ratio_ticks is None:
        ratio_ticks = HMF_RATIO_TICK_POOL
    y_ticks = ratio_ticks[(ratio_ticks >= ymin) & (ratio_ticks <= ymax)]
    if len(y_ticks) >= 2:
        ax.yaxis.set_major_locator(FixedLocator(y_ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(ratio_tick_label))
    ax.yaxis.set_minor_locator(LogLocator(base=10, subs=(2, 5), numticks=20))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.tick_params(axis="y", which="major", labelsize=11.0, pad=2.0)
    for tick_label in ax.get_yticklabels():
        tick_label.set_verticalalignment("center")


def residual_ylim(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return -0.3, 0.3
    lower = min(-1.2 * HMF_RESIDUAL_LINTHRESH, 1.08 * float(values.min()))
    upper = max(1.2 * HMF_RESIDUAL_LINTHRESH, 1.08 * float(values.max()))
    return lower, upper


def set_hmf_residual_ticks(ax):
    set_hmf_x_ticks(ax)
    ymin, ymax = ax.get_ylim()
    pool = np.array([-10.0, -1.0, -0.1, 0.0, 0.1, 1.0, 10.0])
    ticks = pool[(pool >= ymin) & (pool <= ymax)]
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:g}"))
    ax.tick_params(axis="y", which="major", labelsize=9.5, pad=2.0)


def apply_completeness_cut(centers, hmf, err):
    complete = centers >= M200C_COMPLETE_MIN_MSUN
    return centers[complete], hmf[complete], err[complete]


def mark_m200c_resolution(ax, annotate=False):
    """Mark the low-mass region below the plotted M200c completeness cut."""
    ax.axvspan(1.0e8, M200C_COMPLETE_MIN_MSUN, color="0.82", alpha=0.22, lw=0, zorder=0)
    ax.axvline(M200C_COMPLETE_MIN_MSUN, color="0.35", linestyle="--", linewidth=0.85, alpha=0.9, zorder=1)
    if annotate:
        ax.text(
            0.12,
            0.84,
            r"$N_{\rm DM}\lesssim100$",
            transform=ax.transAxes,
            ha="left",
            va="center",
            fontsize=7.0,
            color="0.35",
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.88, "pad": 0.8},
        )


def load_m200c_hmf_catalog(path, chunk_size=500_000, progress_label=None):
    with h5py.File(path, "r") as f:
        group = f["SO"]["200_crit"]
        mass_ds = group["TotalMass"]
        npart_ds = group["NumberOfDarkMatterParticles"]
        redshift = float(np.asarray(f["Header"].attrs["Redshift"]).flat[0])
        box_size_mpc = float(np.asarray(f["Header"].attrs["BoxSize"]).flat[0])

        counts = np.zeros(len(MASS_BINS_MSUN) - 1, dtype=np.float64)
        n_kept = 0
        n_total = len(mass_ds)
        for start in range(0, n_total, chunk_size):
            if progress_label and start and start % 1_000_000 == 0:
                print(f"{progress_label}: processed {start}/{n_total} M200c rows", flush=True)
            stop = min(start + chunk_size, n_total)
            mass_msun = np.asarray(mass_ds[start:stop], dtype=np.float64) * MASS_UNIT_MSUN
            npart = np.asarray(npart_ds[start:stop], dtype=np.int64)
            valid = np.isfinite(mass_msun) & (mass_msun > 0.0) & (npart >= NPART_MIN)
            n_kept += int(np.count_nonzero(valid))
            if np.any(valid):
                counts += np.histogram(mass_msun[valid], bins=MASS_BINS_MSUN)[0]

    redshift = 0.0 if abs(redshift) < 1.0e-8 else redshift
    dlnm = np.diff(np.log(MASS_BINS_MSUN))
    volume = box_size_mpc**3
    dndlnm = counts / (volume * dlnm)
    err = np.sqrt(counts) / (volume * dlnm)
    centers = np.sqrt(MASS_BINS_MSUN[:-1] * MASS_BINS_MSUN[1:])
    valid_bins = counts > 0
    centers, dndlnm, err = apply_completeness_cut(
        centers[valid_bins], dndlnm[valid_bins], err[valid_bins]
    )
    return centers, dndlnm, err, redshift, box_size_mpc, n_kept, n_total


def binned_hmf_dndlnm(mass_msun, box_size_mpc):
    counts, edges = np.histogram(mass_msun, bins=MASS_BINS_MSUN)
    dlnm = np.diff(np.log(edges))
    volume = box_size_mpc**3
    dndlnm = counts / (volume * dlnm)
    err = np.sqrt(counts) / (volume * dlnm)
    centers = np.sqrt(edges[:-1] * edges[1:])
    valid = counts > 0
    return centers[valid], dndlnm[valid], err[valid]


def bocquet16_theory(redshift, ps_model):
    if not colossus_has_project_models():
        return _fallback_bocquet16_theory(redshift, ps_model)
    mass_msun_h = THEORY_MASS_MSUN * H
    hmf_h3 = mass_function.massFunction(
        mass_msun_h,
        redshift,
        mdef="200c",
        model="bocquet16",
        q_out="dndlnM",
        ps_args={"model": ps_model},
        hydro=False,
    )
    return THEORY_MASS_MSUN, hmf_h3 * H**3


def interpolate_ratio(sim_mass, sim_hmf, sim_err, theory_mass, theory_hmf, sim_err_lo=None, sim_err_hi=None):
    finite = np.isfinite(theory_hmf) & (theory_hmf > 0.0)
    theory_at_sim = 10 ** np.interp(
        np.log10(sim_mass),
        np.log10(theory_mass[finite]),
        np.log10(theory_hmf[finite]),
        left=np.nan,
        right=np.nan,
    )
    valid = np.isfinite(theory_at_sim) & (theory_at_sim > 0.0)
    if sim_err_lo is not None and sim_err_hi is not None:
        return (
            sim_mass[valid],
            sim_hmf[valid] / theory_at_sim[valid],
            sim_err_lo[valid] / theory_at_sim[valid],
            sim_err_hi[valid] / theory_at_sim[valid],
        )
    return sim_mass[valid], sim_hmf[valid] / theory_at_sim[valid], sim_err[valid] / theory_at_sim[valid]


def bt_to_pl_ratio(bt_data, pl_data):
    pl_lookup = {
        round(float(np.log10(mass)), 10): (hmf, err)
        for mass, hmf, err in zip(pl_data["mass"], pl_data["hmf"], pl_data["err"])
        if np.isfinite(mass) and np.isfinite(hmf) and np.isfinite(err) and hmf > 0.0
    }
    masses = []
    bt_hmfs = []
    bt_errs = []
    pl_hmfs = []
    pl_errs = []
    for mass, hmf, err in zip(bt_data["mass"], bt_data["hmf"], bt_data["err"]):
        key = round(float(np.log10(mass)), 10)
        if key not in pl_lookup or not (np.isfinite(hmf) and np.isfinite(err) and hmf > 0.0):
            continue
        pl_hmf, pl_err = pl_lookup[key]
        masses.append(mass)
        bt_hmfs.append(hmf)
        bt_errs.append(err)
        pl_hmfs.append(pl_hmf)
        pl_errs.append(pl_err)
    ratios, ratio_err_lo, ratio_err_hi = poisson_ratio_asym_errors(
        bt_hmfs, pl_hmfs, err1=bt_errs, err2=pl_errs
    )
    return np.asarray(masses), ratios, ratio_err_lo, ratio_err_hi


def collect_results():
    sim_results = {name: {} for name in MODELS}
    theory_results = {name: {} for name in MODELS}

    for snap in SNAPSHOTS:
        for name, model in MODELS.items():
            path = Path(str(model["template"]).format(snap=snap))
            if not path.exists():
                print(f"Missing file: {path}")
                continue

            cache_file = CACHE_DIR / f"{name}_snap{snap}_m200c_bocquet16_input.npz"
            if cache_file.exists():
                cached = np.load(cache_file)
                centers = cached["centers"]
                hmf = cached["hmf"]
                err = cached["err"]
                centers, hmf, err = apply_completeness_cut(centers, hmf, err)
                redshift = float(cached["redshift"])
                n_kept = int(cached["n_kept"])
                n_total = int(cached["n_total"])
                print(f"{snap} {model['label']}: loaded cached M200c HMF", flush=True)
            else:
                centers, hmf, err, redshift, box_size, n_kept, n_total = load_m200c_hmf_catalog(
                    path, progress_label=f"{snap} {model['label']}"
                )
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(
                    cache_file,
                    centers=centers,
                    hmf=hmf,
                    err=err,
                    redshift=redshift,
                    n_kept=n_kept,
                    n_total=n_total,
                )
            theory_mass, theory_hmf = bocquet16_theory(redshift, model["ps_model"])
            err_lo, err_hi = poisson_asym_errors(hmf, sym_err=err)
            ratio_mass, ratio, ratio_err_lo, ratio_err_hi = interpolate_ratio(
                centers, hmf, err, theory_mass, theory_hmf, sim_err_lo=err_lo, sim_err_hi=err_hi
            )

            sim_results[name][snap] = {
                "mass": centers,
                "hmf": hmf,
                "err": err,
                "err_lo": err_lo,
                "err_hi": err_hi,
                "ratio_mass": ratio_mass,
                "ratio": ratio,
                "ratio_err_lo": ratio_err_lo,
                "ratio_err_hi": ratio_err_hi,
                "redshift": redshift,
                "n_kept": n_kept,
                "n_total": n_total,
            }
            theory_results[name][snap] = {
                "mass": theory_mass,
                "hmf": theory_hmf,
                "redshift": redshift,
            }
            print(f"{snap} {model['label']}: kept {n_kept}/{n_total} M200c halos")

    return sim_results, theory_results


def collect_results_from_public():
    grouped = {name: {snap: [] for snap in SNAPSHOTS} for name in MODELS}
    with PUBLIC_POINTS_PATH.open(newline="") as handle:
        for row in csv.DictReader(handle):
            name = PUBLIC_MODEL_MAP.get(row.get("model", ""))
            snap = str(int(float(row.get("snapshot", "nan")))).zfill(4)
            if name not in MODELS or snap not in SNAPSHOTS:
                continue
            grouped[name][snap].append(row)

    sim_results = {name: {} for name in MODELS}
    theory_results = {name: {} for name in MODELS}
    for snap in SNAPSHOTS:
        for name, model in MODELS.items():
            rows = grouped[name].get(snap, [])
            if not rows:
                continue
            rows = sorted(rows, key=lambda item: float(item["M_200c_Msun"]))
            centers = np.asarray([float(row["M_200c_Msun"]) for row in rows], dtype=float)
            hmf_key = "dn_dlnM" if "dn_dlnM" in rows[0] else "dn_dlog10M"
            hmf = np.asarray([float(row[hmf_key]) for row in rows], dtype=float)
            err = np.asarray([float(row["poisson_err"]) for row in rows], dtype=float)
            complete = centers >= M200C_COMPLETE_MIN_MSUN
            centers = centers[complete]
            hmf = hmf[complete]
            err = err[complete]
            if centers.size == 0:
                continue
            redshift = float(rows[0]["redshift"])
            n_kept = int(float(rows[0].get("n_kept", 0) or 0))
            n_total = int(float(rows[0].get("n_total", 0) or 0))
            theory_mass, theory_hmf = bocquet16_theory(redshift, model["ps_model"])
            err_lo, err_hi = poisson_asym_errors(hmf, sym_err=err)
            ratio_mass, ratio, ratio_err_lo, ratio_err_hi = interpolate_ratio(
                centers, hmf, err, theory_mass, theory_hmf, sim_err_lo=err_lo, sim_err_hi=err_hi
            )
            sim_results[name][snap] = {
                "mass": centers,
                "hmf": hmf,
                "err": err,
                "err_lo": err_lo,
                "err_hi": err_hi,
                "ratio_mass": ratio_mass,
                "ratio": ratio,
                "ratio_err_lo": ratio_err_lo,
                "ratio_err_hi": ratio_err_hi,
                "redshift": redshift,
                "n_kept": n_kept,
                "n_total": n_total,
            }
            theory_results[name][snap] = {
                "mass": theory_mass,
                "hmf": theory_hmf,
                "redshift": redshift,
            }
    return sim_results, theory_results


def ratio_ylim(values, fallback=(0.5, 10.0), *, expand_large_range=True):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values) & (values > 0.0)]
    if values.size == 0:
        return fallback
    ymin = max(0.08, values.min() * 0.82)
    ymax = max(2.0, values.max() * 1.18)
    if expand_large_range and ymax / ymin > 30.0:
        ymin = 10.0 ** np.floor(np.log10(ymin))
        ymax = 1.35 * 10.0 ** np.ceil(np.log10(ymax))
    return ymin, ymax


def plot_results(sim_results, theory_results):
    apply_journal_style(base_fontsize=15.5)

    n_panels = len(SNAPSHOTS)
    n_cols = min(PANEL_COLUMNS, n_panels)
    n_rows = int(np.ceil(n_panels / n_cols))
    bt_pl_ratio_results = {name: {} for name in ("BT_soft", "BT_deep")}
    bt_pl_ratio_values_by_row = {row: [] for row in range(n_rows)}
    sim_b16_residuals_by_row = {row: [] for row in range(n_rows)}

    for idx, snap in enumerate(SNAPSHOTS):
        row = idx // n_cols
        pl_data = sim_results.get("PL", {}).get(snap)
        if pl_data is None:
            continue
        for name in ("BT_soft", "BT_deep"):
            bt_data = sim_results.get(name, {}).get(snap)
            if bt_data is None:
                continue
            ratio_mass, ratio, ratio_err_lo, ratio_err_hi = bt_to_pl_ratio(bt_data, pl_data)
            bt_pl_ratio_results[name][snap] = {
                "mass": ratio_mass,
                "ratio": ratio,
                "ratio_err_lo": ratio_err_lo,
                "ratio_err_hi": ratio_err_hi,
            }
            bt_pl_ratio_values_by_row[row].extend(
                np.concatenate([ratio, ratio - ratio_err_lo, ratio + ratio_err_hi])
            )
        for name in MODELS:
            data = sim_results.get(name, {}).get(snap)
            if data is not None:
                residual = data["ratio"] - 1.0
                err_lo = data["ratio_err_lo"]
                err_hi = data["ratio_err_hi"]
                sim_b16_residuals_by_row[row].extend(
                    np.concatenate([residual, residual - err_lo, residual + err_hi])
                )

    bt_pl_ratio_ylims = {}
    sim_b16_residual_ylims = {}
    for row in range(n_rows):
        bt_pl_ratio_ylims[row] = ratio_ylim(
            bt_pl_ratio_values_by_row.get(row, []),
            expand_large_range=(row > 0),
        )
        sim_b16_residual_ylims[row] = residual_ylim(
            sim_b16_residuals_by_row.get(row, [])
        )

    fig = plt.figure(figsize=(3.20 * n_cols, 4.35 * n_rows))
    outer = gridspec.GridSpec(
        n_rows,
        n_cols,
        figure=fig,
        left=0.110,
        right=0.995,
        bottom=0.085,
        top=0.985,
        wspace=0.10,
        hspace=0.12,
    )

    for idx, snap in enumerate(SNAPSHOTS):
        inner = gridspec.GridSpecFromSubplotSpec(
            3, 1, subplot_spec=outer[idx], height_ratios=[4.0, 1.15, 1.25], hspace=0.08
        )
        ax_upper = fig.add_subplot(inner[0])
        ax_bt = fig.add_subplot(inner[1], sharex=ax_upper)
        ax_model = fig.add_subplot(inner[2], sharex=ax_upper)
        row = idx // n_cols
        col = idx % n_cols

        redshift = None
        for name, model in MODELS.items():
            if snap in theory_results[name]:
                theory = theory_results[name][snap]
                redshift = theory["redshift"]
                ax_upper.plot(
                    theory["mass"],
                    theory["hmf"],
                    color=model["color"],
                    linestyle=model["linestyle"],
                    linewidth=1.25,
                    alpha=0.95,
                )
            if snap in sim_results[name]:
                sim = sim_results[name][snap]
                ax_upper.errorbar(
                    sim["mass"],
                    sim["hmf"],
                    yerr=np.vstack((sim["err_lo"], sim["err_hi"])),
                    fmt=model["marker"],
                    color=model["color"],
                    markersize=3.5,
                    capsize=1.5,
                    alpha=0.9,
                    markerfacecolor="white",
                    markeredgewidth=0.7,
                    elinewidth=0.65,
                )
                ax_model.errorbar(
                    sim["ratio_mass"],
                    sim["ratio"] - 1.0,
                    yerr=np.vstack((sim["ratio_err_lo"], sim["ratio_err_hi"])),
                    fmt=model["marker"],
                    color=model["color"],
                    markersize=3.2,
                    capsize=1.3,
                    alpha=0.9,
                    markerfacecolor="white",
                    markeredgewidth=0.7,
                    elinewidth=0.6,
                )

        for name in ("BT_soft", "BT_deep"):
            if snap in bt_pl_ratio_results[name]:
                ratio_data = bt_pl_ratio_results[name][snap]
                model = MODELS[name]
                ax_bt.errorbar(
                    ratio_data["mass"],
                    ratio_data["ratio"],
                    yerr=np.vstack((ratio_data["ratio_err_lo"], ratio_data["ratio_err_hi"])),
                    fmt=model["marker"],
                    color=model["color"],
                    markersize=3.3,
                    capsize=1.4,
                    alpha=0.9,
                    markerfacecolor="white",
                    markeredgewidth=0.7,
                    elinewidth=0.6,
                )

        format_axes(ax_upper, grid=True)
        format_axes(ax_bt, grid=True)
        format_axes(ax_model, grid=True)
        y_min = 1.0e-8 if row > 0 else 1.0e-5
        ax_upper.set(xscale="log", yscale="log", xlim=(1.0e8, 2.0e11), ylim=(y_min, 1.0e2))
        ax_bt.set(xscale="log", yscale="log", xlim=(1.0e8, 2.0e11), ylim=bt_pl_ratio_ylims[row])
        ax_model.set_xscale("log")
        ax_model.set_yscale(
            "symlog",
            linthresh=HMF_RESIDUAL_LINTHRESH,
            linscale=1.0,
            base=10,
        )
        ax_model.set_xlim(1.0e8, 2.0e11)
        ax_model.set_ylim(*sim_b16_residual_ylims[row])
        set_hmf_log_ticks(ax_upper, y_decades=(int(np.log10(y_min)), 2))
        row_ratio_ticks = np.array([0.1, 1.0, 10.0]) if row == 0 else np.array([0.1, 10.0, 1000.0])
        set_hmf_ratio_ticks(ax_bt, ratio_ticks=row_ratio_ticks)
        set_hmf_residual_ticks(ax_model)
        mark_m200c_resolution(ax_upper, annotate=False)
        mark_m200c_resolution(ax_bt, annotate=(idx == 0))
        mark_m200c_resolution(ax_model, annotate=False)
        mark_pivot_masses(ax_upper, annotate=True, label_y=0.79, fontsize=10.5)
        mark_pivot_masses(ax_bt, annotate=False)
        mark_pivot_masses(ax_model, annotate=False)
        ax_bt.axhline(1.0, color="black", linewidth=0.7, alpha=0.65)
        ax_bt.axhline(2.0, color="0.5", linewidth=0.55, linestyle=":", alpha=0.7)
        ax_bt.axhline(5.0, color="0.5", linewidth=0.55, linestyle=":", alpha=0.7)
        ax_model.axhspan(-0.1, 0.1, color="0.82", alpha=0.22, lw=0, zorder=0)
        ax_model.axhline(0.0, color="black", linewidth=0.7, alpha=0.75)
        ax_model.axhline(-0.1, color="0.5", linewidth=0.55, linestyle=":", alpha=0.7)
        ax_model.axhline(0.1, color="0.5", linewidth=0.55, linestyle=":", alpha=0.7)

        if redshift is not None:
            panel_label(
                ax_upper,
                rf"$z={format_redshift(redshift, 2)}$",
                loc=(0.95, 0.92),
                ha="right",
                fontsize=15.0,
            )

        if row == n_rows - 1:
            ax_model.set_xlabel(r"$M_{200c}\,[M_\odot]$")
        else:
            ax_model.tick_params(labelbottom=False)
        ax_upper.tick_params(labelbottom=False)
        ax_bt.tick_params(labelbottom=False)

        if col == 0:
            ax_upper.set_ylabel(r"$dn/d\ln M_{200c}\,[{\rm Mpc}^{-3}]$")
            ax_bt.set_ylabel(r"$f_{\rm BT}/f_{\rm PL}$")
            ax_model.set_ylabel(r"$\Delta f/f_{\rm B16}$")
        else:
            ax_upper.tick_params(labelleft=False)
            ax_bt.tick_params(labelleft=False)
            ax_model.tick_params(labelleft=False)

    handles = []
    labels = []
    for model in MODELS.values():
        line = plt.Line2D(
            [0], [0], color=model["color"], linestyle=model["linestyle"], linewidth=1.25
        )
        marker = plt.Line2D(
            [0],
            [0],
            color=model["color"],
            marker=model["marker"],
            markersize=3.7,
            markerfacecolor="white",
            markeredgewidth=0.7,
            linestyle="",
        )
        handles.append((line, marker))
        labels.append(model["label"])

    fig.axes[0].legend(
        handles,
        labels,
        title=r"B16 $M_{200c}$; BT: $m_s=1.5$",
        handler_map={tuple: HandlerTuple(ndivide=None)},
        loc="lower left",
        fontsize=12.3,
        title_fontsize=12.0,
        frameon=True,
        framealpha=0.75,
        edgecolor="none",
        borderpad=0.25,
        labelspacing=0.25,
        handletextpad=0.35,
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PAPERPLOT_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_path = Path(os.environ.get("M200C_HMF_OUTPUT_PATH", OUTPUT_PATH))
    paperplot_output_path = Path(
        os.environ.get("M200C_HMF_PAPERPLOT_OUTPUT_PATH", PAPERPLOT_OUTPUT_PATH)
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    paperplot_output_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Saving: {output_path}", flush=True)
    fig.savefig(output_path, dpi=320, bbox_inches="tight", pad_inches=0.08)
    if output_path.resolve() != paperplot_output_path.resolve():
        print(f"Copying: {paperplot_output_path}", flush=True)
        shutil.copy2(output_path, paperplot_output_path)
    plt.close(fig)
    print(f"Saved: {output_path}")
    print(f"Saved: {paperplot_output_path}")


def main():
    setup_cosmology()
    if PUBLIC_POINTS_PATH.exists() and os.environ.get("M200C_HMF_USE_CATALOG", "0") != "1":
        sim_results, theory_results = collect_results_from_public()
    else:
        sim_results, theory_results = collect_results()
    plot_results(sim_results, theory_results)


if __name__ == "__main__":
    main()
