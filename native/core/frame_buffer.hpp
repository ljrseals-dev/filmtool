#pragma once

#include <cstddef>
#include <cstdint>
#include <limits>
#include <string>
#include <utility>
#include <vector>

namespace filmtool::native::core {

enum class ErrorCode {
    Ok = 0,
    InvalidDimensions,
    EmptyBuffer,
    InvalidParameter,
    OutOfBounds,
    DimensionMismatch,
    IoError,
    Unsupported
};

template <typename T>
struct Result {
    T value{};
    ErrorCode error{ErrorCode::Ok};
    std::string message{};

    [[nodiscard]] bool ok() const noexcept { return error == ErrorCode::Ok; }

    static Result success(T result) {
        return Result{std::move(result), ErrorCode::Ok, {}};
    }

    static Result failure(ErrorCode code, std::string detail) {
        return Result{T{}, code, std::move(detail)};
    }
};

[[nodiscard]] inline bool valid_extent(std::uint32_t width, std::uint32_t height,
                                       std::size_t channels) noexcept {
    if (width == 0U || height == 0U || channels == 0U) {
        return false;
    }
    const auto w = static_cast<std::size_t>(width);
    const auto h = static_cast<std::size_t>(height);
    return w <= std::numeric_limits<std::size_t>::max() / h &&
           w * h <= std::numeric_limits<std::size_t>::max() / channels;
}

struct FrameRGBA {
    std::uint32_t width{0};
    std::uint32_t height{0};
    std::vector<float> data{};

    FrameRGBA() = default;
    FrameRGBA(std::uint32_t w, std::uint32_t h, float fill = 0.0F)
        : width(w), height(h) {
        if (valid_extent(w, h, 4U)) {
            data.assign(static_cast<std::size_t>(w) * h * 4U, fill);
        } else {
            width = 0U;
            height = 0U;
        }
    }

    FrameRGBA(const FrameRGBA&) = delete;
    FrameRGBA& operator=(const FrameRGBA&) = delete;
    FrameRGBA(FrameRGBA&&) noexcept = default;
    FrameRGBA& operator=(FrameRGBA&&) noexcept = default;

    [[nodiscard]] bool empty() const noexcept {
        return width == 0U || height == 0U ||
               data.size() != static_cast<std::size_t>(width) * height * 4U;
    }
    [[nodiscard]] std::size_t pixel_count() const noexcept {
        return static_cast<std::size_t>(width) * height;
    }
    float& at(std::uint32_t x, std::uint32_t y, std::uint32_t channel) noexcept {
        return data[(static_cast<std::size_t>(y) * width + x) * 4U + channel];
    }
    [[nodiscard]] float at(std::uint32_t x, std::uint32_t y,
                           std::uint32_t channel) const noexcept {
        return data[(static_cast<std::size_t>(y) * width + x) * 4U + channel];
    }
    [[nodiscard]] float luma(std::uint32_t x, std::uint32_t y) const noexcept {
        return 0.2126F * at(x, y, 0U) + 0.7152F * at(x, y, 1U) +
               0.0722F * at(x, y, 2U);
    }
};

struct GrayPlane {
    std::uint32_t width{0};
    std::uint32_t height{0};
    std::vector<float> data{};

    GrayPlane() = default;
    GrayPlane(std::uint32_t w, std::uint32_t h, float fill = 0.0F)
        : width(w), height(h) {
        if (valid_extent(w, h, 1U)) {
            data.assign(static_cast<std::size_t>(w) * h, fill);
        } else {
            width = 0U;
            height = 0U;
        }
    }

    GrayPlane(const GrayPlane&) = delete;
    GrayPlane& operator=(const GrayPlane&) = delete;
    GrayPlane(GrayPlane&&) noexcept = default;
    GrayPlane& operator=(GrayPlane&&) noexcept = default;

    [[nodiscard]] bool empty() const noexcept {
        return width == 0U || height == 0U ||
               data.size() != static_cast<std::size_t>(width) * height;
    }
    float& at(std::uint32_t x, std::uint32_t y) noexcept {
        return data[static_cast<std::size_t>(y) * width + x];
    }
    [[nodiscard]] float at(std::uint32_t x, std::uint32_t y) const noexcept {
        return data[static_cast<std::size_t>(y) * width + x];
    }
};

struct AudioBuffer {
    std::uint32_t sample_rate{48000U};
    std::vector<float> samples{};
};

} // namespace filmtool::native::core
