// FIPS 180-4 SHA-1 digest used to verify user-supplied ROM files.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>

namespace log2v {

class Sha1 {
public:
    Sha1();

    void update(const void* data, std::size_t size);
    std::array<std::uint8_t, 20> finish();
    std::string finish_hex();

private:
    void transform(const std::uint8_t block[64]);

    std::uint32_t state_[5];
    std::uint64_t total_bytes_ = 0;
    std::uint8_t buffer_[64]{};
    std::size_t buffered_ = 0;
    bool finished_ = false;
};

}  // namespace log2v
