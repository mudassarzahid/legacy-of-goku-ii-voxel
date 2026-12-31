// Process-local policy, immutable files. A key covers the actual inputs to
// one pure computation, including its format and algorithm revision. Nothing
// says which records a later build still asks for: opening the cache lets go
// of those not read for longest once all of them take more than their room.
#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <vector>

namespace log2v {

class BuildCache {
public:
    static constexpr std::uintmax_t kRoom = 768ull * 1024 * 1024;
    explicit BuildCache(std::filesystem::path root = {}, std::uintmax_t room = kRoom);
    bool enabled() const { return writer_ != nullptr; }
    bool read(std::uint64_t key, std::size_t limit, std::vector<std::byte>* bytes) const;
    void write(std::uint64_t key, std::vector<std::byte> bytes) const;

private:
    struct Writer;
    std::shared_ptr<Writer> writer_;
};

}  // namespace log2v
