#pragma once

#include <algorithm>
#include <vector>

#include "assets/Signature.h"
#include "gba/Decode.h"

namespace log2v {

struct PictureMask {
    std::uint64_t key = 0;
    float cx = 0, cy = 0;
};

// The silhouette survives palette fades, tile renumbering and changes in the layers behind it.
inline PictureMask picture_mask(const FrameSnapshot& snapshot, const BgLayer& layer) {
    if (!layer.enabled || layer.blended || !layer.filled || layer.scroll_x || layer.scroll_y) return {};
    int left = kScreenWidth, top = kScreenHeight, right = 0, bottom = 0;
    for (int y = 0; y < kScreenHeight; y += 8) {
        for (int x = 0; x < kScreenWidth; x += 8) {
            if (!layer.entries[y / 8 * kMapTiles + x / 8]) continue;
            left = std::min(left, x);
            top = std::min(top, y);
            right = std::max(right, x + 8);
            bottom = std::max(bottom, y + 8);
        }
    }
    if (right <= left || bottom <= top) return {};
    const int w = right - left, h = bottom - top;
    std::vector<std::uint8_t> mask(w * h * 4);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const auto e = layer.entries[(top + y) / 8 * kMapTiles + (left + x) / 8];
            if (bg_tile_pixel_opaque(snapshot.vram.data(), layer.char_base, layer.color256, e, x % 8, y % 8)) {
                mask[(y * w + x) * 4 + 3] = 255;
            }
        }
    }
    const auto key = pixel_signature(mask.data(), w, h);
    return {key, left + w * 0.5f, top + h * 0.5f};
}

}  // namespace log2v
