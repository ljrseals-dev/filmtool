#pragma once

#include "native/core/sha256.hpp"
#include <fstream>
#include <string>

namespace filmtool::native::core {

struct ProvenanceManifest {
    std::string operator_name;
    std::string input_sha256;
    std::string model_or_lut_sha256;
    std::string params_json;
    std::string output_sha256;

    [[nodiscard]] std::string to_json_line() const {
        const std::string parameters = params_json.empty() ? "{}" : params_json;
        return "{\"operator\":\"" + operator_name +
               "\",\"input_sha256\":\"" + input_sha256 +
               "\",\"model_or_lut_sha256\":\"" + model_or_lut_sha256 +
               "\",\"params\":" + parameters +
               ",\"output_sha256\":\"" + output_sha256 + "\"}";
    }
};

[[nodiscard]] inline bool append_audit_log(const std::string& path,
                                           const ProvenanceManifest& manifest) {
    std::ofstream output(path, std::ios::out | std::ios::app);
    if (!output.is_open()) {
        return false;
    }
    output << manifest.to_json_line() << '\n';
    output.flush();
    return output.good();
}

} // namespace filmtool::native::core
