#pragma once

#include "native/core/frame_buffer.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace filmtool::native::vfx {

// Cell-centred velocity and pressure fields. The first implementation uses
// periodic boundaries so the discrete divergence, gradient, and Laplacian
// share one consistent seven-point stencil.
struct VelocityGrid {
    static constexpr std::size_t max_cells = 2000000U;

    std::uint32_t nx{0U}, ny{0U}, nz{0U};
    std::vector<float> u, v, w, pressure, pressure_scratch;

    VelocityGrid() = default;

    VelocityGrid(std::uint32_t x, std::uint32_t y, std::uint32_t z)
        : nx(x), ny(y), nz(z) {
        if (x < 2U || y < 2U || z < 2U) {
            nx = ny = nz = 0U;
            return;
        }
        const auto xy = static_cast<std::uint64_t>(x) * y;
        if (xy > max_cells || static_cast<std::uint64_t>(z) > max_cells / xy) {
            nx = ny = nz = 0U;
            return;
        }
        const auto count = static_cast<std::size_t>(xy * z);
        u.assign(count, 0.0F);
        v.assign(count, 0.0F);
        w.assign(count, 0.0F);
        pressure.assign(count, 0.0F);
        pressure_scratch.assign(count, 0.0F);
    }

    [[nodiscard]] std::size_t index(std::uint32_t x, std::uint32_t y,
                                    std::uint32_t z) const noexcept {
        return (static_cast<std::size_t>(z) * ny + y) * nx + x;
    }

    [[nodiscard]] bool valid() const noexcept {
        if (nx < 2U || ny < 2U || nz < 2U) return false;
        const auto xy = static_cast<std::uint64_t>(nx) * ny;
        if (xy > max_cells || static_cast<std::uint64_t>(nz) > max_cells / xy)
            return false;
        const auto count = static_cast<std::size_t>(xy * nz);
        if (u.size() != count || v.size() != count || w.size() != count ||
            pressure.size() != count || pressure_scratch.size() != count)
            return false;
        for (std::size_t i = 0; i < count; ++i) {
            if (!std::isfinite(u[i]) || !std::isfinite(v[i]) ||
                !std::isfinite(w[i]) || !std::isfinite(pressure[i]) ||
                !std::isfinite(pressure_scratch[i]))
                return false;
        }
        return true;
    }

    [[nodiscard]] std::uint32_t wrap_x(int x) const noexcept {
        const int n = static_cast<int>(nx);
        return static_cast<std::uint32_t>((x % n + n) % n);
    }
    [[nodiscard]] std::uint32_t wrap_y(int y) const noexcept {
        const int n = static_cast<int>(ny);
        return static_cast<std::uint32_t>((y % n + n) % n);
    }
    [[nodiscard]] std::uint32_t wrap_z(int z) const noexcept {
        const int n = static_cast<int>(nz);
        return static_cast<std::uint32_t>((z % n + n) % n);
    }
};

struct ProjectionParams {
    float cell_x{1.0F};
    float cell_y{1.0F};
    float cell_z{1.0F};
    std::uint32_t iterations{48U};
};

[[nodiscard]] inline float velocity_divergence(
    const VelocityGrid& grid, std::uint32_t x, std::uint32_t y,
    std::uint32_t z, const ProjectionParams& params) noexcept {
    const auto i = grid.index(x, y, z);
    const auto xm = grid.index(grid.wrap_x(static_cast<int>(x) - 1),
                               y, z);
    const auto ym = grid.index(x, grid.wrap_y(static_cast<int>(y) - 1),
                               z);
    const auto zm = grid.index(x, y,
                               grid.wrap_z(static_cast<int>(z) - 1));
    return (grid.u[i] - grid.u[xm]) / params.cell_x +
           (grid.v[i] - grid.v[ym]) / params.cell_y +
           (grid.w[i] - grid.w[zm]) / params.cell_z;
}

[[nodiscard]] inline double divergence_l2(const VelocityGrid& grid,
                                            const ProjectionParams& params) noexcept {
    if (!grid.valid()) return 0.0;
    double sum = 0.0;
    for (std::uint32_t z = 0; z < grid.nz; ++z) {
        for (std::uint32_t y = 0; y < grid.ny; ++y) {
            for (std::uint32_t x = 0; x < grid.nx; ++x) {
                const double d = velocity_divergence(grid, x, y, z, params);
                sum += d * d;
            }
        }
    }
    return std::sqrt(sum / static_cast<double>(grid.u.size()));
}

// Solves the periodic Poisson equation with bounded Jacobi iterations, then
// subtracts the forward pressure gradient. This is a deterministic CPU
// projection stage, not a high-order or physically validated fluid solver.
[[nodiscard]] inline core::ErrorCode project_velocity(
    VelocityGrid& grid, const ProjectionParams& params = {}) noexcept {
    if (!grid.valid()) return core::ErrorCode::EmptyBuffer;
    if (!std::isfinite(params.cell_x) || !std::isfinite(params.cell_y) ||
        !std::isfinite(params.cell_z) || params.cell_x <= 0.0F ||
        params.cell_y <= 0.0F || params.cell_z <= 0.0F ||
        params.iterations == 0U || params.iterations > 200U) {
        return core::ErrorCode::InvalidParameter;
    }

    const float ix2 = 1.0F / (params.cell_x * params.cell_x);
    const float iy2 = 1.0F / (params.cell_y * params.cell_y);
    const float iz2 = 1.0F / (params.cell_z * params.cell_z);
    const float denominator = 2.0F * (ix2 + iy2 + iz2);
    if (!std::isfinite(denominator) || denominator <= 0.0F)
        return core::ErrorCode::InvalidParameter;

    std::fill(grid.pressure.begin(), grid.pressure.end(), 0.0F);
    for (std::uint32_t iteration = 0; iteration < params.iterations; ++iteration) {
        for (std::uint32_t z = 0; z < grid.nz; ++z) {
            for (std::uint32_t y = 0; y < grid.ny; ++y) {
                for (std::uint32_t x = 0; x < grid.nx; ++x) {
                    const auto i = grid.index(x, y, z);
                    const auto xp = grid.index(grid.wrap_x(static_cast<int>(x) + 1), y, z);
                    const auto xm = grid.index(grid.wrap_x(static_cast<int>(x) - 1), y, z);
                    const auto yp = grid.index(x, grid.wrap_y(static_cast<int>(y) + 1), z);
                    const auto ym = grid.index(x, grid.wrap_y(static_cast<int>(y) - 1), z);
                    const auto zp = grid.index(x, y, grid.wrap_z(static_cast<int>(z) + 1));
                    const auto zm = grid.index(x, y, grid.wrap_z(static_cast<int>(z) - 1));
                    const float div = velocity_divergence(grid, x, y, z, params);
                    grid.pressure_scratch[i] =
                        ((grid.pressure[xp] + grid.pressure[xm]) * ix2 +
                         (grid.pressure[yp] + grid.pressure[ym]) * iy2 +
                         (grid.pressure[zp] + grid.pressure[zm]) * iz2 - div) /
                        denominator;
                }
            }
        }
        grid.pressure.swap(grid.pressure_scratch);
    }

    for (std::uint32_t z = 0; z < grid.nz; ++z) {
        for (std::uint32_t y = 0; y < grid.ny; ++y) {
            for (std::uint32_t x = 0; x < grid.nx; ++x) {
                const auto i = grid.index(x, y, z);
                const auto xp = grid.index(grid.wrap_x(static_cast<int>(x) + 1), y, z);
                const auto yp = grid.index(x, grid.wrap_y(static_cast<int>(y) + 1), z);
                const auto zp = grid.index(x, y, grid.wrap_z(static_cast<int>(z) + 1));
                grid.u[i] -= (grid.pressure[xp] - grid.pressure[i]) / params.cell_x;
                grid.v[i] -= (grid.pressure[yp] - grid.pressure[i]) / params.cell_y;
                grid.w[i] -= (grid.pressure[zp] - grid.pressure[i]) / params.cell_z;
            }
        }
    }
    return grid.valid() ? core::ErrorCode::Ok : core::ErrorCode::InvalidParameter;
}

} // namespace filmtool::native::vfx
