#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <omp.h>

static inline int64_t wrap_idx(int64_t i, int64_t res) {
    int64_t m = i % res;
    return (m < 0) ? (m + res) : m;
}

void deposit_ngp_f64(
    const double *coords,
    int64_t n,
    double box,
    int res,
    double *grid,
    double shift,
    int voxel_floor
) {
    const double scale = (double)res / box;
    const int64_t r64 = (int64_t)res;
    #pragma omp parallel for schedule(static)
    for (int64_t i = 0; i < n; ++i) {
        const double ux = coords[3 * i + 0] * scale + shift;
        const double uy = coords[3 * i + 1] * scale + shift;
        const double uz = coords[3 * i + 2] * scale + shift;
        const double off = voxel_floor ? 0.0 : 0.5;
        const int64_t ix = wrap_idx((int64_t)floor(ux + off), r64);
        const int64_t iy = wrap_idx((int64_t)floor(uy + off), r64);
        const int64_t iz = wrap_idx((int64_t)floor(uz + off), r64);
        const int64_t flat = (ix * r64 + iy) * r64 + iz;
        #pragma omp atomic update
        grid[flat] += 1.0;
    }
}

void deposit_ngp_f32(
    const double *coords,
    int64_t n,
    double box,
    int res,
    float *grid,
    double shift,
    int voxel_floor
) {
    const double scale = (double)res / box;
    const int64_t r64 = (int64_t)res;
    #pragma omp parallel for schedule(static)
    for (int64_t i = 0; i < n; ++i) {
        const double ux = coords[3 * i + 0] * scale + shift;
        const double uy = coords[3 * i + 1] * scale + shift;
        const double uz = coords[3 * i + 2] * scale + shift;
        const double off = voxel_floor ? 0.0 : 0.5;
        const int64_t ix = wrap_idx((int64_t)floor(ux + off), r64);
        const int64_t iy = wrap_idx((int64_t)floor(uy + off), r64);
        const int64_t iz = wrap_idx((int64_t)floor(uz + off), r64);
        const int64_t flat = (ix * r64 + iy) * r64 + iz;
        #pragma omp atomic update
        grid[flat] += 1.0f;
    }
}

void deposit_cic_f64(
    const double *coords,
    int64_t n,
    double box,
    int res,
    double *grid,
    double shift
) {
    const double scale = (double)res / box;
    const int64_t r64 = (int64_t)res;
    #pragma omp parallel for schedule(static)
    for (int64_t i = 0; i < n; ++i) {
        const double ux = coords[3 * i + 0] * scale + shift;
        const double uy = coords[3 * i + 1] * scale + shift;
        const double uz = coords[3 * i + 2] * scale + shift;

        const int64_t bx = (int64_t)floor(ux);
        const int64_t by = (int64_t)floor(uy);
        const int64_t bz = (int64_t)floor(uz);

        const double dx = ux - (double)bx;
        const double dy = uy - (double)by;
        const double dz = uz - (double)bz;

        const int64_t ix[2] = {wrap_idx(bx, r64), wrap_idx(bx + 1, r64)};
        const int64_t iy[2] = {wrap_idx(by, r64), wrap_idx(by + 1, r64)};
        const int64_t iz[2] = {wrap_idx(bz, r64), wrap_idx(bz + 1, r64)};

        const double wx[2] = {1.0 - dx, dx};
        const double wy[2] = {1.0 - dy, dy};
        const double wz[2] = {1.0 - dz, dz};

        for (int a = 0; a < 2; ++a) {
            const int64_t px = ix[a] * r64;
            for (int b = 0; b < 2; ++b) {
                const int64_t pxy = (px + iy[b]) * r64;
                const double wxy = wx[a] * wy[b];
                for (int c = 0; c < 2; ++c) {
                    const int64_t flat = pxy + iz[c];
                    const double val = wxy * wz[c];
                    #pragma omp atomic update
                    grid[flat] += val;
                }
            }
        }
    }
}

static inline void pcs_1d(double u, int64_t res, int64_t idx[4], double w[4]) {
    const int64_t base = (int64_t)floor(u);
    const double t = u - (double)base;
    const double omt = 1.0 - t;
    const double inv6 = 1.0 / 6.0;
    idx[0] = wrap_idx(base - 1, res);
    idx[1] = wrap_idx(base, res);
    idx[2] = wrap_idx(base + 1, res);
    idx[3] = wrap_idx(base + 2, res);
    w[0] = inv6 * omt * omt * omt;
    w[1] = inv6 * (4.0 - 6.0 * t * t + 3.0 * t * t * t);
    w[2] = inv6 * (4.0 - 6.0 * omt * omt + 3.0 * omt * omt * omt);
    w[3] = inv6 * t * t * t;
}

void deposit_pcs_f64(
    const double *coords,
    int64_t n,
    double box,
    int res,
    double *grid,
    double shift
) {
    const double scale = (double)res / box;
    const int64_t r64 = (int64_t)res;
    #pragma omp parallel for schedule(static)
    for (int64_t i = 0; i < n; ++i) {
        int64_t ix[4], iy[4], iz[4];
        double wx[4], wy[4], wz[4];
        pcs_1d(coords[3 * i + 0] * scale + shift, r64, ix, wx);
        pcs_1d(coords[3 * i + 1] * scale + shift, r64, iy, wy);
        pcs_1d(coords[3 * i + 2] * scale + shift, r64, iz, wz);

        for (int a = 0; a < 4; ++a) {
            const int64_t px = ix[a] * r64;
            for (int b = 0; b < 4; ++b) {
                const int64_t pxy = (px + iy[b]) * r64;
                const double wxy = wx[a] * wy[b];
                for (int c = 0; c < 4; ++c) {
                    const int64_t flat = pxy + iz[c];
                    const double val = wxy * wz[c];
                    #pragma omp atomic update
                    grid[flat] += val;
                }
            }
        }
    }
}

void deposit_pcs_f32(
    const double *coords,
    int64_t n,
    double box,
    int res,
    float *grid,
    double shift
) {
    const double scale = (double)res / box;
    const int64_t r64 = (int64_t)res;
    #pragma omp parallel for schedule(static)
    for (int64_t i = 0; i < n; ++i) {
        int64_t ix[4], iy[4], iz[4];
        double wx[4], wy[4], wz[4];
        pcs_1d(coords[3 * i + 0] * scale + shift, r64, ix, wx);
        pcs_1d(coords[3 * i + 1] * scale + shift, r64, iy, wy);
        pcs_1d(coords[3 * i + 2] * scale + shift, r64, iz, wz);

        for (int a = 0; a < 4; ++a) {
            const int64_t px = ix[a] * r64;
            for (int b = 0; b < 4; ++b) {
                const int64_t pxy = (px + iy[b]) * r64;
                const double wxy = wx[a] * wy[b];
                for (int c = 0; c < 4; ++c) {
                    const int64_t flat = pxy + iz[c];
                    const float val = (float)(wxy * wz[c]);
                    #pragma omp atomic update
                    grid[flat] += val;
                }
            }
        }
    }
}

void direct_dft_chunk_f64(
    const double *coords,
    int64_t n,
    const double *kvecs,
    int n_k,
    double *out_re,
    double *out_im
) {
    #pragma omp parallel
    {
        double *loc_re = (double *)calloc((size_t)n_k, sizeof(double));
        double *loc_im = (double *)calloc((size_t)n_k, sizeof(double));
        #pragma omp for schedule(static) nowait
        for (int64_t i = 0; i < n; ++i) {
            const double x = coords[3 * i + 0];
            const double y = coords[3 * i + 1];
            const double z = coords[3 * i + 2];
            for (int m = 0; m < n_k; ++m) {
                const double ph = kvecs[3 * m + 0] * x + kvecs[3 * m + 1] * y + kvecs[3 * m + 2] * z;
                loc_re[m] += cos(ph);
                loc_im[m] -= sin(ph);
            }
        }
        #pragma omp critical
        {
            for (int m = 0; m < n_k; ++m) {
                out_re[m] += loc_re[m];
                out_im[m] += loc_im[m];
            }
        }
        free(loc_re);
        free(loc_im);
    }
}
