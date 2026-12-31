#include "replay/ReplayRecorder.h"

#if defined(_WIN32)
#include <process.h>
#else
#include <unistd.h>
#endif

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <utility>

#include "core/Path.h"
#include "host/mgba/MgbaHost.h"

namespace log2v {
namespace {

namespace fs = std::filesystem;

long process_id() {
#if defined(_WIN32)
    return static_cast<long>(_getpid());
#else
    return static_cast<long>(getpid());
#endif
}

std::uint64_t tree_bytes(const fs::path& path) {
    std::error_code ec;
    if (fs::is_regular_file(path, ec)) return fs::file_size(path, ec);
    std::uint64_t total = 0;
    for (const fs::directory_entry& e : fs::recursive_directory_iterator(path, ec)) {
        if (e.is_regular_file(ec)) total += e.file_size(ec);
    }
    return total;
}

std::string read_line(const std::string& path) {
    std::ifstream in(fs_path(path));
    std::string line;
    std::getline(in, line);
    return line;
}

}  // namespace

ReplayLimits replay_limits_from(const char* spec) {
    ReplayLimits limits;
    if (!spec) return limits;
    const std::string text = spec;
    std::size_t at = 0;
    while (at < text.size()) {
        const std::size_t end = text.find(',', at);
        const std::string item = text.substr(at, end == std::string::npos ? std::string::npos : end - at);
        const std::size_t eq = item.find('=');
        if (eq != std::string::npos) {
            const std::string key = item.substr(0, eq);
            const std::uint64_t value = std::strtoull(item.c_str() + eq + 1, nullptr, 10);
            if (value > 0) {
                if (key == "segment") limits.segment_frames = value;
                if (key == "keep") limits.keep_frames = value;
                if (key == "dense") limits.dense_frames = value;
                if (key == "sparse") limits.sparse_frames = value;
                if (key == "bytes") limits.session_bytes = value;
                if (key == "others") limits.other_sessions_bytes = value;
            }
        }
        if (end == std::string::npos) break;
        at = end + 1;
    }
    return limits;
}

ReplayRecorder::~ReplayRecorder() { stop(); }

bool ReplayRecorder::start(const std::string& root, MgbaHost& host, const std::string& args, std::string* error,
                           const ReplayLimits& limits) {
    stop();
    limits_ = limits;
    char stamp[32], started[32];
    const std::time_t now = std::time(nullptr);
    std::strftime(stamp, sizeof stamp, "%Y%m%d-%H%M%S", std::localtime(&now));
    std::strftime(started, sizeof started, "%Y-%m-%d %H:%M:%S", std::localtime(&now));
    const std::string name = std::string(stamp) + "-" + std::to_string(process_id());
    dir_ = root + "/" + name;
    std::error_code ec;
    fs::create_directories(fs_path(dir_), ec);
    SessionInfo info;
    info.rom_code = host.game_code();
    info.rom_crc32 = host.rom_crc32();
    info.started = started;
    info.previous = read_line(root + "/last-session");
    info.args = args;
    if (ec || !write_session_info(dir_ + "/session.ini", info)) {
        if (error) *error = "cannot write " + dir_;
        dir_.clear();
        return false;
    }
    if (std::FILE* f = open_file(root + "/last-session", "w")) {
        std::fprintf(f, "%s\n", name.c_str());
        std::fclose(f);
    }

    stopping_ = false;
    have_view_ = false;
    steering_ = false;
    closed_.clear();
    frames_ = 0;
    next_seq_ = 0;
    worker_ = std::thread([this] { worker_main(); });
    post([this, root, name] { prune_other_sessions(root, name); });
    host_ = &host;
    open_segment(false);
    host.set_log(this);
    return true;
}

void ReplayRecorder::stop() {
    if (host_) {
        host_->set_log(nullptr);
        close_segment();
        host_ = nullptr;
    }
    if (worker_.joinable()) {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            stopping_ = true;
        }
        wake_.notify_one();
        worker_.join();
    }
}

void ReplayRecorder::record(const GuestOp& op) {
    if (!host_) return;
    if (op.kind == GuestOpKind::LoadState) {
        // Playback enters what follows only through the loaded machine.
        if (guest_ops_ == 0) {
            --next_seq_;  // nothing ran after the last cut: retake that checkpoint
            open_segment(true);
        } else {
            close_segment();
            open_segment(true);
        }
        return;
    }
    encode_op(op, steering_, &body_);
    ++op_count_;
    ++guest_ops_;
    if (op.kind != GuestOpKind::Frame) return;
    ++frames_;
    if (++segment_frames_ >= limits_.segment_frames) {
        close_segment();
        open_segment(false);
    }
}

void ReplayRecorder::intent(const IntentRecord& intent) {
    if (!host_) return;
    encode_intent(intent, &body_);
    ++op_count_;
}

void ReplayRecorder::view(const ViewRecord& view) {
    if (!host_ || (have_view_ && view == view_)) return;
    view_ = view;
    have_view_ = true;
    encode_view(view, &body_);
    ++op_count_;
}

void ReplayRecorder::open_segment(bool load_cut) {
    header_ = {next_seq_++, frames_, load_cut};
    body_.clear();
    op_count_ = 0;
    guest_ops_ = 0;
    segment_frames_ = 0;
    // Playback can enter here, so the segment says which camera is in use.
    if (have_view_) {
        encode_view(view_, &body_);
        ++op_count_;
    }
    Checkpoint checkpoint;
    checkpoint.seq = header_.seq;
    checkpoint.frame = frames_;
    checkpoint.load_cut = load_cut;
    checkpoint.state = host_->state_bytes();
    checkpoint.save = host_->save_bytes();
    checkpoint.rom_patches = host_->rom_patches();
    checkpoint_bytes_ = checkpoint.state.size() + checkpoint.save.size();
    post([this, checkpoint = std::move(checkpoint)] {
        if (!write_checkpoint(dir_ + "/" + checkpoint_name(checkpoint.seq), checkpoint)) {
            std::fprintf(stderr, "[replay] cannot write checkpoint %u\n", checkpoint.seq);
        }
    });
}

void ReplayRecorder::close_segment() {
    Closed closed{header_, segment_frames_, 0, checkpoint_bytes_};
    std::vector<std::uint8_t> file = encode_segment(header_, body_, op_count_);
    closed.segment_bytes = file.size();
    body_.clear();
    op_count_ = 0;
    post([this, closed, file = std::move(file)] {
        const std::string path = dir_ + "/" + segment_name(closed.header.seq);
        const std::string tmp = path + ".tmp";
        std::FILE* f = open_file(tmp, "wb");
        const bool ok = f && std::fwrite(file.data(), 1, file.size(), f) == file.size();
        if (f) std::fclose(f);
        std::error_code ec;
        if (ok) fs::rename(fs_path(tmp), fs_path(path), ec);
        if (!ok || ec) std::fprintf(stderr, "[replay] cannot write %s\n", path.c_str());
        retain(closed);
    });
}

void ReplayRecorder::post(std::function<void()> job) {
    {
        std::lock_guard<std::mutex> lock(mutex_);
        jobs_.push_back(std::move(job));
    }
    wake_.notify_one();
}

void ReplayRecorder::worker_main() {
    for (;;) {
        std::function<void()> job;
        {
            std::unique_lock<std::mutex> lock(mutex_);
            wake_.wait(lock, [this] { return stopping_ || !jobs_.empty(); });
            if (jobs_.empty()) return;  // stopping, and everything is written
            job = std::move(jobs_.front());
            jobs_.pop_front();
        }
        job();
    }
}

void ReplayRecorder::retain(Closed closed) {
    closed_.push_back(closed);
    const std::uint64_t latest = closed.header.first_frame + closed.frames;

    // Older than the dense window: one checkpoint per sparse bucket. Load
    // cuts are the only way into their segments, and the first entry is
    // where playback starts: both stay.
    std::uint64_t kept_bucket = ~0ull;
    for (std::size_t i = 0; i < closed_.size(); ++i) {
        Closed& c = closed_[i];
        if (c.checkpoint_bytes == 0) continue;
        const std::uint64_t bucket = c.header.first_frame / limits_.sparse_frames;
        const bool old = c.header.first_frame + limits_.dense_frames < latest;
        if (i > 0 && old && !c.header.load_cut && bucket == kept_bucket) {
            std::error_code ec;
            fs::remove_all(fs_path(dir_ + "/" + checkpoint_name(c.header.seq)), ec);
            c.checkpoint_bytes = 0;
            continue;
        }
        kept_bucket = bucket;
    }

    // Playback must start at a checkpoint: drop whole prefixes up to one.
    auto next_checkpoint = [this](std::size_t from) {
        for (std::size_t k = from; k < closed_.size(); ++k) {
            if (closed_[k].checkpoint_bytes > 0) return k;
        }
        return closed_.size();
    };
    std::size_t drop = 0;
    for (std::size_t k = next_checkpoint(1); k < closed_.size(); k = next_checkpoint(k + 1)) {
        if (closed_[k].header.first_frame + limits_.keep_frames > latest) break;
        drop = k;
    }
    drop_front(drop);
    auto total = [this] {
        std::uint64_t bytes = 0;
        for (const Closed& c : closed_) bytes += c.segment_bytes + c.checkpoint_bytes;
        return bytes;
    };
    while (total() > limits_.session_bytes) {
        const std::size_t k = next_checkpoint(1);
        if (k >= closed_.size()) break;
        drop_front(k);
    }
}

void ReplayRecorder::drop_front(std::size_t count) {
    std::error_code ec;
    for (std::size_t i = 0; i < count && i < closed_.size(); ++i) {
        fs::remove(fs_path(dir_ + "/" + segment_name(closed_[i].header.seq)), ec);
        fs::remove_all(fs_path(dir_ + "/" + checkpoint_name(closed_[i].header.seq)), ec);
    }
    closed_.erase(closed_.begin(), closed_.begin() + static_cast<long>(std::min(count, closed_.size())));
}

void ReplayRecorder::prune_other_sessions(const std::string& root, const std::string& keep) {
    std::error_code ec;
    std::vector<std::pair<std::string, std::uint64_t>> sessions;
    for (const fs::directory_entry& e : fs::directory_iterator(fs_path(root), ec)) {
        const std::string name = utf8_string(e.path().filename());
        if (!e.is_directory(ec) || name == keep || !fs::exists(e.path() / "session.ini", ec)) continue;
        sessions.emplace_back(name, tree_bytes(e.path()));
    }
    std::sort(sessions.begin(), sessions.end());  // names start with the time: oldest first
    std::uint64_t total = 0;
    for (const auto& s : sessions) total += s.second;
    for (const auto& [name, bytes] : sessions) {
        if (total <= limits_.other_sessions_bytes) break;
        fs::remove_all(fs_path(root + "/" + name), ec);
        total -= bytes;
    }
}

}  // namespace log2v
