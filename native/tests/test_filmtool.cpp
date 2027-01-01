#include "native/core/frame_buffer.hpp"
#include "native/core/sha256.hpp"
#include "native/fx/magic_mask.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <type_traits>

int main() {
    using namespace filmtool::native;
    static_assert(!std::is_copy_constructible_v<core::FrameRGBA>);
    static_assert(std::is_nothrow_move_constructible_v<core::FrameRGBA>);

    assert(core::Sha256::hash_string("abc") ==
           "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");

    core::FrameRGBA frame(8U, 8U, 0.1F);
    assert(!frame.empty());
    for (std::uint32_t y = 2U; y < 6U; ++y) {
        for (std::uint32_t x = 2U; x < 6U; ++x) {
            frame.at(x, y, 0U) = 0.9F;
        }
    }

    const fx::MagicMaskParams params{0.1F, {{3U, 3U, true}, {2U, 2U, false}}};
    auto first = fx::run_magic_mask(frame, params);
    auto second = fx::run_magic_mask(frame, params);
    assert(first.ok() && second.ok());
    assert(core::Sha256::hash_floats(first.value.data) ==
           core::Sha256::hash_floats(second.value.data));
    assert(first.value.at(3U, 3U) > 0.0F);
    assert(first.value.at(2U, 2U) == 0.0F);

    auto no_positive = fx::run_magic_mask(frame, {0.1F, {{0U, 0U, false}}});
    assert(!no_positive.ok());
    assert(no_positive.error == core::ErrorCode::InvalidParameter);

    auto invalid_threshold = fx::run_magic_mask(frame, {NAN, {{3U, 3U, true}}});
    assert(!invalid_threshold.ok());
    assert(invalid_threshold.error == core::ErrorCode::InvalidParameter);

    auto out_of_bounds = fx::run_magic_mask(frame, {0.1F, {{99U, 3U, true}}});
    assert(!out_of_bounds.ok());
    assert(out_of_bounds.error == core::ErrorCode::OutOfBounds);

    core::FrameRGBA empty;
    auto empty_result = fx::run_magic_mask(empty, params);
    assert(!empty_result.ok());
    assert(empty_result.error == core::ErrorCode::EmptyBuffer);

    std::cout << "native deterministic tests passed\n";
    return 0;
}
