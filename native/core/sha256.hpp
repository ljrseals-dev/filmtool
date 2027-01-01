#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <iomanip>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace filmtool::native::core {

class Sha256 {
public:
    Sha256() noexcept { reset(); }

    void reset() noexcept {
        state_ = {0x6a09e667U, 0xbb67ae85U, 0x3c6ef372U, 0xa54ff53aU,
                  0x510e527fU, 0x9b05688cU, 0x1f83d9abU, 0x5be0cd19U};
        bit_count_ = 0U;
        buffer_size_ = 0U;
    }

    void update(const std::uint8_t* bytes, std::size_t length) noexcept {
        if (bytes == nullptr || length == 0U) {
            return;
        }
        for (std::size_t i = 0; i < length; ++i) {
            buffer_[buffer_size_++] = bytes[i];
            if (buffer_size_ == buffer_.size()) {
                transform(buffer_.data());
                bit_count_ += 512U;
                buffer_size_ = 0U;
            }
        }
    }

    void update(std::string_view value) noexcept {
        update(reinterpret_cast<const std::uint8_t*>(value.data()), value.size());
    }

    void update(const std::vector<float>& values) noexcept {
        update(reinterpret_cast<const std::uint8_t*>(values.data()),
               values.size() * sizeof(float));
    }

    [[nodiscard]] std::string digest_hex() const {
        Sha256 copy = *this;
        const std::uint64_t total_bits =
            copy.bit_count_ + static_cast<std::uint64_t>(copy.buffer_size_) * 8U;
        copy.buffer_[copy.buffer_size_++] = 0x80U;
        if (copy.buffer_size_ > 56U) {
            while (copy.buffer_size_ < 64U) {
                copy.buffer_[copy.buffer_size_++] = 0U;
            }
            copy.transform(copy.buffer_.data());
            copy.buffer_size_ = 0U;
        }
        while (copy.buffer_size_ < 56U) {
            copy.buffer_[copy.buffer_size_++] = 0U;
        }
        for (int shift = 56; shift >= 0; shift -= 8) {
            copy.buffer_[copy.buffer_size_++] =
                static_cast<std::uint8_t>((total_bits >> shift) & 0xffU);
        }
        copy.transform(copy.buffer_.data());

        std::ostringstream output;
        output << std::hex << std::setfill('0');
        for (const auto word : copy.state_) {
            output << std::setw(8) << word;
        }
        return output.str();
    }

    [[nodiscard]] static std::string hash_string(std::string_view value) {
        Sha256 hash;
        hash.update(value);
        return hash.digest_hex();
    }

    [[nodiscard]] static std::string hash_floats(const std::vector<float>& values) {
        Sha256 hash;
        hash.update(values);
        return hash.digest_hex();
    }

private:
    std::array<std::uint32_t, 8> state_{};
    std::array<std::uint8_t, 64> buffer_{};
    std::uint64_t bit_count_{0U};
    std::size_t buffer_size_{0U};

    [[nodiscard]] static constexpr std::uint32_t rotate_right(std::uint32_t value,
                                                               std::uint32_t amount) noexcept {
        return (value >> amount) | (value << (32U - amount));
    }

    void transform(const std::uint8_t* block) noexcept {
        static constexpr std::array<std::uint32_t, 64> constants{
            0x428a2f98U,0x71374491U,0xb5c0fbcfU,0xe9b5dba5U,0x3956c25bU,0x59f111f1U,0x923f82a4U,0xab1c5ed5U,
            0xd807aa98U,0x12835b01U,0x243185beU,0x550c7dc3U,0x72be5d74U,0x80deb1feU,0x9bdc06a7U,0xc19bf174U,
            0xe49b69c1U,0xefbe4786U,0x0fc19dc6U,0x240ca1ccU,0x2de92c6fU,0x4a7484aaU,0x5cb0a9dcU,0x76f988daU,
            0x983e5152U,0xa831c66dU,0xb00327c8U,0xbf597fc7U,0xc6e00bf3U,0xd5a79147U,0x06ca6351U,0x14292967U,
            0x27b70a85U,0x2e1b2138U,0x4d2c6dfcU,0x53380d13U,0x650a7354U,0x766a0abbU,0x81c2c92eU,0x92722c85U,
            0xa2bfe8a1U,0xa81a664bU,0xc24b8b70U,0xc76c51a3U,0xd192e819U,0xd6990624U,0xf40e3585U,0x106aa070U,
            0x19a4c116U,0x1e376c08U,0x2748774cU,0x34b0bcb5U,0x391c0cb3U,0x4ed8aa4aU,0x5b9cca4fU,0x682e6ff3U,
            0x748f82eeU,0x78a5636fU,0x84c87814U,0x8cc70208U,0x90befffaU,0xa4506cebU,0xbef9a3f7U,0xc67178f2U};
        std::array<std::uint32_t, 64> words{};
        for (std::size_t i = 0; i < 16U; ++i) {
            const std::size_t offset = i * 4U;
            words[i] = (static_cast<std::uint32_t>(block[offset]) << 24U) |
                       (static_cast<std::uint32_t>(block[offset + 1U]) << 16U) |
                       (static_cast<std::uint32_t>(block[offset + 2U]) << 8U) |
                       static_cast<std::uint32_t>(block[offset + 3U]);
        }
        for (std::size_t i = 16U; i < 64U; ++i) {
            const auto s0 = rotate_right(words[i - 15U], 7U) ^
                            rotate_right(words[i - 15U], 18U) ^ (words[i - 15U] >> 3U);
            const auto s1 = rotate_right(words[i - 2U], 17U) ^
                            rotate_right(words[i - 2U], 19U) ^ (words[i - 2U] >> 10U);
            words[i] = words[i - 16U] + s0 + words[i - 7U] + s1;
        }
        auto a = state_[0]; auto b = state_[1]; auto c = state_[2]; auto d = state_[3];
        auto e = state_[4]; auto f = state_[5]; auto g = state_[6]; auto h = state_[7];
        for (std::size_t i = 0; i < 64U; ++i) {
            const auto sum1 = rotate_right(e, 6U) ^ rotate_right(e, 11U) ^ rotate_right(e, 25U);
            const auto choose = (e & f) ^ ((~e) & g);
            const auto temp1 = h + sum1 + choose + constants[i] + words[i];
            const auto sum0 = rotate_right(a, 2U) ^ rotate_right(a, 13U) ^ rotate_right(a, 22U);
            const auto majority = (a & b) ^ (a & c) ^ (b & c);
            const auto temp2 = sum0 + majority;
            h = g; g = f; f = e; e = d + temp1;
            d = c; c = b; b = a; a = temp1 + temp2;
        }
        state_[0] += a; state_[1] += b; state_[2] += c; state_[3] += d;
        state_[4] += e; state_[5] += f; state_[6] += g; state_[7] += h;
    }
};

} // namespace filmtool::native::core
