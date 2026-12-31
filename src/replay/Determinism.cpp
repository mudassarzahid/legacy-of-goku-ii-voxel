// Measures whether a fresh mGBA core reproduces every frame from the same
// starting state, save bytes, and guest ops (docs/decisions.md, AGENTS.md rule 8).
#include "replay/Determinism.h"

#include "core/Path.h"

#include <zlib.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include "app/AppInternal.h"
#include "app/WalkSteer.h"
#include "gba/Decode.h"
#include "gba/SnapshotHash.h"
#include "host/GuestLog.h"
#include "host/mgba/MgbaHost.h"
#include "input/GbaKeys.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

using Clock = std::chrono::steady_clock;

// Off-axis by default, so the D-pad walks diagonally and WalkSteer writes the
// player's fixed-point position into EWRAM: the op the replay must carry.
constexpr float kDefaultProbeYaw = 30.0f;
constexpr int kDefaultProbeFrames = 3600;

struct OpRecorder final : GuestLog {
    std::vector<GuestOp> ops;
    void record(const GuestOp& op) override { ops.push_back(op); }
};

struct MachineImage {
    std::vector<std::uint8_t> state;
    std::vector<std::uint8_t> save;
};

struct Checkpoint {
    MachineImage image;
    std::size_t op_index = 0;
    int frame = -1;
};

struct SteeredRun {
    std::vector<std::uint64_t> fingerprints;
    std::vector<std::uint32_t> keys;  // per frame, as the guest got them
    std::vector<GuestOp> ops;
    Checkpoint checkpoint;
    double hash_ms_total = 0.0, hash_ms_max = 0.0;
    int camera_relative_frames = 0;
    int non_field_frames = 0;    // fades, loads, menus, dialogue
    int area_changes = 0;        // the run crossed into another area this often
};

bool read_file(const std::string& path, std::vector<std::uint8_t>* out) {
    std::FILE* f = open_file(path, "rb");
    if (!f) return false;
    std::fseek(f, 0, SEEK_END);
    const long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    out->assign(size > 0 ? static_cast<std::size_t>(size) : 0u, 0);
    const bool ok = size > 0 && std::fread(out->data(), 1, out->size(), f) == out->size();
    std::fclose(f);
    return ok;
}

// A fresh core on the same ROM, standing in `image`. The save is a private
// in-memory copy: nothing this probe does reaches a .sav file.
bool open_core(MgbaHost& host, const AppOptions& options, const MachineImage& image) {
    HostConfig config;
    config.rom_path = options.rom_path;
    config.bios_path = options.bios_path;
    config.verbose = options.verbose;
    std::string error;
    if (!host.init(config, &error)) return false;
    if (!host.use_save_bytes(image.save)) {
        std::fprintf(stderr, "[determinism] could not attach the save image\n");
        return false;
    }
    if (!host.load_state_bytes(image.state)) {
        std::fprintf(stderr, "[determinism] the core refused the start state\n");
        return false;
    }
    return true;
}

// The app's own frame step (AppLoop.cpp step_game, AppCapture.cpp run_headless_capture),
// without rendering: the camera is fixed, so the input yaw is too.
SteeredRun run_steered(MgbaHost& host, const AppOptions& options, float yaw, int frames,
                       int checkpoint_frame,
                       const std::vector<std::pair<int, std::uint32_t>>& presses) {
    SteeredRun run;
    OpRecorder recorder;
    host.set_log(&recorder);
    WorldMap world;
    WalkSteer steer;
    host.capture_snapshot();
    Scene scene = decode_frame(host);
    world.update(scene);
    std::uint64_t area = world.area();
    for (int frame = 0; frame < frames; ++frame) {
        if (frame == checkpoint_frame) {
            run.checkpoint = {{host.state_bytes(), host.save_bytes()}, recorder.ops.size(), frame};
        }
        std::uint32_t keys = 0;
        for (const auto& press : presses) {
            if (frame >= press.first && frame < press.first + options.press_hold) keys |= press.second;
        }
        MoveIntent intent;
        if (camera_relative(scene, true)) {
            intent = camera_relative_intent(keys, yaw, kDpad);
            ++run.camera_relative_frames;
        }
        const std::uint32_t guest_keys = steer.keys(keys, intent, scene);
        host.set_keys(guest_keys);
        steer.pre_step(host, scene, intent);
        host.run_frame();
        host.capture_snapshot();
        const auto t0 = Clock::now();
        run.fingerprints.push_back(snapshot_fingerprint(host.snapshot()));
        const double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        run.hash_ms_total += ms;
        run.hash_ms_max = std::max(run.hash_ms_max, ms);
        run.keys.push_back(guest_keys);
        scene = decode_frame(host);
        world.update(scene);
        steer.post_step(host, scene, world, camera_relative(scene, true));
        if (!scene.field) ++run.non_field_frames;
        if (world.area() != area) {
            area = world.area();
            ++run.area_changes;
        }
    }
    host.set_log(nullptr);
    run.ops = std::move(recorder.ops);
    return run;
}

// Exact replay: the recorded ops alone drive the guest; no steer code runs.
// With `same_value`, marks (by op index) the EWRAM writes that stored the
// word the guest already held: replaying them changes nothing.
std::vector<std::uint64_t> replay_ops(MgbaHost& host, const std::vector<GuestOp>& ops,
                                      std::size_t from, int* load_states,
                                      std::vector<bool>* same_value = nullptr) {
    std::vector<std::uint64_t> fingerprints;
    std::vector<std::pair<std::uint32_t, std::uint32_t>> step_writes;  // from the last capture
    if (same_value) same_value->assign(ops.size(), false);
    host.capture_snapshot();
    for (std::size_t i = from; i < ops.size(); ++i) {
        const GuestOp& op = ops[i];
        switch (op.kind) {
            case GuestOpKind::Frame:
                host.set_keys(op.value);
                host.run_frame();
                host.capture_snapshot();
                fingerprints.push_back(snapshot_fingerprint(host.snapshot()));
                step_writes.clear();
                break;
            case GuestOpKind::Ram32:
                if (same_value) {
                    const std::uint32_t at = op.address - 0x02000000u;
                    std::uint32_t held = 0;
                    std::memcpy(&held, host.snapshot().ewram.data() + at, sizeof held);
                    for (const auto& [address, value] : step_writes) {
                        if (address == op.address) held = value;
                    }
                    (*same_value)[i] = held == op.value;
                    step_writes.emplace_back(op.address, op.value);
                }
                host.write_ram32(op.address, op.value);
                break;
            case GuestOpKind::Rom32: host.patch_rom32(op.address, op.value); break;
            case GuestOpKind::LoadState: ++*load_states; break;
        }
    }
    return fingerprints;
}

// The first frame (counted from the run's start) where `got`, which starts
// at frame `offset`, differs from `want`; -1 when none does.
int first_divergence(const std::vector<std::uint64_t>& want, const std::vector<std::uint64_t>& got,
                     int offset, int* differing) {
    const std::size_t expected = want.size() - static_cast<std::size_t>(offset);
    int first = -1;
    *differing = 0;
    for (std::size_t i = 0; i < expected; ++i) {
        if (i >= got.size() || got[i] != want[i + static_cast<std::size_t>(offset)]) {
            if (first < 0) first = offset + static_cast<int>(i);
            ++*differing;
        }
    }
    return first;
}

// Compares `got` with `want` from frame `offset` on; prints and returns
// whether they agree on every frame.
bool compare(const char* name, const std::vector<std::uint64_t>& want,
             const std::vector<std::uint64_t>& got, int offset) {
    const std::size_t expected = want.size() - static_cast<std::size_t>(offset);
    int differing = 0;
    const int first = first_divergence(want, got, offset, &differing);
    if (got.size() != expected) {
        std::printf("[determinism] %-34s FAIL: %zu frames, expected %zu\n", name, got.size(), expected);
        return false;
    }
    if (differing == 0) {
        std::printf("[determinism] %-34s ok   (%zu frames from frame %d)\n", name, expected, offset);
        return true;
    }
    std::printf("[determinism] %-34s FAIL: first divergence at frame %d, %d of %zu frames differ\n",
                name, first, differing, expected);
    return false;
}

void report_checkpoint_cost(MgbaHost& host) {
    const auto t0 = Clock::now();
    const std::vector<std::uint8_t> state = host.state_bytes();
    const auto t1 = Clock::now();
    const std::vector<std::uint8_t> save = host.save_bytes();
    const auto t2 = Clock::now();
    uLongf packed_size = compressBound(static_cast<uLong>(state.size()));
    std::vector<Bytef> packed(packed_size);
    const int z = compress2(packed.data(), &packed_size, state.data(), static_cast<uLong>(state.size()), 1);
    const auto t3 = Clock::now();
    auto ms = [](Clock::time_point a, Clock::time_point b) {
        return std::chrono::duration<double, std::milli>(b - a).count();
    };
    std::printf("[determinism] checkpoint: state %zu B in %.3f ms, save %zu B in %.3f ms;"
                " state zlib-1 %lu B in %.2f ms%s\n",
                state.size(), ms(t0, t1), save.size(), ms(t1, t2),
                static_cast<unsigned long>(packed_size), ms(t2, t3), z == Z_OK ? "" : " (zlib failed)");
}

bool write_fingerprints(const std::string& path, const SteeredRun& run) {
    std::error_code ec;
    const std::filesystem::path parent = fs_path(path).parent_path();
    if (!parent.empty()) std::filesystem::create_directories(parent, ec);
    std::FILE* f = open_file(path, "w");
    if (!f) return false;
    std::fputs("frame\tfingerprint\tkeys\n", f);
    for (std::size_t i = 0; i < run.fingerprints.size(); ++i) {
        std::fprintf(f, "%zu\t%016llx\t%03x\n", i, static_cast<unsigned long long>(run.fingerprints[i]),
                     run.keys[i]);
    }
    return std::fclose(f) == 0;
}

}  // namespace

int run_determinism(const AppOptions& options) {
    if (options.resume_dir.empty()) {
        std::fprintf(stderr, "[determinism] needs --resume DIR (a saved state.ss, and game.sav if any)\n");
        return 2;
    }
    MachineImage start;
    if (!read_file(options.resume_dir + "/state.ss", &start.state)) {
        std::fprintf(stderr, "[determinism] no state.ss in %s\n", options.resume_dir.c_str());
        return 2;
    }
    if (!read_file(options.resume_dir + "/game.sav", &start.save)) start.save.clear();

    const int frames = options.frames_set && options.capture_frames > 0 ? options.capture_frames
                                                                         : kDefaultProbeFrames;
    const float yaw = options.yaw_set ? options.camera_yaw : kDefaultProbeYaw;
    const int half = frames / 2;
    const auto presses = parse_press_spec(options.press_spec);
    std::printf("[determinism] %s from %s: %d frames, yaw %.1f, %zu presses held %d frames, save %zu B\n",
                options.rom_path.c_str(), options.resume_dir.c_str(), frames, yaw, presses.size(),
                options.press_hold, start.save.size());

    // A: the reference run, with a checkpoint taken halfway.
    SteeredRun recorded;
    {
        MgbaHost host;
        if (!open_core(host, options, start)) return 2;
        recorded = run_steered(host, options, yaw, frames, half, presses);
        report_checkpoint_cost(host);
    }
    int frame_ops = 0, ewram_ops = 0, rom_ops = 0, load_ops = 0;
    for (const GuestOp& op : recorded.ops) {
        switch (op.kind) {
            case GuestOpKind::Frame: ++frame_ops; break;
            case GuestOpKind::Ram32: ++ewram_ops; break;
            case GuestOpKind::Rom32: ++rom_ops; break;
            case GuestOpKind::LoadState: ++load_ops; break;
        }
    }
    std::printf("[determinism] recorded %d frames (%d steerable, %d not field, %d area changes), %d EWRAM writes,"
                " %d ROM patches, %d loads; fingerprint mean %.3f ms, max %.3f ms\n",
                frame_ops, recorded.camera_relative_frames, recorded.non_field_frames, recorded.area_changes,
                ewram_ops, rom_ops, load_ops,
                recorded.hash_ms_total / std::max(1, frame_ops), recorded.hash_ms_max);
    if (ewram_ops == 0) {
        std::printf("[determinism] warning: no EWRAM writes, so WalkSteer's walk was not exercised;"
                    " start from a field state and hold a direction off-axis\n");
    }
    if (!options.determinism_path.empty()) {
        if (!write_fingerprints(options.determinism_path, recorded)) {
            std::fprintf(stderr, "[determinism] could not write %s\n", options.determinism_path.c_str());
            return 2;
        }
        std::printf("[determinism] fingerprints -> %s\n", options.determinism_path.c_str());
    }

    bool all = true;
    std::vector<bool> same_value;  // per op: an EWRAM write of the word already there
    {  // B: the same steered run on a fresh core (no checkpoint taken this time).
        MgbaHost host;
        if (!open_core(host, options, start)) return 2;
        const SteeredRun again = run_steered(host, options, yaw, frames, -1, presses);
        all &= compare("steered again", recorded.fingerprints, again.fingerprints, 0);
        if (again.ops != recorded.ops) {
            std::printf("[determinism] %-34s FAIL: the steer produced different guest ops\n", "steered again (ops)");
            all = false;
        }
    }
    {  // C: exact replay of the recorded ops from the start.
        MgbaHost host;
        if (!open_core(host, options, start)) return 2;
        int loads = 0;
        all &= compare("replay ops from start", recorded.fingerprints,
                       replay_ops(host, recorded.ops, 0, &loads, &same_value), 0);
        // E: the halfway checkpoint loaded into this used core, as playback
        // does when it crosses a LoadState: nothing of the run may leak through.
        if (recorded.checkpoint.frame >= 0) {
            const bool loaded = host.use_save_bytes(recorded.checkpoint.image.save) &&
                                host.load_state_bytes(recorded.checkpoint.image.state);
            if (!loaded) {
                std::printf("[determinism] %-34s FAIL: the used core refused the checkpoint\n",
                            "checkpoint into a used core");
                all = false;
            } else {
                all &= compare("checkpoint into a used core", recorded.fingerprints,
                               replay_ops(host, recorded.ops, recorded.checkpoint.op_index, &loads),
                               recorded.checkpoint.frame);
            }
        }
    }
    if (recorded.checkpoint.frame >= 0) {  // D: exact replay from the halfway checkpoint.
        MgbaHost host;
        if (!open_core(host, options, recorded.checkpoint.image)) return 2;
        int loads = 0;
        all &= compare("replay ops from checkpoint", recorded.fingerprints,
                       replay_ops(host, recorded.ops, recorded.checkpoint.op_index, &loads),
                       recorded.checkpoint.frame);
    }
    const auto redundant = std::count(same_value.begin(), same_value.end(), true);
    std::printf("[determinism] %ld of %d EWRAM writes stored the word already there\n",
                static_cast<long>(redundant), ewram_ops);
    if (ewram_ops > 0) {
        // Control: the same replay minus one EWRAM write must diverge, or the
        // fingerprint cannot see what the ops carry and every "ok" is blind.
        // Not every write matters (the game can overwrite a word before it
        // reads it), so up to eight writes spread over the run are tried.
        std::vector<std::size_t> writes;
        for (std::size_t i = 0; i < recorded.ops.size(); ++i) {
            if (recorded.ops[i].kind == GuestOpKind::Ram32) writes.push_back(i);
        }
        constexpr std::size_t kTries = 8;
        int no_effect = 0, first = -1, at = -1;
        for (std::size_t k = 0; k < kTries && first < 0; ++k) {
            const std::size_t victim = writes[writes.size() * (2 * k + 1) / (2 * kTries)];
            if (k > 0 && victim == writes[writes.size() * (2 * k - 1) / (2 * kTries)]) continue;
            std::vector<GuestOp> dropped = recorded.ops;
            const auto victim_at = dropped.begin() + static_cast<long>(victim);
            at = static_cast<int>(std::count_if(dropped.begin(), victim_at,
                                                [](const GuestOp& op) { return op.kind == GuestOpKind::Frame; }));
            dropped.erase(victim_at);
            MgbaHost host;
            if (!open_core(host, options, start)) return 2;
            int loads = 0, differing = 0;
            first = first_divergence(recorded.fingerprints, replay_ops(host, dropped, 0, &loads), 0, &differing);
            if (first < 0) {
                ++no_effect;
                // A store the same frame step writes over again is dead by construction.
                bool overwritten = false;
                for (std::size_t i = victim + 1;
                     i < recorded.ops.size() && recorded.ops[i].kind != GuestOpKind::Frame; ++i) {
                    overwritten |= recorded.ops[i].kind == GuestOpKind::Ram32 &&
                                   recorded.ops[i].address == recorded.ops[victim].address;
                }
                std::printf("[determinism]   control: the write to %08x before frame %d had no effect%s%s\n",
                            recorded.ops[victim].address, at,
                            overwritten ? " (written again before that frame ran)" : "",
                            same_value[victim] ? " (it stored the word already there)" : "");
            }
        }
        if (first < 0) {
            std::printf("[determinism] %-34s FAIL: dropping any of %d EWRAM writes changed nothing\n",
                        "control (one write dropped)", no_effect);
            all = false;
        } else {
            std::printf("[determinism] %-34s ok   (diverges at frame %d, write dropped before frame %d;"
                        " %d tried before had no effect)\n",
                        "control (one write dropped)", first, at, no_effect);
        }
    }
    std::printf("[determinism] %s\n", all ? "PASS: every run reproduced every frame" : "FAIL");
    return all ? 0 : 1;
}

}  // namespace log2v
