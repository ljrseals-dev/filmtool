#pragma once
#include "native/core/frame_buffer.hpp"
#include "native/vfx/math.hpp"
#include "native/vfx/render.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace filmtool::native::vfx {
struct CompositeParams { float exposure{1.0F}; float streak{0.18F}; float grain{0.008F}; std::uint64_t seed{1337U}; };
[[nodiscard]] inline float filmic(float x) noexcept {
    x=std::max(0.0F,x);
    return clamp01((x*(2.51F*x+0.03F))/(x*(2.43F*x+0.59F)+0.14F));
}
[[nodiscard]] inline core::Result<core::FrameRGBA> composite(const AovSet& a,const CompositeParams& p) {
    const auto n=static_cast<std::size_t>(a.width)*a.height;
    if(a.width==0U||a.height==0U||a.beauty.size()!=n||a.emission.size()!=n)
        return core::Result<core::FrameRGBA>::failure(core::ErrorCode::EmptyBuffer,"AOV dimensions or buffers are invalid");
    if(!std::isfinite(p.exposure)||p.exposure<0.0F||!std::isfinite(p.streak)||p.streak<0.0F||!std::isfinite(p.grain)||p.grain<0.0F)
        return core::Result<core::FrameRGBA>::failure(core::ErrorCode::InvalidParameter,"Invalid composite parameters");
    core::FrameRGBA out(a.width,a.height,0.0F);
    if(out.empty()) return core::Result<core::FrameRGBA>::failure(core::ErrorCode::InvalidDimensions,"Output frame allocation failed");
    for(std::uint32_t y=0;y<a.height;++y) for(std::uint32_t x=0;x<a.width;++x) {
        const auto i=static_cast<std::size_t>(y)*a.width+x;
        Vec3 c=a.beauty[i]*p.exposure;
        if(x>0U&&x+1U<a.width) c=c+(a.emission[i-1U]+a.emission[i+1U])*(p.streak*0.5F);
        SplitMix64 rng(p.seed^(static_cast<std::uint64_t>(i)*0x9e3779b97f4a7c15ULL));
        const float noise=(rng.unit()*2.0F-1.0F)*p.grain;
        out.at(x,y,0U)=filmic(c.x+noise);out.at(x,y,1U)=filmic(c.y+noise);out.at(x,y,2U)=filmic(c.z+noise);out.at(x,y,3U)=1.0F;
    }
    return core::Result<core::FrameRGBA>::success(std::move(out));
}
} // namespace filmtool::native::vfx
