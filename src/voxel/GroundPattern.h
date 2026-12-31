// Repeating 2D biome ground pattern inference for forest floor restoration
// and hidden strips behind cliffs. Host-agnostic.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <set>
#include <unordered_map>
#include <utility>
#include <vector>

namespace log2v {

struct GroundPatternSample {
    int wx = 0;
    int wy = 0;
    std::uint16_t tile = 0;
    std::int32_t art = -1;
};

// The tiles of a ground with more than a few pixels in colours it does not have all over: with
// a stone on them, a crack or a flower. `pixels` gives the 64 of a tile, four bytes each.
template <typename Pixels>
std::set<std::uint16_t> odd_tiles(const std::vector<GroundPatternSample>& ground, Pixels pixels) {
    constexpr std::size_t kCommon = 4;  // one cell of so many has the colour
    constexpr int kFew = 3;             // pixels
    std::map<std::uint16_t, std::map<std::uint32_t, int>> colours;
    std::map<std::uint32_t, std::size_t> cells;
    for (const GroundPatternSample& c : ground) {
        const auto [it, fresh] = colours.try_emplace(c.tile);
        const std::uint8_t* px = fresh ? pixels(c.tile) : nullptr;
        for (int p = 0; fresh && p < 64; ++p, px += 4) {
            ++it->second[static_cast<std::uint32_t>(px[0]) << 16 | static_cast<std::uint32_t>(px[1]) << 8 | px[2]];
        }
        for (const auto& [colour, _] : it->second) ++cells[colour];
    }
    std::set<std::uint16_t> odd;
    for (const auto& [tile, of_it] : colours) {
        int rare = 0;
        for (const auto& [colour, count] : of_it) rare += cells[colour] * kCommon < ground.size() ? count : 0;
        if (rare > kFew) odd.insert(tile);
    }
    return odd;
}

class GroundPattern {
public:
    // `most_slots`: no longer pattern than the samples can tell of.
    void build(const std::vector<GroundPatternSample>& samples,
               std::uint16_t fallback_tile, std::int32_t fallback_art = -1, int most_slots = 64) {
        px_ = 1;
        py_ = 1;
        fallback_tile_ = fallback_tile;
        fallback_art_ = fallback_art;
        slots_.assign(1, {fallback_tile, fallback_art});
        weighted_.clear();
        total_weight_ = 0;
        if (samples.empty()) return;

        struct Candidate {
            int px;
            int py;
        };
        static constexpr Candidate kCandidates[] = {
            {1, 1}, {2, 2}, {3, 3}, {4, 2}, {2, 4}, {4, 4},
            {6, 3}, {3, 6}, {6, 6}, {8, 4}, {4, 8}, {8, 8},
        };
        struct Result {
            int px = 1;
            int py = 1;
            float agree = 0.0f;
            std::vector<Slot> slots;
        };

        std::vector<Result> results;
        results.reserve(std::size(kCandidates));
        float best_agree = -1.0f;
        float agree_1x1 = 0.0f;
        const float inv_n = 1.0f / static_cast<float>(samples.size());

        for (const Candidate& cand : kCandidates) {
            const int nslots = cand.px * cand.py;
            if (nslots > std::max(most_slots, 1)) continue;
            std::vector<std::unordered_map<std::uint16_t, std::pair<int, std::int32_t>>> counts(
                static_cast<std::size_t>(nslots));
            for (const GroundPatternSample& s : samples) {
                const int idx = emod(s.wy, cand.py) * cand.px + emod(s.wx, cand.px);
                auto& entry = counts[static_cast<std::size_t>(idx)][s.tile];
                if (entry.first == 0) entry.second = s.art;
                ++entry.first;
            }
            Result r;
            r.px = cand.px;
            r.py = cand.py;
            r.slots.assign(static_cast<std::size_t>(nslots), {0, -1});
            int matched = 0;
            int filled = 0;
            for (int si = 0; si < nslots; ++si) {
                int best_c = 0;
                std::uint16_t best_t = 0;
                std::int32_t best_a = -1;
                for (const auto& [t, info] : counts[static_cast<std::size_t>(si)]) {
                    if (info.first > best_c || (info.first == best_c && t < best_t)) {
                        best_c = info.first;
                        best_t = t;
                        best_a = info.second;
                    }
                }
                if (best_c > 0) {
                    r.slots[static_cast<std::size_t>(si)] = {best_t, best_a};
                    matched += best_c;
                    ++filled;
                }
            }
            if (nslots > 1 && filled * 4 < nslots * 3) continue;
            r.agree = static_cast<float>(matched) * inv_n;
            if (nslots == 1) agree_1x1 = r.agree;
            if (r.agree > best_agree) best_agree = r.agree;
            results.push_back(std::move(r));
        }

        const Result* chosen = nullptr;
        for (const Result& r : results) {
            if (r.agree < best_agree - 0.03f) continue;
            if (r.px * r.py > 1 && r.agree < agree_1x1 + 0.08f) continue;
            chosen = &r;
            break;
        }
        if (!chosen && !results.empty()) chosen = &results.front();

        if (chosen) {
            px_ = chosen->px;
            py_ = chosen->py;
            slots_ = chosen->slots;
            if (slots_.size() == 1 && slots_[0].tile != 0) {
                fallback_tile_ = slots_[0].tile;
                fallback_art_ = slots_[0].art;
            }
            fill_empty_slots();
        }

        // If no periodic pattern fits well and the biome uses several varied
        // ground tiles, fall back to weighted deterministic spatial hashing.
        if (px_ == 1 && py_ == 1 && agree_1x1 < 0.75f) {
            std::unordered_map<std::uint16_t, std::pair<int, std::int32_t>> freq;
            for (const GroundPatternSample& s : samples) {
                auto& entry = freq[s.tile];
                if (entry.first == 0) entry.second = s.art;
                ++entry.first;
            }
            struct WeightedTile {
                std::uint16_t tile;
                std::int32_t art;
                int count;
            };
            std::vector<WeightedTile> ranked;
            ranked.reserve(freq.size());
            const int min_count = std::max(2, static_cast<int>(samples.size()) / 40);
            for (const auto& [t, info] : freq) {
                if (info.first >= min_count) ranked.push_back({t, info.second, info.first});
            }
            std::sort(ranked.begin(), ranked.end(), [](const WeightedTile& a, const WeightedTile& b) {
                return a.count != b.count ? a.count > b.count : a.tile < b.tile;
            });
            if (ranked.size() >= 2) {
                const std::size_t keep = std::min<std::size_t>(ranked.size(), 16);
                for (std::size_t i = 0; i < keep; ++i) {
                    total_weight_ += ranked[i].count;
                    weighted_.push_back({ranked[i].tile, ranked[i].art, total_weight_});
                }
            }
        }
    }

    // Leaves out the tiles that should not repeat: the nearest of the others takes the place of
    // each. Where that would be more than one of `share`, so this ground looks.
    template <typename Odd>
    void leave_out(Odd odd, std::size_t share = 3) {
        const auto count = std::count_if(slots_.begin(), slots_.end(), [&](const Slot& s) { return odd(s.tile); });
        if (share * static_cast<std::size_t>(count) > slots_.size()) return;
        for (Slot& s : slots_) {
            if (odd(s.tile)) s = {};
        }
        fill_empty_slots();
    }

    int period_x() const { return px_; }
    int period_y() const { return py_; }
    bool valid() const { return fallback_tile_ != 0 || !slots_.empty(); }

    std::uint16_t tile_at(int wx, int wy) const {
        if (!weighted_.empty()) return pick_weighted(wx, wy).tile;
        const Slot& s = slots_[static_cast<std::size_t>(emod(wy, py_) * px_ + emod(wx, px_))];
        return s.tile ? s.tile : fallback_tile_;
    }

    // None before build(): a level of a room can lack any floor to read one from.
    std::int32_t art_at(int wx, int wy) const {
        if (!weighted_.empty()) return pick_weighted(wx, wy).art;
        if (slots_.empty()) return -1;
        const Slot& s = slots_[static_cast<std::size_t>(emod(wy, py_) * px_ + emod(wx, px_))];
        return s.art >= 0 ? s.art : fallback_art_;
    }

private:
    struct Slot {
        std::uint16_t tile = 0;
        std::int32_t art = -1;
    };
    struct WeightedSlot {
        std::uint16_t tile = 0;
        std::int32_t art = -1;
        int cum_weight = 0;
    };

    // An unobserved slot is as the nearest filled one.
    void fill_empty_slots() {
        for (int sy = 0; sy < py_; ++sy) {
            for (int sx = 0; sx < px_; ++sx) {
                Slot& dst = slots_[static_cast<std::size_t>(sy * px_ + sx)];
                if (dst.tile != 0) continue;
                int best_d = 1000000;
                Slot repl{fallback_tile_, fallback_art_};
                for (int oy = 0; oy < py_; ++oy) {
                    for (int ox = 0; ox < px_; ++ox) {
                        const Slot& cand = slots_[static_cast<std::size_t>(oy * px_ + ox)];
                        if (cand.tile == 0) continue;
                        const int dx = std::min(std::abs(ox - sx), px_ - std::abs(ox - sx));
                        const int dy = std::min(std::abs(oy - sy), py_ - std::abs(oy - sy));
                        if (dx + dy >= best_d) continue;
                        best_d = dx + dy;
                        repl = cand;
                    }
                }
                dst = repl;
            }
        }
    }

    static int emod(int v, int m) {
        const int r = v % m;
        return r < 0 ? r + m : r;
    }

    const WeightedSlot& pick_weighted(int wx, int wy) const {
        std::uint32_t h = static_cast<std::uint32_t>(wx) * 0x9E3779B1u ^
                          static_cast<std::uint32_t>(wy) * 0x85EBCA77u;
        h ^= h >> 16;
        h *= 0x7FEB352Du;
        h ^= h >> 15;
        const int target = static_cast<int>(h % static_cast<std::uint32_t>(total_weight_));
        for (const WeightedSlot& w : weighted_) {
            if (target < w.cum_weight) return w;
        }
        return weighted_.back();
    }

    int px_ = 1;
    int py_ = 1;
    std::uint16_t fallback_tile_ = 0;
    std::int32_t fallback_art_ = -1;
    std::vector<Slot> slots_;
    std::vector<WeightedSlot> weighted_;
    int total_weight_ = 0;
};

}  // namespace log2v
