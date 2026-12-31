// The colours of a map's painted rock, and how far its stones stand out of a wall.
#pragma once

#include <cstdint>
#include <unordered_map>
#include <vector>

namespace log2v {

class RockPaints {
public:
    // `paints`: CliffField::paints, which it adds to.
    explicit RockPaints(std::vector<std::uint32_t>* paints) : paints_(paints) {}

    // A colour as an entry of them, counted from 1; the nearest one where they are full.
    std::uint8_t of(std::uint32_t rgb);

    static float light_of(std::uint32_t rgb);  // 0..1
    // What is painted light stands out, what lies in the dark between lies back: 0..255.
    static std::uint8_t stands_out(float light);
    // The same of each pixel of a picture (entries of `paints` + 1, 0: none), by the light round it,
    // so that stones are round; `wraps`: it goes on over its own edges.
    static constexpr int kSoft = 2;  // px round one that count
    static std::vector<std::uint8_t> relief_of(const std::vector<std::uint8_t>& picture, int w, bool wraps, const std::vector<std::uint32_t>& paints);

private:
    int nearest(std::uint32_t rgb) const;

    std::vector<std::uint32_t>* paints_;
    std::unordered_map<std::uint32_t, int> index_;
    std::uint32_t last_rgb_ = 0;
    std::uint8_t last_ = 0;
};

}  // namespace log2v
