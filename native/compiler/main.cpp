#include "native/compiler/scene_compiler.hpp"

#include <fstream>
#include <iostream>
#include <iterator>
#include <string>

namespace {

bool read_file(const std::string& path, std::string& content) {
    std::ifstream input(path, std::ios::binary);
    if (!input) return false;
    content.assign(std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>());
    return input.good() || input.eof();
}

void usage() {
    std::cerr << "usage:\n"
              << "  ftlc validate <scene.ftl>\n"
              << "  ftlc inspect <scene.ftl>\n"
              << "  ftlc build <scene.ftl> --out <scene.ftlir>\n";
}

} // namespace

int main(int argc, char** argv) {
    using filmtool::native::compiler::compile_scene;
    if (argc < 3) { usage(); return 2; }
    const std::string command = argv[1];
    const std::string input_path = argv[2];
    std::string source;
    if (!read_file(input_path, source)) {
        std::cerr << "ftlc: cannot read input: " << input_path << '\n';
        return 1;
    }
    const auto compiled = compile_scene(source);
    if (!compiled.success) {
        std::cerr << input_path << ':' << compiled.diagnostic.line << ':'
                  << compiled.diagnostic.column << ": error: "
                  << compiled.diagnostic.message << '\n';
        return 1;
    }
    if (command == "validate") {
        std::cout << "valid scene; ir_sha256=" << compiled.sha256 << '\n';
        return 0;
    }
    if (command == "inspect") {
        std::cout << compiled.ir;
        std::cout << "sha256 " << compiled.sha256 << '\n';
        return 0;
    }
    if (command == "build") {
        if (argc != 5 || std::string(argv[3]) != "--out") { usage(); return 2; }
        const std::string output_path = argv[4];
        std::ofstream output(output_path, std::ios::binary | std::ios::trunc);
        if (!output) {
            std::cerr << "ftlc: cannot open output: " << output_path << '\n';
            return 1;
        }
        output.write(compiled.ir.data(), static_cast<std::streamsize>(compiled.ir.size()));
        output.flush();
        if (!output.good()) {
            std::cerr << "ftlc: failed writing output: " << output_path << '\n';
            return 1;
        }
        std::cout << "output=" << output_path << "\nir_sha256=" << compiled.sha256 << '\n';
        return 0;
    }
    usage();
    return 2;
}
