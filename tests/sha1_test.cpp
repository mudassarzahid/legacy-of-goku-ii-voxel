#include "core/Sha1.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace log2v;

namespace {

bool expect_hash(const char* label, const void* data, std::size_t size, const char* expected) {
    Sha1 sha;
    sha.update(data, size);
    const std::string got = sha.finish_hex();
    if (got != expected) {
        std::fprintf(stderr, "sha1 %s: got %s, expected %s\n", label, got.c_str(), expected);
        return false;
    }
    return true;
}

bool test_vectors() {
    bool ok = true;
    ok &= expect_hash("empty", "", 0, "da39a3ee5e6b4b0d3255bfef95601890afd80709");
    ok &= expect_hash("abc", "abc", 3, "a9993e364706816aba3e25717850c26c9cd0d89d");
    const char* two_blocks = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    ok &= expect_hash("448-bit", two_blocks, std::strlen(two_blocks),
                      "84983e441c3bd26ebaae4aa1f95129e5e54670f1");
    const char* long_vec =
        "abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmno"
        "ijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu";
    ok &= expect_hash("896-bit", long_vec, std::strlen(long_vec),
                      "a49b2446a02c645bf419f995b67091253a04a259");

    // Block-boundary lengths: 55, 56, 63, 64, 65 bytes of 'x'.
    const std::string x65(65, 'x');
    ok &= expect_hash("len55", x65.data(), 55, "cef734ba81a024479e09eb5a75b6ddae62e6abf1");
    ok &= expect_hash("len56", x65.data(), 56, "901305367c259952f4e7af8323f480d59f81335b");
    ok &= expect_hash("len63", x65.data(), 63, "0ddc4e0cccd9a12850deb5abb0853a4425559fec");
    ok &= expect_hash("len64", x65.data(), 64, "bb2fa3ee7afb9f54c6dfb5d021f14b1ffe40c163");
    ok &= expect_hash("len65", x65.data(), 65, "78c741ddc482e4cdf8c474a0876347a0905b6233");
    return ok;
}

bool test_streaming_million_a() {
    Sha1 sha;
    const std::string chunk(1000, 'a');
    for (int i = 0; i < 1000; ++i) sha.update(chunk.data(), chunk.size());
    const std::string got = sha.finish_hex();
    const char* expected = "34aa973cd4c4daa4f61eeb2bdbad27316534016f";
    if (got != expected) {
        std::fprintf(stderr, "sha1 1M 'a': got %s, expected %s\n", got.c_str(), expected);
        return false;
    }
    // Calling finish() repeatedly returns the same digest.
    const auto d1 = sha.finish();
    const auto d2 = sha.finish();
    if (d1 != d2) {
        std::fprintf(stderr, "sha1 finish() not idempotent\n");
        return false;
    }
    return true;
}

bool test_uneven_chunks() {
    const std::string msg =
        "The quick brown fox jumps over the lazy dog and runs across two SHA-1 blocks cleanly!";
    Sha1 whole;
    whole.update(msg.data(), msg.size());
    Sha1 streamed;
    const std::size_t steps[] = {1, 2, 3, 5, 8, 13, 21, 34};
    std::size_t pos = 0;
    for (const std::size_t step : steps) {
        if (pos >= msg.size()) break;
        const std::size_t n = pos + step <= msg.size() ? step : msg.size() - pos;
        streamed.update(msg.data() + pos, n);
        pos += n;
    }
    if (pos < msg.size()) streamed.update(msg.data() + pos, msg.size() - pos);
    if (whole.finish_hex() != streamed.finish_hex()) {
        std::fprintf(stderr, "sha1 chunked mismatch\n");
        return false;
    }
    return true;
}

}  // namespace

int main() {
    return test_vectors() && test_streaming_million_a() && test_uneven_chunks() ? 0 : 1;
}
