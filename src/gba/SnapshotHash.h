// Computes a fingerprint over FrameSnapshot IO registers and RAM (VRAM, OAM,
// palette, IWRAM, EWRAM). Excludes the cartridge; ROM patches log via host/GuestLog.h.
#pragma once

#include <cstdint>

#include "core/Hash.h"
#include "gba/FrameSnapshot.h"

namespace log2v {

inline std::uint64_t snapshot_fingerprint(const FrameSnapshot& s) {
    std::uint16_t io[3 + 4 * 3] = {s.dispcnt, s.bldcnt, s.bldalpha};
    for (int bg = 0; bg < 4; ++bg) {
        io[3 + bg * 3] = s.bg[bg].cnt;
        io[4 + bg * 3] = s.bg[bg].hofs;
        io[5 + bg * 3] = s.bg[bg].vofs;
    }
    std::uint64_t h = hash_bytes(io, sizeof io);
    h = hash_bytes(s.vram.data(), s.vram.size(), h);
    h = hash_bytes(s.oam.data(), s.oam.size(), h);
    h = hash_bytes(s.palette.data(), s.palette.size(), h);
    h = hash_bytes(s.iwram.data(), s.iwram.size(), h);
    return hash_bytes(s.ewram.data(), s.ewram.size(), h);
}

}  // namespace log2v
