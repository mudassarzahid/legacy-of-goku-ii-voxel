// Sink for every host mutation of the emulated guest (docs/decisions.md): frame
// keys, work-RAM writes (WalkSteer), ROM word patches (AreaWarp), and state loads.
// Replaying these ops from the same starting state reproduces the guest exactly.
#pragma once

#include <cstdint>

namespace log2v {

enum class GuestOpKind : std::uint8_t {
    Frame,      // one emulated frame ran; value = the GBA keys it ran with,
                // fingerprint = gba/SnapshotHash.h of the machine after it
    Ram32,    // address/value: a word written into work RAM
    Rom32,      // address/value: a word of the in-memory cartridge image replaced
    LoadState,  // a save state replaced the machine (value unused)
};

struct GuestOp {
    GuestOpKind kind = GuestOpKind::Frame;
    std::uint32_t address = 0;
    std::uint32_t value = 0;
    std::uint64_t fingerprint = 0;  // Frame only
    bool operator==(const GuestOp&) const = default;
};

class GuestLog {
public:
    virtual ~GuestLog() = default;
    virtual void record(const GuestOp& op) = 0;
};

}  // namespace log2v
