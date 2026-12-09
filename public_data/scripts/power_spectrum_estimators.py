#!/usr/bin/env python3
"""Independent, memory-aware 3D matter power-spectrum estimators and direct-DFT reference."""

from __future__ import annotations

import numpy as np
from scipy.fft import rfftn

ASSIGNMENT_ORDERS = {"ngp": 1, "cic": 2, "pcs": 4}
SHOT_NOISE_MODES = ("equal-mass", "mass-weighted", "none")


def _deposit_chunk_ngp(
    grid: np.ndarray,
    u: np.ndarray,
    masses: np.ndarray,
    resolution: int,
    *,
    voxel_floor: bool = False,
) -> None:
    if voxel_floor:
        idx = np.floor(u).astype(np.int64) % resolution
    else:
        idx = np.floor(u + 0.5).astype(np.int64) % resolution
    flat = (idx[:, 0] * resolution + idx[:, 1]) * resolution + idx[:, 2]
    grid_flat = grid.ravel()
    np.add.at(grid_flat, flat, masses)


def _deposit_chunk_cic(
    grid: np.ndarray,
    u: np.ndarray,
    masses: np.ndarray,
    resolution: int,
) -> None:
    base = np.floor(u).astype(np.int64)
    frac = u - base
    i0 = base % resolution
    i1 = (base + 1) % resolution
    w0 = 1.0 - frac
    w1 = frac

    grid_flat = grid.ravel()
    for sx, wx in ((i0[:, 0], w0[:, 0]), (i1[:, 0], w1[:, 0])):
        px = sx * resolution
        for sy, wy in ((i0[:, 1], w0[:, 1]), (i1[:, 1], w1[:, 1])):
            pxy = (px + sy) * resolution
            wxy = masses * wx * wy
            for sz, wz in ((i0[:, 2], w0[:, 2]), (i1[:, 2], w1[:, 2])):
                np.add.at(grid_flat, pxy + sz, wxy * wz)


def _pcs_weights_1d(u_axis: np.ndarray, resolution: int):
    base = np.floor(u_axis).astype(np.int64)
    t = u_axis - base
    omt = 1.0 - t
    inv6 = 1.0 / 6.0
    w_m1 = inv6 * (omt ** 3)
    w_0 = inv6 * (4.0 - 6.0 * (t ** 2) + 3.0 * (t ** 3))
    w_p1 = inv6 * (4.0 - 6.0 * (omt ** 2) + 3.0 * (omt ** 3))
    w_p2 = inv6 * (t ** 3)
    return (
        ((base - 1) % resolution, w_m1),
        (base % resolution, w_0),
        ((base + 1) % resolution, w_p1),
        ((base + 2) % resolution, w_p2),
    )


def _deposit_chunk_pcs(
    grid: np.ndarray,
    u: np.ndarray,
    masses: np.ndarray,
    resolution: int,
) -> None:
    x_terms = _pcs_weights_1d(u[:, 0], resolution)
    y_terms = _pcs_weights_1d(u[:, 1], resolution)
    z_terms = _pcs_weights_1d(u[:, 2], resolution)
    grid_flat = grid.ravel()

    for ix, wx in x_terms:
        px = ix * resolution
        for iy, wy in y_terms:
            pxy = (px + iy) * resolution
            wxy = masses * wx * wy
            for iz, wz in z_terms:
                np.add.at(grid_flat, pxy + iz, wxy * wz)


def deposit_particles_chunked(
    coords: np.ndarray,
    masses: np.ndarray | None,
    box_size: float,
    resolution: int,
    *,
    assignment: str = "pcs",
    shift_cells: float = 0.0,
    chunk_size: int = 250_000,
    voxel_floor_ngp: bool = False,
) -> tuple[np.ndarray, float, float, int]:
    """Stream particles onto a periodic 3D mesh, returning (mass_grid, sum_m, sum_m2, n_part)."""
    assignment_key = assignment.lower()
    if assignment_key not in ASSIGNMENT_ORDERS:
        raise ValueError(f"Unsupported assignment '{assignment}'. Choose from {tuple(ASSIGNMENT_ORDERS)}")
    res = int(resolution)
    if res < 4:
        raise ValueError(f"resolution must be >= 4 (got {res})")
    box = float(box_size)
    if not np.isfinite(box) or box <= 0.0:
        raise ValueError(f"box_size must be positive and finite (got {box_size})")

    n_part = len(coords)
    if n_part == 0:
        raise ValueError("Cannot deposit empty particle array")

    grid = np.zeros((res, res, res), dtype=np.float64)
    scale = res / box
    sum_m = 0.0
    sum_m2 = 0.0

    for start in range(0, n_part, int(chunk_size)):
        stop = min(start + int(chunk_size), n_part)
        xyz = np.asarray(coords[start:stop], dtype=np.float64)
        if masses is None:
            m_chunk = np.ones(stop - start, dtype=np.float64)
        else:
            m_chunk = np.asarray(masses[start:stop], dtype=np.float64).reshape(-1)
            if m_chunk.size == 1 and (stop - start) > 1:
                m_chunk = np.repeat(m_chunk[0], stop - start)
        sum_m += float(np.sum(m_chunk, dtype=np.float64))
        sum_m2 += float(np.sum(m_chunk * m_chunk, dtype=np.float64))
        u = xyz * scale + shift_cells

        if assignment_key == "ngp":
            _deposit_chunk_ngp(grid, u, m_chunk, res, voxel_floor=voxel_floor_ngp)
        elif assignment_key == "cic":
            _deposit_chunk_cic(grid, u, m_chunk, res)
        else:
            _deposit_chunk_pcs(grid, u, m_chunk, res)

    if sum_m <= 0.0 or not np.isfinite(sum_m):
        raise ValueError(f"Total particle mass must be finite and positive (got {sum_m})")
    return grid, sum_m, sum_m2, n_part


def _rfftn_overdensity(grid: np.ndarray, total_mass: float, workers: int = 1) -> np.ndarray:
    mean_cell_mass = total_mass / float(grid.size)
    delta = grid / mean_cell_mass - 1.0
    return rfftn(delta, workers=workers) / float(grid.size)


def compute_power_spectrum(
    coords: np.ndarray,
    masses: np.ndarray | None,
    box_size: float,
    *,
    resolution: int = 256,
    assignment: str = "pcs",
    interlace: bool = True,
    deconvolve: bool = True,
    shot_noise_mode: str = "equal-mass",
    wavenumber_bins: np.ndarray | None = None,
    workers: int = 1,
    chunk_size: int = 250_000,
    voxel_floor_ngp: bool = False,
) -> dict[str, object]:
    """Compute raw and shot-noise-subtracted 3D P(k) using exact R2C Hermitian weighting."""
    assignment_key = assignment.lower()
    if assignment_key not in ASSIGNMENT_ORDERS:
        raise ValueError(f"Unsupported assignment '{assignment}'")
    if shot_noise_mode not in SHOT_NOISE_MODES:
        raise ValueError(f"Unsupported shot_noise_mode '{shot_noise_mode}'")

    res = int(resolution)
    box = float(box_size)
    order = ASSIGNMENT_ORDERS[assignment_key]

    grid0, sum_m, sum_m2, n_part = deposit_particles_chunked(
        coords,
        masses,
        box,
        res,
        assignment=assignment_key,
        shift_cells=0.0,
        chunk_size=chunk_size,
        voxel_floor_ngp=voxel_floor_ngp,
    )
    delta_k = _rfftn_overdensity(grid0, sum_m, workers=workers)

    cell_size = box / res
    dk = 2.0 * np.pi / box
    kx = np.fft.fftfreq(res, d=cell_size) * (2.0 * np.pi)
    ky = kx
    kz = np.fft.rfftfreq(res, d=cell_size) * (2.0 * np.pi)

    if interlace:
        grid_shift, sum_m_shift, _, _ = deposit_particles_chunked(
            coords,
            masses,
            box,
            res,
            assignment=assignment_key,
            shift_cells=0.5,
            chunk_size=chunk_size,
            voxel_floor_ngp=voxel_floor_ngp,
        )
        delta_k_shift = _rfftn_overdensity(grid_shift, sum_m_shift, workers=workers)
        # Align shifted grid (x + H/2) back to unshifted frame via exp(+i k . H/2)
        half_h = 0.5 * cell_size
        phase_x = np.exp(1j * kx * half_h)[:, None, None]
        phase_y = np.exp(1j * ky * half_h)[None, :, None]
        phase_z = np.exp(1j * kz * half_h)[None, None, :]
        delta_k = 0.5 * (delta_k + delta_k_shift * phase_x * phase_y * phase_z)

    if deconvolve:
        # np.sinc(x) = sin(pi x)/(pi x); argument k_d * H / (2 pi) gives sin(k_d H / 2) / (k_d H / 2).
        wx = np.sinc(kx * cell_size / (2.0 * np.pi)) ** order
        wy = np.sinc(ky * cell_size / (2.0 * np.pi)) ** order
        wz = np.sinc(kz * cell_size / (2.0 * np.pi)) ** order
        window = wx[:, None, None] * wy[None, :, None] * wz[None, None, :]
        delta_k = np.divide(
            delta_k,
            window,
            out=np.zeros_like(delta_k),
            where=np.abs(window) > 1.0e-12,
        )

    volume = box**3
    power_3d = (delta_k.real**2 + delta_k.imag**2) * volume

    # R2C multiplicity weights: 1 on self-conjugate planes kz=0 and kz=N/2, 2 on 0 < kz < N/2
    r2c_weights = np.full(kz.size, 2.0, dtype=np.float64)
    r2c_weights[0] = 1.0
    if res % 2 == 0:
        r2c_weights[-1] = 1.0

    k_mag = np.sqrt(kx[:, None, None] ** 2 + ky[None, :, None] ** 2 + kz[None, None, :] ** 2)
    w_3d = np.broadcast_to(r2c_weights[None, None, :], k_mag.shape)

    # Exclude k=0 DC mode from binning
    nonzero = k_mag > 0.0
    k_flat = k_mag[nonzero]
    p_flat = power_3d[nonzero]
    w_flat = w_3d[nonzero]

    if wavenumber_bins is None:
        kbins = np.arange(0.5, res // 2 + 1, 1.0) * dk
    else:
        kbins = np.asarray(wavenumber_bins, dtype=np.float64)

    mode_counts, _ = np.histogram(k_flat, bins=kbins, weights=w_flat)
    k_sum, _ = np.histogram(k_flat, bins=kbins, weights=k_flat * w_flat)
    p_sum, _ = np.histogram(k_flat, bins=kbins, weights=p_flat * w_flat)

    valid = mode_counts > 0
    k_centers = np.full(kbins.size - 1, np.nan, dtype=np.float64)
    p_raw = np.full(kbins.size - 1, np.nan, dtype=np.float64)
    k_centers[valid] = k_sum[valid] / mode_counts[valid]
    p_raw[valid] = p_sum[valid] / mode_counts[valid]

    shot_equal = volume / float(n_part)
    shot_weighted = volume * sum_m2 / (sum_m * sum_m)
    if shot_noise_mode == "equal-mass":
        shot_used = shot_equal
    elif shot_noise_mode == "mass-weighted":
        shot_used = shot_weighted
    else:
        shot_used = 0.0

    p_shot_sub = p_raw - shot_used
    k_ny_analysis = np.pi * res / box
    n_part_1d = float(round(n_part ** (1.0 / 3.0)))
    k_ny_particle = np.pi * n_part_1d / box

    return {
        "k": k_centers,
        "P_raw": p_raw,
        "P_shot_subtracted": p_shot_sub,
        "n_modes": mode_counts,
        "shot_noise_equal_mass": float(shot_equal),
        "shot_noise_mass_weighted": float(shot_weighted),
        "shot_noise_value": float(shot_used),
        "shot_noise_mode": shot_noise_mode,
        "assignment": assignment_key,
        "interlacing": bool(interlace),
        "deconvolved": bool(deconvolve),
        "resolution": int(res),
        "box_size": float(box),
        "n_particles": int(n_part),
        "total_mass": float(sum_m),
        "k_nyquist_analysis": float(k_ny_analysis),
        "k_nyquist_particle": float(k_ny_particle),
    }


def direct_dft_modes(
    coords: np.ndarray,
    masses: np.ndarray | None,
    box_size: float,
    k_vectors: np.ndarray,
    *,
    chunk_size: int = 100_000,
) -> dict[str, np.ndarray]:
    """Evaluate exact particle-level DFT modes delta(k) = sum m_j exp(-i k.x_j) / sum m_j."""
    k_vecs = np.asarray(k_vectors, dtype=np.float64)
    if k_vecs.ndim != 2 or k_vecs.shape[1] != 3:
        raise ValueError(f"k_vectors must have shape (M, 3), got {k_vecs.shape}")

    n_part = len(coords)
    sum_m = 0.0
    sum_m2 = 0.0
    accum = np.zeros(k_vecs.shape[0], dtype=np.complex128)

    for start in range(0, n_part, int(chunk_size)):
        stop = min(start + int(chunk_size), n_part)
        xyz = np.asarray(coords[start:stop], dtype=np.float64)
        if masses is None:
            m_chunk = np.ones(stop - start, dtype=np.float64)
        else:
            m_chunk = np.asarray(masses[start:stop], dtype=np.float64).reshape(-1)
            if m_chunk.size == 1 and (stop - start) > 1:
                m_chunk = np.repeat(m_chunk[0], stop - start)
        sum_m += float(np.sum(m_chunk))
        sum_m2 += float(np.sum(m_chunk * m_chunk))
        phase = xyz @ k_vecs.T
        accum += np.exp(-1j * phase).T @ m_chunk

    delta_k = accum / sum_m
    volume = float(box_size) ** 3
    p_raw = (delta_k.real**2 + delta_k.imag**2) * volume
    k_mag = np.linalg.norm(k_vecs, axis=1)
    shot_equal = volume / float(n_part)
    shot_weighted = volume * sum_m2 / (sum_m * sum_m)
    return {
        "k_vectors": k_vecs,
        "k": k_mag,
        "delta_k": delta_k,
        "P_raw": p_raw,
        "P_shot_subtracted_equal": p_raw - shot_equal,
        "P_shot_subtracted_weighted": p_raw - shot_weighted,
    }
