#include "voxel/PlanHoles.h"

#include <cmath>
#include <cstdint>

namespace log2v {
namespace {

using Kind = PlanCell::Kind;

// The height of the ground before a hole (`step` 1) or behind it (-1), NaN where nothing
// shows any.
float ground_beyond(const TerrainPlan& plan, const PlanHole& hole, int step) {
    constexpr int kReach = 3;
    const int from = step > 0 ? hole.foot : hole.top;
    for (int k = 1; k <= kReach; ++k) {
        for (int d = 0; d <= hole.x1 - hole.x0; ++d) {
            const int x = (hole.x0 + hole.x1) / 2 + (d % 2 == 0 ? d / 2 : -(d + 1) / 2), y = from + k * step;
            if (plan.inside(x, y) && (plan.at(x, y).kind == Kind::Floor || plan.at(x, y).kind == Kind::Land)) return plan.at(x, y).height;
        }
    }
    return std::nanf("");
}

}  // namespace

void close_holes(const std::vector<PlanHole>& holes, PlanMap* map) {
    using Cell = PlanMap::Cell;
    for (const PlanHole& hole : holes) {
        const auto close = [&](int y, bool top, std::uint8_t mouth) {
            for (int x = hole.x0; x <= hole.x1; ++x) {
                if (!map->inside(x, y)) continue;
                const std::size_t k = map->at(x, y);
                map->cells[k] = top ? Cell::Ground : Cell::Rock;
                map->behind[k] = map->wet[k] = map->over_pool[k] = 0;
                if (!top) map->rim[k] = 0;
                map->mouth[k] = mouth;
            }
        };
        // Over an arch goes what is beside it: its rock, or the top of that.
        const auto is_top = [&](int y) { return map->inside(hole.x0 - 1, y) && map->cells[map->at(hole.x0 - 1, y)] == Cell::Ground; };
        for (int y = hole.top; y <= hole.foot; ++y) {
            close(y, !hole.cave && is_top(y), hole.cave ? static_cast<std::uint8_t>(hole.foot - hole.top + 1) : PlanMap::kArch);
        }
        // So it does over the way on from the mouth of a cave, all of it under the mountain's art.
        const auto goes_on = [&](int y) {
            for (int x = hole.x0; x <= hole.x1; ++x) {
                if (!map->inside(x, y) || map->cells[map->at(x, y)] != Cell::Open || map->behind[map->at(x, y)] == 0) return false;
            }
            return true;
        };
        for (int y = hole.top - 1; hole.cave && goes_on(y); --y) close(y, is_top(y), 0);
    }
}

void vault_holes(std::vector<PlanHole>* holes, TerrainPlan* plan) {
    for (PlanHole& hole : *holes) {
        // The last row of the rock before it may be painted as the ground it stands on.
        const auto closed = [&](int y) {
            int rock = 0;
            for (int x = hole.x0; x <= hole.x1; ++x) rock += plan->inside(x, y) && plan->at(x, y).kind == Kind::Rock;
            return rock * 2 > hole.x1 - hole.x0;
        };
        for (int k = 0; k < 2 && closed(hole.foot + 1); ++k) ++hole.foot;
        const float before = ground_beyond(*plan, hole, 1), beyond = hole.cave ? before : ground_beyond(*plan, hole, -1);
        if (std::isnan(before)) continue;
        const float climb = std::isnan(beyond) ? 0.0f : beyond - before;
        for (int y = hole.top; y <= hole.foot; ++y) {
            const float under = before + climb * (static_cast<float>(hole.foot - y) + 0.5f) / static_cast<float>(hole.foot - hole.top + 1);
            for (int x = hole.x0; x <= hole.x1; ++x) {
                if (!plan->inside(x, y)) continue;
                PlanCell& p = plan->cells[plan->index(x, y)];
                if (p.kind != Kind::Rock && p.kind != Kind::Land) continue;
                if (p.kind == Kind::Land && p.borrowed) {  // the ground over a cave is only as thick as its rock
                    p.kind = Kind::Rock;
                    p.terrace = p.height;
                    p.ramp = false;
                }
                p.vault = true;
                p.under = under;
                p.deck = static_cast<std::int8_t>(std::lround(under));
            }
        }
    }
}

}  // namespace log2v
