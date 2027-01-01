#include "native/core/frame_buffer.hpp"
#include "native/core/provenance.hpp"
#include "native/core/sha256.hpp"
#include "native/fx/magic_mask.hpp"
#include <iostream>
#include <string>

int main(int argc, char** argv) {
    using namespace filmtool::native;
    if (argc > 2) {
        std::cerr << "usage: filmtool_native_cli [audit.jsonl]\n";
        return 2;
    }
    core::FrameRGBA frame(16U, 16U, 0.2F);
    if (frame.empty()) {
        std::cerr << "frame allocation failed\n";
        return 1;
    }
    for (std::uint32_t y = 4U; y < 12U; ++y) {
        for (std::uint32_t x = 4U; x < 12U; ++x) {
            frame.at(x, y, 0U) = 0.9F;
            frame.at(x, y, 1U) = 0.8F;
            frame.at(x, y, 2U) = 0.7F;
            frame.at(x, y, 3U) = 1.0F;
        }
    }

    fx::MagicMaskParams parameters{0.1F, {{8U, 8U, true}, {0U, 0U, false}}};
    auto matte = fx::run_magic_mask(frame, parameters);
    if (!matte.ok()) {
        std::cerr << "magic_mask failed: " << matte.message << '\n';
        return 1;
    }

    core::ProvenanceManifest manifest{
        "magic_mask_seeded_chroma",
        core::Sha256::hash_floats(frame.data),
        core::Sha256::hash_string("builtin-deterministic-fallback-v1"),
        "{\"color_threshold\":0.1,\"prompt_count\":2}",
        core::Sha256::hash_floats(matte.value.data)};
    const std::string audit_path = argc == 2 ? argv[1] : "filmtool_native_audit.jsonl";
    if (!core::append_audit_log(audit_path, manifest)) {
        std::cerr << "failed to append provenance audit log: " << audit_path << '\n';
        return 1;
    }
    std::cout << manifest.to_json_line() << '\n';
    return 0;
}
