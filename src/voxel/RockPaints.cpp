#include "voxel/RockPaints.h"

#include <algorithm>
#include <cstdlib>

#include "voxel/CliffMesh.h"

namespace log2v {

float RockPaints::light_of(std::uint32_t rgb) {
    return static_cast<float>((rgb & 0xFFu) * 77 + (rgb >> 8 & 0xFFu) * 150 + (rgb >> 16 & 0xFFu) * 29) / 65280.0f;
}

std::uint8_t RockPaints::stands_out(float light) {
    constexpr float kDark = 0.2f, kLight = 0.58f;
    return static_cast<std::uint8_t>(255.0f * std::clamp((light - kDark) / (kLight - kDark), 0.0f, 1.0f));
}

std::uint8_t RockPaints::of(std::uint32_t rgb) {
    if (rgb == last_rgb_) return last_;
    last_rgb_ = rgb;
    const auto [it, fresh] = index_.try_emplace(rgb, static_cast<int>(paints_->size()) + 1);
    if (fresh) {
        if (paints_->size() < CliffField::kMaxPaints) paints_->push_back(rgb);
        else it->second = nearest(rgb) + 1;
    }
    return last_ = static_cast<std::uint8_t>(it->second);
}

int RockPaints::nearest(std::uint32_t rgb) const {
    int best = 0, best_far = 1 << 30;
    for (std::size_t k = 0; k < paints_->size(); ++k) {
        int far = 0;
        for (const int s : {0, 8, 16}) {
            const int d = static_cast<int>(((*paints_)[k] >> s) & 0xFFu) - static_cast<int>((rgb >> s) & 0xFFu);
            far += d * d;
        }
        if (far < best_far) {
            best_far = far;
            best = static_cast<int>(k);
        }
    }
    return best;
}

std::vector<std::uint8_t> RockPaints::relief_of(const std::vector<std::uint8_t>& picture, int w, bool wraps, const std::vector<std::uint32_t>& paints) {
    const int h = w > 0 ? static_cast<int>(picture.size()) / w : 0;
    std::vector<std::uint8_t> out(picture.size(), 0);
    for (int z = 0; z < h; ++z) {
        for (int x = 0; x < w; ++x) {
            float sum = 0.0f, weight = 0.0f;
            for (int dz = -kSoft; dz <= kSoft; ++dz) {
                for (int dx = -kSoft; dx <= kSoft; ++dx) {
                    const int nx = wraps ? (x + dx + w) % w : x + dx, nz = wraps ? (z + dz + h) % h : z + dz;
                    if (nx < 0 || nz < 0 || nx >= w || nz >= h) continue;
                    const std::uint8_t paint = picture[static_cast<std::size_t>(nz * w + nx)];
                    if (paint == 0) continue;
                    const auto near = static_cast<float>((kSoft + 1 - std::abs(dx)) * (kSoft + 1 - std::abs(dz)));
                    sum += near * light_of(paints[paint - 1u]);
                    weight += near;
                }
            }
            if (weight > 0.0f) out[static_cast<std::size_t>(z * w + x)] = stands_out(sum / weight);
        }
    }
    return out;
}

}  // namespace log2v
