#include "scene/UnreachedWalk.h"

#include <cstddef>
#include <utility>
#include <vector>

namespace log2v {

void shut_unreached(const std::array<std::uint8_t, kWalkBytes>& rom, std::array<std::uint8_t, kWalkBytes>* walk) {
    constexpr int kSide = kWalkCells;
    const auto bit = [](const std::array<std::uint8_t, kWalkBytes>& map, int cell) {
        return ((map[static_cast<std::size_t>(cell >> 3)] >> (cell & 7)) & 1u) != 0;
    };
    std::vector<int> patch;
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(kSide * kSide), 0);
    for (std::size_t byte = 0; byte < walk->size(); ++byte) {
        if (((*walk)[byte] & ~rom[byte] & 0xFFu) == 0) continue;
        for (int start = static_cast<int>(byte) * 8; start < static_cast<int>(byte) * 8 + 8; ++start) {
            if (seen[static_cast<std::size_t>(start)] || !bit(*walk, start) || bit(rom, start)) continue;
            bool reached = false;
            patch.assign(1, start);
            seen[static_cast<std::size_t>(start)] = 1;
            for (std::size_t head = 0; head < patch.size(); ++head) {
                const int x = patch[head] % kSide, y = patch[head] / kSide;
                for (const auto& [dx, dy] : {std::pair{0, -1}, std::pair{0, 1}, std::pair{-1, 0}, std::pair{1, 0}}) {
                    if (x + dx < 0 || y + dy < 0 || x + dx >= kSide || y + dy >= kSide) continue;
                    const int to = (y + dy) * kSide + x + dx;
                    if (!bit(*walk, to)) continue;
                    reached = reached || bit(rom, to);
                    if (bit(rom, to) || seen[static_cast<std::size_t>(to)]) continue;
                    seen[static_cast<std::size_t>(to)] = 1;
                    patch.push_back(to);
                }
            }
            if (reached) continue;
            for (const int cell : patch) (*walk)[static_cast<std::size_t>(cell >> 3)] &= static_cast<std::uint8_t>(~(1u << (cell & 7)));
        }
    }
}

}  // namespace log2v
