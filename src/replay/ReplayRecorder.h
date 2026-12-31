// Records a rolling window of guest ops and checkpoints (replay/ReplayFormat.h).
// Attaches to MgbaHost as its GuestLog; the simulation thread encodes ops and
// snapshots states (~0.05 ms) while a worker thread writes files and prunes old ones.
#pragma once

#include <condition_variable>
#include <cstdint>
#include <deque>
#include <functional>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "replay/ReplayFormat.h"
#include "host/GuestLog.h"

namespace log2v {

class MgbaHost;

struct ReplayLimits {
    std::uint64_t segment_frames = kSegmentFrames;
    std::uint64_t keep_frames = 60ull * 60 * 60;   // one hour of ops
    std::uint64_t dense_frames = 10ull * 60 * 60;  // every checkpoint of the last 10 minutes
    std::uint64_t sparse_frames = 60ull * 60;      // then one per minute
    std::uint64_t session_bytes = 256ull << 20;    // this session
    std::uint64_t other_sessions_bytes = 512ull << 20;  // earlier sessions in the same root
};

// LOG2V_REPLAY_LIMITS="segment=N,keep=N,dense=N,sparse=N,bytes=N,others=N"
// (frames, bytes; any subset) shrinks the limits to test cuts and retention.
ReplayLimits replay_limits_from(const char* spec);

class ReplayRecorder final : public GuestLog {
public:
    ReplayRecorder() = default;
    ~ReplayRecorder() override;
    ReplayRecorder(const ReplayRecorder&) = delete;
    ReplayRecorder& operator=(const ReplayRecorder&) = delete;

    // Starts a session under `root`, attaches to `host`, and saves the initial checkpoint.
    bool start(const std::string& root, MgbaHost& host, const std::string& args, std::string* error,
               const ReplayLimits& limits = {});
    // Writes what is pending, detaches, and waits for the worker.
    void stop();

    const std::string& session_dir() const { return dir_; }

    void record(const GuestOp& op) override;

    // The play loop's side (no-ops while not recording). `intent` comes right
    // before the frame's steer; EWRAM writes made while `steering(true)` are
    // tagged as the steer's. `view` is noted only when it changed.
    void intent(const IntentRecord& intent);
    void steering(bool on) { steering_ = on; }
    void view(const ViewRecord& view);

private:
    struct Closed {  // a written segment, as the worker's retention sees it
        SegmentHeader header;
        std::uint64_t frames = 0;
        std::uint64_t segment_bytes = 0;
        std::uint64_t checkpoint_bytes = 0;  // 0: none kept
    };

    void open_segment(bool load_cut);
    void close_segment();
    void post(std::function<void()> job);
    void worker_main();
    void retain(Closed closed);           // worker thread
    void drop_front(std::size_t count);   // worker thread
    void prune_other_sessions(const std::string& root, const std::string& keep);  // worker thread

    MgbaHost* host_ = nullptr;
    std::string dir_;
    ReplayLimits limits_;
    std::uint64_t frames_ = 0;

    SegmentHeader header_;
    std::vector<std::uint8_t> body_;
    std::uint32_t op_count_ = 0;
    std::uint64_t segment_frames_ = 0;
    std::uint64_t checkpoint_bytes_ = 0;
    std::uint32_t next_seq_ = 0;
    std::uint32_t guest_ops_ = 0;  // this segment's, without intent/view notes
    bool steering_ = false;
    bool have_view_ = false;
    ViewRecord view_;

    std::thread worker_;
    std::mutex mutex_;
    std::condition_variable wake_;
    std::deque<std::function<void()>> jobs_;
    bool stopping_ = false;
    std::vector<Closed> closed_;  // worker thread only
};

}  // namespace log2v
