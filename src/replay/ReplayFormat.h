// On-disk replay sessions (docs/decisions.md):
//   replays/<session>/session.ini     ROM code + CRC-32, start time, argv, previous session
//   replays/<session>/seg-NNNNNN.rec  guest ops, Intent, and View records (<= kSegmentFrames)
//   replays/<session>/ckpt-NNNNNN/    state.ss, game.sav, rom_patches.tsv, checkpoint.ini
// Checkpoints double as --resume directories; load_cut segments must enter via their own checkpoint.
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "host/GuestLog.h"

namespace log2v {

constexpr std::uint64_t kSegmentFrames = 600;  // default: 10 s per segment and per dense checkpoint

// The play loop's input for one steered frame, before WalkSteer.
struct IntentRecord {
    std::uint32_t keys = 0;  // GBA keys as pressed (screen-relative D-pad)
    float input_yaw = 0.0f;  // the camera yaw the D-pad walks relative to
    bool walk_relative = false;
    bool voxel = false;
    bool operator==(const IntentRecord&) const = default;
};

// The camera that drew the frames that follow (the renderer's active camera,
// so the auto camera's turns are in it too).
struct ViewRecord {
    float yaw = 0.0f, pitch = 45.0f, distance = 200.0f;
    float hour = -1.0f;  // outdoor solar hour in force
    bool voxel = true;
    bool follow = false;
    bool operator==(const ViewRecord&) const = default;
};

enum class ReplayOpKind : std::uint8_t { Guest, Intent, View };
struct ReplayOp {
    ReplayOpKind kind = ReplayOpKind::Guest;
    GuestOp guest;
    bool steer = false;  // an EWRAM write WalkSteer made
    IntentRecord intent;
    ViewRecord view;
};

struct SegmentHeader {
    std::uint32_t seq = 0;
    std::uint64_t first_frame = 0;  // frames the session ran before this segment's first op
    bool load_cut = false;          // starts right after a state load: enter only via its checkpoint
};

// Append one op to a segment body.
void encode_op(const GuestOp& op, bool steer, std::vector<std::uint8_t>* out);
void encode_intent(const IntentRecord& intent, std::vector<std::uint8_t>* out);
void encode_view(const ViewRecord& view, std::vector<std::uint8_t>* out);
// A complete segment file: header + ops.
std::vector<std::uint8_t> encode_segment(const SegmentHeader& header, const std::vector<std::uint8_t>& body,
                                         std::uint32_t op_count);
bool read_segment(const std::string& path, SegmentHeader* header, std::vector<ReplayOp>* ops,
                  std::string* error);

struct Checkpoint {
    std::uint32_t seq = 0;
    std::uint64_t frame = 0;
    bool load_cut = false;
    std::vector<std::uint8_t> state;
    std::vector<std::uint8_t> save;
    std::vector<std::pair<std::uint32_t, std::uint32_t>> rom_patches;
};
bool write_checkpoint(const std::string& dir, const Checkpoint& checkpoint);
bool read_checkpoint(const std::string& dir, Checkpoint* checkpoint, std::string* error);

struct SessionInfo {
    std::string rom_code;
    std::uint32_t rom_crc32 = 0;
    std::string started;   // local time, YYYY-MM-DD HH:MM:SS
    std::string previous;  // the session this one resumed from (Cmd+R), if any
    std::string args;      // the command line, for a person reading it
};
bool write_session_info(const std::string& path, const SessionInfo& info);
bool read_session_info(const std::string& path, SessionInfo* info);

std::string segment_name(std::uint32_t seq);     // seg-000042.rec
std::string checkpoint_name(std::uint32_t seq);  // ckpt-000042

// Segments and checkpoints present in a session directory, in sequence order.
struct SessionEntry {
    SegmentHeader header;
    std::string segment_path;
    std::string checkpoint_dir;  // empty: no checkpoint kept for this segment
};
std::vector<SessionEntry> list_session(const std::string& dir);

}  // namespace log2v
