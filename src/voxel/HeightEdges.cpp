// The edges of a planned map's cliffs, pixel by pixel; HeightPlan.cpp reads the
// map cell by cell.
//
// Painted rock ends where its colours do. The flat top of raised ground ends at
// an outline the art over the walker draws, but not where the top stands: the
// picture is oblique, so it lies further north, over ground the walker passes
// behind it on. TopFitter moves it south onto its own cells.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <limits>
#include <unordered_map>
#include <utility>
#include <vector>

#include "voxel/PlanPaint.h"
#include "voxel/PlanRim.h"

namespace log2v::detail {
namespace {

using Cell = PlanMap::Cell;

std::uint64_t pixel_bit(int px, int py) { return 1ull << ((py & 7) * 8 + (px & 7)); }

// Whether a pixel is painted as rock: what the pixels within three of it speak for.
class RockReader {
public:
    RockReader(const HeightSolveState& s, const PlanArt& art)
        : s_(s), painter_(s.world, s.tile_forest, art, s.ground_paints), masks_(static_cast<std::size_t>(s.n), 0), read_(static_cast<std::size_t>(s.n), 0),
          at_(static_cast<std::size_t>(s.n), -1) {
        pixels_.reserve(static_cast<std::size_t>(s.n));
    }

    std::uint64_t mask(int cell) {
        const auto k = static_cast<std::size_t>(cell);
        if (!read_[k]) {
            read_[k] = 1;
            masks_[k] = weigh(cell);
        }
        return masks_[k];
    }
    bool rock(int px, int py) { return (mask(py / 8 * s_.w + px / 8) & pixel_bit(px, py)) != 0; }
    // The colours of the ground he walks on: a palette entry that a fiftieth of it shows.
    void learn_ground(const PlanMap& map) {
        constexpr int kShare = 50;
        std::array<int, 256> seen{};
        int all = 0;
        for (int i = 0; i < s_.n; ++i) {
            const auto k = static_cast<std::size_t>(i);
            if (map.cells[k] != Cell::Open || map.behind[k] != 0 || map.specks[k] != 0) continue;
            for (const std::uint8_t entry : pixels_of(i)) {
                if (entry == 0) continue;
                ++seen[entry];
                ++all;
            }
        }
        for (std::size_t e = 1; e < seen.size(); ++e) of_ground_[e] = seen[e] * kShare >= all;
    }
    // The pixels of a cell in such a colour.
    std::uint64_t ground_coloured(int cell) {
        const std::array<std::uint8_t, 64>& painted = pixels_of(cell);
        std::uint64_t found = 0;
        for (std::size_t p = 0; p < 64; ++p) found |= static_cast<std::uint64_t>(of_ground_[painted[p]]) << p;
        return found;
    }
    // The pixels of a cell in the colours of rock, lit or not.
    std::uint64_t stone_coloured(int cell) {
        constexpr int kLit = -20;  // rock_evidence: sand and dirt share those of lit rock
        const std::array<std::uint8_t, 64>& painted = pixels_of(cell);
        std::uint64_t found = 0;
        for (std::size_t p = 0; p < 64; ++p) found |= static_cast<std::uint64_t>(painted[p] != 0 && rock_evidence(painted[p]) > kLit) << p;
        return found;
    }
    // The pixels of a cell that show nothing.
    std::uint64_t blank(int cell) {
        const std::array<std::uint8_t, 64>& painted = pixels_of(cell);
        std::uint64_t found = 0;
        for (std::size_t p = 0; p < 64; ++p) found |= static_cast<std::uint64_t>(painted[p] == 0) << p;
        return found;
    }
    // The pixels of a cell painted as the stones along a plateau's edge.
    std::uint64_t stones(int cell) {
        const std::array<std::uint8_t, 64>& painted = pixels_of(cell);
        std::uint64_t found = 0;
        for (std::size_t p = 0; p < 64; ++p) found |= static_cast<std::uint64_t>(is_rim_stone(painted[p])) << p;
        return found;
    }

private:
    static constexpr int kReach = 3, kSide = 8 + 2 * kReach;

    const std::array<std::uint8_t, 64>& pixels_of(int i) {
        static constexpr std::array<std::uint8_t, 64> kNone{};
        const WorldCell* cell = s_.world.cell(s_.x0 + i % s_.w, s_.y0 + i / s_.w);
        if (!cell) return kNone;
        std::int32_t& at = at_[static_cast<std::size_t>(i)];
        if (at < 0) {
            at = static_cast<std::int32_t>(pixels_.size());
            const bool covered = s_.cells[static_cast<std::size_t>(i)].under_top && s_.world.walk(s_.x0 + i % s_.w, s_.y0 + i / s_.w) != Walk::Open;
            pixels_.push_back(painter_.pixels(*cell, covered || painter_.read(*cell).crown));
        }
        return pixels_[static_cast<std::size_t>(at)];
    }

    std::uint64_t weigh(int i) {
        const int cx = i % s_.w, cy = i / s_.w;
        std::array<int, kSide * kSide> speaks{};
        for (int py = 0; py < kSide; ++py) {
            for (int px = 0; px < kSide; ++px) {
                const int gx = cx * 8 + px - kReach, gy = cy * 8 + py - kReach;
                if (gx < 0 || gy < 0 || gx >= s_.w * 8 || gy >= s_.h * 8) continue;
                const std::uint8_t entry = pixels_of(gy / 8 * s_.w + gx / 8)[static_cast<std::size_t>(gy % 8 * 8 + gx % 8)];
                speaks[static_cast<std::size_t>(py * kSide + px)] = entry == 0 ? 0 : rock_evidence(entry);
            }
        }
        std::uint64_t mask = 0;
        for (int py = 0; py < 8; ++py) {
            for (int px = 0; px < 8; ++px) {
                int sum = 0;
                for (int dy = -kReach; dy <= kReach; ++dy) {
                    for (int dx = -kReach; dx <= kReach; ++dx) {
                        const int near = std::max(std::abs(dx), std::abs(dy)) <= 1 ? 3 : 1;
                        sum += near * speaks[static_cast<std::size_t>((py + kReach + dy) * kSide + px + kReach + dx)];
                    }
                }
                if (sum > 0) mask |= pixel_bit(px, py);
            }
        }
        return mask;
    }

    const HeightSolveState& s_;
    const PlanPainter painter_;
    std::vector<std::uint64_t> masks_;
    std::vector<std::uint8_t> read_;
    std::vector<std::int32_t> at_;  // cell -> its pixels
    std::vector<std::array<std::uint8_t, 64>> pixels_;
    std::array<bool, 256> of_ground_{};
};

// Of a rock cell's pixels painted as ground, those that reach the ground beside
// it are that ground's, or the leaves of a forest that stands there; a tuft in the
// middle of a cliff is part of the cliff, and so is a cave, a door or a ladder at its
// foot, whose colours no ground has.
std::uint64_t without_ground(const PlanMap& map, int cx, int cy, std::uint64_t rock, std::uint64_t coloured) {
    std::uint64_t ground = 0;
    bool leaves = false;
    for (int d = 0; d < 9; ++d) leaves = leaves || (map.inside(cx + d % 3 - 1, cy + d / 3 - 1) && map.sunk[map.at(cx + d % 3 - 1, cy + d / 3 - 1)] != 0);
    if (!leaves) rock |= ~coloured;
    const auto touch = [&](int dx, int dy, std::uint64_t edge_pixels) {
        if (!map.inside(cx + dx, cy + dy)) return;
        const std::size_t k = map.at(cx + dx, cy + dy);
        if (map.cells[k] == Cell::Open || map.cells[k] == Cell::Ground || map.sunk[k] != 0) ground |= edge_pixels & ~rock;
    };
    touch(0, -1, 0x00000000000000FFull);
    touch(0, 1, 0xFF00000000000000ull);
    touch(-1, 0, 0x0101010101010101ull);
    touch(1, 0, 0x8080808080808080ull);
    for (std::uint64_t grown = ground; grown != 0;) {
        const std::uint64_t next = (ground << 8 | ground >> 8 | (ground & 0x7F7F7F7F7F7F7F7Full) << 1 |
                                    (ground & 0xFEFEFEFEFEFEFEFEull) >> 1) & ~rock & ~ground;
        ground |= next;
        grown = next;
    }
    return ~ground;
}

class TopFitter {
public:
    TopFitter(const HeightSolveState& s, const PlanArt& art, const PlanMap& map, const TerrainPlan& plan, RockReader* rock)
        : s_(s), map_(map), plan_(plan), painter_(s.world, s.tile_forest, art, s.ground_paints), rock_(*rock) {}

    // Whether stones line most of where the tops of a map end.
    bool lined() {
        constexpr std::size_t kFewest = 64;  // px of such edges
        std::size_t ends = 0, stones = 0;
        for (const Chain& chain : chain_ends()) {
            for (const End& e : chain.ends) {
                ++ends;
                stones += e.drawn && has_stone(e.px, e.outline);
            }
        }
        return ends >= kFewest && stones * 3 >= ends * 2;
    }

    std::vector<TopEdge> run() {
        for (Chain& chain : chain_ends()) {
            if (!shift(&chain)) continue;
            for (std::size_t k = 0; k < chain.ends.size(); ++k) lay(chain.ends[k], chain.back[k], chain.front[k]);
            carry_front(chain);
        }
        cut_rim();
        cut_in_place();
        std::vector<TopEdge> found;
        for (auto& [cell, edge] : edges_) {
            part_ground(cell, &edge);
            found.push_back(edge);
        }
        std::sort(found.begin(), found.end(), [](const TopEdge& a, const TopEdge& b) { return a.cell < b.cell; });
        return found;
    }

private:
    // Where a top begins in one pixel column, coming from the north.
    struct End {
        int px = 0, row = 0;    // its first blocked cell
        int outline = 0;        // the pixel row its art begins at, if `drawn`
        bool drawn = false;
        float top = 0.0f;       // its level
    };
    // The ends side by side along one edge, and how far (px) each column's art
    // moves south at its back and at its front.
    struct Chain {
        std::vector<End> ends;
        std::vector<int> back, front;
    };

    int id(int x, int y) const { return y * map_.w + x; }
    Cell cell(int x, int y) const { return map_.cells[map_.at(x, y)]; }
    bool is_top(int x, int y) const {
        if (!map_.inside(x, y)) return false;
        const PlanCell& p = plan_.at(x, y);
        return p.crest || (p.kind == PlanCell::Kind::Land && cell(x, y) == Cell::Ground);
    }
    float level(int x, int y) const { return plan_.at(x, y).height; }
    // A plateau that leans is a level lower from one place to the next.
    float step(int x, int y) const { return plan_.at(x, y).ramp ? 1.5f : 0.5f; }
    bool same_top(int x, int y, float top) const { return is_top(x, y) && std::abs(level(x, y) - top) < step(x, y) + 0.5f; }
    // Open or blocked ground at least a level below.
    bool lower_ground(int x, int y, float top) const {
        if (!map_.inside(x, y)) return false;
        const Cell c = cell(x, y);
        return (c == Cell::Open || c == Cell::Ground || c == Cell::Water || plan_.at(x, y).sunken) &&
               level(x, y) < top - (c == Cell::Ground ? step(x, y) : 0.5f);
    }
    // The same, or what stands on such ground.
    bool drops_to(int x, int y, float top) const {
        if (!map_.inside(x, y)) return false;
        const bool stands = cell(x, y) == Cell::Object && map_.wood[map_.at(x, y)] == 0;
        return lower_ground(x, y, top) || (stands && level(x, y) < top - 1.5f);
    }
    std::uint64_t over(int x, int y) {
        const auto [it, fresh] = over_.try_emplace(id(x, y), 0);
        if (fresh) {
            const WorldCell* c = s_.world.cell(s_.x0 + x, s_.y0 + y);
            it->second = c ? painter_.over_pixels(*c) : 0;
        }
        return it->second;
    }
    bool over_at(int px, int py) { return (over(px / 8, py / 8) & pixel_bit(px, py)) != 0; }

    // ---- where tops end -------------------------------------------------------

    std::vector<Chain> chain_ends() {
        std::vector<Chain> chains;
        std::vector<std::size_t> open;  // chains the column before ended in
        for (int px = 0; px < map_.w * 8; ++px) {
            std::vector<std::size_t> next;
            for (int y = 1; y < map_.h; ++y) {
                if (!is_top(px / 8, y) || same_top(px / 8, y - 1, level(px / 8, y))) continue;
                if (!lower_ground(px / 8, y - 1, level(px / 8, y))) continue;
                const End end = read_end(px, y);
                std::size_t best = chains.size();
                int best_far = 25;
                for (const std::size_t c : open) {
                    const End& last = chains[c].ends.back();
                    if (last.px != px - 1 || std::abs(last.top - end.top) > 1.5f) continue;
                    int far = 8 * std::abs(last.row - end.row);
                    if (last.drawn && end.drawn) far = std::min(far, std::abs(last.outline - end.outline));
                    if (far < best_far) {
                        best_far = far;
                        best = c;
                    }
                }
                if (best == chains.size()) chains.emplace_back();
                chains[best].ends.push_back(end);
                next.push_back(best);
            }
            open = std::move(next);
        }
        return chains;
    }

    End read_end(int px, int row) {
        End end{px, row, row * 8, false, level(px / 8, row)};
        const int x = px / 8, edge = row * 8;
        int y = edge;
        while (y > 0 && edge - y < kFarthest && lower_ground(x, (y - 1) / 8, end.top) && over_at(px, y - 1)) --y;
        if (y == edge) {
            // Nothing over the ground behind: the outline runs through its own cells.
            const int stop = same_top(x, row + 1, end.top) ? edge + 16 : edge + 8;
            if (cell(x, row) != Cell::Ground || !has_outline(x, row)) return end;
            while (y < stop && cell(x, y / 8) == Cell::Ground && (outside(x, y / 8) & pixel_bit(px, y)) != 0) ++y;
            if (y == stop) return end;
        }
        end.outline = y + before_stones(px, y);
        end.drawn = true;
        return end;
    }
    static constexpr int kFarthest = 14 * 8;

    // The tiles with a top's edge stones in them show some of the ground before those too: how
    // far down a column the stones begin, 0 where there are none.
    int before_stones(int px, int row) {
        constexpr int kReach = 20, kThick = 6, kMost = 4;  // px
        for (int d = 0; d < kReach; ++d) {
            int stones = 0;
            for (int k = 0; k < kThick; ++k) stones += is_stone(px, row + d + k);
            if (stones >= kMost && is_stone(px, row + d)) return std::max(0, d - 1);  // from their outline on
        }
        return 0;
    }
    bool is_stone(int px, int py) {
        return py >= 0 && py < map_.h * 8 && (rock_.stones(id(px / 8, py / 8)) & pixel_bit(px, py)) != 0;
    }

    // Whether a column shows a stone in the 8 pixels from a row on.
    bool has_stone(int px, int row) {
        for (int y = row; y < row + 8; ++y) {
            if (is_stone(px, y)) return true;
        }
        return false;
    }

    // ---- how far they move ----------------------------------------------------

    // The back of a top moves until none of it lies over the ground behind and a little rock
    // fits between: to a line just inside its cells that does not follow their corners. No
    // further than leaves some of it before its front edge.
    bool shift(Chain* chain) {
        constexpr float kSlant = 0.5f;  // px a column
        constexpr int kLeast = 6;       // px of its depth
        const std::size_t n = chain->ends.size();
        const std::vector<float> line = inside_cells(*chain), outline = even_outline(*chain);
        std::vector<float> back(n, 0.0f);
        int drawn = 0;
        for (std::size_t k = 0; k < n; ++k) {
            const End& e = chain->ends[k];
            if (!e.drawn) continue;
            ++drawn;
            back[k] = std::max(0.0f, line[k] - outline[k]);
        }
        if (drawn < 8) return false;
        steady(*chain, &back);
        const std::vector<float> least = back;
        // Where nothing is drawn it moves with the columns beside it.
        for (std::size_t k = 1; k < n; ++k) {
            if (!chain->ends[k].drawn) back[k] = std::max(back[k], back[k - 1] - kSlant);
        }
        for (std::size_t k = n - 1; k-- > 0;) {
            if (!chain->ends[k].drawn) back[k] = std::max(back[k], back[k + 1] - kSlant);
        }
        chain->front = front_shifts(*chain);
        chain->back.resize(n);
        for (std::size_t k = 0; k < n; ++k) {
            const End& e = chain->ends[k];
            const int stop = last_row(e) * 8;
            const int ends = plan_.at(e.px / 8, stop / 8 - 1).crest ? brink(e, first_crest(e) * 8, stop) + chain->front[k] : stop;
            const auto most = static_cast<float>(ends - e.outline - kLeast);
            chain->back[k] = static_cast<int>(std::lround(std::max(least[k], std::min(back[k], most))));
            chain->front[k] = std::min(chain->front[k], chain->back[k]);
        }
        return true;
    }

    // The straightest line through a chain's first cells, a wall's depth inside them at the
    // least and not much more: their corners are as high as that is wide.
    static std::vector<float> inside_cells(const Chain& chain) {
        constexpr int kRounds = 120;
        constexpr float kInside = 2.0f, kWide = 8.0f, kOver = 1.7f;  // px; px; over-relaxation
        const std::size_t n = chain.ends.size();
        std::vector<float> line(n);
        const auto least = [&](std::size_t k) { return static_cast<float>(chain.ends[k].row * 8) + kInside; };
        for (std::size_t k = 0; k < n; ++k) line[k] = least(k) + 0.5f * kWide;
        for (int round = 0; round < kRounds; ++round) {
            for (std::size_t j = 0; j < n; ++j) {
                const std::size_t k = round % 2 == 0 ? j : n - 1 - j;
                const float mean = 0.5f * (line[k > 0 ? k - 1 : k] + line[k + 1 < n ? k + 1 : k]);
                line[k] = std::clamp(line[k] + kOver * (mean - line[k]), least(k), least(k) + kWide);
            }
        }
        return line;
    }
    // Where its art begins, without each stone that sticks out.
    static std::vector<float> even_outline(const Chain& chain) {
        constexpr std::size_t kRound = 6;  // columns
        std::vector<float> even;
        for (std::size_t k = 0; k < chain.ends.size(); ++k) {
            float sum = 0.0f, count = 0.0f;
            for (std::size_t j = k > kRound ? k - kRound : 0; j < std::min(chain.ends.size(), k + kRound + 1); ++j) {
                if (!chain.ends[j].drawn || std::abs(chain.ends[j].outline - chain.ends[k].outline) > 12) continue;
                sum += static_cast<float>(chain.ends[j].outline);
                count += 1.0f;
            }
            even.push_back(count > 0.0f ? sum / count : static_cast<float>(chain.ends[k].outline));
        }
        return even;
    }

    // Where the edge runs away from the viewer its stones go on up a column for
    // as long as it does, which says nothing of how far the top hides what is
    // behind it. No column says much more than those round it do.
    static void steady(const Chain& chain, std::vector<float>* back) {
        constexpr std::size_t kRound = 24;
        constexpr float kMore = 8.0f;
        const std::vector<float> was = *back;
        std::vector<float> round;
        for (std::size_t k = 0; k < was.size(); ++k) {
            round.clear();
            for (std::size_t j = k > kRound ? k - kRound : 0; j < std::min(was.size(), k + kRound + 1); ++j) {
                if (chain.ends[j].drawn) round.push_back(was[j]);
            }
            if (round.empty()) continue;
            const auto middle = round.begin() + static_cast<std::ptrdiff_t>(round.size() / 2);
            std::nth_element(round.begin(), middle, round.end());
            (*back)[k] = std::min(was[k], *middle + kMore);
        }
    }

    // One past the last row of the top that begins at `end`.
    int last_row(const End& end) const {
        int y = end.row;
        while (same_top(end.px / 8, y, end.top)) ++y;
        return y;
    }

    // Where the decoder laid the top on cells painted as the face below it
    // (PlanCell::crest), its front edge moves onto them; it keeps its painted
    // line, so all columns side by side go about as far.
    std::vector<int> front_shifts(const Chain& chain) {
        constexpr int kMean = 16;
        const std::size_t n = chain.ends.size();
        std::vector<float> want(n, 0.0f), mean(n, 0.0f);
        std::vector<std::uint8_t> laid(n, 0);
        for (std::size_t k = 0; k < n; ++k) {
            const End& e = chain.ends[k];
            const int stop = last_row(e);
            int crest = e.row;
            while (crest < stop && !plan_.at(e.px / 8, crest).crest) ++crest;
            if (crest == stop) continue;
            laid[k] = 1;
            want[k] = static_cast<float>(stop * 8 - brink(e, crest * 8, stop * 8));
        }
        for (std::size_t k = 0; k < n; ++k) {
            if (!laid[k]) continue;
            float sum = 0.0f;
            int count = 0;
            for (std::size_t j = k > kMean ? k - kMean : 0; j < std::min(n, k + kMean + 1); ++j) {
                if (!laid[j]) continue;
                sum += want[j];
                ++count;
            }
            mean[k] = sum / static_cast<float>(count);
        }
        for (std::size_t k = 1; k < n; ++k) mean[k] = std::min(mean[k], mean[k - 1] + 1.0f);
        for (std::size_t k = n - 1; k-- > 0;) mean[k] = std::min(mean[k], mean[k + 1] + 1.0f);
        std::vector<int> front(n, 0);
        for (std::size_t k = 0; k < n; ++k) front[k] = std::max(0, static_cast<int>(std::lround(mean[k])));
        return front;
    }

    // The pixel row where the picture goes over from the top to the rock below.
    int brink(const End& end, int from, int stop) {
        constexpr int kGround = 4;  // px of ground that are no stone's shine
        int y = from;
        if (!rock_.rock(end.px, y)) {
            while (y < stop + 8 && y < map_.h * 8 && !rock_.rock(end.px, y)) ++y;
            return std::min(y, stop);
        }
        const int outline = end.drawn ? end.outline : end.row * 8;
        for (int ground = 0; y > outline;) {
            --y;
            ground = rock_.rock(end.px, y) ? 0 : ground + 1;
            if (ground == kGround) return y + kGround;
        }
        return outline;
    }

    // ---- laying them down -----------------------------------------------------

    TopEdge& edge_of(int x, int y, float top) {
        const auto [it, fresh] = edges_.try_emplace(id(x, y));
        if (fresh) {
            it->second.cell = id(x, y);
            it->second.level = it->second.foot = top;
            if (cell(x, y) != Cell::Rock) it->second.top = ~0ull;
        }
        return it->second;
    }
    static void set(TopEdge* e, int px, int py, bool top, int up) {
        const std::uint64_t bit = pixel_bit(px, py);
        e->top = top ? e->top | bit : e->top & ~bit;
        e->up[static_cast<std::size_t>((py & 7) * 8 + (px & 7))] = static_cast<std::uint8_t>(top ? up : 0);
    }

    // The art of one pixel column: its back edge and what follows, then, where
    // rows of the top have to go, its front edge.
    void lay(const End& end, int back, int front) {
        constexpr int kEdge = 24;   // px of the back that move as one
        constexpr int kFringe = 9;  // px before its front edge with stones and tufts in them
        const int x = end.px / 8, stop = last_row(end) * 8;
        const bool laid = front > 0 || plan_.at(x, stop / 8 - 1).crest;
        const int begins = std::max(end.outline + back, end.row * 8 + (back > 0 ? 1 : 0));
        const int ends = laid ? brink(end, first_crest(end) * 8, stop) + front : stop;
        const int cut = std::min(begins + kEdge, laid ? (begins + ends) / 2 : stop);
        // Where the ground goes on past that edge there is none: it shows what is painted before it.
        const int fringe = laid && goes_on(end, stop / 8) && ends - front - 3 * kFringe > end.outline ? ends - kFringe : ends;
        for (int y = end.row * 8; y < std::max(stop, ends) && y < map_.h * 8; ++y) {
            const int up = y < cut ? back : y < fringe ? front : front + kFringe;
            const bool top = y >= begins && y < ends && shows_top(end.px, y - up, end.top);
            const bool own = cell(x, y / 8) == Cell::Ground;
            if (top && up == 0 && own && edges_.find(id(x, y / 8)) == edges_.end()) continue;
            if (!own && cell(x, y / 8) != Cell::Rock) continue;
            TopEdge& edge = edge_of(x, y / 8, end.top);
            set(&edge, end.px, y, top, up);
            if (y < begins && back > 0) edge.back |= pixel_bit(end.px, y);
        }
    }
    // Whether the decoder has ground at the level of a top on the rock before it.
    bool goes_on(const End& end, int row) const {
        const int x = end.px / 8;
        if (!map_.inside(x, row) || cell(x, row) != Cell::Rock) return false;
        const PlanCell& p = plan_.at(x, row);
        return p.borrowed && std::abs((p.kind == PlanCell::Kind::Rock ? p.terrace : p.height) - end.top) < 0.5f;
    }
    int first_crest(const End& end) const {
        int y = end.row;
        while (y + 1 < map_.h && !plan_.at(end.px / 8, y).crest && same_top(end.px / 8, y + 1, end.top)) ++y;
        return y;
    }

    // Whether the picture shows this top at a pixel.
    bool shows_top(int px, int py, float top) {
        if (py < 0) return false;
        const int x = px / 8, y = py / 8;
        if (cell(x, y) == Cell::Ground && same_top(x, y, top)) return (outside(x, y) & pixel_bit(px, py)) == 0;
        return over_at(px, py) || cell(x, y) == Cell::Rock || cell(x, y) == Cell::Object;
    }

    // An edge is drawn through a cell where the art over the walker ends in it,
    // or by a line of stones.
    bool has_outline(int x, int y) {
        const std::uint64_t drawn = over(x, y);
        return drawn != 0 ? drawn != ~0ull : map_.rim[map_.at(x, y)] != 0;
    }

    // The pixels of a top's own cell that lie outside its drawn edge: those the
    // lower ground beside it reaches without crossing that edge. None where it
    // gets through to the inside, for then there is no telling.
    std::uint64_t outside(int x, int y) {
        const auto [it, fresh] = outside_.try_emplace(id(x, y), 0);
        if (!fresh || !has_outline(x, y)) return it->second;
        const std::uint64_t over_art = over(x, y);
        const std::uint64_t edge = over_art != 0 ? over_art : rock_.stones(id(x, y));
        const float top = level(x, y);
        struct Side {
            int dx, dy;
            std::uint64_t pixels;
        };
        constexpr std::array<Side, 8> kSides{{{0, -1, 0x00000000000000FFull}, {0, 1, 0xFF00000000000000ull},
                                              {-1, 0, 0x0101010101010101ull}, {1, 0, 0x8080808080808080ull},
                                              {-1, -1, 1ull}, {1, -1, 1ull << 7}, {-1, 1, 1ull << 56}, {1, 1, 1ull << 63}}};
        std::uint64_t reached = 0;
        for (const Side& s : kSides) {
            if (drops_to(x + s.dx, y + s.dy, top)) reached |= s.pixels & ~edge;
        }
        for (std::uint64_t was = 0; was != reached;) {
            was = reached;
            reached |= (reached << 8 | reached >> 8 | (reached & 0x7F7F7F7F7F7F7F7Full) << 1 |
                        (reached & 0xFEFEFEFEFEFEFEFEull) >> 1) & ~edge;
        }
        for (std::size_t k = 0; k < 4; ++k) {
            const int nx = x + kSides[k].dx, ny = y + kSides[k].dy;
            const bool inner = map_.inside(nx, ny) && cell(nx, ny) == Cell::Ground && same_top(nx, ny, top) && !has_outline(nx, ny);
            if (inner && std::popcount(reached & kSides[k].pixels) > 2) return 0;
        }
        return outside_[id(x, y)] = reached;
    }

    // The rock below a front edge that moved goes from there back to its own
    // place at the foot, and so does the rock beside it.
    void carry_front(const Chain& chain) {
        const auto fall = [&](int px, int row, float top, int front) {
            const int x = px / 8;
            int y = row;
            while (y < map_.h && cell(x, y) == Cell::Rock) ++y;
            const float foot = y < map_.h && plan_.at(x, y).kind != PlanCell::Kind::Void ? level(x, y)
                                                                                         : level(x, std::max(y - 1, row));
            for (int k = row; k < y; ++k) {
                TopEdge& e = edge_of(x, k, top);
                e.foot = foot;
                e.front[static_cast<std::size_t>(px & 7)] = static_cast<std::uint8_t>(front);
            }
        };
        const std::size_t n = chain.ends.size();
        for (std::size_t k = 0; k < n; ++k) {
            const End& e = chain.ends[k];
            const int row = first_crest(e);
            if (chain.front[k] > 0 && cell(e.px / 8, row) == Cell::Rock) fall(e.px, row, e.top, chain.front[k]);
        }
        for (const int side : {-1, 1}) {
            const End& last = side < 0 ? chain.ends.front() : chain.ends.back();
            int front = 2 * (side < 0 ? chain.front.front() : chain.front.back());
            for (int px = last.px + side; front > 0 && px >= 0 && px < map_.w * 8; px += side, --front) {
                int row = last.row;
                while (row < last.row + 4 && row < map_.h && cell(px / 8, row) != Cell::Rock) ++row;
                if (row >= map_.h || cell(px / 8, row) != Cell::Rock) break;
                fall(px, row, last.top, front / 2);
            }
        }
    }

    // ---- edges that stay where they are painted -------------------------------

    // Ground over open air (PlanRim.h) ends where its picture does, or breaks off along its
    // cells where that fills them.
    void cut_rim() {
        for (int y = 0; y < map_.h; ++y) {
            for (int x = 0; x < map_.w; ++x) {
                const PlanCell& self = plan_.at(x, y);
                if ((cell(x, y) != Cell::Open && cell(x, y) != Cell::Ground) || self.kind == PlanCell::Kind::Rock || self.kind == PlanCell::Kind::Void) continue;
                const auto open = [&](int dx, int dy) { return map_.inside(x + dx, y + dy) && hangs(plan_.at(x + dx, y + dy)); };
                bool rim = false;
                for (int d = 0; d < 9; ++d) rim = rim || open(d % 3 - 1, d / 3 - 1);
                if (!rim) continue;
                std::uint64_t past = rock_.blank(id(x, y));
                if (past == ~0ull) continue;
                if (past == 0) past = ragged(x, y, open);
                if (past == 0) continue;
                TopEdge& edge = edge_of(x, y, level(x, y));
                edge.top &= ~past;
                edge.low = -static_cast<float>(kLandBelow);
            }
        }
    }

    // The outline of a top's side runs through its own cells: what lies outside
    // it there is the lower ground.
    void cut_in_place() {
        for (int y = 0; y < map_.h; ++y) {
            for (int x = 0; x < map_.w; ++x) {
                if (edges_.count(id(x, y)) != 0) continue;
                if (cell(x, y) == Cell::Open) {
                    const std::uint64_t past = water_below(x, y) | crowns_below(x, y);
                    if (past != 0) edge_of(x, y, level(x, y)).top = ~past;
                    continue;
                }
                if (cell(x, y) != Cell::Ground || !is_top(x, y)) continue;
                const std::uint64_t cut = has_outline(x, y) ? outside(x, y) : 0;
                const float top = level(x, y);
                const auto drops = [&](int dx, int dy) { return drops_to(x + dx, y + dy, top); };
                if (const std::uint64_t past = cut != 0 ? cut : ragged(x, y, drops); past != 0) edge_of(x, y, top).top = ~past;
            }
        }
    }

    // The pixels of ground he walks on that show the water it stands above. Where
    // that is all of the cell, a crown hid it, and he keeps his ground.
    std::uint64_t water_below(int x, int y) const {
        bool shore = false;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                shore = shore || (lower_ground(x + dx, y + dy, level(x, y)) && cell(x + dx, y + dy) == Cell::Water);
            }
        }
        const WorldCell* c = shore && !plan_.at(x, y).ramp ? s_.world.cell(s_.x0 + x, s_.y0 + y) : nullptr;
        const std::uint64_t water = c ? painter_.water_pixels(*c) : 0;
        return water == ~0ull ? 0 : water;
    }

    // The pixels of ground he walks on that lie past the stones of its edge, over
    // a forest further down.
    std::uint64_t crowns_below(int x, int y) {
        bool brink = false;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) brink = brink || (map_.inside(x + dx, y + dy) && plan_.at(x + dx, y + dy).sunken);
        }
        return brink && map_.rim[map_.at(x, y)] != 0 ? outside(x, y) : 0;
    }

    // Where the map draws no edge the ground breaks off along its cells, but no
    // rock does so in a straight line: up to a few pixels of them are missing. `drops`:
    // whether it does towards a cell beside this one.
    template <typename Drops>
    std::uint64_t ragged(int x, int y, const Drops& drops) const {
        const bool north = drops(0, -1), south = drops(0, 1), west = drops(-1, 0), east = drops(1, 0);
        std::uint64_t past = 0;
        const auto bitten = [&](int along, int row) {  // px lost at a place along an edge
            const auto lattice = [&](int k) {
                unsigned h = static_cast<unsigned>(k) * 73856093u ^ static_cast<unsigned>(row) * 19349663u;
                h ^= h >> 13u;
                h *= 0x5bd1e995u;
                return static_cast<float>((h ^ h >> 15u) & 0xFFu) / 255.0f;
            };
            constexpr int kStone = 5;
            const int stone = along / kStone;
            const float t = static_cast<float>(along % kStone) / static_cast<float>(kStone);
            return 1.0f + 3.0f * (lattice(stone) * (1.0f - t) + lattice(stone + 1) * t);
        };
        // The world's own coordinates, so that a map looks the same from every window.
        const int wx = (s_.x0 + x) * 8 + (1 << 16), wy = (s_.y0 + y) * 8 + (1 << 16);
        for (int p = 0; p < 64; ++p) {
            const int px = p % 8, py = p / 8;
            const bool gone = (north && static_cast<float>(py) < bitten(wx + px, 1)) || (south && static_cast<float>(7 - py) < bitten(wx + px, 2)) ||
                              (west && static_cast<float>(px) < bitten(wy + py, 3)) || (east && static_cast<float>(7 - px) < bitten(wy + py, 4));
            if (gone) past |= 1ull << p;
        }
        return past;
    }

    // Outside a top there is a few pixels of rock down its side, then ground; but
    // where the top moved from, its own picture is no ground to show.
    void part_ground(int cell_id, TopEdge* edge) {
        const int x = cell_id % map_.w, y = cell_id / map_.w;
        if (cell(x, y) == Cell::Rock || edge->top == ~0ull || edge->low < 0.0f) return;
        for (int p = 0; p < 64; ++p) {
            if (((edge->top | edge->back) >> p & 1u) != 0) continue;
            bool near = false;
            for (int dy = -kWall; dy <= kWall && !near; ++dy) {
                for (int dx = -kWall; dx <= kWall && !near; ++dx) {
                    if (dx * dx + dy * dy <= kWall * kWall) near = is_laid(x * 8 + p % 8 + dx, y * 8 + p / 8 + dy, edge->level);
                }
            }
            if (!near) edge->ground |= 1ull << p;
        }
        int low = std::numeric_limits<int>::max();
        for (int dy = edge->back != 0 ? -2 : -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (drops_to(x + dx, y + dy, edge->level)) low = std::min(low, static_cast<int>(plan_.at(x + dx, y + dy).level));
            }
        }
        edge->low = static_cast<float>(low == std::numeric_limits<int>::max() ? static_cast<int>(edge->level) : low);
    }
    bool is_laid(int px, int py, float top) const {
        if (px < 0 || py < 0 || px >= map_.w * 8 || py >= map_.h * 8) return false;
        const auto it = edges_.find(id(px / 8, py / 8));
        if (it != edges_.end()) return (it->second.top & pixel_bit(px, py)) != 0;
        return same_top(px / 8, py / 8, top) || (cell(px / 8, py / 8) == Cell::Open && std::abs(level(px / 8, py / 8) - top) < 1.0f);
    }

    static constexpr int kWall = 4;  // px a wall no picture shows is deep, foot to brink

    const HeightSolveState& s_;
    const PlanMap& map_;
    const TerrainPlan& plan_;
    const PlanPainter painter_;
    RockReader& rock_;
    std::unordered_map<int, std::uint64_t> over_, outside_;
    std::unordered_map<int, TopEdge> edges_;
};

}  // namespace

PlanEdges find_plan_edges(const HeightSolveState& s, const PlanArt& art, const PlanMap& map, const TerrainPlan& plan, bool cliffs) {
    PlanEdges edges;
    edges.rock.assign(static_cast<std::size_t>(s.n), ~0ull);
    edges.stone.assign(static_cast<std::size_t>(s.n), 0);
    if (art.materials->pixels.empty()) return edges;
    RockReader rock(s, art);
    rock.learn_ground(map);
    for (int i = 0; i < s.n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        const int cx = i % s.w, cy = i / s.w;
        if (plan.at(cx, cy).painted) edges.stone[k] = rock.stone_coloured(i);
        if (plan.at(cx, cy).vault) continue;  // the ground seen there lies in the hole, not before the rock
        if (map.cells[k] == Cell::Open && s.cells[k].under_top) edges.rock[k] = rock.mask(i);
        if (map.cells[k] != Cell::Rock || (!map.below.empty() && (map.below[k].dx | map.below[k].dy) != 0)) continue;
        bool edge = false;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (!map.inside(cx + dx, cy + dy)) continue;
                const std::size_t beside = map.at(cx + dx, cy + dy);
                const Cell c = map.cells[beside];
                edge = edge || c == Cell::Open || c == Cell::Ground || c == Cell::Water || map.sunk[beside] != 0;
            }
        }
        if (edge) edges.rock[k] = without_ground(map, cx, cy, rock.mask(i), rock.ground_coloured(i));
    }
    if (cliffs || TopFitter(s, art, map, plan, &rock).lined()) edges.tops = TopFitter(s, art, map, plan, &rock).run();
    return edges;
}

}  // namespace log2v::detail
