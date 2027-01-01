#pragma once

#include "native/core/sha256.hpp"
#include "native/vfx/scene.hpp"

#include <cerrno>
#include <cstddef>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <locale>
#include <set>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>

namespace filmtool::native::compiler {

[[nodiscard]] std::string serialize(const vfx::Scene& scene);

struct Diagnostic {
    std::size_t line{1U};
    std::size_t column{1U};
    std::string message;
};

struct CompileResult {
    bool success{false};
    vfx::Scene scene{};
    Diagnostic diagnostic{};
    std::string ir;
    std::string sha256;
};

namespace detail {

enum class TokenKind { Identifier, Number, LeftBrace, RightBrace, Semicolon, End, Invalid };

struct Token {
    TokenKind kind{TokenKind::Invalid};
    std::string text;
    std::size_t line{1U};
    std::size_t column{1U};
};

class Lexer {
public:
    explicit Lexer(std::string_view source) : source_(source) {}

    Token next() {
        skip_space_and_comments();
        const std::size_t line = line_;
        const std::size_t column = column_;
        if (position_ >= source_.size()) return {TokenKind::End, {}, line, column};
        const char c = source_[position_];
        if (c == '{') { advance(); return {TokenKind::LeftBrace, "{", line, column}; }
        if (c == '}') { advance(); return {TokenKind::RightBrace, "}", line, column}; }
        if (c == ';') { advance(); return {TokenKind::Semicolon, ";", line, column}; }
        if (is_identifier_start(c)) {
            std::string text;
            while (position_ < source_.size() && is_identifier_part(source_[position_])) {
                text.push_back(source_[position_]);
                advance();
            }
            return {TokenKind::Identifier, std::move(text), line, column};
        }
        if (is_number_start(c)) {
            std::string text;
            while (position_ < source_.size()) {
                const char value = source_[position_];
                if ((value >= '0' && value <= '9') || value == '.' || value == '+' ||
                    value == '-' || value == 'e' || value == 'E') {
                    text.push_back(value);
                    advance();
                } else {
                    break;
                }
            }
            return {TokenKind::Number, std::move(text), line, column};
        }
        advance();
        return {TokenKind::Invalid, std::string(1U, c), line, column};
    }

private:
    std::string_view source_;
    std::size_t position_{0U};
    std::size_t line_{1U};
    std::size_t column_{1U};

    static bool is_identifier_start(char c) noexcept {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
    }
    static bool is_identifier_part(char c) noexcept {
        return is_identifier_start(c) || (c >= '0' && c <= '9');
    }
    static bool is_number_start(char c) noexcept {
        return (c >= '0' && c <= '9') || c == '-' || c == '+' || c == '.';
    }
    void advance() noexcept {
        if (source_[position_] == '\n') { ++line_; column_ = 1U; }
        else { ++column_; }
        ++position_;
    }
    void skip_space_and_comments() noexcept {
        for (;;) {
            while (position_ < source_.size() &&
                   (source_[position_] == ' ' || source_[position_] == '\t' ||
                    source_[position_] == '\r' || source_[position_] == '\n')) advance();
            if (position_ < source_.size() && source_[position_] == '#') {
                while (position_ < source_.size() && source_[position_] != '\n') advance();
                continue;
            }
            if (position_ + 1U < source_.size() && source_[position_] == '/' &&
                source_[position_ + 1U] == '/') {
                while (position_ < source_.size() && source_[position_] != '\n') advance();
                continue;
            }
            break;
        }
    }
};

class Parser {
public:
    explicit Parser(std::string_view source) : lexer_(source) { token_ = lexer_.next(); }

    CompileResult parse() {
        if (!expect_identifier("scene")) return failure();
        if (!expect(TokenKind::LeftBrace, "expected '{' after scene")) return failure();
        std::set<std::string> seen;
        while (token_.kind != TokenKind::RightBrace && token_.kind != TokenKind::End) {
            if (token_.kind != TokenKind::Identifier) {
                set_error("expected a scene property or block");
                return failure();
            }
            const std::string key = token_.text;
            if (!seen.insert(key).second) {
                set_error("duplicate scene property '" + key + "'");
                return failure();
            }
            advance();
            if (key == "camera") {
                if (!parse_camera()) return failure();
            } else if (key == "light") {
                if (!parse_light()) return failure();
            } else if (key == "sphere") {
                if (!parse_sphere()) return failure();
            } else if (key == "width") {
                std::uint32_t value = 0U;
                if (!parse_unsigned(value)) return failure();
                scene_.width = value;
            } else if (key == "height") {
                std::uint32_t value = 0U;
                if (!parse_unsigned(value)) return failure();
                scene_.height = value;
            } else if (key == "seed") {
                std::uint64_t value = 0U;
                if (!parse_seed(value)) return failure();
                scene_.seed = value;
            } else {
                set_error("unknown scene property '" + key + "'");
                return failure();
            }
        }
        if (!expect(TokenKind::RightBrace, "expected '}' to close scene")) return failure();
        if (token_.kind != TokenKind::End) {
            set_error("unexpected content after scene");
            return failure();
        }
        if (!vfx::valid_scene(scene_)) {
            set_error("scene failed runtime validation (camera, light, geometry, or dimensions)");
            return failure();
        }
        CompileResult result;
        result.success = true;
        result.scene = scene_;
        result.ir = serialize(scene_);
        result.sha256 = core::Sha256::hash_string(result.ir);
        return result;
    }

private:
    Lexer lexer_;
    Token token_{};
    vfx::Scene scene_{};
    Diagnostic error_{};
    bool has_error_{false};

    void advance() { token_ = lexer_.next(); }
    void set_error(std::string message) {
        if (!has_error_) {
            error_ = {token_.line, token_.column, std::move(message)};
            has_error_ = true;
        }
    }
    bool expect(TokenKind kind, const char* message) {
        if (token_.kind != kind) { set_error(message); return false; }
        advance();
        return true;
    }
    bool expect_identifier(const char* expected) {
        if (token_.kind != TokenKind::Identifier || token_.text != expected) {
            set_error(std::string("expected '") + expected + "'");
            return false;
        }
        advance();
        return true;
    }
    bool parse_float(float& output) {
        if (token_.kind != TokenKind::Number) { set_error("expected a numeric value"); return false; }
        errno = 0;
        char* end = nullptr;
        const float value = std::strtof(token_.text.c_str(), &end);
        if (errno == ERANGE || end == token_.text.c_str() || *end != '\0' || !std::isfinite(value)) {
            set_error("numeric value must be finite and representable");
            return false;
        }
        output = value;
        advance();
        return true;
    }
    bool parse_unsigned(std::uint32_t& output) {
        if (token_.kind != TokenKind::Number || token_.text.empty() ||
            token_.text.find_first_of(".+-eE") != std::string::npos) {
            set_error("expected an unsigned integer");
            return false;
        }
        errno = 0;
        char* end = nullptr;
        const unsigned long value = std::strtoul(token_.text.c_str(), &end, 10);
        if (errno == ERANGE || end == token_.text.c_str() || *end != '\0' ||
            value == 0UL || value > 16000000UL) {
            set_error("integer is outside the supported range");
            return false;
        }
        output = static_cast<std::uint32_t>(value);
        advance();
        return expect(TokenKind::Semicolon, "expected ';' after integer");
    }
    bool parse_seed(std::uint64_t& output) {
        if (token_.kind != TokenKind::Number || token_.text.empty() ||
            token_.text.find_first_of(".+-eE") != std::string::npos) {
            set_error("seed must be an unsigned integer");
            return false;
        }
        errno = 0;
        char* end = nullptr;
        const unsigned long long value = std::strtoull(token_.text.c_str(), &end, 10);
        if (errno == ERANGE || end == token_.text.c_str() || *end != '\0') {
            set_error("seed is outside the supported range");
            return false;
        }
        output = static_cast<std::uint64_t>(value);
        advance();
        return expect(TokenKind::Semicolon, "expected ';' after seed");
    }
    bool parse_vector(vfx::Vec3& value) {
        return parse_float(value.x) && parse_float(value.y) && parse_float(value.z) &&
               expect(TokenKind::Semicolon, "expected ';' after vector");
    }
    bool parse_camera() {
        if (!expect(TokenKind::LeftBrace, "expected '{' after camera")) return false;
        std::set<std::string> seen;
        while (token_.kind != TokenKind::RightBrace && token_.kind != TokenKind::End) {
            if (token_.kind != TokenKind::Identifier) { set_error("expected camera property"); return false; }
            const std::string key = token_.text;
            if (!seen.insert(key).second) { set_error("duplicate camera property '" + key + "'"); return false; }
            advance();
            if (key == "position") { if (!parse_vector(scene_.camera.position)) return false; }
            else if (key == "forward") { if (!parse_vector(scene_.camera.forward)) return false; }
            else if (key == "up") { if (!parse_vector(scene_.camera.up)) return false; }
            else if (key == "focal_length_mm") { if (!parse_float(scene_.camera.focal_length_mm) || !expect(TokenKind::Semicolon, "expected ';'")) return false; }
            else if (key == "sensor_width_mm") { if (!parse_float(scene_.camera.sensor_width_mm) || !expect(TokenKind::Semicolon, "expected ';'")) return false; }
            else if (key == "anamorphic_squeeze") { if (!parse_float(scene_.camera.anamorphic_squeeze) || !expect(TokenKind::Semicolon, "expected ';'")) return false; }
            else { set_error("unknown camera property '" + key + "'"); return false; }
        }
        return expect(TokenKind::RightBrace, "expected '}' to close camera");
    }
    bool parse_light() {
        if (!expect(TokenKind::LeftBrace, "expected '{' after light")) return false;
        std::set<std::string> seen;
        while (token_.kind != TokenKind::RightBrace && token_.kind != TokenKind::End) {
            if (token_.kind != TokenKind::Identifier) { set_error("expected light property"); return false; }
            const std::string key = token_.text;
            if (!seen.insert(key).second) { set_error("duplicate light property '" + key + "'"); return false; }
            advance();
            if (key == "direction") { if (!parse_vector(scene_.key.direction)) return false; }
            else if (key == "color") { if (!parse_vector(scene_.key.color)) return false; }
            else if (key == "intensity") { if (!parse_float(scene_.key.intensity) || !expect(TokenKind::Semicolon, "expected ';'")) return false; }
            else if (key == "haze_density") { if (!parse_float(scene_.key.haze_density) || !expect(TokenKind::Semicolon, "expected ';'")) return false; }
            else { set_error("unknown light property '" + key + "'"); return false; }
        }
        return expect(TokenKind::RightBrace, "expected '}' to close light");
    }
    bool parse_sphere() {
        if (!expect(TokenKind::LeftBrace, "expected '{' after sphere")) return false;
        std::set<std::string> seen;
        while (token_.kind != TokenKind::RightBrace && token_.kind != TokenKind::End) {
            if (token_.kind != TokenKind::Identifier) { set_error("expected sphere property"); return false; }
            const std::string key = token_.text;
            if (!seen.insert(key).second) { set_error("duplicate sphere property '" + key + "'"); return false; }
            advance();
            if (key == "center") { if (!parse_vector(scene_.sphere_center)) return false; }
            else if (key == "radius") { if (!parse_float(scene_.sphere_radius) || !expect(TokenKind::Semicolon, "expected ';'")) return false; }
            else { set_error("unknown sphere property '" + key + "'"); return false; }
        }
        return expect(TokenKind::RightBrace, "expected '}' to close sphere");
    }
    CompileResult failure() const {
        CompileResult result;
        result.diagnostic = error_;
        return result;
    }
};

} // namespace detail

[[nodiscard]] inline std::string serialize(const vfx::Scene& scene) {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << "FTLIR 1\n" << std::setprecision(9)
        << "resolution " << scene.width << ' ' << scene.height << '\n'
        << "seed " << scene.seed << '\n'
        << "camera.position " << scene.camera.position.x << ' ' << scene.camera.position.y << ' ' << scene.camera.position.z << '\n'
        << "camera.forward " << scene.camera.forward.x << ' ' << scene.camera.forward.y << ' ' << scene.camera.forward.z << '\n'
        << "camera.up " << scene.camera.up.x << ' ' << scene.camera.up.y << ' ' << scene.camera.up.z << '\n'
        << "camera.focal_length_mm " << scene.camera.focal_length_mm << '\n'
        << "camera.sensor_width_mm " << scene.camera.sensor_width_mm << '\n'
        << "camera.anamorphic_squeeze " << scene.camera.anamorphic_squeeze << '\n'
        << "light.direction " << scene.key.direction.x << ' ' << scene.key.direction.y << ' ' << scene.key.direction.z << '\n'
        << "light.color " << scene.key.color.x << ' ' << scene.key.color.y << ' ' << scene.key.color.z << '\n'
        << "light.intensity " << scene.key.intensity << '\n'
        << "light.haze_density " << scene.key.haze_density << '\n'
        << "sphere.center " << scene.sphere_center.x << ' ' << scene.sphere_center.y << ' ' << scene.sphere_center.z << '\n'
        << "sphere.radius " << scene.sphere_radius << '\n';
    return out.str();
}

[[nodiscard]] inline CompileResult compile_scene(std::string_view source) {
    return detail::Parser(source).parse();
}

} // namespace filmtool::native::compiler
