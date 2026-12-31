#include "gba/SeamFit.h"

#include <algorithm>
#include <cstddef>
#include <cstdlib>

namespace log2v {
namespace {

constexpr int kFar = 3, kLook = 4;  // cells it may be moved by, and is looked at for

// How much of its colours each cell shares with the one across the edge, 0 where too few
// cells face each other.
float shared(const std::vector<EdgeCell>& own, const std::vector<EdgeCell>& other, int at) {
    constexpr int kFewest = 4, kBlank = 52;
    int same = 0, cells = 0;
    for (int k = std::max(0, at); k < std::min(static_cast<int>(own.size()), at + static_cast<int>(other.size())); ++k) {
        const EdgeCell &a = own[static_cast<std::size_t>(k)], &b = other[static_cast<std::size_t>(k - at)];
        if (a[0] >= kBlank || b[0] >= kBlank) continue;
        for (std::size_t c = 0; c < a.size(); ++c) same += std::min(a[c], b[c]);
        ++cells;
    }
    return cells < kFewest ? 0.0f : static_cast<float>(same) / static_cast<float>(64 * cells);
}

}  // namespace

int seam_shift(const std::vector<EdgeCell>& own, const std::vector<EdgeCell>& other, int at) {
    constexpr float kLeast = 0.5f, kGain = 0.1f, kClear = 0.05f;
    std::array<float, 2 * kLook + 3> shares{};  // one more at each end
    const auto share = [&](int s) -> float& { return shares[static_cast<std::size_t>(s + kLook + 1)]; };
    for (int s = -kLook; s <= kLook; ++s) share(s) = shared(own, other, at + s);
    int best = 0;
    for (int s = -kFar; s <= kFar; ++s) {
        if (share(s) > share(best) || (share(s) >= share(best) && std::abs(s) < std::abs(best))) best = s;
    }
    if (share(best) < kLeast || share(best) < share(0) + kGain) return 0;
    // Another place that is as good would make either a guess.
    for (int s = -kLook; s <= kLook; ++s) {
        const bool peak = share(s) >= share(s - 1) && share(s) >= share(s + 1);
        if (s != best && peak && share(s) > share(best) - kClear) return 0;
    }
    return best;
}

}  // namespace log2v
