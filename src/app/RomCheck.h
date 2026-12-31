// Validates user-supplied GBA ROM files by SHA-1 and GBA header, and stores
// the accepted path in the per-user rom.ini file.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace log2v {

inline constexpr std::uint64_t kExpectedRomSize = 8ull * 1024ull * 1024ull;
inline constexpr const char* kSha1Usa = "18e0715dec419f3501c301511530d2edcd590f8b";
inline constexpr const char* kSha1Europe = "db36ff52fcd63f753f9d66439aa3d2216701c326";

enum class RomStatus {
    AcceptedUsa,
    AcceptedEurope,
    ModifiedAllowed,  // GBA header says ALFE or ALFP, but SHA-1 or size differs
    ZipUnsupported,
    OtherGame,
    WrongSize,
    InvalidFile,
    Missing,
};

struct RomVerdict {
    RomStatus status = RomStatus::InvalidFile;
    std::string path;
    std::string game_code;
    std::string game_title;
    std::string sha1;
    std::uint64_t size = 0;
    std::string summary;
    std::string detail;

    bool accepted() const {
        return status == RomStatus::AcceptedUsa || status == RomStatus::AcceptedEurope;
    }
    bool can_play_anyway() const { return status == RomStatus::ModifiedAllowed; }
};

struct RememberedRom {
    std::string path;
    bool allow_unverified = false;
    std::string unverified_sha1;
};

RomVerdict classify_rom(const std::string& path, const std::uint8_t* head, std::size_t head_size,
                        std::uint64_t total_size, const std::string& sha1_hex);
RomVerdict check_rom_file(const std::string& path);

bool load_remembered_rom(const std::string& ini_path, RememberedRom* out);
bool save_remembered_rom(const std::string& ini_path, const RememberedRom& rom);

}  // namespace log2v
