#pragma once

#include "native/core/frame_buffer.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <queue>
#include <utility>
#include <vector>

namespace filmtool::native::fx {

struct PointPrompt {
    std::uint32_t x{0U};
    std::uint32_t y{0U};
    bool positive{true};
};

struct MagicMaskParams {
    float color_threshold{0.12F};
    std::vector<PointPrompt> prompts{};
};

[[nodiscard]] inline core::Result<core::GrayPlane>
run_magic_mask(const core::FrameRGBA& frame, const MagicMaskParams& params) {
    if (frame.empty()) {
        return core::Result<core::GrayPlane>::failure(
            core::ErrorCode::EmptyBuffer, "Magic Mask input frame is empty");
    }
    if (!std::isfinite(params.color_threshold) || params.color_threshold < 0.0F ||
        params.color_threshold > 1.7320509F) {
        return core::Result<core::GrayPlane>::failure(
            core::ErrorCode::InvalidParameter, "Color threshold must be finite and within [0, sqrt(3)]");
    }
    if (params.prompts.empty()) {
        return core::Result<core::GrayPlane>::failure(
            core::ErrorCode::InvalidParameter, "At least one point prompt is required");
    }

    const auto pixel_count = frame.pixel_count();
    std::vector<std::uint8_t> blocked(pixel_count, 0U);
    std::vector<std::uint8_t> visited(pixel_count, 0U);
    std::queue<std::pair<std::size_t, std::size_t>> pending;
    std::vector<std::array<float, 3>> seeds{};

    for (const auto& prompt : params.prompts) {
        if (prompt.x >= frame.width || prompt.y >= frame.height) {
            return core::Result<core::GrayPlane>::failure(
                core::ErrorCode::OutOfBounds, "A prompt coordinate is outside the frame");
        }
        const auto index = static_cast<std::size_t>(prompt.y) * frame.width + prompt.x;
        if (prompt.positive) {
            seeds.push_back({frame.at(prompt.x, prompt.y, 0U),
                             frame.at(prompt.x, prompt.y, 1U),
                             frame.at(prompt.x, prompt.y, 2U)});
            pending.emplace(index, seeds.size() - 1U);
            visited[index] = 1U;
        } else {
            blocked[index] = 1U;
        }
    }
    if (seeds.empty()) {
        return core::Result<core::GrayPlane>::failure(
            core::ErrorCode::InvalidParameter, "At least one positive prompt is required");
    }

    core::GrayPlane matte(frame.width, frame.height, 0.0F);
    for (const auto& prompt : params.prompts) {
        if (prompt.positive) {
            matte.at(prompt.x, prompt.y) = 1.0F;
        }
    }

    static constexpr int dx[4]{1, -1, 0, 0};
    static constexpr int dy[4]{0, 0, 1, -1};
    while (!pending.empty()) {
        const auto current = pending.front();
        pending.pop();
        const auto cx = static_cast<std::uint32_t>(current.first % frame.width);
        const auto cy = static_cast<std::uint32_t>(current.first / frame.width);
        const auto& seed = seeds[current.second];

        for (std::size_t direction = 0; direction < 4U; ++direction) {
            const auto nx = static_cast<std::int64_t>(cx) + dx[direction];
            const auto ny = static_cast<std::int64_t>(cy) + dy[direction];
            if (nx < 0 || ny < 0 || nx >= frame.width || ny >= frame.height) {
                continue;
            }
            const auto ux = static_cast<std::uint32_t>(nx);
            const auto uy = static_cast<std::uint32_t>(ny);
            const auto index = static_cast<std::size_t>(uy) * frame.width + ux;
            if (visited[index] != 0U || blocked[index] != 0U) {
                continue;
            }
            const float dr = frame.at(ux, uy, 0U) - seed[0];
            const float dg = frame.at(ux, uy, 1U) - seed[1];
            const float db = frame.at(ux, uy, 2U) - seed[2];
            const float distance = std::sqrt(dr * dr + dg * dg + db * db);
            if (distance <= params.color_threshold) {
                visited[index] = 1U;
                matte.at(ux, uy) = 1.0F;
                pending.emplace(index, current.second);
            }
        }
    }

    // Deterministic one-pixel edge coverage estimate; this is not a neural matte.
    core::GrayPlane refined(frame.width, frame.height, 0.0F);
    for (std::uint32_t y = 0U; y < frame.height; ++y) {
        for (std::uint32_t x = 0U; x < frame.width; ++x) {
            if (matte.at(x, y) <= 0.0F) {
                continue;
            }
            unsigned int foreground_neighbors = 0U;
            unsigned int valid_neighbors = 0U;
            for (std::size_t direction = 0; direction < 4U; ++direction) {
                const auto nx = static_cast<std::int64_t>(x) + dx[direction];
                const auto ny = static_cast<std::int64_t>(y) + dy[direction];
                if (nx >= 0 && ny >= 0 && nx < frame.width && ny < frame.height) {
                    ++valid_neighbors;
                    if (matte.at(static_cast<std::uint32_t>(nx),
                                 static_cast<std::uint32_t>(ny)) > 0.0F) {
                        ++foreground_neighbors;
                    }
                }
            }
            const float coverage = static_cast<float>(foreground_neighbors) /
                                   static_cast<float>(std::max(1U, valid_neighbors));
            refined.at(x, y) = foreground_neighbors == valid_neighbors ? 1.0F :
                               0.75F + 0.25F * coverage;
        }
    }
    return core::Result<core::GrayPlane>::success(std::move(refined));
}

} // namespace filmtool::native::fx
