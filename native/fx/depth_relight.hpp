#pragma once
#include "native/core/frame_buffer.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace filmtool::native::fx {
enum class LightType { Directional, Point, Spot };

struct RelightLight {
    LightType type{LightType::Directional};
    float x{0.0F}, y{0.0F}, z{1.0F};
    float position_x{0.5F}, position_y{0.5F}, position_z{0.0F};
    float intensity{1.0F}, falloff{1.0F};
    float inner_cone_cos{0.9F}, outer_cone_cos{0.7F};
};
struct RelightParams {
    float depth_scale{2.0F}, ambient{0.25F};
    float ambient_occlusion_strength{0.15F}, haze{0.0F};
    std::vector<RelightLight> lights{{}};
};
namespace detail {
[[nodiscard]] inline float dot3(float ax,float ay,float az,float bx,float by,float bz) noexcept {
    return ax*bx+ay*by+az*bz;
}
[[nodiscard]] inline bool finite_light(const RelightLight& l) noexcept {
    return std::isfinite(l.x)&&std::isfinite(l.y)&&std::isfinite(l.z)&&
      std::isfinite(l.position_x)&&std::isfinite(l.position_y)&&std::isfinite(l.position_z)&&
      std::isfinite(l.intensity)&&std::isfinite(l.falloff)&&
      std::isfinite(l.inner_cone_cos)&&std::isfinite(l.outer_cone_cos);
}
} // namespace detail

// Consumes a supplied normalized depth map. Monocular depth inference is a separate operator.
[[nodiscard]] inline core::Result<core::FrameRGBA>
run_depth_relight(const core::FrameRGBA& color,const core::GrayPlane& depth,
                  const RelightParams& params = {}) {
    if(color.empty()||depth.empty()) return core::Result<core::FrameRGBA>::failure(
      core::ErrorCode::EmptyBuffer,"Relight requires non-empty color and depth buffers");
    if(color.width!=depth.width||color.height!=depth.height) return core::Result<core::FrameRGBA>::failure(
      core::ErrorCode::DimensionMismatch,"Relight color and depth dimensions differ");
    if(!std::isfinite(params.depth_scale)||params.depth_scale<0.0F||
       !std::isfinite(params.ambient)||params.ambient<0.0F||
       !std::isfinite(params.ambient_occlusion_strength)||params.ambient_occlusion_strength<0.0F||
       params.ambient_occlusion_strength>1.0F||!std::isfinite(params.haze)||
       params.haze<0.0F||params.haze>1.0F) return core::Result<core::FrameRGBA>::failure(
         core::ErrorCode::InvalidParameter,"Relight scalar parameters are invalid");
    for(const auto& l:params.lights) {
        if(!detail::finite_light(l)||l.intensity<0.0F||l.falloff<0.0F||
           l.inner_cone_cos < -1.0F||l.inner_cone_cos>1.0F||
           l.outer_cone_cos < -1.0F||l.outer_cone_cos>1.0F||
           (l.type==LightType::Spot&&l.inner_cone_cos<l.outer_cone_cos))
          return core::Result<core::FrameRGBA>::failure(
            core::ErrorCode::InvalidParameter,"Relight light parameters are invalid");
        if(l.type!=LightType::Point&&detail::dot3(l.x,l.y,l.z,l.x,l.y,l.z)<=1.0e-16F)
          return core::Result<core::FrameRGBA>::failure(
            core::ErrorCode::InvalidParameter,"Directional or spot light has a zero direction");
    }
    for(float d:depth.data) if(!std::isfinite(d)||d<0.0F||d>1.0F)
      return core::Result<core::FrameRGBA>::failure(
        core::ErrorCode::InvalidParameter,"Depth samples must be finite and normalized to [0, 1]");
    for(float c:color.data) if(!std::isfinite(c)||c<0.0F||c>1.0F)
      return core::Result<core::FrameRGBA>::failure(
        core::ErrorCode::InvalidParameter,"Color samples must be finite and normalized to [0, 1]");

    core::FrameRGBA output(color.width,color.height,0.0F);
    if(output.empty()) return core::Result<core::FrameRGBA>::failure(
      core::ErrorCode::InvalidDimensions,"Unable to allocate relight output");
    const auto sample=[&depth](std::int64_t x,std::int64_t y) noexcept {
      const auto sx=static_cast<std::uint32_t>(std::clamp<std::int64_t>(x,0,
        static_cast<std::int64_t>(depth.width)-1));
      const auto sy=static_cast<std::uint32_t>(std::clamp<std::int64_t>(y,0,
        static_cast<std::int64_t>(depth.height)-1));
      return depth.at(sx,sy);
    };
    for(std::uint32_t y=0;y<color.height;++y) for(std::uint32_t x=0;x<color.width;++x) {
      const auto ix=static_cast<std::int64_t>(x), iy=static_cast<std::int64_t>(y);
      const float tl=sample(ix-1,iy-1), t=sample(ix,iy-1), tr=sample(ix+1,iy-1);
      const float l=sample(ix-1,iy), r=sample(ix+1,iy);
      const float bl=sample(ix-1,iy+1), b=sample(ix,iy+1), br=sample(ix+1,iy+1);
      const float gx=((tr+2.0F*r+br)-(tl+2.0F*l+bl))*0.125F;
      const float gy=((bl+2.0F*b+br)-(tl+2.0F*t+tr))*0.125F;
      float nx=-gx*params.depth_scale, ny=-gy*params.depth_scale, nz=1.0F;
      const float nlen=std::sqrt(detail::dot3(nx,ny,nz,nx,ny,nz));
      nx/=nlen; ny/=nlen; nz/=nlen;
      const float u=(static_cast<float>(x)+0.5F)/static_cast<float>(color.width);
      const float v=(static_cast<float>(y)+0.5F)/static_cast<float>(color.height);
      const float z=depth.at(x,y);
      float direct=0.0F;
      for(const auto& light:params.lights) {
        float lx=light.x,ly=light.y,lz=light.z,attenuation=1.0F,cone=1.0F;
        if(light.type!=LightType::Directional) {
          lx=light.position_x-u; ly=light.position_y-v; lz=light.position_z-z;
          const float d2=detail::dot3(lx,ly,lz,lx,ly,lz), distance=std::sqrt(d2);
          if(distance<=1.0e-8F) continue;
          lx/=distance; ly/=distance; lz/=distance;
          attenuation=1.0F/(1.0F+light.falloff*d2);
          if(light.type==LightType::Spot) {
            const float dl=std::sqrt(detail::dot3(light.x,light.y,light.z,light.x,light.y,light.z));
            const float emitter_dot=detail::dot3(-lx,-ly,-lz,light.x/dl,light.y/dl,light.z/dl);
            const float width=light.inner_cone_cos-light.outer_cone_cos;
            cone=width<=1.0e-8F?(emitter_dot>=light.inner_cone_cos?1.0F:0.0F):
              std::clamp((emitter_dot-light.outer_cone_cos)/width,0.0F,1.0F);
          }
        } else {
          const float dl=std::sqrt(detail::dot3(lx,ly,lz,lx,ly,lz));
          lx/=dl; ly/=dl; lz/=dl;
        }
        direct+=light.intensity*attenuation*cone*
          std::max(0.0F,detail::dot3(nx,ny,nz,lx,ly,lz));
      }
      // Screen-space depth-gradient occlusion approximation; not ray-traced AO.
      const float grad=std::sqrt(gx*gx+gy*gy);
      const float ao=1.0F-params.ambient_occlusion_strength*
        std::clamp(grad*params.depth_scale,0.0F,1.0F);
      const float illumination=std::max(0.0F,params.ambient+direct)*ao;
      const float haze=std::clamp(z*params.haze,0.0F,1.0F);
      for(std::uint32_t c=0;c<3U;++c) {
        const float lit=std::clamp(color.at(x,y,c)*illumination,0.0F,1.0F);
        output.at(x,y,c)=lit*(1.0F-haze)+haze;
      }
      output.at(x,y,3U)=color.at(x,y,3U);
    }
    return core::Result<core::FrameRGBA>::success(std::move(output));
}
} // namespace filmtool::native::fx
