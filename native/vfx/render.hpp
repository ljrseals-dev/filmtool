#pragma once
#include "native/core/frame_buffer.hpp"
#include "native/vfx/scene.hpp"
#include "native/vfx/simulation.hpp"
#include "native/vfx/combustion.hpp"
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace filmtool::native::vfx {
struct AovSet {
    std::uint32_t width{0U},height{0U};
    std::vector<Vec3> beauty,diffuse,specular,emission,volumetric,normal,fire_emission;
    std::vector<float> depth,heat_distortion;
};
[[nodiscard]] inline core::Result<AovSet> render(const Scene& s,const SmokeGrid& smoke) {
    if(!valid_scene(s)) return core::Result<AovSet>::failure(core::ErrorCode::InvalidParameter,"Invalid scene or camera parameters");
    if(!smoke.valid()) return core::Result<AovSet>::failure(core::ErrorCode::EmptyBuffer,"Smoke grid is invalid");
    AovSet a; a.width=s.width;a.height=s.height;
    const auto count=static_cast<std::size_t>(s.width)*s.height;
    a.beauty.resize(count);a.diffuse.resize(count);a.specular.resize(count);a.emission.resize(count);a.volumetric.resize(count);a.normal.resize(count);a.fire_emission.assign(count,Vec3{});a.heat_distortion.assign(count,0.0F);a.depth.assign(count,1.0e6F);
    const Vec3 f=s.camera.forward.normalized();
    const Vec3 right=f.cross(s.camera.up).normalized();
    const Vec3 up=right.cross(f).normalized();
    const Vec3 light=(s.key.direction*-1.0F).normalized();
    const float scale=s.camera.sensor_width_mm/(2.0F*s.camera.focal_length_mm);
    const float aspect=static_cast<float>(s.width)/static_cast<float>(s.height);
    for(std::uint32_t y=0;y<s.height;++y) for(std::uint32_t x=0;x<s.width;++x) {
        const auto i=static_cast<std::size_t>(y)*s.width+x;
        const float sx=(2.0F*(static_cast<float>(x)+0.5F)/static_cast<float>(s.width)-1.0F)*aspect*scale*s.camera.anamorphic_squeeze;
        const float sy=(1.0F-2.0F*(static_cast<float>(y)+0.5F)/static_cast<float>(s.height))*scale;
        const Vec3 ray=(f+right*sx+up*sy).normalized();
        const Vec3 oc=s.camera.position-s.sphere_center;
        const float b=oc.dot(ray), c=oc.dot(oc)-s.sphere_radius*s.sphere_radius, disc=b*b-c;
        Vec3 d{},sp{},em{},n{};
        if(disc>=0.0F) {
            const float t=-b-std::sqrt(disc);
            if(t>0.0F) {
                a.depth[i]=t;
                const Vec3 hit=s.camera.position+ray*t;
                n=(hit-s.sphere_center).normalized();
                const float ndl=std::max(0.0F,n.dot(light));
                const Vec3 albedo{0.10F,0.18F,0.27F};
                d=albedo*(ndl*s.key.intensity);
                const Vec3 view=(s.camera.position-hit).normalized();
                const Vec3 halfv=(light+view).normalized();
                const float ndh=std::max(0.0F,n.dot(halfv));
                const float rough=0.38F, alpha=rough*rough, alpha2=alpha*alpha;
                const float den=ndh*ndh*(alpha2-1.0F)+1.0F;
                const float ggx=alpha2/(3.14159265F*den*den+1.0e-6F);
                sp=s.key.color*(ggx*0.045F*s.key.intensity);
                const float rim=std::pow(1.0F-std::max(0.0F,n.dot(view)),3.0F);
                em=Vec3{0.08F,0.35F,1.0F}*(rim*1.8F);
            }
        }
        const auto gx=static_cast<int>((static_cast<float>(x)/static_cast<float>(s.width))*static_cast<float>(smoke.nx));
        const auto gy=static_cast<int>((static_cast<float>(y)/static_cast<float>(s.height))*static_cast<float>(smoke.ny));
        const float density=smoke.sample(gx,gy,static_cast<int>(smoke.nz/2U));
        const Vec3 vol=s.key.color*(density*s.key.haze_density*s.key.intensity*0.22F);
        a.diffuse[i]=d;a.specular[i]=sp;a.emission[i]=em;a.volumetric[i]=vol;a.normal[i]=n;
        a.beauty[i]=d+sp+em+vol;
    }
    return core::Result<AovSet>::success(std::move(a));
}

[[nodiscard]] inline core::Result<AovSet> render(const Scene& s,const SmokeGrid& smoke,const CombustionGrid& combustion) {
    if (!smoke.valid() || !combustion.valid())
        return core::Result<AovSet>::failure(core::ErrorCode::EmptyBuffer,"Smoke or combustion grid is invalid");
    if (smoke.nx != combustion.nx || smoke.ny != combustion.ny || smoke.nz != combustion.nz)
        return core::Result<AovSet>::failure(core::ErrorCode::DimensionMismatch,"Smoke and combustion grid dimensions differ");
    auto result = render(s,smoke);
    if (!result.ok()) return result;
    auto& a = result.value;
    for (std::uint32_t y=0U; y<a.height; ++y) {
        for (std::uint32_t x=0U; x<a.width; ++x) {
            const auto i=static_cast<std::size_t>(y)*a.width+x;
            const float gx=(static_cast<float>(x)+0.5F)*static_cast<float>(combustion.nx)/static_cast<float>(a.width)-0.5F;
            const float gy=(static_cast<float>(y)+0.5F)*static_cast<float>(combustion.ny)/static_cast<float>(a.height)-0.5F;
            const float gz=0.5F*static_cast<float>(combustion.nz-1U);
            const float temperature=std::clamp(sample_scalar_trilinear(combustion.temperature,combustion,gx,gy,gz),0.0F,1.0F);
            const float fuel=std::clamp(sample_scalar_trilinear(combustion.fuel,combustion,gx,gy,gz),0.0F,1.0F);
            const float heat=temperature*temperature*(0.25F+0.75F*fuel);
            const Vec3 fire{heat,heat*0.28F,heat*0.055F};
            a.fire_emission[i]=fire;
            a.emission[i]=a.emission[i]+fire;
            a.beauty[i]=a.beauty[i]+fire;
            a.heat_distortion[i]=std::clamp(temperature*(0.35F+0.65F*fuel),0.0F,1.0F);
        }
    }
    return result;
}
} // namespace filmtool::native::vfx
