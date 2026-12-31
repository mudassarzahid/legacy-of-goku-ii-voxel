// Fast non-cryptographic 64-bit hash for per-frame state fingerprints.
//
// Four independent lanes keep the multiplier pipeline full: a whole
// FrameSnapshot (~390 KB) has to hash well under 0.1 ms on every emulated
// frame (docs/decisions.md). Only equality matters; the
// value is not stable across versions of this function.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace log2v {

namespace hash_detail {
constexpr std::uint64_t kPrime1 = 0x9E3779B185EBCA87ull;
constexpr std::uint64_t kPrime2 = 0xC2B2AE3D27D4EB4Full;
constexpr std::uint64_t kPrime3 = 0x165667B19E3779F9ull;

constexpr std::uint64_t rotl(std::uint64_t x, int r) { return (x << r) | (x >> (64 - r)); }

constexpr std::uint64_t round(std::uint64_t acc, std::uint64_t input) {
    return rotl(acc + input * kPrime2, 31) * kPrime1;
}

inline std::uint64_t load64(const std::uint8_t* p) {
    std::uint64_t v;
    std::memcpy(&v, p, sizeof v);
    return v;
}
}  // namespace hash_detail

inline std::uint64_t hash_bytes(const void* data, std::size_t size, std::uint64_t seed = 0) {
    using namespace hash_detail;
    const auto* p = static_cast<const std::uint8_t*>(data);
    std::uint64_t a = seed + kPrime1 + kPrime2, b = seed + kPrime2, c = seed, d = seed - kPrime1;
    std::size_t i = 0;
    for (; i + 32 <= size; i += 32) {
        a = round(a, load64(p + i));
        b = round(b, load64(p + i + 8));
        c = round(c, load64(p + i + 16));
        d = round(d, load64(p + i + 24));
    }
    std::uint64_t h = rotl(a, 1) + rotl(b, 7) + rotl(c, 12) + rotl(d, 18) + size;
    for (; i + 8 <= size; i += 8) h = rotl(h ^ round(0, load64(p + i)), 27) * kPrime1 + kPrime3;
    for (; i < size; ++i) h = rotl(h ^ (p[i] * kPrime3), 11) * kPrime1;
    h ^= h >> 33;
    h *= kPrime2;
    h ^= h >> 29;
    h *= kPrime3;
    h ^= h >> 32;
    return h;
}

}  // namespace log2v
