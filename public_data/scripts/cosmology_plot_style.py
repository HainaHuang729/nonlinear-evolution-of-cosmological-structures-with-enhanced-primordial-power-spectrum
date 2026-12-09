"""Shared plotting style for cosmology publication figures.

The defaults are intentionally conservative and should work on headless
clusters without requiring a full LaTeX installation.
"""

from pathlib import Path

import matplotlib as mpl
import numpy as np


JOURNAL_COLORS = {
    "blue": "#0072B2",
    "orange": "#D55E00",
    "green": "#009E73",
    "purple": "#CC79A7",
    "sky": "#56B4E9",
    "yellow": "#E69F00",
    "black": "#000000",
    "gray": "#666666",
}


MODEL_COLORS = {"PL": "#222222", "BT1": "#C0392B", "BT10": "#2469AD"}
PIVOT_MASSES_MSUN = {"BT1": 1.69e13, "BT10": 1.69e10}


def apply_journal_style(base_fontsize: float = 8.5) -> None:
    """Apply a compact ApJ/MNRAS-like Matplotlib style."""
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["STIXGeneral", "Times New Roman", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "axes.unicode_minus": False,
            "font.size": base_fontsize,
            "axes.labelsize": base_fontsize + 1.6,
            "axes.labelweight": "bold",
            "axes.titlesize": base_fontsize + 1.8,
            "axes.titleweight": "bold",
            "axes.linewidth": 1.1,
            "legend.fontsize": base_fontsize - 1.0,
            "legend.frameon": False,
            "legend.handlelength": 1.8,
            "legend.borderaxespad": 0.4,
            "xtick.labelsize": base_fontsize + 1.0,
            "ytick.labelsize": base_fontsize + 1.0,
            "xtick.direction": "in",
            "ytick.direction": "in",
            "xtick.top": True,
            "ytick.right": True,
            "xtick.major.size": 5.2,
            "ytick.major.size": 5.2,
            "xtick.minor.size": 3.0,
            "ytick.minor.size": 3.0,
            "xtick.major.width": 1.1,
            "ytick.major.width": 1.1,
            "xtick.minor.width": 0.9,
            "ytick.minor.width": 0.9,
            "lines.linewidth": 1.35,
            "lines.markersize": 3.5,
            "errorbar.capsize": 2.0,
            "figure.dpi": 150,
            "savefig.dpi": 600,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.08,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )


def format_axes(ax, *, grid: bool = False) -> None:
    """Use consistent ticks, spines, and optional light grids on an axis."""
    ax.tick_params(
        which="major",
        direction="in",
        top=True,
        right=True,
        length=5.2,
        width=1.1,
    )
    ax.tick_params(
        which="minor",
        direction="in",
        top=True,
        right=True,
        length=3.0,
        width=0.9,
    )
    for spine in ax.spines.values():
        spine.set_linewidth(1.1)
    if grid:
        ax.grid(True, which="major", color="0.88", linestyle="-", linewidth=0.5)


def sparse_errorbar(ax, *args, marker_stride=2, marker_offset=0, show_caps=False, **kwargs):
    """Space large symbols while retaining every measurement and error bar.

    Small dots show all measured centres. The original interval segments are
    retained at every x coordinate, with light strokes and optional caps. No input
    arrays, bin definitions, or uncertainty values are subsampled.
    """
    kwargs = dict(kwargs)
    kwargs["capsize"] = kwargs.get("capsize", 1.2) if show_caps else 0
    kwargs["elinewidth"] = min(kwargs.get("elinewidth", 0.5), 0.5)
    kwargs["markersize"] = min(kwargs.get("markersize", 3.0), 3.0)
    container = ax.errorbar(*args, **kwargs)
    line, caps, bars = container.lines
    if line is not None:
        line.set_markevery((marker_offset, marker_stride))
        # Retain the smaller marker at every original centre, including values
        # with zero uncertainty or missing/nonfinite error extents.
        ax.plot(
            line.get_xdata(), line.get_ydata(), linestyle="none", marker=".",
            markersize=1.35, color=line.get_color(), alpha=0.65,
            zorder=line.get_zorder() - 0.05, label="_nolegend_",
        )
    for interval in (*bars, *caps):
        interval.set_alpha(0.60)
    return container


def panel_label(ax, text, loc=(0.05, 0.90), fontsize=None, ha="left"):
    """Place a small unobtrusive label inside a panel."""
    ax.text(
        loc[0],
        loc[1],
        text,
        transform=ax.transAxes,
        ha=ha,
        va="top",
        fontsize=fontsize,
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1.5},
    )


def mark_pivot_masses(
    ax,
    *,
    log10_x: bool = False,
    annotate: bool = False,
    label_y: float = 0.92,
    fontsize: float = 8.0,
    models: tuple[str, ...] = ("BT1", "BT10"),
    label_overrides: dict[str, tuple[float, str]] | None = None,
) -> None:
    """Draw color-coded dotted vertical markers for BT pivot masses M_p inside xlim."""
    xmin, xmax = ax.get_xlim()
    if xmin > xmax:
        xmin, xmax = xmax, xmin
    log_xmin = xmin if log10_x else np.log10(xmin)
    log_xmax = xmax if log10_x else np.log10(xmax)
    span = log_xmax - log_xmin
    if span <= 0:
        return

    for model in models:
        mp = PIVOT_MASSES_MSUN[model]
        log_mp = float(np.log10(mp))
        x_frac = (log_mp - log_xmin) / span
        if not (0.01 < x_frac < 0.99):
            continue
        x_val = log_mp if log10_x else mp
        color = MODEL_COLORS[model]
        ax.axvline(x_val, color=color, linestyle=":", linewidth=1.05, alpha=0.82, zorder=1.6)
        if annotate:
            y_pos, ha = (label_y, "right")
            if label_overrides and model in label_overrides:
                y_pos, ha = label_overrides[model]
            dx = -0.015 if ha == "right" else 0.015
            ax.text(
                x_frac + dx,
                y_pos,
                r"$M_p$",
                transform=ax.transAxes,
                ha=ha,
                va="top",
                fontsize=fontsize,
                color=color,
                zorder=5.5,
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.78, "pad": 0.6},
            )


def format_redshift(z, precision=2):
    """Format redshift labels without displaying negative zero."""
    z = float(z)
    if abs(z) < 0.5 * 10**(-precision):
        z = 0.0
    return f"{z:.{precision}f}"


def save_publication_figure(fig, output_path, close=True):
    """Save a PNG figure using journal-friendly settings."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    png_path = output_path.with_suffix(".png")
    fig.savefig(png_path)

    if close:
        import matplotlib.pyplot as plt

        plt.close(fig)


_POISSON_1SIGMA_PLO = 0.15865525393145707  # 0.5 * erfc(1 / sqrt(2))
_POISSON_1SIGMA_PHI = 0.8413447460685429   # 1 - _POISSON_1SIGMA_PLO


def poisson_asym_errors(values, sym_err=None, counts=None):
    """Compute exact 1-sigma Garwood/Gehrels asymmetric Poisson error bars.

    Returns (err_lo, err_hi) matching ``values`` shape, strictly positive lower
    bounds (``values - err_lo > 0``) for all ``n >= 1``.
    """
    from scipy.stats import chi2

    vals = np.asarray(values, dtype=float)
    if counts is not None:
        n = np.asarray(counts, dtype=float)
    else:
        if sym_err is None:
            raise ValueError("Provide either sym_err or counts")
        se = np.asarray(sym_err, dtype=float)
        n = np.zeros_like(vals, dtype=float)
        valid_se = np.isfinite(vals) & (vals > 0.0) & np.isfinite(se) & (se > 0.0)
        n[valid_se] = np.rint((vals[valid_se] / se[valid_se]) ** 2)

    err_lo = np.zeros_like(vals, dtype=float)
    err_hi = np.zeros_like(vals, dtype=float)
    valid = np.isfinite(vals) & (vals > 0.0) & np.isfinite(n) & (n >= 1.0)
    if np.any(valid):
        nv = n[valid]
        n_lo = 0.5 * chi2.ppf(_POISSON_1SIGMA_PLO, 2.0 * nv)
        n_hi = 0.5 * chi2.ppf(_POISSON_1SIGMA_PHI, 2.0 * (nv + 1.0))
        err_lo[valid] = np.maximum(vals[valid] * (1.0 - n_lo / nv), 0.0)
        err_hi[valid] = np.maximum(vals[valid] * (n_hi / nv - 1.0), 0.0)
    return err_lo, err_hi


def poisson_ratio_asym_errors(val1, val2, *, err1=None, err2=None, counts1=None, counts2=None):
    """Compute exact 1-sigma conditional-binomial (Clopper-Pearson) Poisson ratio interval.

    Returns ``(ratio, err_lo, err_hi)`` for ``val1 / val2`` assuming independent
    Poisson counts ``n1, n2 >= 1`` scaled by respective bin normalizations.
    """
    from scipy.stats import beta

    v1 = np.asarray(val1, dtype=float)
    v2 = np.asarray(val2, dtype=float)
    if counts1 is not None:
        n1 = np.asarray(counts1, dtype=float)
    else:
        if err1 is None:
            raise ValueError("Provide either err1 or counts1")
        e1 = np.asarray(err1, dtype=float)
        n1 = np.zeros_like(v1, dtype=float)
        m1 = np.isfinite(v1) & (v1 > 0.0) & np.isfinite(e1) & (e1 > 0.0)
        n1[m1] = np.rint((v1[m1] / e1[m1]) ** 2)

    if counts2 is not None:
        n2 = np.asarray(counts2, dtype=float)
    else:
        if err2 is None:
            raise ValueError("Provide either err2 or counts2")
        e2 = np.asarray(err2, dtype=float)
        n2 = np.zeros_like(v2, dtype=float)
        m2 = np.isfinite(v2) & (v2 > 0.0) & np.isfinite(e2) & (e2 > 0.0)
        n2[m2] = np.rint((v2[m2] / e2[m2]) ** 2)

    ratio = np.full_like(v1, np.nan, dtype=float)
    err_lo = np.full_like(v1, np.nan, dtype=float)
    err_hi = np.full_like(v1, np.nan, dtype=float)

    valid = (
        np.isfinite(v1)
        & (v1 > 0.0)
        & np.isfinite(v2)
        & (v2 > 0.0)
        & np.isfinite(n1)
        & (n1 >= 1.0)
        & np.isfinite(n2)
        & (n2 >= 1.0)
    )
    if np.any(valid):
        n1v = n1[valid]
        n2v = n2[valid]
        scale = (v1[valid] / n1v) / (v2[valid] / n2v)
        r = v1[valid] / v2[valid]
        p_low = beta.ppf(_POISSON_1SIGMA_PLO, n1v, n2v + 1.0)
        p_high = beta.ppf(_POISSON_1SIGMA_PHI, n1v + 1.0, n2v)
        r_lo = scale * (p_low / (1.0 - p_low))
        r_hi = scale * (p_high / (1.0 - p_high))
        ratio[valid] = r
        err_lo[valid] = np.maximum(r - r_lo, 0.0)
        err_hi[valid] = np.maximum(r_hi - r, 0.0)
    return ratio, err_lo, err_hi
