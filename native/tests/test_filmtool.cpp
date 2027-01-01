#include "native/core/frame_buffer.hpp"
#include "native/core/sha256.hpp"
#include "native/fx/intellitrack.hpp"
#include "native/fx/depth_relight.hpp"
#include "native/fx/magic_mask.hpp"
#include "native/fx/transcript_edit.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <type_traits>

namespace {

filmtool::native::core::FrameRGBA make_pattern(std::uint32_t offset_x) {
    filmtool::native::core::FrameRGBA frame(48U, 40U, 0.0F);
    for (std::uint32_t y = 0U; y < 40U; ++y) {
        for (std::uint32_t x = 0U; x < 48U; ++x) {
            const auto source_x = static_cast<std::int32_t>(x) -
                                  static_cast<std::int32_t>(offset_x);
            const float pattern = (source_x >= 12 && source_x < 22 && y >= 11U && y < 21U)
                ? static_cast<float>(((source_x * 17 + static_cast<std::int32_t>(y) * 13) % 23) + 1) / 24.0F
                : 0.0F;
            frame.at(x, y, 0U) = pattern;
            frame.at(x, y, 1U) = pattern;
            frame.at(x, y, 2U) = pattern;
            frame.at(x, y, 3U) = 1.0F;
        }
    }
    return frame;
}

} // namespace

int main() {
    using namespace filmtool::native;
    static_assert(!std::is_copy_constructible_v<core::FrameRGBA>);
    static_assert(std::is_nothrow_move_constructible_v<core::FrameRGBA>);

    assert(core::Sha256::hash_string("abc") ==
           "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");

    core::FrameRGBA frame(8U, 8U, 0.1F);
    for (std::uint32_t y = 2U; y < 6U; ++y) {
        for (std::uint32_t x = 2U; x < 6U; ++x) {
            frame.at(x, y, 0U) = 0.9F;
        }
    }

    const fx::MagicMaskParams mask_params{0.1F, {{3U, 3U, true}, {2U, 2U, false}}};
    auto first = fx::run_magic_mask(frame, mask_params);
    auto second = fx::run_magic_mask(frame, mask_params);
    assert(first.ok() && second.ok());
    assert(core::Sha256::hash_floats(first.value.data) ==
           core::Sha256::hash_floats(second.value.data));
    assert(first.value.at(3U, 3U) > 0.0F);
    assert(first.value.at(2U, 2U) == 0.0F);

    auto no_positive = fx::run_magic_mask(frame, {0.1F, {{0U, 0U, false}}});
    assert(!no_positive.ok() && no_positive.error == core::ErrorCode::InvalidParameter);
    auto invalid_threshold = fx::run_magic_mask(frame, {NAN, {{3U, 3U, true}}});
    assert(!invalid_threshold.ok() && invalid_threshold.error == core::ErrorCode::InvalidParameter);
    auto out_of_bounds = fx::run_magic_mask(frame, {0.1F, {{99U, 3U, true}}});
    assert(!out_of_bounds.ok() && out_of_bounds.error == core::ErrorCode::OutOfBounds);
    core::FrameRGBA empty;
    auto empty_result = fx::run_magic_mask(empty, mask_params);
    assert(!empty_result.ok() && empty_result.error == core::ErrorCode::EmptyBuffer);

    // A textured patch translates by exactly three pixels between frames.
    auto previous = make_pattern(0U);
    auto current = make_pattern(3U);
    const fx::TrackPoint initial{16, 16, 0.0F, 0.0F, 1.0F, true};
    const fx::PointTrackParams track_params{3, 7, 0.35F, 0.85F};
    auto tracked = fx::track_point_ssd(previous, current, initial, track_params);
    assert(tracked.ok());
    assert(tracked.value.visible);
    assert(tracked.value.x == 19 && tracked.value.y == 16);
    assert(tracked.value.vx == 3.0F && tracked.value.vy == 0.0F);
    auto tracked_repeat = fx::track_point_ssd(previous, current, initial, track_params);
    assert(tracked_repeat.ok());
    assert(tracked_repeat.value.x == tracked.value.x);
    assert(tracked_repeat.value.y == tracked.value.y);
    assert(tracked_repeat.value.confidence == tracked.value.confidence);

    auto invalid_track = fx::track_point_ssd(previous, current, initial,
                                              fx::PointTrackParams{-1, 7, 0.35F, 0.85F});
    assert(!invalid_track.ok() && invalid_track.error == core::ErrorCode::InvalidParameter);
    auto outside_track = fx::track_point_ssd(previous, current,
                                              fx::TrackPoint{-1, 16, 0.0F, 0.0F, 1.0F, true});
    assert(!outside_track.ok() && outside_track.error == core::ErrorCode::OutOfBounds);

    core::FrameRGBA wrong_size(16U, 16U, 0.0F);
    auto mismatch = fx::track_point_ssd(previous, wrong_size, initial);
    assert(!mismatch.ok() && mismatch.error == core::ErrorCode::DimensionMismatch);


    // Relight consumes an existing normalized depth map; it does not infer depth.
    core::FrameRGBA flat_color(8U, 8U, 0.4F);
    core::GrayPlane flat_depth(8U, 8U, 0.5F);
    fx::RelightParams relight{};
    relight.ambient = 0.25F;
    relight.lights = {{fx::LightType::Directional, 0.0F, 0.0F, 1.0F}};
    auto lit = fx::run_depth_relight(flat_color, flat_depth, relight);
    assert(lit.ok());
    assert(std::fabs(lit.value.at(4U, 4U, 0U) - 0.5F) < 1.0e-5F);
    assert(lit.value.at(4U, 4U, 3U) == 0.4F);
    auto lit_again = fx::run_depth_relight(flat_color, flat_depth, relight);
    assert(lit_again.ok());
    assert(core::Sha256::hash_floats(lit.value.data) ==
           core::Sha256::hash_floats(lit_again.value.data));

    fx::RelightParams point{};
    point.ambient = 0.0F;
    point.lights = {{fx::LightType::Point, 0.0F, 0.0F, 1.0F,
                     0.5F, 0.5F, 1.0F, 1.0F, 0.0F}};
    auto point_result = fx::run_depth_relight(flat_color, flat_depth, point);
    assert(point_result.ok() && point_result.value.at(4U, 4U, 0U) > 0.0F);

    fx::RelightParams spot{};
    spot.ambient = 0.0F;
    spot.lights = {{fx::LightType::Spot, 0.0F, 0.0F, -1.0F,
                    0.5F, 0.5F, 1.0F, 1.0F, 0.0F, 0.9F, 0.7F}};
    auto spot_result = fx::run_depth_relight(flat_color, flat_depth, spot);
    assert(spot_result.ok() && spot_result.value.at(4U, 4U, 0U) > 0.0F);

    fx::RelightParams invalid_light{};
    invalid_light.lights = {{fx::LightType::Directional, 0.0F, 0.0F, 0.0F}};
    auto bad_light = fx::run_depth_relight(flat_color, flat_depth, invalid_light);
    assert(!bad_light.ok() && bad_light.error == core::ErrorCode::InvalidParameter);
    flat_depth.at(0U, 0U) = NAN;
    auto bad_depth = fx::run_depth_relight(flat_color, flat_depth, relight);
    assert(!bad_depth.ok() && bad_depth.error == core::ErrorCode::InvalidParameter);

    const std::vector<fx::WordToken> words{
        {"hello", 0.0, 0.4}, {"world", 0.5, 0.9},
        {"again", 2.0, 2.4}, {"friend", 2.5, 2.9}};
    auto edl = fx::build_edl_strip_silence(words, 0.35);
    assert(edl.ok() && edl.value.size() == 2U);
    assert(edl.value[0].in_sec == 0.0 && edl.value[0].out_sec == 0.9);
    assert(edl.value[0].first_word == 0U && edl.value[0].last_word_exclusive == 2U);
    auto selection = fx::build_edl_for_word_range(words, 1U, 3U);
    assert(selection.ok() && selection.value.in_sec == 0.5 && selection.value.out_sec == 2.4);
    auto transcript_json = fx::serialize_word_tokens_json({{"quoted", 0.0, 0.8}});
    assert(transcript_json.ok());
    assert(transcript_json.value.find("\"quoted\"") != std::string::npos);
    auto invalid_words = fx::build_edl_strip_silence({{"bad", 1.0, 0.5}});
    assert(!invalid_words.ok() && invalid_words.error == core::ErrorCode::InvalidParameter);

    std::cout << "native deterministic tests passed\n";
    return 0;
}
