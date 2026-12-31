#include "core/Sha1.h"

#include <cstdio>
#include <cstring>

namespace log2v {
namespace {

inline std::uint32_t rol32(std::uint32_t value, int bits) {
    return (value << bits) | (value >> (32 - bits));
}

}  // namespace

Sha1::Sha1()
    : state_{0x67452301u, 0xEFCDAB89u, 0x98BADCFEu, 0x10325476u, 0xC3D2E1F0u} {}

void Sha1::transform(const std::uint8_t block[64]) {
    std::uint32_t w[80];
    for (int i = 0; i < 16; ++i) {
        w[i] = (static_cast<std::uint32_t>(block[i * 4 + 0]) << 24) |
               (static_cast<std::uint32_t>(block[i * 4 + 1]) << 16) |
               (static_cast<std::uint32_t>(block[i * 4 + 2]) << 8) |
               static_cast<std::uint32_t>(block[i * 4 + 3]);
    }
    for (int i = 16; i < 80; ++i) {
        w[i] = rol32(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    }

    std::uint32_t a = state_[0];
    std::uint32_t b = state_[1];
    std::uint32_t c = state_[2];
    std::uint32_t d = state_[3];
    std::uint32_t e = state_[4];

    for (int i = 0; i < 80; ++i) {
        std::uint32_t f = 0;
        std::uint32_t k = 0;
        if (i < 20) {
            f = (b & c) | ((~b) & d);
            k = 0x5A827999u;
        } else if (i < 40) {
            f = b ^ c ^ d;
            k = 0x6ED9EBA1u;
        } else if (i < 60) {
            f = (b & c) | (b & d) | (c & d);
            k = 0x8F1BBCDCu;
        } else {
            f = b ^ c ^ d;
            k = 0xCA62C1D6u;
        }
        const std::uint32_t temp = rol32(a, 5) + f + e + k + w[i];
        e = d;
        d = c;
        c = rol32(b, 30);
        b = a;
        a = temp;
    }

    state_[0] += a;
    state_[1] += b;
    state_[2] += c;
    state_[3] += d;
    state_[4] += e;
}

void Sha1::update(const void* data, std::size_t size) {
    if (finished_ || !data || size == 0) return;
    const auto* bytes = static_cast<const std::uint8_t*>(data);
    total_bytes_ += size;

    if (buffered_ > 0) {
        const std::size_t take = 64 - buffered_;
        if (size < take) {
            std::memcpy(buffer_ + buffered_, bytes, size);
            buffered_ += size;
            return;
        }
        std::memcpy(buffer_ + buffered_, bytes, take);
        transform(buffer_);
        bytes += take;
        size -= take;
        buffered_ = 0;
    }

    while (size >= 64) {
        transform(bytes);
        bytes += 64;
        size -= 64;
    }

    if (size > 0) {
        std::memcpy(buffer_, bytes, size);
        buffered_ = size;
    }
}

std::array<std::uint8_t, 20> Sha1::finish() {
    if (!finished_) {
        const std::uint64_t total_bits = total_bytes_ * 8u;
        buffer_[buffered_++] = 0x80u;
        if (buffered_ > 56) {
            std::memset(buffer_ + buffered_, 0, 64 - buffered_);
            transform(buffer_);
            buffered_ = 0;
        }
        std::memset(buffer_ + buffered_, 0, 56 - buffered_);
        for (int i = 0; i < 8; ++i) {
            buffer_[56 + i] = static_cast<std::uint8_t>(total_bits >> (56 - 8 * i));
        }
        transform(buffer_);
        buffered_ = 0;
        finished_ = true;
    }

    std::array<std::uint8_t, 20> digest{};
    for (int i = 0; i < 5; ++i) {
        digest[static_cast<std::size_t>(i * 4 + 0)] = static_cast<std::uint8_t>(state_[i] >> 24);
        digest[static_cast<std::size_t>(i * 4 + 1)] = static_cast<std::uint8_t>(state_[i] >> 16);
        digest[static_cast<std::size_t>(i * 4 + 2)] = static_cast<std::uint8_t>(state_[i] >> 8);
        digest[static_cast<std::size_t>(i * 4 + 3)] = static_cast<std::uint8_t>(state_[i]);
    }
    return digest;
}

std::string Sha1::finish_hex() {
    const auto digest = finish();
    static constexpr char kHex[] = "0123456789abcdef";
    std::string out(40, '0');
    for (std::size_t i = 0; i < digest.size(); ++i) {
        out[i * 2 + 0] = kHex[digest[i] >> 4];
        out[i * 2 + 1] = kHex[digest[i] & 0x0Fu];
    }
    return out;
}

}  // namespace log2v
