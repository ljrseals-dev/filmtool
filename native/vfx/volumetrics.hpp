#pragma once

#include "native/core/frame_buffer.hpp"
#include "native/vfx/simulation.hpp"
#include "native/vfx/velocity_field.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace filmtool::native::vfx {

struct SmokeTransportParams {
    // Grid-space velocity, in voxels per second.
    Vec3 velocity{0.0F, 0.0F, 0.0F};
    // Additional upward velocity in voxels per second.
    float buoyancy{0.35F};
    // Explicit six-neighbour diffusion coefficient (voxels^2 / second).
    float diffusion{0.08F};
    // Exponential density loss per second.
    float dissipation{0.12F};
};

[[nodiscard]] inline float sample_trilinear(
    const SmokeGrid& grid, float x, float y, float z) noexcept {
    const float max_x = static_cast<float>(grid.nx - 1U);
    const float max_y = static_cast<float>(grid.ny - 1U);
    const float max_z = static_cast<float>(grid.nz - 1U);
    x = std::clamp(x, 0.0F, max_x);
    y = std::clamp(y, 0.0F, max_y);
    z = std::clamp(z, 0.0F, max_z);

    const auto x0 = static_cast<std::uint32_t>(x);
    const auto y0 = static_cast<std::uint32_t>(y);
    const auto z0 = static_cast<std::uint32_t>(z);
    const auto x1 = std::min(x0 + 1U, grid.nx - 1U);
    const auto y1 = std::min(y0 + 1U, grid.ny - 1U);
    const auto z1 = std::min(z0 + 1U, grid.nz - 1U);
    const float tx = x - static_cast<float>(x0);
    const float ty = y - static_cast<float>(y0);
    const float tz = z - static_cast<float>(z0);

    const float c00 = grid.density[grid.index(x0, y0, z0)] * (1.0F - tx) +
                      grid.density[grid.index(x1, y0, z0)] * tx;
    const float c10 = grid.density[grid.index(x0, y1, z0)] * (1.0F - tx) +
                      grid.density[grid.index(x1, y1, z0)] * tx;
    const float c01 = grid.density[grid.index(x0, y0, z1)] * (1.0F - tx) +
                      grid.density[grid.index(x1, y0, z1)] * tx;
    const float c11 = grid.density[grid.index(x0, y1, z1)] * (1.0F - tx) +
                      grid.density[grid.index(x1, y1, z1)] * tx;
    const float c0 = c00 * (1.0F - ty) + c10 * ty;
    const float c1 = c01 * (1.0F - ty) + c11 * ty;
    return c0 * (1.0F - tz) + c1 * tz;
}

// Deterministic semi-Lagrangian scalar transport. The velocity field is
// intentionally uniform in this first CPU implementation; callers can
// supply wind and buoyancy without introducing nondeterministic scheduling.
[[nodiscard]] inline core::ErrorCode advance_smoke(
    SmokeGrid& grid, float dt, const SmokeTransportParams& params = {}) {
    if (!grid.valid()) return core::ErrorCode::EmptyBuffer;
    if (!std::isfinite(dt) || dt <= 0.0F || dt > 0.1F ||
        !params.velocity.finite() || !std::isfinite(params.buoyancy) ||
        !std::isfinite(params.diffusion) || params.diffusion < 0.0F ||
        !std::isfinite(params.dissipation) || params.dissipation < 0.0F ||
        params.dissipation > 100.0F ||
        params.diffusion * dt > (1.0F / 6.0F)) {
        return core::ErrorCode::InvalidParameter;
    }

    const Vec3 velocity{
        params.velocity.x, params.velocity.y + params.buoyancy,
        params.velocity.z};
    const float decay = std::exp(-params.dissipation * dt);
    const float alpha = params.diffusion * dt;
    std::vector<float> advected(grid.density.size());

    for (std::uint32_t z = 0; z < grid.nz; ++z) {
        for (std::uint32_t y = 0; y < grid.ny; ++y) {
            for (std::uint32_t x = 0; x < grid.nx; ++x) {
                const float back_x = static_cast<float>(x) - velocity.x * dt;
                const float back_y = static_cast<float>(y) - velocity.y * dt;
                const float back_z = static_cast<float>(z) - velocity.z * dt;
                advected[grid.index(x, y, z)] =
                    sample_trilinear(grid, back_x, back_y, back_z) * decay;
            }
        }
    }

    const auto at = [&grid, &advected](int x, int y, int z) noexcept {
        const auto cx = static_cast<std::uint32_t>(
            std::clamp(x, 0, static_cast<int>(grid.nx) - 1));
        const auto cy = static_cast<std::uint32_t>(
            std::clamp(y, 0, static_cast<int>(grid.ny) - 1));
        const auto cz = static_cast<std::uint32_t>(
            std::clamp(z, 0, static_cast<int>(grid.nz) - 1));
        return advected[grid.index(cx, cy, cz)];
    };

    for (std::uint32_t z = 0; z < grid.nz; ++z) {
        for (std::uint32_t y = 0; y < grid.ny; ++y) {
            for (std::uint32_t x = 0; x < grid.nx; ++x) {
                const auto i = grid.index(x, y, z);
                const int ix = static_cast<int>(x);
                const int iy = static_cast<int>(y);
                const int iz = static_cast<int>(z);
                const float center = advected[i];
                const float neighbours =
                    at(ix - 1, iy, iz) + at(ix + 1, iy, iz) +
                    at(ix, iy - 1, iz) + at(ix, iy + 1, iz) +
                    at(ix, iy, iz - 1) + at(ix, iy, iz + 1);
                grid.scratch[i] = std::clamp(
                    center * (1.0F - 6.0F * alpha) +
                    neighbours * alpha, 0.0F, 1.0F);
            }
        }
    }
    grid.density.swap(grid.scratch);
    return core::ErrorCode::Ok;
}


[[nodiscard]] inline Vec3 sample_velocity_trilinear(
    const VelocityGrid& grid, float x, float y, float z) noexcept {
    x = std::clamp(x, 0.0F, static_cast<float>(grid.nx - 1U));
    y = std::clamp(y, 0.0F, static_cast<float>(grid.ny - 1U));
    z = std::clamp(z, 0.0F, static_cast<float>(grid.nz - 1U));
    const auto x0=static_cast<std::uint32_t>(x), y0=static_cast<std::uint32_t>(y);
    const auto z0=static_cast<std::uint32_t>(z);
    const auto x1=std::min(x0+1U,grid.nx-1U);
    const auto y1=std::min(y0+1U,grid.ny-1U);
    const auto z1=std::min(z0+1U,grid.nz-1U);
    const float tx=x-static_cast<float>(x0), ty=y-static_cast<float>(y0);
    const float tz=z-static_cast<float>(z0);
    const auto sample=[&](const std::vector<float>& field) noexcept {
        const float c00=field[grid.index(x0,y0,z0)]*(1.0F-tx)+field[grid.index(x1,y0,z0)]*tx;
        const float c10=field[grid.index(x0,y1,z0)]*(1.0F-tx)+field[grid.index(x1,y1,z0)]*tx;
        const float c01=field[grid.index(x0,y0,z1)]*(1.0F-tx)+field[grid.index(x1,y0,z1)]*tx;
        const float c11=field[grid.index(x0,y1,z1)]*(1.0F-tx)+field[grid.index(x1,y1,z1)]*tx;
        const float c0=c00*(1.0F-ty)+c10*ty;
        const float c1=c01*(1.0F-ty)+c11*ty;
        return c0*(1.0F-tz)+c1*tz;
    };
    return {sample(grid.u),sample(grid.v),sample(grid.w)};
}

// Semi-Lagrangian smoke advection driven by the projected per-voxel velocity
// field. A midpoint trace samples the field twice to reduce first-order
// trajectory error while retaining deterministic serial evaluation.
[[nodiscard]] inline core::ErrorCode advance_smoke(
    SmokeGrid& grid, const VelocityGrid& velocity, float dt,
    const SmokeTransportParams& params = {}) {
    if (!grid.valid() || !velocity.valid() ||
        grid.nx != velocity.nx || grid.ny != velocity.ny ||
        grid.nz != velocity.nz) return core::ErrorCode::DimensionMismatch;
    if (!std::isfinite(dt) || dt <= 0.0F || dt > 0.1F ||
        !params.velocity.finite() || !std::isfinite(params.buoyancy) ||
        !std::isfinite(params.diffusion) || params.diffusion < 0.0F ||
        !std::isfinite(params.dissipation) || params.dissipation < 0.0F ||
        params.dissipation > 100.0F ||
        params.diffusion * dt > (1.0F / 6.0F))
        return core::ErrorCode::InvalidParameter;

    const float decay=std::exp(-params.dissipation*dt);
    const float alpha=params.diffusion*dt;
    std::vector<float> advected(grid.density.size());
    for(std::uint32_t z=0;z<grid.nz;++z) {
        for(std::uint32_t y=0;y<grid.ny;++y) {
            for(std::uint32_t x=0;x<grid.nx;++x) {
                const float px=static_cast<float>(x), py=static_cast<float>(y), pz=static_cast<float>(z);
                Vec3 v0=sample_velocity_trilinear(velocity,px,py,pz);
                v0.x+=params.velocity.x;
                v0.y+=params.velocity.y+params.buoyancy;
                v0.z+=params.velocity.z;
                const Vec3 midpoint{px-0.5F*dt*v0.x,py-0.5F*dt*v0.y,pz-0.5F*dt*v0.z};
                Vec3 vm=sample_velocity_trilinear(velocity,midpoint.x,midpoint.y,midpoint.z);
                vm.x+=params.velocity.x;
                vm.y+=params.velocity.y+params.buoyancy;
                vm.z+=params.velocity.z;
                const float back_x=px-dt*vm.x, back_y=py-dt*vm.y, back_z=pz-dt*vm.z;
                advected[grid.index(x,y,z)]=sample_trilinear(grid,back_x,back_y,back_z)*decay;
            }
        }
    }
    const auto at=[&grid,&advected](int x,int y,int z) noexcept {
        const auto cx=static_cast<std::uint32_t>(std::clamp(x,0,static_cast<int>(grid.nx)-1));
        const auto cy=static_cast<std::uint32_t>(std::clamp(y,0,static_cast<int>(grid.ny)-1));
        const auto cz=static_cast<std::uint32_t>(std::clamp(z,0,static_cast<int>(grid.nz)-1));
        return advected[grid.index(cx,cy,cz)];
    };
    for(std::uint32_t z=0;z<grid.nz;++z) {
        for(std::uint32_t y=0;y<grid.ny;++y) {
            for(std::uint32_t x=0;x<grid.nx;++x) {
                const auto i=grid.index(x,y,z);
                const int ix=static_cast<int>(x),iy=static_cast<int>(y),iz=static_cast<int>(z);
                const float neighbours=at(ix-1,iy,iz)+at(ix+1,iy,iz)+
                    at(ix,iy-1,iz)+at(ix,iy+1,iz)+at(ix,iy,iz-1)+at(ix,iy,iz+1);
                grid.scratch[i]=std::clamp(advected[i]*(1.0F-6.0F*alpha)+neighbours*alpha,0.0F,1.0F);
            }
        }
    }
    grid.density.swap(grid.scratch);
    return core::ErrorCode::Ok;
}

} // namespace filmtool::native::vfx
