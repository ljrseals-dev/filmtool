#pragma once

#include "native/core/frame_buffer.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>

namespace filmtool::native::fx {

struct TrackPoint {
    std::int32_t x{0};
    std::int32_t y{0};
    float vx{0.0F};
    float vy{0.0F};
    float confidence{1.0F};
    bool visible{true};
};

struct PointTrackParams {
    std::int32_t patch_radius{3};
    std::int32_t search_radius{8};
    float minimum_confidence{0.35F};
    float occluded_velocity_decay{0.85F};
};

[[nodiscard]] inline core::Result<TrackPoint>
track_point_ssd(const core::FrameRGBA& previous,
                const core::FrameRGBA& current,
                const TrackPoint& last,
                const PointTrackParams& params = {}) {
    if (previous.empty() || current.empty()) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::EmptyBuffer, "Point tracker received an empty frame");
    }
    if (previous.width != current.width || previous.height != current.height) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::DimensionMismatch, "Point tracker frame dimensions differ");
    }
    if (previous.width > static_cast<std::uint32_t>(std::numeric_limits<std::int32_t>::max()) ||
        previous.height > static_cast<std::uint32_t>(std::numeric_limits<std::int32_t>::max())) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::InvalidDimensions, "Frame dimensions exceed tracker coordinate range");
    }
    if (params.patch_radius < 0 || params.search_radius < 0 ||
        params.patch_radius > 128 || params.search_radius > 512 ||
        !std::isfinite(params.minimum_confidence) ||
        params.minimum_confidence < 0.0F || params.minimum_confidence > 1.0F ||
        !std::isfinite(params.occluded_velocity_decay) ||
        params.occluded_velocity_decay < 0.0F || params.occluded_velocity_decay > 1.0F ||
        !std::isfinite(last.vx) || !std::isfinite(last.vy) ||
        !std::isfinite(last.confidence)) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::InvalidParameter, "Point tracker parameters or motion state are invalid");
    }

    const auto width = static_cast<std::int32_t>(previous.width);
    const auto height = static_cast<std::int32_t>(previous.height);
    const auto radius = params.patch_radius;
    if (last.x < radius || last.y < radius ||
        last.x >= width - radius || last.y >= height - radius) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::OutOfBounds, "Previous tracking patch is outside the frame");
    }

    const double predicted_x_value = static_cast<double>(last.x) + last.vx;
    const double predicted_y_value = static_cast<double>(last.y) + last.vy;
    if (predicted_x_value < static_cast<double>(std::numeric_limits<std::int32_t>::min()) ||
        predicted_x_value > static_cast<double>(std::numeric_limits<std::int32_t>::max()) ||
        predicted_y_value < static_cast<double>(std::numeric_limits<std::int32_t>::min()) ||
        predicted_y_value > static_cast<double>(std::numeric_limits<std::int32_t>::max())) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::InvalidParameter, "Predicted tracking coordinate overflows");
    }
    const auto predicted_x = static_cast<std::int32_t>(std::lround(predicted_x_value));
    const auto predicted_y = static_cast<std::int32_t>(std::lround(predicted_y_value));

    float best_mean_ssd = std::numeric_limits<float>::infinity();
    std::int32_t best_x = predicted_x;
    std::int32_t best_y = predicted_y;
    bool found_candidate = false;
    const auto patch_width = static_cast<std::uint32_t>(2 * radius + 1);
    const float sample_count = static_cast<float>(patch_width * patch_width);

    for (std::int32_t offset_y = -params.search_radius;
         offset_y <= params.search_radius; ++offset_y) {
        for (std::int32_t offset_x = -params.search_radius;
             offset_x <= params.search_radius; ++offset_x) {
            const auto candidate_x64 = static_cast<std::int64_t>(predicted_x) + offset_x;
            const auto candidate_y64 = static_cast<std::int64_t>(predicted_y) + offset_y;
            if (candidate_x64 < radius || candidate_y64 < radius ||
                candidate_x64 >= static_cast<std::int64_t>(width) - radius ||
                candidate_y64 >= static_cast<std::int64_t>(height) - radius) {
                continue;
            }
            const auto candidate_x = static_cast<std::int32_t>(candidate_x64);
            const auto candidate_y = static_cast<std::int32_t>(candidate_y64);
            float sum_squared_error = 0.0F;
            bool finite_patch = true;
            for (std::int32_t py = -radius; py <= radius && finite_patch; ++py) {
                for (std::int32_t px = -radius; px <= radius; ++px) {
                    const float reference = previous.luma(
                        static_cast<std::uint32_t>(last.x + px),
                        static_cast<std::uint32_t>(last.y + py));
                    const float sample = current.luma(
                        static_cast<std::uint32_t>(candidate_x + px),
                        static_cast<std::uint32_t>(candidate_y + py));
                    if (!std::isfinite(reference) || !std::isfinite(sample)) {
                        finite_patch = false;
                        break;
                    }
                    const float difference = reference - sample;
                    sum_squared_error += difference * difference;
                }
            }
            if (!finite_patch) {
                continue;
            }
            const float mean_ssd = sum_squared_error / sample_count;
            if (mean_ssd < best_mean_ssd) {
                best_mean_ssd = mean_ssd;
                best_x = candidate_x;
                best_y = candidate_y;
                found_candidate = true;
            }
        }
    }

    if (!found_candidate) {
        return core::Result<TrackPoint>::failure(
            core::ErrorCode::OutOfBounds, "No valid candidate patch in the search window");
    }

    const float confidence = 1.0F / (1.0F + best_mean_ssd);
    TrackPoint next{};
    next.confidence = confidence;
    next.visible = confidence >= params.minimum_confidence;
    if (next.visible) {
        next.x = best_x;
        next.y = best_y;
        next.vx = static_cast<float>(best_x - last.x);
        next.vy = static_cast<float>(best_y - last.y);
    } else {
        // Preserve a bounded motion prediction but explicitly mark the point occluded.
        next.x = std::clamp(predicted_x, radius, width - radius - 1);
        next.y = std::clamp(predicted_y, radius, height - radius - 1);
        next.vx = last.vx * params.occluded_velocity_decay;
        next.vy = last.vy * params.occluded_velocity_decay;
    }
    return core::Result<TrackPoint>::success(next);
}

} // namespace filmtool::native::fx
