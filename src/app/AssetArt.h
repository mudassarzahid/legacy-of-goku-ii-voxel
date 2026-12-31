#pragma once

#include <string>
#include <vector>

namespace log2v {

// Find a ROM BG footprint by pixel signatures.
// Each query is: minimum votes, inclusive crop x0 y0 x1 y1, then repeated
// signature dx dy triples relative to the crop's anchor. An optional prefix
// "frame N" or "light N" selects the animation frame and source layer.
int run_asset_art(const std::string& rom_path, const std::string& out_path,
                  const std::vector<std::string>& queries);

}  // namespace log2v
