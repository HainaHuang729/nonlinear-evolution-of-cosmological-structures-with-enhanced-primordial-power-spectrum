#!/usr/bin/env python3
"""Compute Planck 2018 Neistein-Dekel (2006) EPS ODE reference curves (q = 3.0)
for the Warren-corrected FOF mass-assembly history samples.

Reads:
  - public_data/figure_data/input_power_spectra/input_power_spectra.csv
  - public_data/figure_data/mass_assembly_history/pl_warren_selection_summary.csv
  - public_data/figure_data/mass_assembly_history/bt_soft_warren_selection_summary.csv
  - public_data/figure_data/mass_assembly_history/pl_warren_median_mah.csv
  - public_data/figure_data/mass_assembly_history/bt_soft_warren_median_mah.csv

Writes:
  - public_data/figure_data/mass_assembly_history/pl_eps_ode_q3_warren_curves.csv
  - public_data/figure_data/mass_assembly_history/bt_eps_ode_q3_warren_curves.csv
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
from scipy.integrate import quad, solve_ivp
from scipy.interpolate import interp1d

SCRIPT_DIR = Path(__file__).resolve().parent
PUBLIC_DATA_DIR = SCRIPT_DIR.parent
DATA_DIR = PUBLIC_DATA_DIR / "figure_data" / "mass_assembly_history"
PS_CSV = PUBLIC_DATA_DIR / "figure_data" / "input_power_spectra" / "input_power_spectra.csv"

# Planck 2018 cosmology used throughout the simulations and analysis
OM = 0.3153
OL = 0.6847
H_HUBBLE = 0.6736
SIGMA8_PL = 0.8111
DELTA_C = 1.686
RHO_CRIT_H2 = 2.77536627e11  # (h^-1 M_sun) / (h^-1 Mpc)^3
Q_STEP = 3.0


class FlatLCDMGrowth:
    """Linear growth factor D(z) normalized to D(0) = 1 and d(1/D)/dz."""

    def __init__(self, om: float = OM, ol: float = OL):
        self.om = om
        self.ol = ol
        self.z_grid = np.unique(np.concatenate([[-0.02], np.geomspace(1e-4, 60.0, 800) - 1e-4]))
        d_raw = np.array([self._d_raw(z) for z in self.z_grid], dtype=np.float64)
        d0 = self._d_raw(0.0)
        d_norm = d_raw / d0
        inv_d = 1.0 / d_norm
        d_inv_d = np.gradient(inv_d, self.z_grid)
        self._dinv_dz_itp = interp1d(
            self.z_grid, d_inv_d, kind="cubic", bounds_error=False, fill_value="extrapolate"
        )

    def _e(self, z: float) -> float:
        return math.sqrt(self.om * (1.0 + z) ** 3 + self.ol)

    def _d_raw(self, z: float) -> float:
        val, _ = quad(
            lambda zp: (1.0 + zp) / (self.om * (1.0 + zp) ** 3 + self.ol) ** 1.5,
            z,
            np.inf,
            epsrel=1e-10,
        )
        return self._e(z) * val

    def dinv_d_dz(self, z: float) -> float:
        return float(self._dinv_dz_itp(z))


class VarianceSpline:
    """Top-hat mass variance S(M) = sigma^2(M) normalized identically to PL sigma8."""

    def __init__(self, ps_csv: Path):
        self.rho_m = RHO_CRIT_H2 * OM
        by_model: dict[str, list[tuple[float, float]]] = {}
        with ps_csv.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                by_model.setdefault(row["model"], []).append(
                    (float(row["k_hMpc"]), float(row["P_k_Mpc_over_h_cubed"]))
                )

        self.k_tab: dict[str, np.ndarray] = {}
        self.p_tab: dict[str, np.ndarray] = {}
        for model, pts in by_model.items():
            pts.sort()
            self.k_tab[model] = np.array([p[0] for p in pts], dtype=np.float64)
            self.p_tab[model] = np.array([p[1] for p in pts], dtype=np.float64)

        raw_s8_pl = math.sqrt(self._s_raw("PL", 8.0))
        scale_z0 = (SIGMA8_PL / raw_s8_pl) ** 2

        lm_grid = np.linspace(5.0, 15.5, 421)
        self.s_itp: dict[str, interp1d] = {}
        for model in ("PL", "BT_soft"):
            r_grid = (3.0 * (10.0 ** lm_grid) * H_HUBBLE / (4.0 * math.pi * self.rho_m)) ** (1.0 / 3.0)
            s_vals = np.array([self._s_raw(model, float(r)) * scale_z0 for r in r_grid], dtype=np.float64)
            self.s_itp[model] = interp1d(lm_grid, np.log(s_vals), kind="cubic")

    def _s_raw(self, model: str, r_hmpc: float) -> float:
        k = self.k_tab[model]
        p = self.p_tab[model]
        x = k * r_hmpc
        w = np.where(x < 1e-4, 1.0 - x ** 2 / 10.0, 3.0 * (np.sin(x) - x * np.cos(x)) / x ** 3)
        trapz = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
        return float(trapz((k ** 3 * p / (2.0 * math.pi ** 2)) * w ** 2, np.log(k)))

    def s_of_m(self, model: str, m_msun: float) -> float:
        return float(np.exp(self.s_itp[model](math.log10(m_msun))))


def integrate_eps_ode(
    var: VarianceSpline,
    growth: FlatLCDMGrowth,
    model_key: str,
    m0_msun: float,
    z_eval: np.ndarray,
    q: float = Q_STEP,
) -> np.ndarray:
    pref = DELTA_C * math.sqrt(2.0 / math.pi)

    def rhs(z: float, y: list[float]) -> list[float]:
        m_val = math.exp(y[0])
        ds = max(var.s_of_m(model_key, m_val / q) - var.s_of_m(model_key, m_val), 1e-12)
        return [-pref * abs(growth.dinv_d_dz(z)) / math.sqrt(ds)]

    sol = solve_ivp(
        rhs,
        (0.0, float(np.max(z_eval)) + 0.05),
        [math.log(m0_msun)],
        t_eval=z_eval,
        rtol=1e-8,
        atol=1e-10,
    )
    if not sol.success:
        raise RuntimeError(f"ODE integration failed for {model_key} M0={m0_msun}: {sol.message}")
    return np.exp(sol.y[0])


def read_summary_masses(summary_csv: Path) -> list[tuple[float, float]]:
    rows: list[tuple[float, float]] = []
    with summary_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append((float(row["target_M0_msun"]), float(row["median_M0_Msun"])))
    return rows


def write_curves_csv(
    out_csv: Path,
    curve_label: str,
    model_key: str,
    masses: list[tuple[float, float]],
    var: VarianceSpline,
    growth: FlatLCDMGrowth,
    z_eval: np.ndarray,
) -> dict[float, tuple[np.ndarray, np.ndarray]]:
    by_target: dict[float, tuple[np.ndarray, np.ndarray]] = {}
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["model", "M0_msun", "z", "M_over_M0", "M_msun", "q", "delta_c"])
        for target_m0, m0_msun in masses:
            m_z = integrate_eps_ode(var, growth, model_key, m0_msun, z_eval, Q_STEP)
            by_target[target_m0] = (z_eval, m_z)
            for z_val, m_val in zip(z_eval, m_z):
                writer.writerow([
                    curve_label,
                    repr(m0_msun),
                    f"{z_val:.2f}",
                    repr(float(m_val / m0_msun)),
                    repr(float(m_val)),
                    f"{Q_STEP:.1f}",
                    f"{DELTA_C:.3f}",
                ])
    return by_target


def verify_metrics(
    sim_csv: Path,
    model_curves: dict[float, tuple[np.ndarray, np.ndarray]],
    label: str,
) -> None:
    sim_by_target: dict[float, list[tuple[float, float, float]]] = {}
    with sim_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            t_m = float(row["target_M0_msun"])
            sim_by_target.setdefault(t_m, []).append(
                (float(row["z"]), float(row["median_M_msun"]), float(row["n_positive_mass"]) / float(row["n_halos"]))
            )
    for t_m in sim_by_target:
        sim_by_target[t_m].sort()

    targets = [1e9, 3e9, 1e10, 3e10, 1e11, 3e11]
    z_checks = [1.0, 2.0, 4.0, 6.0]
    print(f"\n=== Verification metrics for {label} (Planck 2018 Neistein-Dekel EPS ODE, q={Q_STEP}) ===")
    max_9_11 = 0.0
    max_3e9_11 = 0.0
    max_3e11 = 0.0
    for t_m in targets:
        z_s = np.array([r[0] for r in sim_by_target[t_m]])
        m_s = np.array([r[1] for r in sim_by_target[t_m]])
        det = np.array([r[2] for r in sim_by_target[t_m]])
        z_m, m_m = model_curves[t_m]
        x_s, x_m = np.log10(1.0 + z_s), np.log10(1.0 + z_m)
        rats = []
        diffs = []
        for zt in z_checks:
            xt = math.log10(1.0 + zt)
            ms_z = 10.0 ** np.interp(xt, x_s, np.log10(m_s))
            mm_z = 10.0 ** np.interp(xt, x_m, np.log10(m_m))
            r = ms_z / mm_z
            rats.append(r)
            diffs.append(abs(r - 1.0))
        md = max(diffs)
        if t_m <= 1e11:
            max_9_11 = max(max_9_11, md)
        if 3e9 <= t_m <= 1e11:
            max_3e9_11 = max(max_3e9_11, md)
        if t_m == 3e11:
            max_3e11 = md

        def shell_slope(za_arr: np.ndarray, ma_arr: np.ndarray, za: float, zb: float) -> float:
            ma = np.interp(za, za_arr, ma_arr)
            mb = np.interp(zb, za_arr, ma_arr)
            return -math.log(mb / ma) / (zb - za)

        sr_24 = shell_slope(z_s, m_s, 2.0, 4.0) / shell_slope(z_m, m_m, 2.0, 4.0)
        sr_46 = shell_slope(z_s, m_s, 4.0, 6.0) / shell_slope(z_m, m_m, 4.0, 6.0)
        det6 = float(np.interp(6.0, z_s, det))
        print(
            f"  M0={t_m:.0e}: rats(1,2,4,6)={[round(x, 4) for x in rats]} | "
            f"max|r-1|={md * 100:.2f}% | slope_ratio(2->4,4->6)=({sr_24:.2f},{sr_46:.2f}) | det(z=6)={det6:.3f}"
        )
    print(
        f"  SUMMARY {label}: max[1e9..1e11]={max_9_11 * 100:.2f}%, "
        f"max[3e9..1e11]={max_3e9_11 * 100:.2f}%, max[3e11]={max_3e11 * 100:.2f}%"
    )


def main() -> None:
    growth = FlatLCDMGrowth(OM, OL)
    var = VarianceSpline(PS_CSV)
    z_eval = np.round(np.linspace(0.0, 8.5, 426), 2)

    pl_masses = read_summary_masses(DATA_DIR / "pl_warren_selection_summary.csv")
    bt_masses = read_summary_masses(DATA_DIR / "bt_soft_warren_selection_summary.csv")

    pl_curves = write_curves_csv(
        DATA_DIR / "pl_eps_ode_q3_warren_curves.csv",
        "NeisteinDekel2006_EPS_ODE_q3_Planck2018_PL",
        "PL",
        pl_masses,
        var,
        growth,
        z_eval,
    )
    bt_curves = write_curves_csv(
        DATA_DIR / "bt_eps_ode_q3_warren_curves.csv",
        "NeisteinDekel2006_EPS_ODE_q3_Planck2018_BT_kp1",
        "BT_soft",
        bt_masses,
        var,
        growth,
        z_eval,
    )

    verify_metrics(DATA_DIR / "pl_warren_median_mah.csv", pl_curves, "PL")
    verify_metrics(DATA_DIR / "bt_soft_warren_median_mah.csv", bt_curves, "BT_soft")


if __name__ == "__main__":
    main()
