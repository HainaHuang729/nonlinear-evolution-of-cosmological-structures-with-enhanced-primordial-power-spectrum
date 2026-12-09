#!/usr/bin/env python3
"""Centralized, validated HDF5 unit-conversion helpers for SWIFT and SOAP catalogs."""

from __future__ import annotations

import warnings
import numpy as np

MSUN_IN_G = 1.98841e33
MPC_IN_CM = 3.08567758e24

CGS_NON_COSMO_ATTR = "Conversion factor to CGS (not including cosmological corrections)"
CGS_PHYS_ATTR = "Conversion factor to physical CGS (including cosmological corrections)"
LEGACY_MASS_FACTOR_MSUN = 1.0e10
LEGACY_LENGTH_FACTOR_MPC = 1.0


def scalar_attr(obj, key: str) -> float:
    """Read a scalar numeric HDF5 attribute as float."""
    return float(np.asarray(obj.attrs[key], dtype=float).flat[0])


def _get_hubble_h(handle) -> float | None:
    if "Cosmology" in handle and "h" in handle["Cosmology"].attrs:
        return scalar_attr(handle["Cosmology"], "h")
    if "Header" in handle and "HubbleParam" in handle["Header"].attrs:
        return scalar_attr(handle["Header"], "HubbleParam")
    return None


def _get_scale_factor(handle) -> float | None:
    if "Header" in handle and "Scale-factor" in handle["Header"].attrs:
        return scalar_attr(handle["Header"], "Scale-factor")
    if "Header" in handle and "Redshift" in handle["Header"].attrs:
        z = scalar_attr(handle["Header"], "Redshift")
        if np.isfinite(z) and z > -1.0:
            return 1.0 / (1.0 + z)
    return None


def _cosmological_h_factor(handle, dataset, *, label: str) -> float:
    if "h-scale exponent" not in dataset.attrs:
        return 1.0
    h_exp = scalar_attr(dataset, "h-scale exponent")
    if np.isclose(h_exp, 0.0, atol=1.0e-9):
        return 1.0
    h_val = _get_hubble_h(handle)
    if h_val is None or not np.isfinite(h_val) or h_val <= 0.0:
        raise ValueError(
            f"{label}: dataset has non-zero h-scale exponent ({h_exp}) but Cosmology/h is unavailable"
        )
    return float(h_val**h_exp)


def dataset_mass_to_msun_factor(
    handle,
    dataset,
    *,
    allow_fallback: bool = False,
    fallback_msun: float = LEGACY_MASS_FACTOR_MSUN,
    label: str = "mass dataset",
) -> float:
    """Return multiplicative factor converting raw dataset masses to Msun (h-free)."""
    if "a-scale exponent" in dataset.attrs:
        a_exp = scalar_attr(dataset, "a-scale exponent")
        if not np.isclose(a_exp, 0.0, atol=1.0e-9):
            raise ValueError(f"{label}: unexpected non-zero a-scale exponent {a_exp} for mass")

    h_corr = _cosmological_h_factor(handle, dataset, label=label)

    if CGS_NON_COSMO_ATTR in dataset.attrs:
        return scalar_attr(dataset, CGS_NON_COSMO_ATTR) * h_corr / MSUN_IN_G
    if CGS_PHYS_ATTR in dataset.attrs:
        return scalar_attr(dataset, CGS_PHYS_ATTR) * h_corr / MSUN_IN_G
    if "Units" in handle and "Unit mass in cgs (U_M)" in handle["Units"].attrs:
        return scalar_attr(handle["Units"], "Unit mass in cgs (U_M)") / MSUN_IN_G

    if allow_fallback:
        warnings.warn(
            f"{label}: missing CGS mass conversion metadata; falling back to {fallback_msun:.3e} Msun",
            RuntimeWarning,
            stacklevel=2,
        )
        return float(fallback_msun)
    raise ValueError(f"{label}: missing HDF5 mass unit metadata")


def dataset_length_to_comoving_mpc_factor(
    handle,
    dataset,
    *,
    allow_fallback: bool = False,
    fallback_mpc: float = LEGACY_LENGTH_FACTOR_MPC,
    label: str = "length dataset",
) -> float:
    """Return multiplicative factor converting raw dataset comoving lengths to Mpc (h-free)."""
    a_exp = scalar_attr(dataset, "a-scale exponent") if "a-scale exponent" in dataset.attrs else None
    if a_exp is not None and not (
        np.isclose(a_exp, 1.0, atol=1.0e-9) or np.isclose(a_exp, 0.0, atol=1.0e-9)
    ):
        raise ValueError(f"{label}: unexpected a-scale exponent {a_exp} for length")

    h_corr = _cosmological_h_factor(handle, dataset, label=label)

    if CGS_NON_COSMO_ATTR in dataset.attrs:
        return scalar_attr(dataset, CGS_NON_COSMO_ATTR) * h_corr / MPC_IN_CM
    if CGS_PHYS_ATTR in dataset.attrs:
        phys_cgs = scalar_attr(dataset, CGS_PHYS_ATTR)
        if a_exp is None or np.isclose(a_exp, 0.0, atol=1.0e-9):
            return phys_cgs * h_corr / MPC_IN_CM
        scale_a = _get_scale_factor(handle)
        if scale_a is None or scale_a <= 0.0:
            raise ValueError(f"{label}: physical length conversion requires Header Scale-factor/Redshift")
        return (phys_cgs / scale_a) * h_corr / MPC_IN_CM
    if "Units" in handle and "Unit length in cgs (U_L)" in handle["Units"].attrs:
        return scalar_attr(handle["Units"], "Unit length in cgs (U_L)") / MPC_IN_CM

    if allow_fallback:
        warnings.warn(
            f"{label}: missing CGS length conversion metadata; falling back to {fallback_mpc:.3e} Mpc",
            RuntimeWarning,
            stacklevel=2,
        )
        return float(fallback_mpc)
    raise ValueError(f"{label}: missing HDF5 length unit metadata")


def boxsize_vector_to_comoving_mpc(
    handle,
    *,
    allow_fallback: bool = False,
    fallback_mpc: float = LEGACY_LENGTH_FACTOR_MPC,
) -> np.ndarray:
    """Read Header/BoxSize and convert to a 3-element comoving Mpc vector."""
    raw_box = np.asarray(handle["Header"].attrs["BoxSize"], dtype=float).reshape(-1)
    if raw_box.size == 1:
        raw_box = np.repeat(raw_box[0], 3)
    elif raw_box.size != 3:
        raise ValueError(f"Unexpected BoxSize shape: {raw_box.shape}")

    length_factor = None
    if "Units" in handle and "Unit length in cgs (U_L)" in handle["Units"].attrs:
        length_factor = scalar_attr(handle["Units"], "Unit length in cgs (U_L)") / MPC_IN_CM

    if "PartType1" in handle and "Coordinates" in handle["PartType1"]:
        coord_ds = handle["PartType1/Coordinates"]
        has_coord_units = (
            CGS_NON_COSMO_ATTR in coord_ds.attrs or CGS_PHYS_ATTR in coord_ds.attrs
        )
        if has_coord_units:
            coord_factor = dataset_length_to_comoving_mpc_factor(
                handle,
                coord_ds,
                allow_fallback=allow_fallback,
                fallback_mpc=fallback_mpc,
                label="PartType1/Coordinates",
            )
            if length_factor is not None and not np.isclose(coord_factor, length_factor, rtol=1.0e-5):
                raise ValueError(
                    f"Inconsistent length units between Units/U_L ({length_factor:.8g}) "
                    f"and PartType1/Coordinates ({coord_factor:.8g})"
                )
            length_factor = coord_factor

    if length_factor is None:
        if allow_fallback:
            warnings.warn(
                f"Header/BoxSize: missing Units/U_L; falling back to {fallback_mpc:.3e} Mpc/unit",
                RuntimeWarning,
                stacklevel=2,
            )
            length_factor = float(fallback_mpc)
        else:
            raise ValueError("Header/BoxSize: missing HDF5 length unit metadata")

    return raw_box * length_factor


def boxsize_to_comoving_mpc(
    handle,
    *,
    allow_fallback: bool = False,
    fallback_mpc: float = LEGACY_LENGTH_FACTOR_MPC,
) -> float:
    """Read cubic Header/BoxSize in comoving Mpc and validate isotropy."""
    box_vec = boxsize_vector_to_comoving_mpc(
        handle, allow_fallback=allow_fallback, fallback_mpc=fallback_mpc
    )
    if not np.allclose(box_vec, box_vec[0], rtol=1.0e-6, atol=1.0e-12):
        raise ValueError(f"Non-cubic BoxSize encountered: {box_vec}")
    return float(box_vec[0])


def snapshot_particle_mass_msun(
    handle,
    *,
    part_type: str = "PartType1",
    part_type_index: int = 1,
    allow_fallback: bool = False,
    fallback_msun: float = LEGACY_MASS_FACTOR_MSUN,
    check_equal_mass: bool = True,
    sample_size: int = 4096,
) -> float:
    """Return dark-matter particle mass in Msun from HDF5 unit metadata."""
    header = handle["Header"].attrs
    table_mass_raw = None
    for key in ("InitialMassTable", "MassTable"):
        if key in header:
            arr = np.asarray(header[key], dtype=float).reshape(-1)
            if arr.size > part_type_index and arr[part_type_index] > 0.0:
                table_mass_raw = float(arr[part_type_index])
                break

    table_mass_msun = None
    if table_mass_raw is not None:
        if "Units" in handle and "Unit mass in cgs (U_M)" in handle["Units"].attrs:
            mass_unit_msun = scalar_attr(handle["Units"], "Unit mass in cgs (U_M)") / MSUN_IN_G
            table_mass_msun = table_mass_raw * mass_unit_msun
        elif allow_fallback:
            warnings.warn(
                f"Header/InitialMassTable: missing Units/U_M; falling back to {fallback_msun:.3e} Msun/unit",
                RuntimeWarning,
                stacklevel=2,
            )
            table_mass_msun = table_mass_raw * float(fallback_msun)
        else:
            raise ValueError("Header/InitialMassTable: missing Units/Unit mass in cgs (U_M)")

    if part_type in handle and "Masses" in handle[part_type]:
        mass_ds = handle[f"{part_type}/Masses"]
        factor = dataset_mass_to_msun_factor(
            handle,
            mass_ds,
            allow_fallback=allow_fallback,
            fallback_msun=fallback_msun,
            label=f"{part_type}/Masses",
        )
        n_sample = min(len(mass_ds), max(1, int(sample_size)))
        masses_msun = np.asarray(mass_ds[:n_sample], dtype=float) * factor
        med = float(np.median(masses_msun))
        if check_equal_mass and masses_msun.size > 1:
            if not np.allclose(masses_msun, med, rtol=1.0e-5, atol=0.0):
                raise ValueError(
                    f"{part_type}/Masses is not equal-mass in sampled slice "
                    f"(min={masses_msun.min():.6e}, max={masses_msun.max():.6e})"
                )
        if table_mass_msun is not None and not np.isclose(med, table_mass_msun, rtol=1.0e-4):
            raise ValueError(
                f"Inconsistent particle mass between InitialMassTable ({table_mass_msun:.6e} Msun) "
                f"and {part_type}/Masses ({med:.6e} Msun)"
            )
        return med

    if table_mass_msun is not None:
        return table_mass_msun

    raise ValueError(f"Could not determine particle mass for {part_type}")


def validate_redshift_match(
    expected_z: float,
    actual_z: float,
    *,
    label: str = "redshift",
    rtol: float = 1.0e-4,
    atol: float = 1.0e-5,
) -> None:
    """Verify catalog and snapshot redshifts match within tolerance."""
    if not (np.isfinite(expected_z) and np.isfinite(actual_z)):
        raise ValueError(f"{label}: non-finite redshift ({expected_z}, {actual_z})")
    if not np.isclose(expected_z, actual_z, rtol=rtol, atol=atol):
        raise ValueError(f"{label}: redshift mismatch ({expected_z} vs {actual_z})")
