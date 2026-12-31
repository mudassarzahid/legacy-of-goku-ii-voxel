// Drives a host through a recorded session via its guest ops alone (docs/decisions.md).
// Verifies every frame against its recorded fingerprint and stops on mismatch
// unless re-steering with the current WalkSteer.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "app/App.h"
#include "replay/ReplayFormat.h"

namespace log2v {

class MgbaHost;

class ReplayPlayer {
public:
    enum class Step { Frame, End, Diverged, Error };

    // Reads the session; playback will start at the last checkpoint at or
    // before `from_frame` (the session's first one if there is none).
    bool open(const std::string& session_dir, std::uint64_t from_frame, std::string* error);
    // Checks the ROM and puts `host` in the starting checkpoint.
    bool start(MgbaHost& host, std::string* error);
    // Re-steer mode: skips recorded steer writes and calls `before_frame` for
    // frame keys; caller runs post_step when last_frame_steered(). Mismatches
    // are counted without halting playback.
    using SteerFrame = std::function<std::uint32_t(MgbaHost& host, const IntentRecord& intent)>;
    void set_resteer(SteerFrame before_frame) { resteer_ = std::move(before_frame); }
    bool resteering() const { return static_cast<bool>(resteer_); }

    // Applies ops up to and including the next frame, then compares the
    // machine with the recording.
    Step step(MgbaHost& host);

    bool last_frame_steered() const { return steered_; }
    const IntentRecord& last_intent() const { return intent_; }
    // The camera the player had for the last frame (has_view(): one was recorded).
    bool has_view() const { return have_view_; }
    const ViewRecord& view() const { return view_; }
    // Re-steer: the first frame that differed and how many did.
    bool differed() const { return differed_ > 0; }
    std::uint64_t first_difference() const { return first_difference_; }
    std::uint64_t differences() const { return differed_; }

    const SessionInfo& info() const { return info_; }
    std::uint64_t start_frame() const { return start_frame_; }
    std::uint64_t end_frame() const { return end_frame_; }  // one past the last recorded frame
    // The session frame the last Frame step ran (valid after one).
    std::uint64_t frame() const { return next_frame_ - 1; }
    std::uint64_t expected_fingerprint() const { return expected_; }
    std::uint64_t actual_fingerprint() const { return actual_; }
    const std::string& error() const { return error_; }

    // Writes the diverged machine (state.ss, game.sav, rom_patches.tsv,
    // divergence.txt) as a --resume directory.
    bool write_divergence(MgbaHost& host, const std::string& dir) const;

private:
    bool load_segment(MgbaHost& host, std::size_t index, bool enter_checkpoint);

    std::string dir_;
    SessionInfo info_;
    std::vector<SessionEntry> entries_;
    std::size_t first_entry_ = 0;
    std::size_t entry_ = 0;
    std::vector<ReplayOp> ops_;
    std::size_t op_ = 0;
    std::uint64_t start_frame_ = 0, end_frame_ = 0, next_frame_ = 0;
    std::uint64_t expected_ = 0, actual_ = 0;
    std::string error_;
    SteerFrame resteer_;
    bool have_intent_ = false, steered_ = false, have_view_ = false;
    IntentRecord intent_;
    ViewRecord view_;
    std::uint64_t differed_ = 0, first_difference_ = 0;
};

// The candidate whose CRC-32 is the one `session_dir` was recorded with,
// else an empty string.
std::string rom_for_session(const std::string& session_dir, const std::vector<std::string>& candidates);

// Headless replay verification of `options.replay_dir` over [--from, --to].
// Returns 0 on match (or --resteer), 1 on divergence (writes
// <session>/divergence-<frame>/), 2 on error.
int run_replay_verify(const AppOptions& options);

}  // namespace log2v
