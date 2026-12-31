#include "voxel/PlanRim.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>
#include <utility>

namespace log2v {

void hang_rim(const PlanMap& map, const std::vector<std::uint8_t>& spanned, TerrainPlan* plan) {
    constexpr std::array<std::pair<int, int>, 4> kNeighbours{{{0, -1}, {0, 1}, {-1, 0}, {1, 0}}};
    constexpr int kFar = std::numeric_limits<int>::min();
    const int n = plan->w * plan->h;
    const auto u = [](int i) { return static_cast<std::size_t>(i); };
    const auto of_bridge = [&](int i) { return spanned.empty() ? 0 : static_cast<int>(spanned[u(i)]); };
    const auto is_air = [&](int i) { return map.air[u(i)] != 0 || of_bridge(i) == 2; };
    const auto is_ground = [&](int i) {
        const PlanCell& p = plan->cells[u(i)];
        return p.kind != PlanCell::Kind::Void && !is_air(i) && of_bridge(i) == 0 && (p.kind == PlanCell::Kind::Rock ? p.crest : !p.borrowed);
    };
    const auto spread = [&](std::vector<int> queue, const auto& reach) {
        for (std::size_t head = 0; head < queue.size(); ++head) {
            const int x = queue[head] % plan->w, y = queue[head] / plan->w;
            for (const auto& [dx, dy] : kNeighbours) {
                if (plan->inside(x + dx, y + dy) && reach(queue[head], (y + dy) * plan->w + x + dx)) queue.push_back((y + dy) * plan->w + x + dx);
            }
        }
    };

    // The level of the ground nearest to each cell.
    std::vector<int> level(u(n), kFar), from;
    for (int i = 0; i < n; ++i) {
        if (!is_ground(i)) continue;
        level[u(i)] = plan->cells[u(i)].level;
        from.push_back(i);
    }
    spread(from, [&](int i, int k) {
        if (level[u(k)] != kFar) return false;
        level[u(k)] = level[u(i)];
        return true;
    });

    // Rock no higher than that goes on into the open, and so does what lies at its foot.
    const auto comes_down = [&](int i) {
        const PlanCell& p = plan->cells[u(i)];
        if (p.kind == PlanCell::Kind::Void || is_ground(i) || of_bridge(i) != 0 || level[u(i)] == kFar) return false;
        const auto beside = static_cast<float>(level[u(i)]);
        return p.kind == PlanCell::Kind::Rock ? p.terrace <= beside + 0.5f : p.height < beside - 0.5f;
    };
    std::vector<std::uint8_t> open(u(n), 0);
    from.clear();
    for (int i = 0; i < n; ++i) {
        if (!is_air(i)) continue;
        open[u(i)] = 1;
        from.push_back(i);
    }
    spread(from, [&](int, int k) {
        if (open[u(k)] != 0 || !comes_down(k)) return false;
        open[u(k)] = 1;
        return true;
    });

    // The cliff is as wide as it leans; past that there is only air.
    constexpr int kReach = (kRimLean + 7) / 8;
    const auto near_ground = [&](int i) {
        for (int dy = -kReach; dy <= kReach; ++dy) {
            for (int dx = -kReach; dx <= kReach; ++dx) {
                const int x = i % plan->w + dx, y = i / plan->w + dy;
                if (!plan->inside(x, y) || open[u(y * plan->w + x)] != 0 || of_bridge(y * plan->w + x) != 0) continue;
                if (plan->at(x, y).kind == PlanCell::Kind::Void) continue;
                const int far_x = std::max(0, std::abs(dx) - 1) * 8, far_y = std::max(0, std::abs(dy) - 1) * 8;
                if (far_x * far_x + far_y * far_y < kRimLean * kRimLean) return true;
            }
        }
        return false;
    };
    std::vector<std::uint8_t> cliff(u(n), 0);
    for (int i = 0; i < n; ++i) cliff[u(i)] = open[u(i)] != 0 && level[u(i)] != kFar && near_ground(i);
    for (int i = 0; i < n; ++i) {
        // Beside a bridge the model is all there is, but where its banks come down.
        if (open[u(i)] == 0 || (cliff[u(i)] == 0 && of_bridge(i) != 0)) continue;
        PlanCell& p = plan->cells[u(i)];
        const bool painted = p.painted && of_bridge(i) == 0;
        p = PlanCell{};
        if (cliff[u(i)] == 0) continue;
        p.kind = PlanCell::Kind::Rock;
        p.level = -kLandBelow;
        p.height = -static_cast<float>(kLandBelow);
        p.terrace = static_cast<float>(level[u(i)]);
        p.painted = painted;
    }
}

}  // namespace log2v
