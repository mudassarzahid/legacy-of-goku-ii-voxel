#include "replay/ReplayPlayer.h"

#include "core/Path.h"

#include <zlib.h>

#include <chrono>
#include <cstdio>
#include <fstream>

#include "app/AppInternal.h"
#include "app/WalkSteer.h"
#include "gba/Decode.h"
#include "gba/SnapshotHash.h"
#include "host/mgba/MgbaHost.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

std::uint64_t count_frames(const std::vector<ReplayOp>& ops) {
    std::uint64_t frames = 0;
    for (const ReplayOp& op : ops) {
        frames += op.kind == ReplayOpKind::Guest && op.guest.kind == GuestOpKind::Frame ? 1u : 0u;
    }
    return frames;
}

}  // namespace

bool ReplayPlayer::open(const std::string& session_dir, std::uint64_t from_frame, std::string* error) {
    auto fail = [&](const std::string& why) {
        if (error) *error = why;
        return false;
    };
    dir_ = session_dir;
    if (!read_session_info(dir_ + "/session.ini", &info_)) return fail("no replay session in " + dir_);
    entries_ = list_session(dir_);
    if (entries_.empty()) return fail("no segments in " + dir_);
    std::vector<ReplayOp> last;
    SegmentHeader header;
    std::string why;
    if (!read_segment(entries_.back().segment_path, &header, &last, &why)) return fail(why);
    end_frame_ = header.first_frame + count_frames(last);

    bool found = false;
    for (std::size_t i = 0; i < entries_.size(); ++i) {
        if (entries_[i].checkpoint_dir.empty()) continue;
        if (!found || entries_[i].header.first_frame <= from_frame) {
            first_entry_ = i;
            found = true;
        }
        if (entries_[i].header.first_frame > from_frame) break;
    }
    if (!found) return fail("no checkpoint in " + dir_);
    start_frame_ = entries_[first_entry_].header.first_frame;
    return true;
}

bool ReplayPlayer::start(MgbaHost& host, std::string* error) {
    if (host.rom_crc32() != info_.rom_crc32) {
        char why[160];
        std::snprintf(why, sizeof why, "recorded with %s (CRC-32 %08X), not this ROM (%s, %08X): pass --rom",
                      info_.rom_code.c_str(), info_.rom_crc32, host.game_code().c_str(), host.rom_crc32());
        if (error) *error = why;
        return false;
    }
    if (!load_segment(host, first_entry_, true)) {
        if (error) *error = error_;
        return false;
    }
    return true;
}

bool ReplayPlayer::load_segment(MgbaHost& host, std::size_t index, bool enter_checkpoint) {
    const SessionEntry& entry = entries_[index];
    SegmentHeader header;
    if (!read_segment(entry.segment_path, &header, &ops_, &error_)) return false;
    if (enter_checkpoint || header.load_cut) {
        if (entry.checkpoint_dir.empty()) {
            error_ = entry.segment_path + ": starts after a state load, but its checkpoint is gone";
            return false;
        }
        Checkpoint checkpoint;
        if (!read_checkpoint(entry.checkpoint_dir, &checkpoint, &error_)) return false;
        if (!host.use_save_bytes(checkpoint.save) || !host.load_state_bytes(checkpoint.state)) {
            error_ = entry.checkpoint_dir + ": the core refused the checkpoint";
            return false;
        }
        host.set_rom_patches(checkpoint.rom_patches);
        next_frame_ = header.first_frame;
    } else if (header.first_frame != next_frame_) {
        char why[160];
        std::snprintf(why, sizeof why, "%s: starts at frame %llu, the session is at %llu (a gap)",
                      entry.segment_path.c_str(), static_cast<unsigned long long>(header.first_frame),
                      static_cast<unsigned long long>(next_frame_));
        error_ = why;
        return false;
    }
    entry_ = index;
    op_ = 0;
    return true;
}

ReplayPlayer::Step ReplayPlayer::step(MgbaHost& host) {
    for (;;) {
        if (op_ >= ops_.size()) {
            if (entry_ + 1 >= entries_.size()) return Step::End;
            if (!load_segment(host, entry_ + 1, false)) return Step::Error;
            continue;
        }
        const ReplayOp& entry = ops_[op_++];
        if (entry.kind == ReplayOpKind::View) {
            view_ = entry.view;
            have_view_ = true;
            continue;
        }
        if (entry.kind == ReplayOpKind::Intent) {
            intent_ = entry.intent;
            have_intent_ = true;
            continue;
        }
        const GuestOp& op = entry.guest;
        const bool resteer = resteer_ && have_intent_;
        switch (op.kind) {
            case GuestOpKind::Ram32:
                // The current steer makes its own writes (in before_frame and
                // the caller's post_step).
                if (!(entry.steer && resteer_)) host.write_ram32(op.address, op.value);
                break;
            case GuestOpKind::Rom32: host.patch_rom32(op.address, op.value); break;
            case GuestOpKind::LoadState: break;  // a load cut starts its own segment
            case GuestOpKind::Frame: {
                host.set_keys(resteer ? resteer_(host, intent_) : op.value);
                steered_ = have_intent_;
                have_intent_ = false;
                host.run_frame();
                host.capture_snapshot();
                expected_ = op.fingerprint;
                actual_ = snapshot_fingerprint(host.snapshot());
                ++next_frame_;
                if (actual_ == expected_) return Step::Frame;
                if (differed_++ == 0) first_difference_ = frame();
                return resteer_ ? Step::Frame : Step::Diverged;
            }
        }
    }
}

bool ReplayPlayer::write_divergence(MgbaHost& host, const std::string& dir) const {
    Checkpoint here;
    here.frame = frame();
    here.state = host.state_bytes();
    here.save = host.save_bytes();
    here.rom_patches = host.rom_patches();
    if (!write_checkpoint(dir, here)) return false;
    std::FILE* f = open_file(dir + "/divergence.txt", "w");
    if (!f) return false;
    std::fprintf(f, "session=%s\nframe=%llu\nexpected=%016llx\nactual=%016llx\n", dir_.c_str(),
                 static_cast<unsigned long long>(frame()), static_cast<unsigned long long>(expected_),
                 static_cast<unsigned long long>(actual_));
    return std::fclose(f) == 0;
}

std::string rom_for_session(const std::string& session_dir, const std::vector<std::string>& candidates) {
    SessionInfo info;
    if (!read_session_info(session_dir + "/session.ini", &info)) return {};
    for (const std::string& path : candidates) {
        std::ifstream in(fs_path(path), std::ios::binary);
        if (!in) continue;
        uLong crc = crc32(0L, Z_NULL, 0);
        std::vector<char> buffer(1 << 16);
        while (in.read(buffer.data(), static_cast<std::streamsize>(buffer.size())) || in.gcount() > 0) {
            crc = crc32(crc, reinterpret_cast<const Bytef*>(buffer.data()), static_cast<uInt>(in.gcount()));
        }
        if (static_cast<std::uint32_t>(crc) == info.rom_crc32) return path;
    }
    return {};
}

int run_replay_verify(const AppOptions& options) {
    ReplayPlayer player;
    std::string error;
    const std::uint64_t from = options.replay_from >= 0 ? static_cast<std::uint64_t>(options.replay_from) : 0u;
    if (!player.open(options.replay_dir, from, &error)) {
        std::fprintf(stderr, "[replay] %s\n", error.c_str());
        return 2;
    }
    MgbaHost host;
    HostConfig config;
    config.rom_path = options.rom_path;
    config.bios_path = options.bios_path;
    config.verbose = options.verbose;
    if (!host.init(config, &error) || !player.start(host, &error)) {
        std::fprintf(stderr, "[replay] %s\n", error.c_str());
        return 2;
    }
    const std::uint64_t to = options.replay_to >= 0 ? static_cast<std::uint64_t>(options.replay_to) + 1
                                                    : player.end_frame();
    std::printf("[replay] %s (%s, started %s): frames %llu..%llu of %llu, from the checkpoint at %llu\n",
                options.replay_dir.c_str(), player.info().rom_code.c_str(), player.info().started.c_str(),
                static_cast<unsigned long long>(from), static_cast<unsigned long long>(to - 1),
                static_cast<unsigned long long>(player.end_frame()),
                static_cast<unsigned long long>(player.start_frame()));
    // Re-steer needs what the steer reads: the decoded frame and the world.
    WorldMap world;
    WalkSteer steer;
    Scene scene;
    if (options.replay_resteer) {
        host.capture_snapshot();
        scene = decode_frame(host);
        world.update(scene);
        resteer_with(player, steer, scene);
    }
    const auto t0 = std::chrono::steady_clock::now();
    std::uint64_t played = 0;
    for (;;) {
        const ReplayPlayer::Step step = player.step(host);
        if (options.replay_resteer && step == ReplayPlayer::Step::Frame) {
            scene = decode_frame(host);
            world.update(scene);
            resteer_after(player, steer, host, scene, world);
        }
        if (step == ReplayPlayer::Step::End) break;
        if (step == ReplayPlayer::Step::Error) {
            std::fprintf(stderr, "[replay] %s\n", player.error().c_str());
            return 2;
        }
        ++played;
        if (step == ReplayPlayer::Step::Diverged) {
            const std::string dir =
                options.replay_dir + "/divergence-" + std::to_string(static_cast<unsigned long long>(player.frame()));
            const bool written = player.write_divergence(host, dir);
            std::printf("[replay] DIVERGED at frame %llu: fingerprint %016llx, recorded %016llx; machine %s %s\n",
                        static_cast<unsigned long long>(player.frame()),
                        static_cast<unsigned long long>(player.actual_fingerprint()),
                        static_cast<unsigned long long>(player.expected_fingerprint()),
                        written ? "->" : "could not be written to", dir.c_str());
            return 1;
        }
        if (player.frame() + 1 >= to) break;
    }
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (options.replay_resteer) {
        if (player.differed()) {
            std::printf("[replay] re-steered %llu frames: %llu differ from the recording, the first at frame %llu\n",
                        static_cast<unsigned long long>(played), static_cast<unsigned long long>(player.differences()),
                        static_cast<unsigned long long>(player.first_difference()));
        } else {
            std::printf("[replay] re-steered %llu frames: the current steer reproduces the recording exactly\n",
                        static_cast<unsigned long long>(played));
        }
        return 0;
    }
    std::printf("[replay] ok: %llu frames reproduced exactly (%.0f frames/s)\n",
                static_cast<unsigned long long>(played), seconds > 0.0 ? played / seconds : 0.0);
    return 0;
}

}  // namespace log2v
