#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Compute and cache SWIFT dark-matter power spectra with full provenance metadata."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

import h5py
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from hdf5_unit_utils import (  # noqa: E402
    boxsize_to_comoving_mpc,
    dataset_length_to_comoving_mpc_factor,
    dataset_mass_to_msun_factor,
)
from power_spectrum_estimators import (  # noqa: E402
    SHOT_NOISE_MODES,
    compute_power_spectrum,
)


DEFAULT_H_VAL = 0.6736
DEFAULT_SNAPSHOT_LABELS = ["0056", "0048", "0040", "0032", "0024", "0016"]
DEFAULT_INPUT_TEMPLATE = (
    "/project/tkcastrosim/HNHuang/project_big_sim/data/PL/"
    "PL_128_1024/PL_128_1024_{label}.hdf5"
)
DEFAULT_OUTPUT_PREFIX = "PL_128_1024_snap"
DEFAULT_OUTPUT_DIR = "sim_power_data"
ESTIMATOR_CHOICES = ("swiftsimio-ngp", "ngp", "cic", "pcs")


def _current_git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(SCRIPT_DIR),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compute SWIFT dark-matter power spectra and cache them as .npz."
    )
    parser.add_argument(
        "--path-template",
        default=DEFAULT_INPUT_TEMPLATE,
        help=(
            "Input snapshot template. Use either '{label}' or '{}' as the "
            "snapshot-label placeholder."
        ),
    )
    parser.add_argument(
        "--output-prefix",
        default=DEFAULT_OUTPUT_PREFIX,
        help="Prefix for output .npz files.",
    )
    parser.add_argument(
        "--snap-labels",
        nargs="+",
        default=DEFAULT_SNAPSHOT_LABELS,
        help="Snapshot labels to process.",
    )
    parser.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for output .npz files.",
    )
    parser.add_argument(
        "--resolution",
        type=int,
        default=1024,
        help="Mesh resolution for mass deposition.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=32,
        help="Worker count passed to FFT.",
    )
    parser.add_argument(
        "--estimator",
        choices=ESTIMATOR_CHOICES,
        default="pcs",
        help="Power-spectrum estimator ('pcs', 'cic', 'ngp', or legacy 'swiftsimio-ngp').",
    )
    parser.add_argument(
        "--interlace",
        dest="interlace",
        action="store_true",
        default=True,
        help="Enable 2-grid Fourier interlacing (default: enabled for pcs/cic).",
    )
    parser.add_argument(
        "--no-interlace",
        dest="interlace",
        action="store_false",
        help="Disable Fourier interlacing.",
    )
    parser.add_argument(
        "--deconvolve",
        dest="deconvolve",
        action="store_true",
        default=True,
        help="Deconvolve per-axis assignment window W(k) (default: enabled).",
    )
    parser.add_argument(
        "--no-deconvolve",
        dest="deconvolve",
        action="store_false",
        help="Disable assignment window deconvolution.",
    )
    parser.add_argument(
        "--shot-noise",
        choices=SHOT_NOISE_MODES,
        default="equal-mass",
        help="Shot-noise subtraction mode for primary P output.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip labels whose output .npz already exists and matches current config.",
    )
    parser.add_argument(
        "--force-recompute",
        action="store_true",
        help="Overwrite existing cache files even if metadata differs.",
    )
    parser.add_argument(
        "--legacy-filename",
        action="store_true",
        help="Write to <output_prefix><label>.npz without config suffix (not recommended for mixed runs).",
    )
    parser.add_argument(
        "--allow-unit-fallback",
        action="store_true",
        help="Allow fallback Mpc / 1e10 Msun units if HDF5 lacks CGS attributes.",
    )
    return parser.parse_args(argv)


def format_input_path(path_template: str, label: str) -> str:
    if "{label}" in path_template:
        return path_template.format(label=label)
    return path_template.format(label)


def estimator_config_tag(
    *,
    estimator: str,
    resolution: int,
    interlace: bool,
    deconvolve: bool,
    shot_noise_mode: str,
) -> str:
    if estimator == "swiftsimio-ngp":
        return f"swiftsimio_ngp_n{resolution}_{shot_noise_mode}"
    intl = "intl" if interlace else "nointl"
    dec = "deconv" if deconvolve else "nodeconv"
    return f"{estimator}_n{resolution}_{intl}_{dec}_{shot_noise_mode}"


def build_output_path(
    output_dir: Path,
    output_prefix: str,
    label: str,
    *,
    estimator: str,
    resolution: int,
    interlace: bool,
    deconvolve: bool,
    shot_noise_mode: str,
    legacy_filename: bool = False,
) -> Path:
    if legacy_filename:
        return output_dir / f"{output_prefix}{label}.npz"
    tag = estimator_config_tag(
        estimator=estimator,
        resolution=resolution,
        interlace=interlace,
        deconvolve=deconvolve,
        shot_noise_mode=shot_noise_mode,
    )
    return output_dir / f"{output_prefix}{label}__{tag}.npz"


def expected_cache_metadata(
    *,
    estimator: str,
    resolution: int,
    interlace: bool,
    deconvolve: bool,
    shot_noise_mode: str,
    snapshot_path: str,
) -> dict[str, object]:
    assignment = "ngp" if estimator == "swiftsimio-ngp" else estimator
    eff_interlace = False if estimator == "swiftsimio-ngp" else bool(interlace)
    eff_deconvolve = False if estimator == "swiftsimio-ngp" else bool(deconvolve)
    return {
        "estimator": str(estimator),
        "assignment": str(assignment),
        "interlacing": bool(eff_interlace),
        "deconvolved": bool(eff_deconvolve),
        "resolution": int(resolution),
        "shot_noise_mode": str(shot_noise_mode),
        "snapshot_path": str(snapshot_path),
    }


def _scalar_npz(data, key: str):
    val = data[key]
    return val.item() if hasattr(val, "item") else val


def validate_cached_npz(cache_path: Path, expected: dict[str, object]) -> None:
    """Validate that a cached .npz file contains provenance matching expected config."""
    with np.load(cache_path, allow_pickle=False) as data:
        required = ("k", "P", "P_raw", "P_shot_subtracted", "z", *expected.keys())
        missing = [key for key in required if key not in data.files]
        if missing:
            raise ValueError(
                f"Stale or unversioned cache {cache_path}: missing metadata keys {missing}. "
                "Re-run with --force-recompute or use configuration-tagged filenames."
            )
        mismatches = []
        for key, exp_val in expected.items():
            got = _scalar_npz(data, key)
            if got != exp_val:
                mismatches.append(f"{key}: cached={got!r} != expected={exp_val!r}")
        if mismatches:
            raise ValueError(
                f"Cache metadata mismatch in {cache_path}: " + "; ".join(mismatches)
            )


def _compute_via_swiftsimio(filepath: str, resolution: int, workers: int, h_val: float):
    import swiftsimio
    from swiftsimio import load
    from swiftsimio.visualisation.power_spectrum import (
        deposition_to_power_spectrum,
        render_to_deposit,
    )

    data = load(filepath)
    n_particles = int(data.dark_matter.coordinates.shape[0])
    boxsize = data.metadata.boxsize
    deposit = render_to_deposit(
        data.dark_matter,
        resolution=resolution,
        project="masses",
        parallel=True,
    )
    k_sim, ps_sim, counts = deposition_to_power_spectrum(
        deposit,
        boxsize,
        folding=0,
        cross_deposition=None,
        wavenumber_bins=None,
        workers=workers,
        shot_noise_norm=n_particles,
    )
    k_h = (k_sim / h_val).value
    ps_h = (ps_sim * h_val**3).value
    z = float(data.metadata.redshift)
    box_h = float(boxsize[0].value * h_val)
    shot_eq = (box_h**3) / float(n_particles)
    return {
        "k": k_h,
        "P_raw": ps_h + shot_eq,
        "P_shot_subtracted": ps_h,
        "n_modes": np.asarray(counts, dtype=np.float64),
        "z": z,
        "box_size_hinv_mpc": box_h,
        "n_particles": n_particles,
        "shot_noise_equal_mass": shot_eq,
        "shot_noise_mass_weighted": shot_eq,
        "shot_noise_value": shot_eq,
        "k_nyquist_analysis": float(np.pi * resolution / box_h),
        "k_nyquist_particle": float(np.pi * round(n_particles ** (1.0 / 3.0)) / box_h),
        "swiftsimio_version": str(getattr(swiftsimio, "__version__", "unknown")),
    }


def load_and_save(
    filepath: str,
    label: str,
    output_dir: Path,
    output_prefix: str,
    *,
    resolution: int,
    workers: int,
    estimator: str = "pcs",
    interlace: bool = True,
    deconvolve: bool = True,
    shot_noise_mode: str = "equal-mass",
    legacy_filename: bool = False,
    allow_unit_fallback: bool = False,
    script_commit: str | None = None,
) -> Path:
    """Read one simulation snapshot, compute P(k), and save with full provenance."""
    outfile = build_output_path(
        output_dir,
        output_prefix,
        label,
        estimator=estimator,
        resolution=resolution,
        interlace=interlace,
        deconvolve=deconvolve,
        shot_noise_mode=shot_noise_mode,
        legacy_filename=legacy_filename,
    )
    print(f"处理快照 {label} -> {outfile.name} ...")

    if estimator == "swiftsimio-ngp":
        h_val = DEFAULT_H_VAL
        with h5py.File(filepath, "r") as handle:
            if "Cosmology" in handle and "h" in handle["Cosmology"].attrs:
                h_val = float(np.asarray(handle["Cosmology"].attrs["h"]).flat[0])
        res = _compute_via_swiftsimio(filepath, resolution, workers, h_val)
        assignment = "ngp"
        eff_interlace = False
        eff_deconvolve = False
        eff_shot_mode = "equal-mass"
        swiftsimio_ver = res["swiftsimio_version"]
    else:
        with h5py.File(filepath, "r") as handle:
            h_val = (
                float(np.asarray(handle["Cosmology"].attrs["h"]).flat[0])
                if ("Cosmology" in handle and "h" in handle["Cosmology"].attrs)
                else DEFAULT_H_VAL
            )
            z = float(np.asarray(handle["Header"].attrs["Redshift"]).flat[0])
            box_mpc = boxsize_to_comoving_mpc(handle, allow_fallback=allow_unit_fallback)
            coords_ds = handle["PartType1/Coordinates"]
            coord_factor = dataset_length_to_comoving_mpc_factor(
                handle, coords_ds, allow_fallback=allow_unit_fallback, label="PartType1/Coordinates"
            )
            coords_h = np.asarray(coords_ds[...], dtype=np.float64) * coord_factor * h_val
            if "Masses" in handle["PartType1"]:
                m_ds = handle["PartType1/Masses"]
                m_factor = dataset_mass_to_msun_factor(
                    handle, m_ds, allow_fallback=allow_unit_fallback, label="PartType1/Masses"
                )
                masses = np.asarray(m_ds[...], dtype=np.float64) * m_factor
            else:
                masses = None
        box_h = box_mpc * h_val
        ps_res = compute_power_spectrum(
            coords_h,
            masses,
            box_h,
            resolution=resolution,
            assignment=estimator,
            interlace=interlace,
            deconvolve=deconvolve,
            shot_noise_mode=shot_noise_mode,
            workers=workers,
        )
        res = {
            "k": ps_res["k"],
            "P_raw": ps_res["P_raw"],
            "P_shot_subtracted": ps_res["P_shot_subtracted"],
            "n_modes": ps_res["n_modes"],
            "z": z,
            "box_size_hinv_mpc": box_h,
            "n_particles": ps_res["n_particles"],
            "shot_noise_equal_mass": ps_res["shot_noise_equal_mass"],
            "shot_noise_mass_weighted": ps_res["shot_noise_mass_weighted"],
            "shot_noise_value": ps_res["shot_noise_value"],
            "k_nyquist_analysis": ps_res["k_nyquist_analysis"],
            "k_nyquist_particle": ps_res["k_nyquist_particle"],
        }
        assignment = estimator
        eff_interlace = bool(interlace)
        eff_deconvolve = bool(deconvolve)
        eff_shot_mode = shot_noise_mode
        swiftsimio_ver = "none"

    commit = script_commit or _current_git_commit()
    p_primary = res["P_raw"] if eff_shot_mode == "none" else res["P_shot_subtracted"]
    outfile.parent.mkdir(parents=True, exist_ok=True)
    tmp = outfile.with_suffix(".tmp.npz")
    np.savez(
        tmp,
        k=res["k"],
        P=p_primary,
        P_raw=res["P_raw"],
        P_shot_subtracted=res["P_shot_subtracted"],
        n_modes=res["n_modes"],
        z=np.asarray(res["z"], dtype=np.float64),
        estimator=np.asarray(estimator),
        assignment=np.asarray(assignment),
        interlacing=np.asarray(eff_interlace),
        deconvolved=np.asarray(eff_deconvolve),
        resolution=np.asarray(int(resolution)),
        shot_noise_mode=np.asarray(eff_shot_mode),
        shot_noise_value=np.asarray(res["shot_noise_value"], dtype=np.float64),
        shot_noise_equal_mass=np.asarray(res["shot_noise_equal_mass"], dtype=np.float64),
        shot_noise_mass_weighted=np.asarray(res["shot_noise_mass_weighted"], dtype=np.float64),
        box_size_hinv_mpc=np.asarray(res["box_size_hinv_mpc"], dtype=np.float64),
        n_particles=np.asarray(int(res["n_particles"])),
        k_nyquist_analysis=np.asarray(res["k_nyquist_analysis"], dtype=np.float64),
        k_nyquist_particle=np.asarray(res["k_nyquist_particle"], dtype=np.float64),
        units=np.asarray("k:[h/Mpc], P:[(Mpc/h)^3]"),
        snapshot_path=np.asarray(str(filepath)),
        script_commit=np.asarray(commit),
        swiftsimio_version=np.asarray(swiftsimio_ver),
    )
    tmp.replace(outfile)
    print(f"  已保存: {outfile}")
    return outfile


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    commit = _current_git_commit()

    for label in args.snap_labels:
        filepath = format_input_path(args.path_template, label)
        outfile = build_output_path(
            output_dir,
            args.output_prefix,
            label,
            estimator=args.estimator,
            resolution=args.resolution,
            interlace=args.interlace,
            deconvolve=args.deconvolve,
            shot_noise_mode=args.shot_noise,
            legacy_filename=args.legacy_filename,
        )
        if args.skip_existing and outfile.exists() and not args.force_recompute:
            expected = expected_cache_metadata(
                estimator=args.estimator,
                resolution=args.resolution,
                interlace=args.interlace,
                deconvolve=args.deconvolve,
                shot_noise_mode=args.shot_noise,
                snapshot_path=filepath,
            )
            validate_cached_npz(outfile, expected)
            print(f"跳过快照 {label}; 已校验缓存: {outfile}")
            continue

        load_and_save(
            filepath,
            label,
            output_dir,
            args.output_prefix,
            resolution=args.resolution,
            workers=args.workers,
            estimator=args.estimator,
            interlace=args.interlace,
            deconvolve=args.deconvolve,
            shot_noise_mode=args.shot_noise,
            legacy_filename=args.legacy_filename,
            allow_unit_fallback=args.allow_unit_fallback,
            script_commit=commit,
        )

    print("\n所有数据保存完毕。")


if __name__ == "__main__":
    main()
