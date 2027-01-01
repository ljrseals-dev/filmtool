#pragma once
#include "native/core/frame_buffer.hpp"
#include "native/vfx/math.hpp"
#include "native/vfx/render.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace filmtool::native::vfx {
struct CompositeParams { float exposure{1.0F}; float streak{0.18F}; float grain{0.008F}; std::uint64_t seed{1337U}; float heat_distortion_strength{2.0F}; };
[[nodiscard]] inline float filmic(float x) noexcept {
    x=std::max(0.0F,x);
    return clamp01((x*(2.51F*x+0.03F))/(x*(2.43F*x+0.59F)+0.14F));
}
[[nodiscard]] inline core::Result<core::FrameRGBA> composite(const AovSet& a,const CompositeParams& p) {
    const auto n=static_cast<std::size_t>(a.width)*a.height;
    if(a.width==0U||a.height==0U||a.beauty.size()!=n||a.emission.size()!=n)
        return core::Result<core::FrameRGBA>::failure(core::ErrorCode::EmptyBuffer,"AOV dimensions or buffers are invalid");
    if(!std::isfinite(p.exposure)||p.exposure<0.0F||!std::isfinite(p.streak)||p.streak<0.0F||!std::isfinite(p.grain)||p.grain<0.0F||!std::isfinite(p.heat_distortion_strength)||p.heat_distortion_strength<0.0F||p.heat_distortion_strength>10.0F)
        return core::Result<core::FrameRGBA>::failure(core::ErrorCode::InvalidParameter,"Invalid composite parameters");
    if ((!a.heat_distortion.empty() && a.heat_distortion.size()!=n) || (!a.fire_emission.empty() && a.fire_emission.size()!=n))\n        return core::Result<core::FrameRGBA>::failure(core::ErrorCode::DimensionMismatch,"Optional fire AOV dimensions are invalid");\n    core::FrameRGBA out(a.width,a.height,0.0F);
    if(out.empty()) return core::Result<core::FrameRGBA>::failure(core::ErrorCode::InvalidDimensions,"Output frame allocation failed");
    for(std::uint32_t y=0;y<a.height;++y) for(std::uint32_t x=0;x<a.width;++x) {
        const auto i=static_cast<std::size_t>(y)*a.width+x;
        float sample_x=static_cast<float>(x), sample_y=static_cast<float>(y);
        if(a.heat_distortion.size()==n && p.heat_distortion_strength>0.0F) {
            const auto at_heat=[&a](int px,int py) {
                const auto cx=static_cast<std::uint32_t>(std::clamp(px,0,static_cast<int>(a.width)-1));
                const auto cy=static_cast<std::uint32_t>(std::clamp(py,0,static_cast<int>(a.height)-1));
                return a.heat_distortion[static_cast<std::size_t>(cy)*a.width+cx];
            };
            const float dx=0.5F*(at_heat(static_cast<int>(x)+1,static_cast<int>(y))-at_heat(static_cast<int>(x)-1,static_cast<int>(y)));
            const float dy=0.5F*(at_heat(static_cast<int>(x),static_cast<int>(y)+1)-at_heat(static_cast<int>(x),static_cast<int>(y)-1));
            sample_x=std::clamp(sample_x+dx*p.heat_distortion_strength,0.0F,static_cast<float>(a.width-1U));
            sample_y=std::clamp(sample_y+dy*p.heat_distortion_strength,0.0F,static_cast<float>(a.height-1U));
        }
        const auto x0=static_cast<std::uint32_t>(sample_x), y0=static_cast<std::uint32_t>(sample_y);
        const auto x1=std::min(x0+1U,a.width-1U), y1=std::min(y0+1U,a.height-1U);
        const float tx=sample_x-static_cast<float>(x0), ty=sample_y-static_cast<float>(y0);
        const Vec3 top=a.beauty[static_cast<std::size_t>(y0)*a.width+x0]*(1.0F-tx)+a.beauty[static_cast<std::size_t>(y0)*a.width+x1]*tx;
        const Vec3 bottom=a.beauty[static_cast<std::size_t>(y1)*a.width+x0]*(1.0F-tx)+a.beauty[static_cast<std::size_t>(y1)*a.width+x1]*tx;
        Vec3 c=(top*(1.0F-ty)+bottom*ty)*p.exposure;
        if(x>0U&&x+1U<a.width) c=c+(a.emission[i-1U]+a.emission[i+1U])*(p.streak*0.5F);
        SplitMix64 rng(p.seed^(static_cast<std::uint64_t>(i)*0x9e3779b97f4a7c15ULL));
        const float noise=(rng.unit()*2.0F-1.0F)*p.grain;
        out.at(x,y,0U)=filmic(c.x+noise);out.at(x,y,1U)=filmic(c.y+noise);out.at(x,y,2U)=filmic(c.z+noise);out.at(x,y,3U)=1.0F;
    }
    return core::Result<core::FrameRGBA>::success(std::move(out));
}
} // namespace filmtool::native::vfx
