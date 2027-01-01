#pragma once

#include "native/core/frame_buffer.hpp"
#include "native/vfx/simulation.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace filmtool::native::vfx {

struct ParticleVolumeParams {
    Vec3 minimum{-8.0F, 0.0F, -8.0F};
    Vec3 maximum{8.0F, 12.0F, 8.0F};
    float density_per_particle{0.025F};
    float age_fade_seconds{0.0F};
};

// Stable particle-order trilinear splatting into the scalar smoke density.
// Particles outside the declared world-space bounds are ignored. The function
// is additive and saturates density at one; callers control clearing/decay.
[[nodiscard]] inline core::ErrorCode inject_particles(
    const ParticleSoA& particles, SmokeGrid& grid,
    const ParticleVolumeParams& params = {}) noexcept {
    if (!grid.valid() || !particles.finite_state() || particles.size() == 0U) {
        return core::ErrorCode::EmptyBuffer;
    }
    const Vec3 extent = params.maximum - params.minimum;
    if (!params.minimum.finite() || !params.maximum.finite() ||
        !std::isfinite(params.density_per_particle) ||
        params.density_per_particle < 0.0F ||
        !std::isfinite(params.age_fade_seconds) ||
        params.age_fade_seconds < 0.0F ||
        !extent.finite() || extent.x <= 0.0F ||
        extent.y <= 0.0F || extent.z <= 0.0F) {
        return core::ErrorCode::InvalidParameter;
    }

    for (std::size_t i = 0; i < particles.size(); ++i) {
        const Vec3 p{particles.px[i], particles.py[i], particles.pz[i]};
        if (p.x < params.minimum.x || p.x > params.maximum.x ||
            p.y < params.minimum.y || p.y > params.maximum.y ||
            p.z < params.minimum.z || p.z > params.maximum.z) {
            continue;
        }
        const float gx = (p.x - params.minimum.x) / extent.x *
                         static_cast<float>(grid.nx - 1U);
        const float gy = (p.y - params.minimum.y) / extent.y *
                         static_cast<float>(grid.ny - 1U);
        const float gz = (p.z - params.minimum.z) / extent.z *
                         static_cast<float>(grid.nz - 1U);
        const auto x0 = static_cast<std::uint32_t>(gx);
        const auto y0 = static_cast<std::uint32_t>(gy);
        const auto z0 = static_cast<std::uint32_t>(gz);
        const auto x1 = std::min(x0 + 1U, grid.nx - 1U);
        const auto y1 = std::min(y0 + 1U, grid.ny - 1U);
        const auto z1 = std::min(z0 + 1U, grid.nz - 1U);
        const float tx = gx - static_cast<float>(x0);
        const float ty = gy - static_cast<float>(y0);
        const float tz = gz - static_cast<float>(z0);
        const float fade = params.age_fade_seconds > 0.0F
            ? std::clamp(1.0F - particles.age[i] / params.age_fade_seconds,
                         0.0F, 1.0F)
            : 1.0F;
        const float amount = params.density_per_particle * fade;
        const auto add = [&grid, amount](std::uint32_t x, std::uint32_t y,
                                         std::uint32_t z, float weight) {
            const auto index = grid.index(x, y, z);
            grid.density[index] = std::clamp(
                grid.density[index] + amount * weight, 0.0F, 1.0F);
        };
        add(x0,y0,z0,(1.0F-tx)*(1.0F-ty)*(1.0F-tz));
        add(x1,y0,z0,tx*(1.0F-ty)*(1.0F-tz));
        add(x0,y1,z0,(1.0F-tx)*ty*(1.0F-tz));
        add(x1,y1,z0,tx*ty*(1.0F-tz));
        add(x0,y0,z1,(1.0F-tx)*(1.0F-ty)*tz);
        add(x1,y0,z1,tx*(1.0F-ty)*tz);
        add(x0,y1,z1,(1.0F-tx)*ty*tz);
        add(x1,y1,z1,tx*ty*tz);
    }
    return core::ErrorCode::Ok;
}

} // namespace filmtool::native::vfx
