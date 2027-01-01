#pragma once
#include "native/core/frame_buffer.hpp"
#include "native/vfx/simulation.hpp"
#include "native/vfx/velocity_field.hpp"
#include "native/vfx/volumetrics.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace filmtool::native::vfx {
struct CombustionGrid {
    std::uint32_t nx{0U}, ny{0U}, nz{0U};
    std::vector<float> temperature, fuel, temperature_scratch, fuel_scratch;
    CombustionGrid() = default;
    CombustionGrid(std::uint32_t x, std::uint32_t y, std::uint32_t z) : nx(x), ny(y), nz(z) {
        if (x < 2U || y < 2U || z < 2U) { nx = ny = nz = 0U; return; }
        const auto xy = static_cast<std::uint64_t>(x) * y;
        if (xy > VelocityGrid::max_cells || static_cast<std::uint64_t>(z) > VelocityGrid::max_cells / xy) { nx = ny = nz = 0U; return; }
        const auto count = static_cast<std::size_t>(xy * z);
        temperature.assign(count, 0.0F); fuel.assign(count, 0.0F);
        temperature_scratch.resize(count); fuel_scratch.resize(count);
    }
    [[nodiscard]] std::size_t index(std::uint32_t x, std::uint32_t y, std::uint32_t z) const noexcept {
        return (static_cast<std::size_t>(z) * ny + y) * nx + x;
    }
    [[nodiscard]] bool valid() const noexcept {
        if (nx < 2U || ny < 2U || nz < 2U) return false;
        const auto xy = static_cast<std::uint64_t>(nx) * ny;
        if (xy > VelocityGrid::max_cells || static_cast<std::uint64_t>(nz) > VelocityGrid::max_cells / xy) return false;
        const auto count = static_cast<std::size_t>(xy * nz);
        if (temperature.size() != count || fuel.size() != count || temperature_scratch.size() != count || fuel_scratch.size() != count) return false;
        for (std::size_t i = 0; i < count; ++i)
            if (!std::isfinite(temperature[i]) || !std::isfinite(fuel[i]) || temperature[i] < 0.0F || temperature[i] > 1.0F || fuel[i] < 0.0F || fuel[i] > 1.0F) return false;
        return true;
    }
};
struct CombustionParams {
    float ignition_temperature{0.55F};
    float burn_rate{0.8F};
    float heat_yield{0.7F};
    float smoke_yield{0.5F};
    float cooling{0.18F};
    float diffusion{0.015F};
    float buoyancy_gain{0.35F};
};
[[nodiscard]] inline float sample_scalar_trilinear(const std::vector<float>& field, const CombustionGrid& grid, float x, float y, float z) noexcept {
    x = std::clamp(x, 0.0F, static_cast<float>(grid.nx - 1U));
    y = std::clamp(y, 0.0F, static_cast<float>(grid.ny - 1U));
    z = std::clamp(z, 0.0F, static_cast<float>(grid.nz - 1U));
    const auto x0=static_cast<std::uint32_t>(x), y0=static_cast<std::uint32_t>(y), z0=static_cast<std::uint32_t>(z);
    const auto x1=std::min(x0+1U,grid.nx-1U), y1=std::min(y0+1U,grid.ny-1U), z1=std::min(z0+1U,grid.nz-1U);
    const float tx=x-static_cast<float>(x0), ty=y-static_cast<float>(y0), tz=z-static_cast<float>(z0);
    const auto at=[&field,&grid](std::uint32_t ix,std::uint32_t iy,std::uint32_t iz) noexcept { return field[grid.index(ix,iy,iz)]; };
    const float c00=at(x0,y0,z0)*(1.0F-tx)+at(x1,y0,z0)*tx;
    const float c10=at(x0,y1,z0)*(1.0F-tx)+at(x1,y1,z0)*tx;
    const float c01=at(x0,y0,z1)*(1.0F-tx)+at(x1,y0,z1)*tx;
    const float c11=at(x0,y1,z1)*(1.0F-tx)+at(x1,y1,z1)*tx;
    const float c0=c00*(1.0F-ty)+c10*ty, c1=c01*(1.0F-ty)+c11*ty;
    return c0*(1.0F-tz)+c1*tz;
}
// Deterministic visual-effects combustion model; not chemical kinetics or CFD.
[[nodiscard]] inline core::ErrorCode advance_combustion(CombustionGrid& grid, SmokeGrid& smoke, VelocityGrid& velocity, float dt, const CombustionParams& params = {}) {
    if (!grid.valid() || !smoke.valid() || !velocity.valid()) return core::ErrorCode::EmptyBuffer;
    if (grid.nx != smoke.nx || grid.ny != smoke.ny || grid.nz != smoke.nz || grid.nx != velocity.nx || grid.ny != velocity.ny || grid.nz != velocity.nz) return core::ErrorCode::DimensionMismatch;
    if (!std::isfinite(dt) || dt <= 0.0F || dt > 0.1F ||
        !std::isfinite(params.ignition_temperature) || params.ignition_temperature < 0.0F || params.ignition_temperature >= 1.0F ||
        !std::isfinite(params.burn_rate) || params.burn_rate < 0.0F || params.burn_rate > 100.0F ||
        !std::isfinite(params.heat_yield) || params.heat_yield < 0.0F || params.heat_yield > 10.0F ||
        !std::isfinite(params.smoke_yield) || params.smoke_yield < 0.0F || params.smoke_yield > 10.0F ||
        !std::isfinite(params.cooling) || params.cooling < 0.0F || params.cooling > 100.0F ||
        !std::isfinite(params.diffusion) || params.diffusion < 0.0F || params.diffusion * dt > (1.0F/6.0F) ||
        !std::isfinite(params.buoyancy_gain) || params.buoyancy_gain < 0.0F || params.buoyancy_gain > 100.0F)
        return core::ErrorCode::InvalidParameter;

    std::vector<float> advected_temperature(grid.temperature.size()), advected_fuel(grid.fuel.size());
    for (std::uint32_t z=0; z<grid.nz; ++z) for (std::uint32_t y=0; y<grid.ny; ++y) for (std::uint32_t x=0; x<grid.nx; ++x) {
        const float px=static_cast<float>(x), py=static_cast<float>(y), pz=static_cast<float>(z);
        const Vec3 v0=sample_velocity_trilinear(velocity,px,py,pz);
        const Vec3 mid{px-0.5F*dt*v0.x,py-0.5F*dt*v0.y,pz-0.5F*dt*v0.z};
        const Vec3 vm=sample_velocity_trilinear(velocity,mid.x,mid.y,mid.z);
        const float bx=px-dt*vm.x, by=py-dt*vm.y, bz=pz-dt*vm.z;
        const auto i=grid.index(x,y,z);
        advected_temperature[i]=sample_scalar_trilinear(grid.temperature,grid,bx,by,bz);
        advected_fuel[i]=sample_scalar_trilinear(grid.fuel,grid,bx,by,bz);
    }
    const float alpha=params.diffusion*dt;
    const auto diffuse=[&grid,alpha](const std::vector<float>& src,std::vector<float>& dst,std::uint32_t x,std::uint32_t y,std::uint32_t z) {
        const auto cx=[&grid](int v){return static_cast<std::uint32_t>(std::clamp(v,0,static_cast<int>(grid.nx)-1));};
        const auto cy=[&grid](int v){return static_cast<std::uint32_t>(std::clamp(v,0,static_cast<int>(grid.ny)-1));};
        const auto cz=[&grid](int v){return static_cast<std::uint32_t>(std::clamp(v,0,static_cast<int>(grid.nz)-1));};
        const auto i=grid.index(x,y,z);
        const float n=src[grid.index(cx(static_cast<int>(x)-1),y,z)]+src[grid.index(cx(static_cast<int>(x)+1),y,z)]+
            src[grid.index(x,cy(static_cast<int>(y)-1),z)]+src[grid.index(x,cy(static_cast<int>(y)+1),z)]+
            src[grid.index(x,y,cz(static_cast<int>(z)-1))]+src[grid.index(x,y,cz(static_cast<int>(z)+1))];
        dst[i]=std::clamp(src[i]*(1.0F-6.0F*alpha)+n*alpha,0.0F,1.0F);
    };
    for (std::uint32_t z=0; z<grid.nz; ++z) for (std::uint32_t y=0; y<grid.ny; ++y) for (std::uint32_t x=0; x<grid.nx; ++x) {
        diffuse(advected_temperature,grid.temperature_scratch,x,y,z);
        diffuse(advected_fuel,grid.fuel_scratch,x,y,z);
    }
    for (std::size_t i=0; i<grid.temperature.size(); ++i) {
        const float available=grid.fuel_scratch[i], heat=grid.temperature_scratch[i];
        const float normalized=std::max(0.0F,heat-params.ignition_temperature)/(1.0F-params.ignition_temperature);
        const float burned=std::min(available,params.burn_rate*dt*normalized);
        grid.fuel[i]=std::clamp(available-burned,0.0F,1.0F);
        grid.temperature[i]=std::clamp(heat+params.heat_yield*burned-params.cooling*dt*heat,0.0F,1.0F);
        smoke.density[i]=std::clamp(smoke.density[i]+params.smoke_yield*burned,0.0F,1.0F);
        velocity.v[i]+=params.buoyancy_gain*grid.temperature[i]*dt;
    }
    return grid.valid() && smoke.valid() && velocity.valid() ? core::ErrorCode::Ok : core::ErrorCode::InvalidParameter;
}
} // namespace filmtool::native::vfx
