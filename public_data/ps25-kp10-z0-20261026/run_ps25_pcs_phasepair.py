#!/usr/bin/env python3
"""Compute 1024^3 PCS + 2-grid interlaced + sinc^-4 deconvolved phase-pair spectra for all 24 PS25 snapshots."""

from __future__ import annotations

import argparse
import csv
import ctypes
import gc
import json
from pathlib import Path
import time

import h5py
import numpy as np
import scipy.fft

MSUN_IN_G = 1.98841e33
MPC_IN_CM = 3.08567758e24
CGS_ATTR = "Conversion factor to CGS (not including cosmological corrections)"

DATA_ROOT = Path("/project/tkcastrosim/HNHuang/project_big_sim/data")
AUDIT_NPZ_DIR = Path(
    "/project/tkcastrosim/HNHuang/project_big_sim/analysis/issue01_ps_audit_20261202/outputs/npz"
)
BASELINE_DIR = Path(
    "/project/tkcastrosim/HNHuang/project_21cmFast/article_figure_check_2026-07-08/ps25_paper_format_job2289693"
)

PAIR_SPECS = [
    # PL
    {
        "model": "pl",
        "audit_model": "PL",
        "snap": "0032",
        "orig": DATA_ROOT / "PL/PL_25_1024/PL_25_1024_0032.hdf5",
        "inv": DATA_ROOT / "PL/PL_25_1024/phase_inverted/snapshots_highz/PL_25_1024_inverted_highz_0000.hdf5",
    },
    {
        "model": "pl",
        "audit_model": "PL",
        "snap": "0040",
        "orig": DATA_ROOT / "PL/PL_25_1024/PL_25_1024_0040.hdf5",
        "inv": DATA_ROOT / "PL/PL_25_1024/phase_inverted/snapshots_highz/PL_25_1024_inverted_highz_0001.hdf5",
    },
    {
        "model": "pl",
        "audit_model": "PL",
        "snap": "0048",
        "orig": DATA_ROOT / "PL/PL_25_1024/PL_25_1024_0048.hdf5",
        "inv": DATA_ROOT / "PL/PL_25_1024/phase_inverted/snapshots_lowz/PL_25_1024_inverted_lowz_0000.hdf5",
    },
    {
        "model": "pl",
        "audit_model": "PL",
        "snap": "0056",
        "orig": DATA_ROOT / "PL/PL_25_1024/PL_25_1024_0056.hdf5",
        "inv": DATA_ROOT / "PL/PL_25_1024/phase_inverted/snapshots_lowz/PL_25_1024_inverted_lowz_0001.hdf5",
    },
    # kp1
    {
        "model": "kp1",
        "audit_model": "BTKP1",
        "snap": "0032",
        "orig": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/kp_1_ms_1.5_25_1024_0032.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/phase_inverted/snapshots_highz/kp_1_ms_1.5_25_1024_inverted_highz_0000.hdf5",
    },
    {
        "model": "kp1",
        "audit_model": "BTKP1",
        "snap": "0040",
        "orig": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/kp_1_ms_1.5_25_1024_0040.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/phase_inverted/snapshots_highz/kp_1_ms_1.5_25_1024_inverted_highz_0001.hdf5",
    },
    {
        "model": "kp1",
        "audit_model": "BTKP1",
        "snap": "0048",
        "orig": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/kp_1_ms_1.5_25_1024_0048.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/phase_inverted/snapshots_lowz/kp_1_ms_1.5_25_1024_inverted_lowz_0000.hdf5",
    },
    {
        "model": "kp1",
        "audit_model": "BTKP1",
        "snap": "0056",
        "orig": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/kp_1_ms_1.5_25_1024_0056.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_1_ms_1.5_25_1024/phase_inverted/snapshots_lowz/kp_1_ms_1.5_25_1024_inverted_lowz_0001.hdf5",
    },
    # kp10
    {
        "model": "kp10",
        "audit_model": "BTKP10",
        "snap": "0032",
        "orig": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/kp_10_ms_1.5_25_1024_0032.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/phase_inverted/snapshots_highz/kp_10_ms_1.5_25_1024_inverted_highz_0000.hdf5",
    },
    {
        "model": "kp10",
        "audit_model": "BTKP10",
        "snap": "0040",
        "orig": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/kp_10_ms_1.5_25_1024_0040.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/phase_inverted/snapshots_highz/kp_10_ms_1.5_25_1024_inverted_highz_0001.hdf5",
    },
    {
        "model": "kp10",
        "audit_model": "BTKP10",
        "snap": "0048",
        "orig": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/kp_10_ms_1.5_25_1024_0048.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/phase_inverted/snapshots_lowz/kp_10_ms_1.5_25_1024_inverted_lowz_0000.hdf5",
    },
    {
        "model": "kp10",
        "audit_model": "BTKP10",
        "snap": "0056",
        "orig": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/kp_10_ms_1.5_25_1024_0056.hdf5",
        "inv": DATA_ROOT / "bluetilted/kp_10_ms_1.5_25_1024/phase_inverted/snapshots_lowz/kp_10_ms_1.5_25_1024_inverted_lowz_0001.hdf5",
    },
]


def load_clib(so_path: Path):
    lib = ctypes.CDLL(str(so_path))
    c_dp = ctypes.POINTER(ctypes.c_double)
    lib.deposit_pcs_f64.argtypes = [c_dp, ctypes.c_int64, ctypes.c_double, ctypes.c_int, c_dp, ctypes.c_double]
    return lib


def run_self_test(lib) -> None:
    rng = np.random.default_rng(20261202)
    box = 25.0
    res = 16
    n = 4096
    coords = np.ascontiguousarray(rng.uniform(0.0, box, size=(n, 3)), dtype=np.float64)
    c_ptr = coords.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
    g_pcs_c = np.zeros((res, res, res), dtype=np.float64)
    lib.deposit_pcs_f64(c_ptr, n, box, res, g_pcs_c.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), 0.3)
    assert np.isclose(g_pcs_c.sum(), float(n), rtol=1e-12)
    print("SELF_TEST_PASSED: PCS C kernel conserves mass cleanly.", flush=True)


def grid_to_rfftn_overdensity(grid: np.ndarray, n_part: int, workers: int) -> np.ndarray:
    mean_cell = float(n_part) / float(grid.size)
    grid /= mean_cell
    grid -= 1.0
    delta_k = scipy.fft.rfftn(grid, workers=workers, overwrite_x=True)
    delta_k /= float(grid.size)
    return delta_k


def interlace_rfftn(dk0: np.ndarray, dk1: np.ndarray, box: float, res: int) -> np.ndarray:
    cell = box / float(res)
    half_h = 0.5 * cell
    kx = np.fft.fftfreq(res, d=cell) * (2.0 * np.pi)
    ky = kx
    kz = np.fft.rfftfreq(res, d=cell) * (2.0 * np.pi)
    ph_x = np.exp(1j * kx * half_h)
    ph_y = np.exp(1j * ky * half_h)[:, None]
    ph_z = np.exp(1j * kz * half_h)[None, :]
    ph_yz = ph_y * ph_z
    for ix in range(res):
        dk0[ix] = 0.5 * (dk0[ix] + dk1[ix] * (ph_x[ix] * ph_yz))
    return dk0


def bin_rfftn_power_pcs(delta_k: np.ndarray, box: float, res: int, kbins: np.ndarray):
    cell = box / float(res)
    kx = np.fft.fftfreq(res, d=cell) * (2.0 * np.pi)
    ky = kx
    kz = np.fft.rfftfreq(res, d=cell) * (2.0 * np.pi)
    order = 4  # PCS

    wz_1d = np.sinc(kz * cell / (2.0 * np.pi)) ** order
    wy_1d = np.sinc(ky * cell / (2.0 * np.pi)) ** order
    wx_1d = np.sinc(kx * cell / (2.0 * np.pi)) ** order

    r2c_w = np.full(kz.size, 2.0, dtype=np.float64)
    r2c_w[0] = 1.0
    if res % 2 == 0:
        r2c_w[-1] = 1.0

    volume = box ** 3
    n_bins = kbins.size - 1
    mode_counts = np.zeros(n_bins, dtype=np.float64)
    k_sum = np.zeros(n_bins, dtype=np.float64)
    p_sum = np.zeros(n_bins, dtype=np.float64)

    ky2_kz2 = (ky[:, None] ** 2) + (kz[None, :] ** 2)
    wyz = wy_1d[:, None] * wz_1d[None, :]
    w2d_mult = np.broadcast_to(r2c_w[None, :], (res, kz.size))

    for ix in range(res):
        sl = np.asarray(delta_k[ix], dtype=np.complex128)
        w_slice = wx_1d[ix] * wyz
        sl = np.divide(sl, w_slice, out=np.zeros_like(sl), where=np.abs(w_slice) > 1e-12)
        p_slice = (sl.real ** 2 + sl.imag ** 2) * volume
        k_slice = np.sqrt(kx[ix] ** 2 + ky2_kz2)
        if ix == 0:
            nz = k_slice > 0.0
            kf = k_slice[nz]
            pf = p_slice[nz]
            wf = w2d_mult[nz]
        else:
            kf = k_slice.ravel()
            pf = p_slice.ravel()
            wf = w2d_mult.ravel()
        bi = np.searchsorted(kbins, kf, side="right") - 1
        inb = (bi >= 0) & (bi < n_bins)
        bi = bi[inb]
        w_in = wf[inb]
        mode_counts += np.bincount(bi, weights=w_in, minlength=n_bins)
        k_sum += np.bincount(bi, weights=kf[inb] * w_in, minlength=n_bins)
        p_sum += np.bincount(bi, weights=pf[inb] * w_in, minlength=n_bins)

    k_centers = np.full(n_bins, np.nan, dtype=np.float64)
    p_raw = np.full(n_bins, np.nan, dtype=np.float64)
    ok = mode_counts > 0
    k_centers[ok] = k_sum[ok] / mode_counts[ok]
    p_raw[ok] = p_sum[ok] / mode_counts[ok]
    return k_centers, p_raw, mode_counts


def measure_one_snapshot(path: Path, lib, workers: int, chunk_size: int, res: int = 1024):
    t0 = time.time()
    with h5py.File(path, "r") as f:
        h_val = float(np.asarray(f["Cosmology"].attrs["h"]).flat[0])
        z = float(np.asarray(f["Header"].attrs["Redshift"]).flat[0])
        u_l = float(np.asarray(f["Units"].attrs["Unit length in cgs (U_L)"]).flat[0])
        box_mpc = float(np.asarray(f["Header"].attrs["BoxSize"]).flat[0]) * (u_l / MPC_IN_CM)
        coords_ds = f["PartType1/Coordinates"]
        coord_cgs = float(np.asarray(coords_ds.attrs[CGS_ATTR]).flat[0])
        coord_mpc_factor = coord_cgs / MPC_IN_CM
        assert np.isclose(coord_mpc_factor, u_l / MPC_IN_CM, rtol=1e-5)
        n_part = int(coords_ds.shape[0])
        m_sample = np.asarray(f["PartType1/Masses"][:4096], dtype=np.float64)
        assert np.allclose(m_sample, m_sample[0], rtol=1e-5), f"Non-equal mass in {path}"
        box_h = box_mpc * h_val
        coord_to_h = coord_mpc_factor * h_val

        g0 = np.zeros((res, res, res), dtype=np.float64)
        g1 = np.zeros((res, res, res), dtype=np.float64)
        p0 = g0.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
        p1 = g1.ctypes.data_as(ctypes.POINTER(ctypes.c_double))

        for start in range(0, n_part, chunk_size):
            stop = min(start + chunk_size, n_part)
            xyz = np.ascontiguousarray(np.asarray(coords_ds[start:stop], dtype=np.float64) * coord_to_h)
            c_ptr = xyz.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
            n_c = stop - start
            lib.deposit_pcs_f64(c_ptr, n_c, box_h, res, p0, 0.0)
            lib.deposit_pcs_f64(c_ptr, n_c, box_h, res, p1, 0.5)

    assert np.isclose(g0.sum(), n_part, rtol=1e-9)
    assert np.isclose(g1.sum(), n_part, rtol=1e-9)

    dk0 = grid_to_rfftn_overdensity(g0, n_part, workers)
    del g0
    gc.collect()
    dk1 = grid_to_rfftn_overdensity(g1, n_part, workers)
    del g1
    gc.collect()

    dk0 = interlace_rfftn(dk0, dk1, box_h, res)
    del dk1
    gc.collect()

    dk = 2.0 * np.pi / box_h
    kbins = np.arange(0.5, res // 2 + 1, 1.0) * dk
    k_c, p_raw, n_modes = bin_rfftn_power_pcs(dk0, box_h, res, kbins)
    del dk0
    gc.collect()

    shot_noise = (box_h ** 3) / float(n_part)
    p_sub = p_raw - shot_noise
    print(f"  [{time.time()-t0:5.1f}s] {path.name}: z={z:.8f}, box={box_h:.6f}, N={n_part}", flush=True)
    return {
        "k": k_c,
        "P_raw": p_raw,
        "P_shot_subtracted": p_sub,
        "n_modes": n_modes,
        "z": z,
        "box_h": box_h,
        "n_particles": n_part,
        "shot_noise": shot_noise,
        "path": str(path),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--so-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--chunk-size", type=int, default=16_000_000)
    args = parser.parse_args()

    # Pre-flight path verification for all 24 snapshots
    for spec in PAIR_SPECS:
        for phase in ("orig", "inv"):
            p = spec[phase]
            if not p.exists():
                raise FileNotFoundError(f"Missing snapshot: {p}")

    lib = load_clib(args.so_path)
    run_self_test(lib)

    npz_dir = args.output_dir / "npz"
    npz_dir.mkdir(parents=True, exist_ok=True)

    pair_results = {}
    parity_checks = []
    pair_records = []

    for spec in PAIR_SPECS:
        model, snap, audit_model = spec["model"], spec["snap"], spec["audit_model"]
        print(f"\n=== Pair {model} snap {snap} ===", flush=True)
        res_orig = measure_one_snapshot(spec["orig"], lib, args.workers, args.chunk_size)
        res_inv = measure_one_snapshot(spec["inv"], lib, args.workers, args.chunk_size)

        assert abs(res_orig["z"] - res_inv["z"]) < 1e-6, f"z mismatch: {res_orig['z']} vs {res_inv['z']}"
        assert abs(res_orig["box_h"] - res_inv["box_h"]) < 1e-6
        assert res_orig["n_particles"] == 1073741824 and res_inv["n_particles"] == 1073741824
        assert np.allclose(res_orig["k"], res_inv["k"], rtol=1e-10, atol=1e-12)

        # Cross-check against Job 2422613 if available
        audit_npz = AUDIT_NPZ_DIR / f"{audit_model}_snap{snap}__n1024_pcs_intl_deconv.npz"
        if audit_npz.exists():
            with np.load(audit_npz) as ad:
                max_rel = float(np.max(np.abs(res_orig["P_shot_subtracted"] / ad["P"] - 1.0)))
                assert max_rel < 1e-10, f"Parity mismatch vs {audit_npz.name}: {max_rel}"
                parity_checks.append({"file": audit_npz.name, "max_rel_diff": max_rel})
                print(f"  Parity vs Job 2422613 ({audit_npz.name}): max|rel| = {max_rel:.3e}", flush=True)

        for phase, rdata in (("orig", res_orig), ("inv", res_inv)):
            np.savez(
                npz_dir / f"{model}_snap{snap}_{phase}__n1024_pcs_intl_deconv.npz",
                k=rdata["k"],
                P=rdata["P_shot_subtracted"],
                P_raw=rdata["P_raw"],
                P_shot_subtracted=rdata["P_shot_subtracted"],
                n_modes=rdata["n_modes"],
                z=np.asarray(rdata["z"]),
                box_size_hinv_mpc=np.asarray(rdata["box_h"]),
                n_particles=np.asarray(rdata["n_particles"]),
                shot_noise_value=np.asarray(rdata["shot_noise"]),
                estimator=np.asarray("n1024_pcs_intl_deconv"),
                snapshot_path=np.asarray(rdata["path"]),
            )

        k_pair = 0.5 * (res_orig["k"] + res_inv["k"])
        p_raw_pair = 0.5 * (res_orig["P_raw"] + res_inv["P_raw"])
        p_sub_pair = 0.5 * (res_orig["P_shot_subtracted"] + res_inv["P_shot_subtracted"])
        z_pair = 0.0 if abs(res_inv["z"]) < 1e-12 else float(res_inv["z"])

        np.savez(
            npz_dir / f"{model}_snap{snap}__phasepair_n1024_pcs_intl_deconv.npz",
            k=k_pair,
            P=p_sub_pair,
            P_raw=p_raw_pair,
            P_shot_subtracted=p_sub_pair,
            P_orig=res_orig["P_shot_subtracted"],
            P_inv=res_inv["P_shot_subtracted"],
            n_modes=res_orig["n_modes"],
            z=np.asarray(z_pair),
            box_size_hinv_mpc=np.asarray(res_orig["box_h"]),
            n_particles=np.asarray(res_orig["n_particles"]),
            shot_noise_value=np.asarray(res_orig["shot_noise"]),
            estimator=np.asarray("n1024_pcs_intl_deconv_phasepair"),
            orig_path=np.asarray(res_orig["path"]),
            inv_path=np.asarray(res_inv["path"]),
        )
        pair_results[(snap, model)] = {
            "k": k_pair,
            "P_sub": p_sub_pair,
            "P_raw": p_raw_pair,
            "z": z_pair,
            "shot_noise": res_orig["shot_noise"],
        }
        pair_records.append({
            "model": model,
            "snap": snap,
            "z": z_pair,
            "orig": res_orig["path"],
            "inv": res_inv["path"],
            "box_h": res_orig["box_h"],
        })

    # Rebuild spectra.csv and ratios.csv preserving exact baseline structure, P_HMcode, displayed, marker_plotted
    old_spec_rows = list(csv.DictReader((BASELINE_DIR / "spectra.csv").open()))
    new_spec_rows = []
    max_k_rel_diff = 0.0
    p_shift_records = {}

    # Group index cursor per (snap, model)
    from collections import defaultdict
    cursor = defaultdict(int)
    for row in old_spec_rows:
        snap = row["snapshot"]
        model = row["model"]
        idx = cursor[(snap, model)]
        cursor[(snap, model)] += 1

        pr = pair_results[(snap, model)]
        k_new = float(pr["k"][idx])
        p_new = float(pr["P_sub"][idx])
        k_old = float(row["k_hMpc"])
        p_old = float(row["P_sim"])
        k_rel = abs(k_new / k_old - 1.0)
        if k_rel > max_k_rel_diff:
            max_k_rel_diff = k_rel
        assert k_rel < 1e-6, f"k mismatch at {snap} {model} bin {idx}: {k_new} vs {k_old}"

        out_row = dict(row)
        out_row["redshift"] = str(pr["z"])
        out_row["k_hMpc"] = repr(k_new)
        out_row["P_sim"] = repr(p_new)
        new_spec_rows.append(out_row)

        if int(row["displayed"]):
            p_shift_records.setdefault((snap, model), []).append((k_new, p_old, p_new))

    assert all(v == 512 for v in cursor.values()), f"Unexpected row counts: {dict(cursor)}"

    with (args.output_dir / "spectra.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(old_spec_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(new_spec_rows)

    old_rat_rows = list(csv.DictReader((BASELINE_DIR / "ratios.csv").open()))
    new_rat_rows = []
    ratio_lookup = {}
    for row in old_rat_rows:
        snap = row["snapshot"]
        model = row["model"]
        k_old = float(row["k_hMpc"])
        r_old = float(row["BT_over_PL"])
        k_arr = pair_results[(snap, model)]["k"]
        idx = int(np.argmin(np.abs(k_arr - k_old)))
        k_new = float(k_arr[idx])
        assert abs(k_new / k_old - 1.0) < 1e-6
        r_new = float(pair_results[(snap, model)]["P_sub"][idx] / pair_results[(snap, "pl")]["P_sub"][idx])
        out_row = dict(row)
        out_row["redshift"] = str(pair_results[(snap, model)]["z"])
        out_row["k_hMpc"] = repr(k_new)
        out_row["BT_over_PL"] = repr(r_new)
        new_rat_rows.append(out_row)
        ratio_lookup.setdefault((snap, model), []).append((k_new, r_old, r_new))

    with (args.output_dir / "ratios.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(old_rat_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(new_rat_rows)

    # Summary JSON for manuscript & provenance
    def nearest_metric(snap, model, k_target):
        k_arr = pair_results[(snap, model)]["k"]
        pl_p = pair_results[(snap, "pl")]["P_sub"]
        bt_p = pair_results[(snap, model)]["P_sub"]
        i = int(np.argmin(np.abs(k_arr - k_target)))
        k_val = float(k_arr[i])
        p_pl = float(pl_p[i])
        p_bt = float(bt_p[i])
        return {
            "k": k_val,
            "P_PL": p_pl,
            "P_model": p_bt,
            "BT_over_PL": float(p_bt / p_pl),
            "enhancement_pct": float((p_bt / p_pl - 1.0) * 100.0),
            "Delta2_PL": float(k_val ** 3 * p_pl / (2.0 * np.pi ** 2)),
            "shot_over_P_PL_pct": float(pair_results[(snap, "pl")]["shot_noise"] / p_pl * 100.0),
        }

    abs_shifts = {}
    for (snap, model), pts in p_shift_records.items():
        k_arr = np.array([x[0] for x in pts])
        p_o = np.array([x[1] for x in pts])
        p_n = np.array([x[2] for x in pts])
        abs_shifts[f"{model}_{snap}"] = {
            f"k{int(k0)}": {
                "k": float(k_arr[int(np.argmin(np.abs(k_arr - k0)))]),
                "P_old": float(p_o[int(np.argmin(np.abs(k_arr - k0)))]),
                "P_new": float(p_n[int(np.argmin(np.abs(k_arr - k0)))]),
                "shift_pct": float((p_n[int(np.argmin(np.abs(k_arr - k0)))] / p_o[int(np.argmin(np.abs(k_arr - k0)))] - 1.0) * 100.0),
            }
            for k0 in (5.0, 10.0, 20.0, 32.0)
        }

    ratio_shifts = {}
    for (snap, model), pts in ratio_lookup.items():
        r_o = np.array([x[1] for x in pts])
        r_n = np.array([x[2] for x in pts])
        ratio_shifts[f"{model}_{snap}"] = {
            "max_rel_shift_pct": float(np.max(np.abs(r_n / r_o - 1.0)) * 100.0),
            "new_min_pct": float((np.min(r_n) - 1.0) * 100.0),
            "new_max_pct": float((np.max(r_n) - 1.0) * 100.0),
        }

    summary = {
        "method": "1024^3 PCS + 2-grid Fourier interlacing + exact per-axis sinc^-4 deconvolution, equal-mass V/N shot-noise subtraction, exact-epoch arithmetic phase-pair mean",
        "max_k_rel_diff_vs_baseline": max_k_rel_diff,
        "parity_checks_vs_job2422613": parity_checks,
        "pairs": pair_records,
        "headline_metrics": {
            "z0_kp1_k5": nearest_metric("0056", "kp1", 5.0),
            "z0_kp1_k10": nearest_metric("0056", "kp1", 10.0),
            "z0_kp1_k20": nearest_metric("0056", "kp1", 20.0),
            "z852_kp1_k20": nearest_metric("0032", "kp1", 20.0),
            "z852_kp10_k20": nearest_metric("0032", "kp10", 20.0),
        },
        "abs_P_shifts_displayed": abs_shifts,
        "BT_over_PL_shifts_displayed": ratio_shifts,
    }
    with (args.output_dir / "summary_ps25_pcs_phasepair.json").open("w") as f:
        json.dump(summary, f, indent=2)
    print("\nALL_DONE summary written:", args.output_dir / "summary_ps25_pcs_phasepair.json", flush=True)


if __name__ == "__main__":
    main()
