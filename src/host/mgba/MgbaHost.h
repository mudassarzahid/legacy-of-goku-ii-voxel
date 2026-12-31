// mGBA host: owns the emulated GBA and turns it into FrameSnapshots.
//
// This is the only place in the tree that sees mGBA types. The public surface
// is plain C++ so the renderer never depends on the emulator.
#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "gba/FrameSnapshot.h"
#include "host/GuestLog.h"

struct mCore;
struct mAudioBuffer;

namespace log2v {

struct HostConfig {
    std::string rom_path;
    std::string bios_path;   // optional; HLE BIOS otherwise
    std::string save_path;   // .sav next to the ROM by default
    bool verbose = false;    // keep mGBA's console logging
};

class MgbaHost {
public:
    MgbaHost() = default;
    ~MgbaHost();
    MgbaHost(const MgbaHost&) = delete;
    MgbaHost& operator=(const MgbaHost&) = delete;

    bool init(const HostConfig& config, std::string* error);
    void shutdown();

    void run_frame();
    // Off: frames run without a picture, framebuffer() keeps the last one drawn.
    void draw_frames(bool on);
    // The machine shows nothing but black: all colours are, or the screen is blanked.
    bool dark();

    // Copies VRAM/OAM/palette/registers into the snapshot. Call once per
    // frame after run_frame().
    void capture_snapshot();

    const FrameSnapshot& snapshot() const { return snapshot_; }
    const std::uint32_t* framebuffer() const { return pixels_.data(); }  // XBGR8888

    unsigned audio_sample_rate() const;
    std::size_t read_audio(std::int16_t* out, std::size_t max_frames);

    bool save_state(const std::string& path);
    bool load_state(const std::string& path);
    // The same raw mGBA state, in memory. It holds neither the save data nor
    // the cartridge image: pair it with save_bytes() for a checkpoint.
    std::vector<std::uint8_t> state_bytes() const;
    bool load_state_bytes(const std::vector<std::uint8_t>& state);

    // The cartridge save (EEPROM) as the game currently sees it.
    std::vector<std::uint8_t> save_bytes() const;
    // Runs on a private copy of `save`: the game's writes never reach a file.
    bool use_save_bytes(const std::vector<std::uint8_t>& save);

    // Every later change to the guest is reported to `log` (null: none).
    // While one is attached, run_frame() also captures the snapshot (the
    // next capture_snapshot() is then free) to fingerprint the frame.
    void set_log(GuestLog* log) { log_ = log; }

    // CRC-32 of the cartridge image as loaded, before any patch: which ROM
    // a recording belongs to (ALFE 204142E1).
    std::uint32_t rom_crc32() const { return rom_crc32_; }

    // The words patch_rom32 has changed and not yet put back: a save state
    // does not hold them. set_rom_patches() restores every patched word, then
    // applies `patches` (address, value).
    using RomPatch = std::pair<std::uint32_t, std::uint32_t>;
    std::vector<RomPatch> rom_patches() const;
    void set_rom_patches(const std::vector<RomPatch>& patches);

    void set_keys(std::uint32_t keys) { keys_ = keys; }

    // Overwrites a word of the in-memory ROM image (for src/app/AreaWarp.cpp);
    // snapshot().rom stays pristine because mGBA copies its buffer on first write.
    void patch_rom32(std::uint32_t address, std::uint32_t value);

    // Reads a 32-bit word directly from work RAM without taking a snapshot.
    std::uint32_t read_ram32(std::uint32_t address) const;
    // Writes a word into work RAM (EWRAM or IWRAM) for smooth 360-degree field
    // movement and projectile aiming (src/app/WalkSteer.cpp).
    void write_ram32(std::uint32_t address, std::uint32_t value);

    std::string game_code() const;
    std::string game_title() const;
    bool is_known_rom() const;  // ALFE (USA) or ALFP (Europe)

private:
    void* block_ptr(const char* name, std::size_t* size);

    struct mCore* core_ = nullptr;
    FrameSnapshot snapshot_;
    std::vector<std::uint8_t> cartridge_;  // as loaded, for snapshot().rom
    std::vector<std::uint32_t> pixels_;
    std::uint32_t keys_ = 0;
    GuestLog* log_ = nullptr;
    bool snapshot_current_ = false;  // snapshot_ matches current core state
    std::uint32_t rom_crc32_ = 0;
    std::map<std::uint32_t, RomPatch> rom_patches_;  // address -> (original, current)
    std::string game_code_;
    std::string game_title_;
    bool initialized_ = false;
};

}  // namespace log2v
