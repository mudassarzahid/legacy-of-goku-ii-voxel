#include "voxel/RockTexture.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <limits>
#include <unordered_set>
#include <utility>

namespace log2v {
namespace {

constexpr int kWidth = 256, kHeight = 160;

// Pieces are cut as large as the map has some variety of.
struct Cut {
    int size = 0, overlap = 0;  // px
    int step() const { return size - overlap; }
};
constexpr std::array<Cut, 4> kCuts{{{24, 8}, {20, 4}, {16, 6}, {12, 4}}};  // steps of 16, 16, 10, 8
constexpr std::size_t kVaried = 600;  // different pieces that look like no pattern
constexpr std::size_t kFewest = 40;
// The sides of cliffs that lie in the shade are painted dark, and walls get their shade from
// the sun. Of the rock that faces the viewer half is darker than this (of 255).
constexpr int kInShade = 88;

std::uint32_t scramble(std::uint32_t v) {
    v ^= v >> 16u;
    v *= 0x7feb352du;
    v ^= v >> 15u;
    v *= 0x846ca68bu;
    return v ^ v >> 16u;
}

class Quilt {
public:
    explicit Quilt(const RockSource& source) : from_(source) {}

    RockTexture grow(bool any) {
        if (!find_places(true, kVaried, 1) && (!any || (!find_places(true, kFewest, kCuts.size()) && !find_places(false, 1, kCuts.size())))) return {};
        const int step = cut_.step(), across = kWidth / step, down = kHeight / step;
        out_.w = across * step;
        out_.h = down * step;
        out_.paint.assign(static_cast<std::size_t>(out_.w) * static_cast<std::size_t>(out_.h), 0);
        for (int row = 0; row < down; ++row) {
            for (int column = 0; column < across; ++column) lay(column * step, row * step, static_cast<std::uint32_t>(row * across + column));
        }
        return std::move(out_);
    }

private:
    // Where a piece can be cut: rock all over, nearly all of it in the colours of rock, and
    // in the light if asked. The game lays the same tiles again and again, so of places that
    // show the same only one counts. True if one of the first `cuts` sizes has enough.
    bool find_places(bool lit, std::size_t enough, std::size_t cuts) {
        constexpr int kStep = 2;  // px from one place to the next
        for (std::size_t c = 0; c < cuts; ++c) {
            cut_ = kCuts[c];
            places_.clear();
            std::unordered_set<std::uint64_t> shown;
            for (int cell = 0; cell < from_.w * from_.h; ++cell) {
                for (int p = 0; from_.rock[static_cast<std::size_t>(cell)] != 0 && p < 64; p += p % 8 + kStep < 8 ? kStep : 8 * kStep - p % 8) {
                    const int x = cell % from_.w * 8 + p % 8, y = cell / from_.w * 8 + p / 8;
                    if (!is_rock(x, y)) continue;
                    const int place = y * from_.w * 8 + x;
                    int light = 0;
                    const std::uint64_t picture = look(place, &light);
                    if ((!lit || light >= kInShade) && shown.insert(picture).second) places_.push_back(place);
                }
            }
            if (places_.size() >= enough) return true;
        }
        return false;
    }
    bool is_rock(int x, int y) const {
        if (x + cut_.size > from_.w * 8 || y + cut_.size > from_.h * 8) return false;
        int stone = 0;
        for (int cy = y / 8; cy * 8 < y + cut_.size; ++cy) {
            for (int cx = x / 8; cx * 8 < x + cut_.size; ++cx) {
                // The part of the cell the piece covers.
                const int left = std::max(0, x - cx * 8), right = std::min(8, x + cut_.size - cx * 8);
                const int top = std::max(0, y - cy * 8), bottom = std::min(8, y + cut_.size - cy * 8);
                const std::uint64_t row = (0xFFull >> (8 - right + left)) << left;
                std::uint64_t part = 0;
                for (int r = top; r < bottom; ++r) part |= row << (8 * r);
                const auto i = static_cast<std::size_t>(cy * from_.w + cx);
                if ((from_.rock[i] & part) != part) return false;
                stone += std::popcount(from_.stone[i] & part);
            }
        }
        const int all = cut_.size * cut_.size;
        return (all - stone) * from_.others <= all;
    }
    // What a place shows, by a few of its pixels, and how light those are.
    std::uint64_t look(int place, int* light) const {
        constexpr int kLooks = 6;  // a side
        std::uint64_t hash = 14695981039346656037ull;
        int sum = 0;
        for (int k = 0; k < kLooks * kLooks; ++k) {
            const std::uint8_t paint = source(place, (k % kLooks * cut_.size + k / kLooks) / kLooks, (k / kLooks * cut_.size + k % kLooks) / kLooks);
            hash = (hash ^ paint) * 1099511628211ull;
            sum += from_.light[paint - 1u];
        }
        *light = sum / (kLooks * kLooks);
        return hash;
    }

    std::uint8_t source(int place, int x, int y) const { return (*from_.paint)[static_cast<std::size_t>(place + y * from_.w * 8 + x)]; }
    // The texture goes on over its own edges.
    std::uint8_t& laid(int x, int y) { return out_.paint[static_cast<std::size_t>(y % out_.h * out_.w + x % out_.w)]; }
    int apart(std::uint8_t a, std::uint8_t b) const {
        const int d = static_cast<int>(from_.light[a - 1u]) - static_cast<int>(from_.light[b - 1u]);
        return d * d;
    }

    // One piece, at (left, top): of a few hundred one that fits about as well as the best,
    // which would always be the one that lies there in the picture.
    void lay(int left, int top, std::uint32_t seed) {
        constexpr std::size_t kTries = 200;
        constexpr int kLoose = 4;  // a quarter worse
        struct Laid {
            int offset = 0, light = 0;
        };
        std::vector<Laid> round;  // every second pixel of what is laid there
        for (int y = 0; y < cut_.size; ++y) {
            for (int x = y % 2; x < cut_.size; x += 2) {
                if (const std::uint8_t there = laid(left + x, top + y); there != 0) round.push_back({y * from_.w * 8 + x, from_.light[there - 1u]});
            }
        }
        const std::size_t tries = std::min(kTries, places_.size());
        const std::uint32_t first = scramble(seed * 2654435761u + 77u);
        std::vector<std::pair<int, int>> fits;  // how badly, and the place
        int least = std::numeric_limits<int>::max() / 2;
        for (std::size_t k = 0; k < tries; ++k) {
            const int place = places_[tries == places_.size() ? k : scramble(first + static_cast<std::uint32_t>(k)) % places_.size()];
            const int most = least + least / kLoose + 1;
            int fit = 0;
            for (std::size_t r = 0; r < round.size() && fit < most; ++r) {
                const int d = round[r].light - static_cast<int>(from_.light[(*from_.paint)[static_cast<std::size_t>(place + round[r].offset)] - 1u]);
                fit += d * d;
            }
            fits.emplace_back(fit, place);
            least = std::min(least, fit);
        }
        std::erase_if(fits, [&](const std::pair<int, int>& f) { return f.first > least + least / kLoose; });
        const int best = fits[scramble(first) % fits.size()].second;
        // What is laid stays on its side of the seams with it.
        std::vector<std::uint8_t> keep(static_cast<std::size_t>(cut_.size * cut_.size), 0);
        const int far = cut_.step();
        for (const auto& [along_x, near] : {std::pair{false, true}, std::pair{true, true}, std::pair{false, false}, std::pair{true, false}}) {
            if (is_laid(left, top, along_x, near ? 0 : far)) cut_seam(best, left, top, along_x, near, &keep);
        }
        for (int y = 0; y < cut_.size; ++y) {
            for (int x = 0; x < cut_.size; ++x) {
                std::uint8_t& there = laid(left + x, top + y);
                if (there == 0 || keep[static_cast<std::size_t>(y * cut_.size + x)] == 0) there = source(best, x, y);
            }
        }
    }

    // Whether the strip of a piece's overlap that begins so far in it holds something already.
    bool is_laid(int left, int top, bool along_x, int begin) {
        for (int k = 0; k < cut_.size; ++k) {
            for (int d = begin; d < begin + cut_.overlap; ++d) {
                if (laid(left + (along_x ? k : d), top + (along_x ? d : k)) == 0) return false;
            }
        }
        return true;
    }

    // The line down such a strip on which both differ least; what is laid on its outer
    // side is kept. `near`: the strip at the piece's left or upper edge, else at the other.
    void cut_seam(int place, int left, int top, bool along_x, bool near, std::vector<std::uint8_t>* keep) {
        const int size = cut_.size, wide = cut_.overlap;
        const auto inward = [&](int d) { return near ? d : size - 1 - d; };
        const auto x_of = [&](int k, int d) { return along_x ? k : inward(d); };
        const auto y_of = [&](int k, int d) { return along_x ? inward(d) : k; };
        std::array<std::array<int, 8>, 24> cost{};
        for (int k = 0; k < size; ++k) {
            for (int d = 0; d < wide; ++d) {
                int before = 0;
                if (k > 0) {
                    before = cost[static_cast<std::size_t>(k - 1)][static_cast<std::size_t>(d)];
                    if (d > 0) before = std::min(before, cost[static_cast<std::size_t>(k - 1)][static_cast<std::size_t>(d - 1)]);
                    if (d + 1 < wide) before = std::min(before, cost[static_cast<std::size_t>(k - 1)][static_cast<std::size_t>(d + 1)]);
                }
                cost[static_cast<std::size_t>(k)][static_cast<std::size_t>(d)] = before + apart(laid(left + x_of(k, d), top + y_of(k, d)), source(place, x_of(k, d), y_of(k, d)));
            }
        }
        const auto& last = cost[static_cast<std::size_t>(size - 1)];
        int seam = static_cast<int>(std::min_element(last.begin(), last.begin() + wide) - last.begin());
        for (int k = size - 1; k >= 0; --k) {
            for (int d = 0; d < seam; ++d) (*keep)[static_cast<std::size_t>(y_of(k, d) * size + x_of(k, d))] = 1;
            if (k == 0) break;
            const auto& row = cost[static_cast<std::size_t>(k - 1)];
            const int lo = std::max(0, seam - 1), hi = std::min(wide, seam + 2);
            seam = static_cast<int>(std::min_element(row.begin() + lo, row.begin() + hi) - row.begin());
        }
    }

    const RockSource& from_;
    RockTexture out_;
    Cut cut_;
    std::vector<int> places_;
};

}  // namespace

RockTexture grow_rock_texture(const RockSource& source, bool any) {
    if (!source.paint || source.w <= 0 || source.h <= 0) return {};
    return Quilt(source).grow(any);
}

}  // namespace log2v
