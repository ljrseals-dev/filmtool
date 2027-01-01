#pragma once
#include "native/vfx/math.hpp"
#include <cmath>
#include <cstdint>

namespace filmtool::native::vfx {
struct Camera {
    Vec3 position{0.0F,2.0F,12.0F};
    Vec3 forward{0.0F,0.0F,-1.0F};
    Vec3 up{0.0F,1.0F,0.0F};
    float focal_length_mm{35.0F};
    float sensor_width_mm{54.12F};
    float anamorphic_squeeze{1.0F};
};
struct Light {
    Vec3 direction{-0.4F,-0.6F,-0.7F};
    Vec3 color{0.72F,0.84F,1.0F};
    float intensity{2.0F};
    float haze_density{0.3F};
};
struct Scene {
    Camera camera{};
    Light key{};
    std::uint32_t width{320U}, height{180U};
    std::uint64_t seed{20270101ULL};
    float sphere_radius{2.2F};
    Vec3 sphere_center{0.0F,2.5F,0.0F};
};
[[nodiscard]] inline bool valid_scene(const Scene& s) noexcept {
    const Vec3 f=s.camera.forward.normalized();
    const Vec3 u=s.camera.up.normalized();
    return s.width>0U && s.height>0U &&
      static_cast<std::uint64_t>(s.width)*s.height<=16000000ULL &&
      s.camera.position.finite() && s.camera.forward.finite() && s.camera.up.finite() &&
      s.key.direction.finite() && s.key.color.finite() && s.sphere_center.finite() &&
      std::isfinite(s.camera.focal_length_mm) && s.camera.focal_length_mm>0.0F &&
      std::isfinite(s.camera.sensor_width_mm) && s.camera.sensor_width_mm>0.0F &&
      std::isfinite(s.camera.anamorphic_squeeze) && s.camera.anamorphic_squeeze>0.0F &&
      f.dot(f)>1.0e-12F && u.dot(u)>1.0e-12F && f.cross(u).dot(f.cross(u))>1.0e-8F &&
      s.key.direction.dot(s.key.direction)>1.0e-12F &&
      std::isfinite(s.key.intensity) && s.key.intensity>=0.0F &&
      std::isfinite(s.key.haze_density) && s.key.haze_density>=0.0F &&
      std::isfinite(s.sphere_radius) && s.sphere_radius>0.0F;
}
} // namespace filmtool::native::vfx
