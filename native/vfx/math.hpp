#pragma once
#include <cmath>
#include <cstdint>

namespace filmtool::native::vfx {
struct Vec3 {
    float x{0.0F}, y{0.0F}, z{0.0F};
    [[nodiscard]] constexpr Vec3 operator+(Vec3 b) const noexcept { return {x+b.x,y+b.y,z+b.z}; }
    [[nodiscard]] constexpr Vec3 operator-(Vec3 b) const noexcept { return {x-b.x,y-b.y,z-b.z}; }
    [[nodiscard]] constexpr Vec3 operator*(float s) const noexcept { return {x*s,y*s,z*s}; }
    [[nodiscard]] constexpr float dot(Vec3 b) const noexcept { return x*b.x+y*b.y+z*b.z; }
    [[nodiscard]] constexpr Vec3 cross(Vec3 b) const noexcept {
        return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};
    }
    [[nodiscard]] bool finite() const noexcept {
        return std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z);
    }
    [[nodiscard]] Vec3 normalized() const noexcept {
        const float n=std::sqrt(dot(*this));
        return n>1.0e-12F ? *this*(1.0F/n) : Vec3{};
    }
};
class SplitMix64 {
public:
    explicit constexpr SplitMix64(std::uint64_t seed) noexcept : state_(seed) {}
    [[nodiscard]] constexpr std::uint64_t next() noexcept {
        std::uint64_t z=(state_+=0x9e3779b97f4a7c15ULL);
        z=(z^(z>>30U))*0xbf58476d1ce4e5b9ULL;
        z=(z^(z>>27U))*0x94d049bb133111ebULL;
        return z^(z>>31U);
    }
    [[nodiscard]] float unit() noexcept {
        return static_cast<float>(next()>>40U)*(1.0F/16777216.0F);
    }
private:
    std::uint64_t state_;
};
[[nodiscard]] inline float clamp01(float v) noexcept {
    return v<0.0F?0.0F:(v>1.0F?1.0F:v);
}
} // namespace filmtool::native::vfx
