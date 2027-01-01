#pragma once

#include "native/core/frame_buffer.hpp"
#include <string_view>

namespace filmtool::native::fx {

class IFxOperator {
public:
    virtual ~IFxOperator() = default;
    [[nodiscard]] virtual std::string_view name() const noexcept = 0;
    [[nodiscard]] virtual core::Result<core::FrameRGBA>
    process(const core::FrameRGBA& input) const = 0;
};

} // namespace filmtool::native::fx
