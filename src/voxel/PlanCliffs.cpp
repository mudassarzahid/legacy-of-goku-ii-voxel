// TerrainPlan upright cliffs, rock ground voting, unseen tops, and terraces.
#include "voxel/TerrainPlanInternal.h"

#include <future>

namespace log2v::detail {

void PlanDecoder::read_stretch(int first, int step, int cells, const StretchEnd& a, const StretchEnd& b, float firmly) {
    constexpr float kSame = 0.75f;
    const bool a_higher = b.level == kFree || (a.level != kFree && a.level >= b.level);
    const StretchEnd &high = a_higher ? a : b, &low = a_higher ? b : a;
    if (high.level == kFree || (step == 1 && low.level == kFree)) return;
    if (low.level == kFree) {  // from a foot a column goes up; from ground above it whichever way it was solved
        const int edge = a_higher ? first : first + (cells - 1) * step;
        const bool down = a_higher && (airy_[u(edge)] != 0 || rock_[u(edge)] < high.level - 0.1f);
        if (a_higher && !down && rock_[u(edge)] < high.level + 0.1f) return;
        for (int k = 0; k < cells; ++k) {
            const int i = a_higher ? first + k * step : first + (cells - 1 - k) * step;
            if (rises_from(i, high)) continue;
            (down ? upper_ : lower_).say(u(i), high.level, firmly * fading(k, static_cast<float>(unseen_rise_)), high.from);
        }
        return;
    }
    constexpr float kOver = 2.0f, kFirmly = 0.5f;  // tiles
    const float tall = high.level - low.level;
    int across = cells;  // from the higher one to such a top
    for (int k = 0; k < cells && step == 1; ++k) {
        const GroundOfRock::Say& column = upper_.says[u(first + (a_higher ? k : cells - 1 - k))][0];
        if (column.weight >= kFirmly && column.level > high.level + kOver) across = std::min(across, k);
    }
    for (int k = 0; k < cells; ++k) {
        const auto i = u(first + k * step);
        const int from_high = a_higher ? k : cells - 1 - k;
        const auto fades = [&](int far) { return firmly * fading(far, tall); };
        if (rises_from(first + k * step, high)) continue;
        if (tall < kSame) {  // a mesa has the same ground on both sides, and its column says how tall it is
            // One row of rock between a path and trees on the same
            // level is the lip of the path, not a ridge above it.
            const bool lip = step == w_ && cells == 1 && a.from >= 0 && b.from >= 0 &&
                             open(a.from) && in_.wood[u(b.from)] != 0;
            if (lip || std::abs(goes_down_from_[i] - high.level) < kSame) {
                upper_.say(i, high.level, firmly, high.from);
                continue;
            }
            if (step != 1 || !upper_.said(i)) upper_.say(i, high.level + kEndRise, firmly, GroundOfRock::kRidge);
            lower_.say(i, low.level, firmly, low.from);
            continue;
        }
        if (from_high < across) upper_.say(i, high.level, fades(from_high), high.from);
        if (!ends_below(first + k * step, low)) lower_.say(i, low.level, fades(cells - 1 - from_high), low.from);
    }
}

// Rock that rises from the ground beside it does not come down from the same, though its
// column begins on that further north, or its row goes on to lower ground past it.
bool PlanDecoder::rises_from(int i, const StretchEnd& high) const {
    const int foot = foot_beside_[u(i)];
    return foot >= 0 && high.from >= 0 && surface_[u(stands_on_[u(high.from)])] == surface_[u(stands_on_[u(foot)])] && high.level < ground_at(foot) + 1.0f;
}

// How much a cliff so tall says about rock so many cells from its end.
float PlanDecoder::fading(int far, float tall) {
    const float past = std::max(0.0f, static_cast<float>(far) - kLonger * tall - kMore);
    return 1.0f / (1.0f + 0.25f * past * past);
}

// Where rock stands on the ground beside it, whatever its own column says.
void PlanDecoder::find_feet_beside() {
    constexpr float kFoot = 1.5f;
    foot_beside_.assign(u(n_), -1);
    // A strip between two grounds is the side of the higher one.
    for (const Strip& s : strips_) {
        const float up = ground_at(s.east) - ground_at(s.west);
        for (int x = s.from; x <= s.to && std::abs(up) >= kWall; ++x) foot_beside_[u(id(x, s.y))] = up > 0.0f ? s.west : s.east;
    }
    // So is a wall beside his floor that a blast enters along many rows, whatever lies past it,
    // and one that no map shows the foot of.
    constexpr int kLong = 16;  // rows
    for (const int dx : {-1, 1}) {
        const std::vector<std::uint8_t> entered = find_sides(dx, kLong, true, [&](int k) { return rock(k + dx) && blast(k + dx); });
        const std::vector<std::uint8_t> bare = find_sides(dx, kMinFaceRows, true, [&](int k) { return rock(k + dx) || (k >= w_ && rock(k - w_)); });
        for (const SideWall& s : side_walls_) {
            for (int k = 1; k <= s.deep && s.dx == dx; ++k) {
                const auto i = u(s.floor + k * dx);
                const bool rises = entered[u(s.floor)] != 0 || (bare[u(s.floor)] != 0 && runs_[u(run_of_[i])].below == End::None);
                if (foot_beside_[i] >= 0 || !rises) continue;
                foot_beside_[i] = s.floor;
                lower_.say(i, ground_at(s.floor), kFoot, s.floor);
            }
        }
    }
}

// What every column says, and every row between two grounds: a cliff seen from its side.
void PlanDecoder::read_grounds() {
    constexpr float kAside = 0.5f, kBeside = 0.6f, kPinned = 100.0f;
    upper_ = lower_ = GroundOfRock(u(n_));
    find_feet_beside();
    const auto each_row = [&](bool joined, auto fn) {  // fn(its first cell, its cells, what lies at either end)
        const auto end = [&](int cell, std::size_t side) {
            const int beyond = beside(cell, side);
            if (beyond < 0 || stands_on_[u(beyond)] < 0 || (joined && (sheer_[u(cell)] & bit(side)) != 0)) return StretchEnd{};
            return StretchEnd{ground_at(beyond), beyond};
        };
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                if (!rock(id(x, y))) continue;
                const int from = x;
                while (x + 1 < w_ && rock(id(x + 1, y))) ++x;
                fn(id(from, y), x - from + 1, end(id(from, y), 2), end(id(x, y), 3));
            }
        }
    };
    // A column with one field at both its ends is no ridge on that where its row goes down
    // from it: it runs along a wall he sees from the side.
    goes_down_from_.assign(u(n_), kFree);
    each_row(false, [&](int first, int cells, const StretchEnd& west, const StretchEnd& east) {
        if (west.level == kFree || east.level == kFree || std::abs(west.level - east.level) < kWall) return;
        for (int k = 0; k < cells; ++k) goes_down_from_[u(first + k)] = std::max(west.level, east.level);
    });
    for (const Run& r : runs_) {
        const int top = id(r.x, r.top), bottom = id(r.x, r.bottom);
        StretchEnd above, below;
        if (r.above == End::Floor || r.above == End::Land) above = {ground_at(top - w_), top - w_};
        else if (r.above == End::Behind) above = {top_level(r), outcrop_ground_[u(run_of_[u(top)])]};
        if (r.below == End::Floor || r.below == End::Land) below = {ground_at(bottom + w_), bottom + w_};
        else if (pin_[u(bottom)] != kFree) below = {pin_[u(bottom)], pool_[u(bottom)] >= 0 ? GroundOfRock::kPool - pool_[u(bottom)] : GroundOfRock::kUnseen};
        read_stretch(top, w_, r.rows(), above, below, 1.0f);
        if (r.above != End::None) continue;
        for (int i = top; i <= bottom; i += w_) upper_.say(u(i), rock_[u(top)], 1.0f, GroundOfRock::kCutOff);
    }
    each_row(true, [&](int first, int cells, const StretchEnd& west, const StretchEnd& east) { read_stretch(first, 1, cells, west, east, kAside); });
    for (const SideWall& s : side_walls_) {
        for (int k = 1; k <= s.deep; ++k) upper_.say(u(s.floor + k * s.dx), s.level, kBeside, s.from);
    }
    for (int i = 0; i < n_; ++i) {
        if (!crest_[u(i)]) continue;
        upper_.says[u(i)] = {};
        upper_.say(u(i), rock_[u(i)], kPinned, outcrop_ground_[u(run_of_[u(i)])]);
    }
    const std::vector<float> most = most_over_grounds();
    auto below = std::async(std::launch::async, [this] { settle_grounds(&lower_, std::vector<float>(u(n_), std::numeric_limits<float>::max())); });
    settle_grounds(&upper_, most);
    below.get();
}

// The picture shows ground behind a cliff right down to its brink: none of its rock stands
// higher than that, whatever goes on beside it.
std::vector<float> PlanDecoder::most_over_grounds() const {
    std::vector<float> most(u(n_), std::numeric_limits<float>::max());
    for (const Run& r : runs_) {
        const int top = id(r.x, r.top), bottom = id(r.x, r.bottom);
        const bool ground = r.above == End::Floor || r.above == End::Land, foot = r.below == End::Floor || r.below == End::Land;
        if (!ground && r.above != End::Behind) continue;
        const float level = ground ? ground_at(top - w_) : top_level(r);
        const float tall = level - (foot ? ground_at(bottom + w_) : pin_[u(bottom)] != kFree ? pin_[u(bottom)] : rock_[u(bottom)]);
        if (tall < 0.75f) continue;
        for (int k = 0; k < r.rows() && static_cast<float>(k) <= 1.5f * tall + 3.0f; ++k) {
            if (!ground || !rises_from(top + k * w_, {level, top - w_})) most[u(top + k * w_)] = level;
        }
    }
    return most;
}

// Each cell takes the ground nearest to it through the rock, and then hears those beside it
// as well as what is said there: the one with the most to say for it is its own.
void PlanDecoder::settle_grounds(GroundOfRock* of, const std::vector<float>& most) const {
    constexpr int kRounds = 24;
    constexpr float kSays = 0.2f, kFainter = 0.9f;
    std::vector<GroundOfRock::Says> heard(u(n_));
    std::vector<int> queue;
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || of->says[u(i)][0].firmest < kSays) continue;
        of->far[u(i)] = 0;
        heard[u(i)][0] = of->says[u(i)][0];
        heard[u(i)][0].weight = 1.0f;
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        around(queue[head], [&](int k) {
            if (!rock(k) || of->far[u(k)] >= 0) return;
            of->far[u(k)] = of->far[u(queue[head])] + 1;
            heard[u(k)][0] = heard[u(queue[head])][0];
            heard[u(k)][0].firmest *= kFainter;
            queue.push_back(k);
        });
    }
    std::vector<std::uint8_t> settled(u(n_), 0);
    const auto listen = [&](int i) {
        if (settled[u(i)]) return;
        GroundOfRock::Says all = of->says[u(i)];
        around(i, [&](int k) {
            if (!rock(k)) return;
            for (GroundOfRock::Say s : heard[u(k)]) {
                s.firmest *= kFainter;
                s.heard = true;
                if (s.weight > 0.0f) GroundOfRock::add(&all, s);
            }
        });
        float sum = 0.0f;
        for (const GroundOfRock::Say& s : all) sum += s.weight;
        for (GroundOfRock::Say& s : all) s.weight /= sum;
        const GroundOfRock::Say was = heard[u(i)][0];
        heard[u(i)] = all;
        settled[u(i)] = 1;
        if (std::abs(was.weight - all[0].weight) < 0.005f && was.from == all[0].from) return;
        around(i, [&](int k) { settled[u(k)] = 0; });
    };
    for (int round = 0; round < kRounds; ++round) {
        if (round % 2 == 0) std::for_each(queue.begin(), queue.end(), listen);
        else std::for_each(queue.rbegin(), queue.rend(), listen);
    }
    for (const int i : queue) {
        of->level[u(i)] = std::min(most[u(i)], heard[u(i)][0].level);
        of->from[u(i)] = heard[u(i)][0].from;
    }
}

// The slope says which way rock goes. The cliff between its two grounds stands upright,
// and where it stops him: at its foot if he walks there or it stands in water, at its
// brink if he only walks above. The other rows the picture draws it over go to the ground
// on its far side; where he walks on both, they are a brow of rock between the wall and
// the brink. A ledge he looks up at from the floor before it counts as walked on: he sees
// the wall behind it from there. A mountainside longer than the front of any one cliff goes
// up evenly.
void PlanDecoder::stand_cliffs() {
    terrace_ = rock_;
    brow_.assign(u(n_), 0);
    lender_.assign(u(n_), -1);
    read_grounds();
    find_long_runs();
    const std::vector<std::uint8_t> to_edge = find_unseen_tops();
    const std::vector<std::uint8_t> walked = near_open_ground(), seen = find_ledges_above();
    const std::vector<float> room = room_in_rock(), least = over_mouths();
    const std::vector<std::uint8_t> slope = find_mountainsides(walked, seen);
    struct Cliff {
        int cells = 0, walked_above = 0, walked_below = 0;
    };
    std::map<std::pair<int, int>, Cliff> cliffs;  // by the surfaces above and below
    std::set<std::pair<int, int>> tall_faces;
    const auto surface_at = [&](int cell) { return cell >= 0 ? surface_[u(stands_on_[u(cell)])] : -1; };
    const auto parted = [&](int i) { return std::pair{surface_at(upper_.from[u(i)]), surface_at(lower_.from[u(i)])}; };
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || !upper_.near(u(i)) || to_edge[u(i)] != 0 || !lower_.shown(u(i))) continue;
        Cliff& c = cliffs[parted(i)];
        ++c.cells;
        if (runs_[u(run_of_[u(i)])].straight && upper_.level[u(i)] - lower_.level[u(i)] > static_cast<float>(kMaxUnseenRise)) {
            tall_faces.emplace(surface_at(lower_.from[u(i)]), static_cast<int>(std::round(upper_.level[u(i)])));
        }
        c.walked_above += upper_.from[u(i)] >= 0 && walked[u(upper_.from[u(i)])];
        c.walked_below += walked[u(lower_.from[u(i)])] || seen[u(surface_at(lower_.from[u(i)]))];
    }
    constexpr float kShare = 0.15f;  // of a cliff he walks along, for that to count
    std::vector<int> settled;
    std::vector<std::uint8_t> known(u(n_), 0);
    unseen_.assign(u(n_), kFree);
    std::vector<int> level_rock, footless, falls, wooded;
    for (int i = 0; i < n_; ++i) {
        if (!rock(i)) continue;
        const bool above = upper_.near(u(i)) && to_edge[u(i)] == 0, below = lower_.shown(u(i));
        const int foot = lower_.from[u(i)];
        // Where the map shows no ground, it is laid at a whole level.
        const float high = whole(upper_.level[u(i)]), down = lower_.far[u(i)] >= 0 ? lower_.level[u(i)] : rock_[u(i)];
        const float low = std::min(below ? whole(down) : std::floor(down + 0.5f), above ? high : 1e6f);
        const float t = std::clamp((rock_[u(i)] - low) / std::max(high - low, 0.1f), 0.0f, 1.0f);
        if (crest_[u(i)]) {
            terrace_[u(i)] = rock_[u(i)];
        } else if (!above && !below) {
            if (lower_.far[u(i)] >= 0 || upper_.far[u(i)] >= 0) continue;  // runs off the map both ways
            level_rock.push_back(i);
            terrace_[u(i)] = low;
        } else if (above && !below && airy_[u(i)] != 0) {
            // Nothing lies below: a crag that goes down a little before it breaks off.
            terrace_[u(i)] = high - kShoulder * (high - low) * (1.0f - t);
            brow_[u(i)] = 1;
        } else if (above && below && slope[u(i)] != 0) {
            brow_[u(i)] = 1;
            lender_[u(i)] = std::max(upper_.from[u(i)], -1);
        } else if (above && below) {
            const Cliff& c = cliffs[parted(i)];
            const float share = kShare * static_cast<float>(c.cells);
            const bool from_above = static_cast<float>(c.walked_above) > share, from_below = static_cast<float>(c.walked_below) > share;
            const bool in_water = surface_kind(stands_on_[u(foot)]) == Cell::Water;
            if (from_above && !from_below && !in_water) {
                terrace_[u(i)] = low;
                lender_[u(i)] = foot;
            } else {
                lender_[u(i)] = std::max(upper_.from[u(i)], -1);
                // A tall unbroken face between two paths can spend half its
                // rise on the brow. Keep the same grade across the face,
                // including columns interrupted by a rail on the brink.
                const bool tall = from_below && high - low > static_cast<float>(kMaxUnseenRise) &&
                                  tall_faces.contains({surface_at(foot), static_cast<int>(std::round(high))});
                const float tilt = tall ? 0.5f : kBrow;
                terrace_[u(i)] = from_above ? high - tilt * (high - low) * (1.0f - t) : high;
                brow_[u(i)] = from_above;
            }
        } else if (above) {
            terrace_[u(i)] = low;  // the picture shows nothing of the ground down there
            lender_[u(i)] = foot <= GroundOfRock::kPool ? GroundOfRock::kPool - foot : -1;
            const Run& r = runs_[u(run_of_[u(i)])];
            if (r.below == End::Wood && foot == GroundOfRock::kUnseen) wooded.push_back(i);
            if (r.below == End::Rim && airy_[u(i)] == 0) (in_.fall[u(i)] != 0 ? falls : footless).push_back(i);
        } else if (to_edge[u(i)] == 0) {
            level_rock.push_back(i);
            terrace_[u(i)] = low;
        } else {
            unseen_[u(i)] = low;
            terrace_[u(i)] = low + (walked[u(foot)] != 0 ? 0.0f : kBlocked);
        }
        terrace_[u(i)] = std::max(terrace_[u(i)], least[u(i)]);
        known[u(i)] = 1;
        settled.push_back(i);
    }
    stand_beside(footless);
    carry_brows(wooded);
    join_falls(falls);
    stand_level_rock(level_rock, room);
    raise_unseen_tops(room);
    // Rock that runs off the map at both ends goes on as what is nearest to it.
    for (std::size_t head = 0; head < settled.size(); ++head) {
        around(settled[head], [&](int k) {
            if (!rock(k) || known[u(k)]) return;
            known[u(k)] = 1;
            terrace_[u(k)] = terrace_[u(settled[head])];
            lender_[u(k)] = lender_[u(settled[head])];
            settled.push_back(k);
        });
    }
    fill_notches();
    fill_slots();
    lower_slivers(least);
    lean_walls();
}

// A few cells of rock with nothing but higher ground round them: the game draws no such hole.
void PlanDecoder::fill_notches() {
    constexpr std::size_t kFew = 6;  // cells
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto level = [&](int i) { return rock(i) ? terrace_[u(i)] : stands_on_[u(i)] >= 0 ? ground_at(i) : kFree; };
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || seen[u(i)] != 0) continue;
        int edge = -1;
        const std::vector<int> notch = flood(i, &seen, [&](int k) { return rock(k) && std::abs(terrace_[u(k)] - terrace_[u(i)]) < 0.5f; }, [&](int k) {
            if (edge < 0 || level(k) < level(edge)) edge = k;
        });
        if (edge < 0 || notch.size() > kFew || level(edge) < terrace_[u(i)] + 1.0f) continue;
        for (const int k : notch) {
            terrace_[u(k)] = level(edge);
            lender_[u(k)] = rock(edge) ? lender_[u(edge)] : edge;
        }
    }
}

// Nor a slot one cell wide that runs down between two sides as high as each other: its column
// began on the shore or the ledge at its end, not on the ground beside it. A step in the
// brink is shorter, and a deeper one is a gorge. Water has a bed to run in.
void PlanDecoder::fill_slots() {
    constexpr int kLong = 4;                                      // rows
    constexpr float kEven = 1.0f, kShallow = 1.25f, kDeep = 4.0f;  // tiles
    std::vector<float> sides(u(n_), kFree);  // per cell of a slot: how high the lower of its sides is
    const auto level = [&](int i) { return rock(i) ? terrace_[u(i)] : stands_on_[u(i)] >= 0 && cell(i) != Cell::Water ? ground_at(i) : kFree; };
    for (int i = 0; i < n_; ++i) {
        const int x = i % w_;
        if (x == 0 || x + 1 == w_ || !rock(i) || crest_[u(i)] || in_.fall[u(i)] != 0) continue;
        const float west = level(i - 1), east = level(i + 1), side = std::min(west, east);
        if (side == kFree || std::abs(west - east) > kEven) continue;
        const float depth = side - terrace_[u(i)];
        if (depth >= kShallow && depth <= kDeep) sides[u(i)] = side;
    }
    for (int first = 0; first < n_; ++first) {
        if (sides[u(first)] == kFree || (first >= w_ && sides[u(first - w_)] != kFree)) continue;
        int end = first;
        while (end < n_ && sides[u(end)] != kFree) end += w_;
        if ((end - first) / w_ < kLong) continue;
        for (int i = first; i < end; i += w_) {
            const int side = level(i - 1) <= level(i + 1) ? i - 1 : i + 1;
            terrace_[u(i)] = sides[u(i)];
            lender_[u(i)] = rock(side) ? lender_[u(side)] : side;
        }
    }
}

// Water comes down in one sheet, whatever a nearer edge hides of the rock behind it: that has
// the foot most of its columns have.
void PlanDecoder::join_falls(const std::vector<int>& cells) {
    std::vector<std::uint8_t> falls(u(n_), 0), seen(u(n_), 0);
    for (const int i : cells) falls[u(i)] = 1;
    for (const int start : cells) {
        if (seen[u(start)]) continue;
        const std::vector<int> fall = flood(start, &seen, [&](int k) { return falls[u(k)] != 0; }, [](int) {});
        std::vector<float> feet;
        for (const int i : fall) feet.push_back(terrace_[u(i)]);
        const float foot = median(std::move(feet));
        for (const int i : fall) terrace_[u(i)] = foot;
    }
}

// Where trees hide the foot, the inferred drop can change even
// though the brink continues in the same row. Follow the visible brow
// no farther into the wood than the height of the painted face.
void PlanDecoder::carry_brows(const std::vector<int>& wooded) {
    for (const int i : wooded) {
        const Run& run = runs_[u(run_of_[u(i)])];
        const int above = upper_.from[u(i)];
        if (above < 0) continue;
        const float high = whole(upper_.level[u(i)]);
        for (const int dx : {-1, 1}) {
            int k = i;
            for (int step = 1; step <= run.rows(); ++step) {
                if (!inside(run.x + step * dx, run.top)) break;
                k += dx;
                if (!rock(k) || !upper_.near(u(k)) || whole(upper_.level[u(k)]) != high) break;
                if (!lower_.shown(u(k))) continue;
                if (brow_[u(k)] && std::abs(runs_[u(run_of_[u(k)])].top - run.top) <= 1) {
                    const float brow = high - kBrow * std::max(0.0f, high - rock_[u(i)]);
                    const float into = static_cast<float>(step - 1) / static_cast<float>(run.rows());
                    terrace_[u(i)] = std::lerp(brow, terrace_[u(i)], into * into);
                    brow_[u(i)] = 1;
                    lender_[u(i)] = above;
                }
                break;
            }
        }
    }
}

// A long part of a cliff whose foot a nearer plateau hides stands as the parts beside it do
// that show theirs: at its foot, where those stand there.
void PlanDecoder::stand_beside(const std::vector<int>& cells) {
    constexpr float kGuess = 1.25f;  // tiles a foot not shown may be off
    const auto is_tall = [&](int i) { return static_cast<float>(runs_[u(run_of_[u(i)])].rows()) > kFront; };
    std::vector<std::uint8_t> hidden(u(n_), 0), seen(u(n_), 0);
    for (const int i : cells) hidden[u(i)] = 1;
    const auto top = [&](int i) { return upper_.from[u(i)] >= 0 ? surface_[u(stands_on_[u(upper_.from[u(i)])])] : -1; };
    for (const int start : cells) {
        if (seen[u(start)] || top(start) < 0) continue;
        int at_foot = 0, at_brink = 0;
        const std::vector<int> part = flood(start, &seen, [&](int k) { return hidden[u(k)] != 0 && top(k) == top(start); }, [&](int k) {
            if (!rock(k) || hidden[u(k)] != 0 || crest_[u(k)] != 0 || brow_[u(k)] != 0 || !lower_.shown(u(k)) || top(k) != top(start)) return;
            if (std::abs(lower_.level[u(k)] - lower_.level[u(start)]) > kGuess && !is_tall(start)) return;
            ++(std::abs(terrace_[u(k)] - upper_.level[u(k)]) < std::abs(terrace_[u(k)] - lower_.level[u(k)]) ? at_foot : at_brink);
        });
        if (at_foot <= at_brink) continue;
        for (const int k : part) {
            terrace_[u(k)] = whole(upper_.level[u(k)]);
            lender_[u(k)] = upper_.from[u(k)];
        }
    }
}

// Rock on the long columns of a mountainside, and on the shorter ones that go down beside
// those from the same ground to the same: it is one slope to its end. Where he walks at the
// foot, or sees it from there, those are a wall that stops him.
std::vector<std::uint8_t> PlanDecoder::find_mountainsides(const std::vector<std::uint8_t>& walked, const std::vector<std::uint8_t>& seen) const {
    std::vector<std::uint8_t> found(u(n_), 0);
    const auto falls = [&](int i) {
        return rock(i) && upper_.near(u(i)) && lower_.shown(u(i)) && upper_.level[u(i)] - lower_.level[u(i)] > static_cast<float>(kMaxUnseenRise);
    };
    const auto surface_at = [&](int k) { return k >= 0 ? surface_[u(stands_on_[u(k)])] : -1; };
    std::vector<int> queue;
    for (int i = 0; i < n_; ++i) {
        if (!falls(i) || long_[u(run_of_[u(i)])] == 0) continue;
        found[u(i)] = 1;
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const int i = queue[head];
        around(i, [&](int k) {
            if (found[u(k)] != 0 || !falls(k)) return;
            const int foot = lower_.from[u(k)];
            if (walked[u(foot)] != 0 || seen[u(surface_at(foot))] != 0) return;
            if (surface_at(upper_.from[u(k)]) != surface_at(upper_.from[u(i)]) || surface_at(foot) != surface_at(lower_.from[u(i)])) return;
            found[u(k)] = 1;
            queue.push_back(k);
        });
    }
    return found;
}

// Columns of rock longer than any cliff is painted, most of those near them being so too.
void PlanDecoder::find_long_runs() {
    constexpr int kNear = 6;  // columns on either side
    const auto is_long = [&](int run) { return static_cast<float>(runs_[u(run)].rows()) > 2.0f * kFront; };
    const auto next = [&](int run, int dx) {
        const Run& r = runs_[u(run)];
        const int y = r.top + r.rows() / 2;
        return inside(r.x + dx, y) ? run_of_[u(id(r.x + dx, y))] : -1;
    };
    long_.assign(runs_.size(), 0);
    for (int run = 0; run < static_cast<int>(runs_.size()); ++run) {
        if (!is_long(run)) continue;
        int near = 1, lengthy = 1;
        for (const int dx : {-1, 1}) {
            for (int k = next(run, dx), far = 0; k >= 0 && far < kNear; k = next(k, dx), ++far) {
                ++near;
                lengthy += is_long(k);
            }
        }
        long_[u(run)] = 2 * lengthy >= near;
    }
}

// Rock narrower than three cells is no cliff, whatever its columns say: that stands over
// what lies round it no higher than a boulder does.
void PlanDecoder::lower_slivers(const std::vector<float>& least) {
    const auto known = [&](int i) { return rock(i) || stands_on_[u(i)] >= 0; };
    const auto level = [&](int i) { return rock(i) ? terrace_[u(i)] : ground_at(i); };
    const auto over_nine = [&](const auto& value, float start, auto pick) {
        std::vector<float> found(u(n_), start);
        for (int i = 0; i < n_; ++i) {
            if (!known(i)) continue;
            for (int d = 0; d < 9; ++d) {
                const int x = i % w_ + d % 3 - 1, y = i / w_ + d / 3 - 1;
                if (inside(x, y) && known(id(x, y))) found[u(i)] = pick(found[u(i)], value(id(x, y)));
            }
        }
        return found;
    };
    const std::vector<float> lowest = over_nine(level, 1e6f, [](float a, float b) { return std::min(a, b); });
    const std::vector<float> wide = over_nine([&](int i) { return lowest[u(i)]; }, -1e6f, [](float a, float b) { return std::max(a, b); });
    for (int i = 0; i < n_; ++i) {
        if (rock(i) && !crest_[u(i)] && least[u(i)] == kFree) terrace_[u(i)] = std::min(terrace_[u(i)], wide[u(i)] + static_cast<float>(kLoneRise));
    }
}

// Rock no ground shows the top of, that goes on to where the map ends. Beside open air it
// may also hang from his field, but not where that is its foot.
std::vector<std::uint8_t> PlanDecoder::find_unseen_tops() const {
    std::vector<std::uint8_t> found(u(n_), 0);
    const auto topless = [&](int i) {
        return rock(i) && (airy_[u(i)] == 0 || (lower_.near(u(i)) && lower_.shown(u(i)))) && (!upper_.near(u(i)) || upper_.from[u(i)] == GroundOfRock::kSide || upper_.from[u(i)] == GroundOfRock::kCutOff);
    };
    for (int i = 0; i < n_; ++i) {
        if (found[u(i)] == 0 && topless(i) && out_of_sight(i)) flood(i, &found, topless, [](int) {});
    }
    return found;
}

// Ground lies at whole levels where nothing makes it lean.
float PlanDecoder::whole(float level) {
    constexpr float kNear = 0.15f;
    const float near = std::round(level);
    return std::abs(level - near) < kNear ? near : level;
}

// Rock level with the ground all round is a boulder or a ridge, and stands out of it; less
// where a cliff runs out in one. A few cells of it beside a cliff's own, that lie as high,
// are its brink. What only the layers under a crown show, the game never does.
void PlanDecoder::stand_level_rock(const std::vector<int>& cells, const std::vector<float>& room) {
    const std::vector<float> least = over_mouths();
    std::vector<std::uint8_t> level(u(n_), 0), seen(u(n_), 0), brink(u(n_), 0);
    for (const int i : cells) level[u(i)] = 1;
    for (const int i : cells) {
        if (seen[u(i)]) continue;
        int beside = 0;
        bool even = true;
        const std::vector<int> part = flood(i, &seen, [&](int k) { return level[u(k)] != 0; }, [&](int k) {
            if (!rock(k)) return;
            ++beside;
            even = even && std::abs(terrace_[u(k)] - terrace_[u(i)]) < 0.5f;
        });
        if (beside == 0 || !even || static_cast<int>(part.size()) > kStone) continue;
        for (const int k : part) brink[u(k)] = 1;
    }
    std::vector<std::uint8_t> of_cliff(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (rock(i) && of_cliff[u(i)] == 0 && upper_.near(u(i))) flood(i, &of_cliff, [&](int k) { return rock(k); }, [](int) {});
    }
    for (const int i : cells) {
        const float rise = of_cliff[u(i)] != 0 ? kEndRise : static_cast<float>(kLoneRise);
        if (in_.hidden[u(i)] == 0 && brink[u(i)] == 0) terrace_[u(i)] = std::max(terrace_[u(i)] + std::min(rise, room[u(i)]), least[u(i)]);
    }
}

// Rock with a cave in it is taller than the cave, and does not end right beside it, though
// it goes down further there: the level it reaches at the least, kFree away from any.
std::vector<float> PlanDecoder::over_mouths() const {
    constexpr float kTaper = 0.35f;  // tiles a cell
    constexpr float kOver = 2.0f;    // tiles of rock over the mouth
    std::vector<float> least(u(n_), kFree), rise(u(n_), 0.0f);
    std::vector<int> queue;
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || in_.mouth[u(i)] == 0 || in_.mouth[u(i)] == PlanMap::kArch) continue;
        rise[u(i)] = static_cast<float>(in_.mouth[u(i)]) + kOver;
        least[u(i)] = whole(lower_.level[u(i)]) + rise[u(i)];
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        around(queue[head], [&](int k) {
            if (!rock(k) || rise[u(k)] >= rise[u(queue[head])] - kTaper) return;
            rise[u(k)] = rise[u(queue[head])] - kTaper;
            least[u(k)] = least[u(queue[head])] - kTaper;
            queue.push_back(k);
        });
    }
    return least;
}

// Rock beside open air: the edge of a field over a valley far below.
std::vector<std::uint8_t> PlanDecoder::find_airy_rock() const {
    constexpr int kShare = 5;  // of its border, one part in so many at the least
    std::vector<std::uint8_t> airy(u(n_), 0), seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || seen[u(i)]) continue;
        int open_air = 0, border = 0;
        const std::vector<int> mass = flood(i, &seen, [&](int k) { return rock(k); }, [&](int k) {
            open_air += in_.air[u(k)] != 0;
            ++border;
        });
        if (open_air * kShare < border) continue;
        for (const int k : mass) airy[u(k)] = 1;
    }
    return airy;
}

// The top of a mountain no map shows is level, as high over the highest ground he walks on
// below it as walls out of sight are taken to be, and goes on so over lower ground as long
// as that is no taller a wall than those are at the most. Beyond, it steps down: as high
// over the highest of the rest. Over a ledge he does not reach it goes on as it is beside
// that, and a little over it at the least: how high one lies says nothing about the rest of
// the mountain. A boulder is no higher than it is wide.
void PlanDecoder::raise_unseen_tops(const std::vector<float>& room) {
    constexpr float kOverLedge = 3.0f, kSlack = 2.0f;  // tiles; a wall may be so much taller further on
    const auto tallest = static_cast<float>(kMaxUnseenRise);
    const float rise = std::min(static_cast<float>(unseen_rise_), tallest - kSlack);
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto unseen = [&](int i) { return unseen_[u(i)] != kFree; };
    for (int start = 0; start < n_; ++start) {
        if (!unseen(start) || seen[u(start)]) continue;
        const std::vector<int> mountain = flood(start, &seen, unseen, [](int) {});
        float ledges = kFree;
        std::vector<int> settled;
        std::map<float, float, std::greater<>> steps;  // by the ground he walks on, from the highest down: the top there
        for (const int i : mountain) {
            if (terrace_[u(i)] - unseen_[u(i)] < 0.5f * kBlocked) {
                settled.push_back(i);
                steps[unseen_[u(i)]] = 0.0f;
            } else {
                ledges = std::max(ledges, unseen_[u(i)]);
            }
        }
        float top = kFree;
        for (auto& [ground, step] : steps) {
            if (top == kFree || top > ground + tallest) top = std::round(ground + rise);
            step = top;
        }
        const auto stand = [&](int i, float level) { terrace_[u(i)] = std::min(level, unseen_[u(i)] + std::min(tallest, room[u(i)])); };
        const auto lay_over_ledge = [&](int i, float level) { stand(i, std::max(level, std::ceil(unseen_[u(i)] + kOverLedge))); };
        std::vector<float> beside;
        for (const int i : settled) {
            beside.push_back(steps[unseen_[u(i)]]);
            stand(i, beside.back());
        }
        if (settled.empty()) {
            for (const int i : mountain) lay_over_ledge(i, std::round(ledges + rise));
        }
        for (std::size_t head = 0; head < settled.size(); ++head) {
            around(settled[head], [&](int k) {
                if (!unseen(k) || terrace_[u(k)] - unseen_[u(k)] < 0.5f * kBlocked) return;
                lay_over_ledge(k, beside[head]);
                settled.push_back(k);
                beside.push_back(beside[head]);
            });
        }
    }
    // What one step goes up to may be what another beside it goes on to.
    constexpr int kRounds = 4;
    for (int round = 0; round < kRounds; ++round) {
        if (!go_on_from_shown_tops()) return;
    }
}

// Where the rock of such a mountain meets a top the map does show, that is its own: each
// of its steps is as high as the one it goes on to, or else as its next higher step over a
// ledge, as far as a wall out of sight may be so tall, or a little more rather than end in a
// step across its top. A ledge that more of the mountain stands on is no top of it.
bool PlanDecoder::go_on_from_shown_tops() {
    constexpr float kLeast = 3.0f, kNext = 4.0f;  // tiles over its foot; to its next step
    constexpr float kMost = static_cast<float>(kMaxUnseenRise), kSeam = 1.5f;
    constexpr std::size_t kFewest = 3;            // cells it meets one over
    bool changed = false;
    const auto unseen = [&](int i) { return unseen_[u(i)] != kFree; };
    std::vector<std::uint8_t> seen(u(n_), 0);
    std::vector<int> mountain(u(n_), -1);
    std::set<std::pair<int, int>> feet;  // a mountain, a surface it stands on
    int mountains = 0;
    for (int i = 0; i < n_; ++i) {
        if (!unseen(i) || seen[u(i)]) continue;
        for (const int k : flood(i, &seen, unseen, [](int) {})) {
            mountain[u(k)] = mountains;
            if (lower_.shown(u(k))) feet.emplace(mountains, surface_[u(stands_on_[u(lower_.from[u(k)])])]);
        }
        ++mountains;
    }
    std::fill(seen.begin(), seen.end(), std::uint8_t{0});
    std::vector<std::vector<int>> steps;
    for (int i = 0; i < n_; ++i) {
        if (!unseen(i) || seen[u(i)]) continue;
        const float level = terrace_[u(i)];
        steps.push_back(flood(i, &seen, [&](int k) { return unseen(k) && std::abs(terrace_[u(k)] - level) < 0.1f; }, [](int) {}));
    }
    std::stable_sort(steps.begin(), steps.end(), [&](const auto& p, const auto& q) { return terrace_[u(p[0])] > terrace_[u(q[0])]; });
    for (const std::vector<int>& step : steps) {
        const float level = terrace_[u(step[0])];
        std::vector<float> tops, next, lowest;
        for (const int i : step) {
            lowest.push_back(unseen_[u(i)]);
            around(i, [&](int k) {
                if (unseen(k)) {
                    const float up = terrace_[u(k)] - level;
                    if (up >= 0.1f && up <= kNext) next.push_back(terrace_[u(k)]);
                    return;
                }
                const bool rises = rock(k) && upper_.near(u(k)) && upper_.shown(u(k));
                if (!rises && cell(k) != Cell::Ground) return;
                if (feet.contains({mountain[u(i)], surface_[u(stands_on_[u(rises ? upper_.from[u(k)] : k)])]})) return;
                tops.push_back(whole(rises ? upper_.level[u(k)] : ground_at(k)));
            });
        }
        const float most = share_of(lowest, 0.02f) + kMost;
        const auto fits = [&](float top) { return top >= share_of(lowest, 0.98f) + kLeast && top <= most + kNext; };
        std::erase_if(tops, [&](float top) { return !fits(top); });
        if (tops.size() < kFewest && next.size() < kFewest) continue;
        const float shown = median(tops.size() < kFewest ? std::move(next) : std::move(tops));
        const float top = shown <= most + kSeam ? shown : std::min(shown, std::max(level, most));
        for (const int i : step) {
            if (terrace_[u(i)] < level - 0.1f || top < unseen_[u(i)] + kLeast) continue;
            const float was = std::exchange(terrace_[u(i)], top <= unseen_[u(i)] + kMost + kSeam ? top : unseen_[u(i)] + kMost);
            changed = changed || std::abs(terrace_[u(i)] - was) > 0.1f;
        }
    }
    return changed;
}

// Whether the map ends beside a cell.
bool PlanDecoder::out_of_sight(int i) const {
    const int x = i % w_, y = i / w_;
    if (x == 0 || y == 0 || x + 1 == w_ || y + 1 == h_) return true;
    bool blank = false;
    around(i, [&](int k) { blank = blank || cell(k) == Cell::Blank; });
    return blank;
}

// How tall rock can be for its width: up to three tiles where it is a boulder or a
// ridge of a few cells, anything where it is wide.
std::vector<float> PlanDecoder::room_in_rock() const {
    std::vector<int> far(u(n_), 0), queue;
    for (int i = 0; i < n_; ++i) {
        if (!rock(i)) continue;
        bool edge = false;
        around(i, [&](int k) { edge = edge || (!rock(k) && cell(k) != Cell::Blank); });
        if (!edge) continue;
        far[u(i)] = 1;
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        around(queue[head], [&](int k) {
            if (!rock(k) || far[u(k)] > 0) return;
            far[u(k)] = far[u(queue[head])] + 1;
            queue.push_back(k);
        });
    }
    // Each cell counts as wide as the widest place its way inward leads to.
    std::vector<float> room(u(n_), 0.0f);
    for (auto it = queue.rbegin(); it != queue.rend(); ++it) {
        int widest = far[u(*it)];
        room[u(*it)] = std::max(room[u(*it)], static_cast<float>(widest));
        around(*it, [&](int k) {
            if (rock(k) && far[u(k)] < widest) room[u(k)] = std::max(room[u(k)], room[u(*it)]);
        });
    }
    for (int i = 0; i < n_; ++i) {
        if (!rock(i)) continue;
        const float width = room[u(i)] > 0.0f ? room[u(i)] : 1e3f;  // no edge at all: it fills the map
        room[u(i)] = 0.4f + 0.95f * width + 2.0f * std::max(0.0f, width - 2.0f);
    }
    return room;
}

// Per surface he cannot enter: whether its own cliff stands on his floor.
std::vector<std::uint8_t> PlanDecoder::find_ledges_above() const {
    constexpr int kFew = 3, kShare = 25;  // columns; cells to each of them
    std::vector<int> size(u(surfaces_), 0), columns(u(surfaces_), 0);
    const auto ground = [&](int i) { return u(ground_of_[u(surface_[u(i)])]); };
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0) ++size[ground(i)];
    }
    for (const Run& r : runs_) {
        if (r.above == End::Land && r.below == End::Floor) ++columns[ground(stands_on_[u(id(r.x, r.top - 1))])];
    }
    std::vector<std::uint8_t> seen(u(surfaces_), 0);
    for (std::size_t s = 0; s < seen.size(); ++s) {
        const auto g = u(ground_of_[s]);
        seen[s] = columns[g] >= kFew && columns[g] * kShare >= size[g];
    }
    return seen;
}

// Ground that he walks on, or a few steps beside it and level with that: a bush
// before a cliff does not make the cliff out of his reach.
std::vector<std::uint8_t> PlanDecoder::near_open_ground() const {
    constexpr int kSteps = 5;
    std::vector<int> steps(u(n_), -1), queue;
    for (int i = 0; i < n_; ++i) {
        if (!open(i)) continue;
        steps[u(i)] = 0;
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        around(queue[head], [&](int k) {
            if (steps[u(k)] >= 0 || rock(k) || stands_on_[u(k)] < 0 || steps[u(queue[head])] >= kSteps) return;
            if (std::abs(ground_at(k) - ground_at(queue[head])) >= 1.0f) return;
            steps[u(k)] = steps[u(queue[head])] + 1;
            queue.push_back(k);
        });
    }
    std::vector<std::uint8_t> near(u(n_), 0);
    for (int i = 0; i < n_; ++i) near[u(i)] = steps[u(i)] >= 0;
    return near;
}

// A wall leans back from its foot, and from its brink forward: rock near lower
// ground is no higher than that allows, and near higher ground no lower.
void PlanDecoder::lean_walls() {
    constexpr float kStep = 0.6f;  // tiles; where ground leans it is no wall
    auto beside = std::async(std::launch::async, [this] { return nearest_level(-1.0f); });
    const std::vector<float> foot = nearest_level(1.0f), brink = beside.get();
    wall_.assign(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || crest_[u(i)]) continue;
        const float level = terrace_[u(i)], most = foot[u(i)], least = brink[u(i)];
        wall_[u(i)] = most - 0.5f * kUpright < level - kStep || least + 0.5f * kUpright > level + kStep;
        rock_[u(i)] = least > most ? 0.5f * (least + most) : std::clamp(level, least, most);
    }
    lower_spikes();
}

// A few cells of a brink that the wall leans away from on all sides go down with it.
void PlanDecoder::lower_spikes() {
    constexpr std::size_t kFew = 3;               // cells
    constexpr float kOff = 2.0f, kSame = 1.0f;    // tiles
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || crest_[u(i)] == 0 || seen[u(i)]) continue;
        const float level = rock_[u(i)];
        float beside = kFree;
        const std::vector<int> brink = flood(i, &seen, [&](int k) { return rock(k) && std::abs(rock_[u(k)] - level) < kSame; }, [&](int k) {
            if (rock(k) || stands_on_[u(k)] >= 0) beside = std::max(beside, rock(k) ? rock_[u(k)] : ground_at(k));
        });
        if (brink.size() > kFew || beside == kFree || beside > level - kOff) continue;
        for (const int k : brink) rock_[u(k)] = beside;
    }
}

// The lowest (1) or highest (-1) that a cell's middle can be for the levels round
// it, each kUpright a cell further off, measured from the edge of the cells there.
std::vector<float> PlanDecoder::nearest_level(float sign) const {
    const auto beside_rock = [&](int i) {
        for (int d = 0; d < 9; ++d) {
            const int x = i % w_ + d % 3 - 1, y = i / w_ + d / 3 - 1;
            if (d != 4 && inside(x, y) && rock(id(x, y))) return true;
        }
        return false;
    };
    using Item = std::pair<float, int>;
    constexpr float kAnywhere = 1e6f;
    std::vector<float> field(u(n_), kAnywhere), found(u(n_), kAnywhere);
    std::priority_queue<Item, std::vector<Item>, std::greater<>> queue;
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) && stands_on_[u(i)] < 0) continue;
        field[u(i)] = sign * (rock(i) ? terrace_[u(i)] : ground_at(i)) - 0.5f * kUpright;
        if (beside_rock(i)) queue.push({field[u(i)], i});
    }
    while (!queue.empty()) {
        const auto [value, i] = queue.top();
        queue.pop();
        if (value > field[u(i)]) continue;
        const int x = i % w_, y = i / w_;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if ((dx == 0 && dy == 0) || !inside(x + dx, y + dy)) continue;
                const int k = id(x + dx, y + dy);
                if (!rock(k) || (!rock(i) && !joins(k, -dx, -dy))) continue;
                const float there = value + kUpright * (dx != 0 && dy != 0 ? 1.41f : 1.0f);
                found[u(k)] = std::min(found[u(k)], there);
                if (there >= field[u(k)]) continue;
                field[u(k)] = there;
                queue.push({there, k});
            }
        }
    }
    for (float& f : found) f *= sign;
    return found;
}

// Whether rock meets the ground on that side of it at its level.
bool PlanDecoder::joins(int i, int dx, int dy) const {
    for (std::size_t side = 0; side < kNeighbours.size(); ++side) {
        const auto [sx, sy] = kNeighbours[side];
        if (((sx != 0 && sx == dx) || (sy != 0 && sy == dy)) && (sheer_[u(i)] & bit(side)) != 0) return false;
    }
    return true;
}

// Ground the map does not show goes on there from the cell that lends it, -1: none.
void PlanDecoder::borrow(int i, int lender) {
    PlanCell& c = out(i);
    c.borrowed = true;
    if (lender < 0) return;
    c.lend_x = static_cast<std::int16_t>(lender % w_ - i % w_);
    c.lend_y = static_cast<std::int16_t>(lender / w_ - i / w_);
}

// The pool a cliff stands in goes on there, as it looks beside it: the same picture a
// few times its pattern off. False: it stands in none.
bool PlanDecoder::flood_with(int i, int pool) {
    constexpr int kPattern = 8;  // cells
    if (pool < 0 || surface_kind(pool) != Cell::Water) return false;
    int from = pool;
    for (int far = kPattern; far < w_ && from == pool; far += kPattern) {
        for (const int x : {i % w_ - far, i % w_ + far}) {
            if (x >= 0 && x < w_ && cell(id(x, i / w_)) == Cell::Water) from = id(x, i / w_);
        }
    }
    PlanCell& c = out(i);
    c.kind = Kind::Water;
    c.from_x = static_cast<std::int8_t>(std::clamp(from % w_ - i % w_, -127, 127));
    c.from_y = static_cast<std::int8_t>(from / w_ - i / w_);
    return true;
}

// Beyond its wall a cliff is ground: that of the plateau it carries, or of the
// valley it stands in. The map shows none there, so it borrows some. Where it touches
// neither, a shoulder of a few cells stays rock.
void PlanDecoder::lay_terraces() {
    constexpr int kFewest = 12, kEdgeCells = 4;
    const auto flat = [&](int i) { return rock(i) && !wall_[u(i)] && !brow_[u(i)] && !crest_[u(i)] && in_.fall[u(i)] == 0; };
    // Whether it goes on from a plateau or its painted top beside it, level with that.
    const auto goes_on = [&](int i) {
        bool found = false;
        around(i, [&](int k) {
            const bool top = rock(k) ? crest_[u(k)] != 0 : cell(k) == Cell::Ground && stands_on_[u(k)] >= 0;
            found = found || (top && std::abs((rock(k) ? terrace_[u(k)] : ground_at(k)) - terrace_[u(i)]) < 0.5f);
        });
        return found;
    };
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!flat(i) || seen[u(i)]) continue;
        const std::vector<int> field = flood(i, &seen, [&](int k, int from) { return flat(k) && std::abs(terrace_[u(k)] - terrace_[u(from)]) < 1.0f; }, [](int) {});
        const bool wide = std::any_of(field.begin(), field.end(), [&](int k) {
            return k % w_ + 1 < w_ && k + w_ < n_ && flat(k + 1) && flat(k + w_) && flat(k + w_ + 1);
        });
        const bool large = static_cast<int>(field.size()) >= kFewest && wide;
        if (!large && std::none_of(field.begin(), field.end(), goes_on)) continue;
        for (const int k : field) {
            PlanCell& c = out(k);
            c.kind = Kind::Land;
            c.sheer = 0;
            if (!flood_with(k, lender_[u(k)])) borrow(k, lender_[u(k)]);
            top_[u(k)] = static_cast<int>(std::floor(terrace_[u(k)] + 0.5f));
            even_[u(k)] = terrace_[u(k)];
            laid_.push_back(k);
        }
    }
    // It goes on evenly where that leans.
    std::vector<int> leaning;
    for (const int i : laid_) {
        const auto apart = [&](int k) { return std::abs(even_[u(k)] - even_[u(i)]); };
        around(i, [&](int k) { out(i).ramp = out(i).ramp || (out(k).kind == Kind::Land && !out(k).object && apart(k) > 0.0f && apart(k) < 1.5f); });
        if (out(i).ramp) leaning.push_back(i);
    }
    for (std::size_t head = 0; head < leaning.size(); ++head) {
        around(leaning[head], [&](int k) {
            if (!out(k).borrowed || out(k).ramp || out(k).kind != Kind::Land || even_[u(k)] != even_[u(leaning[head])]) return;
            out(k).ramp = true;
            leaning.push_back(k);
        });
    }
    // So is what lies beyond the wall in its own cells, and round the painted top there.
    std::vector<int> queue = laid_, inland = laid_;
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || !wall_[u(i)] || brow_[u(i)] || in_.fall[u(i)] != 0 || !goes_on(i)) continue;
        borrow(i, lender_[u(i)]);
        queue.push_back(i);
        if (rock_[u(i)] > terrace_[u(i)] - 0.3f) inland.push_back(i);  // its edge is not where the brink was painted
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const float level = terrace_[u(queue[head])];
        const int x = queue[head] % w_, y = queue[head] / w_;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (!inside(x + dx, y + dy)) continue;
                const int k = id(x + dx, y + dy);
                if (out(k).kind != Kind::Rock || !(wall_[u(k)] || crest_[u(k)]) || brow_[u(k)] || out(k).borrowed || std::abs(terrace_[u(k)] - level) >= 1.0f) continue;
                if (out(queue[head]).kind == Kind::Water) continue;  // rock comes out of that
                borrow(k, lender_[u(queue[head])]);
                lender_[u(k)] = lender_[u(queue[head])];
                queue.push_back(k);
            }
        }
    }
    // The brink that was painted there is in the middle of the ground now: grass and
    // stones over a few cells. Where that ends beside them they line it still.
    const auto ends = [&](int i) {
        bool found = false;
        for (int d = 0; d < 9; ++d) {
            const int x = i % w_ + d % 3 - 1, y = i / w_ + d / 3 - 1;
            if (!inside(x, y)) continue;
            const Kind kind = out(id(x, y)).kind;
            found = found || ((kind == Kind::Floor || kind == Kind::Land || kind == Kind::Water) && top_[u(id(x, y))] < top_[u(i)] - (out(i).ramp ? 1 : 0));
        }
        return found;
    };
    queue = std::move(inland);
    std::vector<std::uint8_t> steps(u(n_), 0);
    for (std::size_t head = 0; head < queue.size(); ++head) {
        around(queue[head], [&](int k) {
            const bool shows_edge = in_.rim[u(k)] != 0 || in_.specks[u(k)] >= 2;
            const int step = std::abs(top_[u(k)] - top_[u(queue[head])]);
            if (cell(k) != Cell::Ground || !shows_edge || out(k).borrowed || steps[u(queue[head])] >= kEdgeCells || step > (out(k).ramp ? 1 : 0) || ends(k)) return;
            borrow(k, k);
            steps[u(k)] = static_cast<std::uint8_t>(steps[u(queue[head])] + 1);
            queue.push_back(k);
        });
    }
}

}  // namespace log2v::detail
