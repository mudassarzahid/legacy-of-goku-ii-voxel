#include "app/RomCheck.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>

#include "core/Path.h"
#include "core/Sha1.h"

namespace log2v {
namespace {

namespace fs = std::filesystem;

constexpr std::uint64_t kMaxHashSize = 64ull * 1024ull * 1024ull;

std::string lowercase(const std::string& text) {
    std::string out;
    out.reserve(text.size());
    for (const char ch : text) {
        out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(ch))));
    }
    return out;
}

std::string trim(const std::string& text) {
    const std::size_t begin = text.find_first_not_of(" \t\r\n");
    if (begin == std::string::npos) return {};
    const std::size_t end = text.find_last_not_of(" \t\r\n");
    return text.substr(begin, end - begin + 1);
}

bool ends_with_ci(const std::string& text, const char* suffix) {
    const std::string s = lowercase(text);
    const std::string suf = lowercase(suffix);
    return s.size() >= suf.size() && s.compare(s.size() - suf.size(), suf.size(), suf) == 0;
}

std::string format_size(std::uint64_t bytes) {
    char buf[64];
    if (bytes < 1024u) {
        std::snprintf(buf, sizeof(buf), "%llu B", static_cast<unsigned long long>(bytes));
    } else if (bytes < 1024u * 1024u) {
        std::snprintf(buf, sizeof(buf), "%.1f KB", static_cast<double>(bytes) / 1024.0);
    } else {
        std::snprintf(buf, sizeof(buf), "%.1f MB", static_cast<double>(bytes) / (1024.0 * 1024.0));
    }
    return buf;
}

bool has_zip_magic(const std::uint8_t* head, std::size_t size) {
    if (size < 4) return false;
    return head[0] == 'P' && head[1] == 'K' &&
           ((head[2] == 0x03 && head[3] == 0x04) || (head[2] == 0x05 && head[3] == 0x06) ||
            (head[2] == 0x07 && head[3] == 0x08));
}

bool zip_entry_is_gba(const std::uint8_t* head, std::size_t size) {
    if (size < 30 || head[0] != 'P' || head[1] != 'K' || head[2] != 0x03 || head[3] != 0x04) {
        return false;
    }
    const std::size_t name_len =
        static_cast<std::size_t>(head[26]) | (static_cast<std::size_t>(head[27]) << 8);
    if (name_len == 0 || 30 + name_len > size) return false;
    const std::string entry(reinterpret_cast<const char*>(head + 30), name_len);
    return ends_with_ci(entry, ".gba");
}

bool is_gba_code(const std::uint8_t* p) {
    for (int i = 0; i < 4; ++i) {
        const unsigned char c = p[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))) return false;
    }
    return true;
}

std::string read_gba_title(const std::uint8_t* p) {
    std::string title;
    for (int i = 0; i < 12; ++i) {
        const unsigned char c = p[i];
        if (c == 0) break;
        if (c >= 0x20 && c <= 0x7E) title.push_back(static_cast<char>(c));
    }
    return trim(title);
}

}  // namespace

RomVerdict classify_rom(const std::string& path, const std::uint8_t* head, std::size_t head_size,
                        std::uint64_t total_size, const std::string& sha1_hex) {
    RomVerdict out;
    out.path = path;
    out.size = total_size;
    out.sha1 = sha1_hex;

    if (has_zip_magic(head, head_size) || ends_with_ci(path, ".zip")) {
        out.status = RomStatus::ZipUnsupported;
        out.summary = zip_entry_is_gba(head, head_size)
                          ? "ZIP files are not supported, even with a .gba inside."
                          : "ZIP files are not supported.";
        out.detail = "Unzip the .gba file first, then drop or choose it here.";
        return out;
    }

    if (total_size == kExpectedRomSize && sha1_hex == kSha1Usa) {
        out.status = RomStatus::AcceptedUsa;
        out.game_code = "ALFE";
        out.game_title = head_size >= 0xAC ? read_gba_title(head + 0xA0) : "DBZ LEGACY 2";
        out.summary = "Accepted: The Legacy of Goku II (USA, ALFE).";
        out.detail = "SHA-1 matches the supported USA dump.";
        return out;
    }
    if (total_size == kExpectedRomSize && sha1_hex == kSha1Europe) {
        out.status = RomStatus::AcceptedEurope;
        out.game_code = "ALFP";
        out.game_title = head_size >= 0xAC ? read_gba_title(head + 0xA0) : "DBZ LEGACY 2";
        out.summary = "Accepted: The Legacy of Goku II (Europe, ALFP).";
        out.detail = "SHA-1 matches the supported Europe dump.";
        return out;
    }

    // GBA cartridge header: fixed 0x96 at 0xB2, title at 0xA0..0xAB, 4-char code at 0xAC..0xAF.
    if (head && head_size >= 0xC0 && head[0xB2] == 0x96 && is_gba_code(head + 0xAC)) {
        out.game_code.assign(reinterpret_cast<const char*>(head + 0xAC), 4);
        out.game_title = read_gba_title(head + 0xA0);

        if (out.game_code == "ALFE" || out.game_code == "ALFP") {
            out.status = RomStatus::ModifiedAllowed;
            const std::string region = out.game_code == "ALFE" ? "USA" : "Europe";
            if (total_size != kExpectedRomSize) {
                out.summary = "Modified " + out.game_code + " (" + region + ") dump: wrong size (" +
                              format_size(total_size) + ", expected 8.0 MB).";
            } else {
                out.summary = "Modified " + out.game_code + " (" + region +
                              ") dump: SHA-1 does not match the known release.";
            }
            out.detail = "Refused by default. Choose another file or click Play anyway.";
            return out;
        }

        out.status = RomStatus::OtherGame;
        if (!out.game_title.empty()) {
            out.summary = "Different GBA game: " + out.game_title + " (" + out.game_code + ").";
        } else {
            out.summary = "Different GBA game (code " + out.game_code + ").";
        }
        out.detail = "Expected The Legacy of Goku II: USA (ALFE) or Europe (ALFP).";
        return out;
    }

    if (total_size != kExpectedRomSize) {
        out.status = RomStatus::WrongSize;
        out.summary = "Wrong size (" + format_size(total_size) + ", expected 8.0 MB) and no GBA header.";
        out.detail = "Choose an uncompressed 8 MB .gba dump of The Legacy of Goku II.";
        return out;
    }

    out.status = RomStatus::InvalidFile;
    out.summary = "Not a GBA ROM (missing GBA header).";
    out.detail = "Choose an uncompressed .gba dump of The Legacy of Goku II.";
    return out;
}

RomVerdict check_rom_file(const std::string& path) {
    RomVerdict out;
    out.path = path;
    std::error_code ec;
    const fs::path p = fs_path(path);
    if (path.empty() || !fs::exists(p, ec)) {
        out.status = RomStatus::Missing;
        out.summary = "File not found.";
        out.detail = path;
        return out;
    }
    if (fs::is_directory(p, ec)) {
        out.status = RomStatus::InvalidFile;
        out.summary = "That is a folder, not a .gba file.";
        out.detail = "Drop or choose a single .gba ROM file.";
        return out;
    }
    const std::uint64_t total_size = fs::file_size(p, ec);
    if (ec) {
        out.status = RomStatus::InvalidFile;
        out.summary = "Could not read this file.";
        out.detail = path;
        return out;
    }

    std::FILE* f = open_file(path, "rb");
    if (!f) {
        out.status = RomStatus::InvalidFile;
        out.summary = "Could not open this file.";
        out.detail = path;
        return out;
    }

    std::uint8_t head[512]{};
    const std::size_t head_size = std::fread(head, 1, sizeof(head), f);
    if (std::ferror(f)) {
        std::fclose(f);
        out.status = RomStatus::InvalidFile;
        out.summary = "Could not read this file.";
        out.detail = path;
        return out;
    }

    // Avoid hashing multi-gigabyte non-ROM files if dropped by mistake.
    std::string digest;
    if (total_size <= kMaxHashSize) {
        Sha1 sha1;
        sha1.update(head, head_size);
        if (head_size == sizeof(head)) {
            std::uint8_t buf[65536];
            for (;;) {
                const std::size_t n = std::fread(buf, 1, sizeof(buf), f);
                if (n > 0) sha1.update(buf, n);
                if (n < sizeof(buf)) break;
            }
        }
        const bool read_error = std::ferror(f) != 0;
        std::fclose(f);
        if (read_error) {
            out.status = RomStatus::InvalidFile;
            out.summary = "Error reading this file.";
            out.detail = path;
            return out;
        }
        digest = sha1.finish_hex();
    } else {
        std::fclose(f);
    }

    return classify_rom(path, head, head_size, total_size, digest);
}

bool load_remembered_rom(const std::string& ini_path, RememberedRom* out) {
    if (!out || ini_path.empty()) return false;
    *out = RememberedRom{};
    std::ifstream in(fs_path(ini_path));
    if (!in) return false;
    std::string line;
    while (std::getline(in, line)) {
        const std::string text = trim(line);
        if (text.empty() || text[0] == '#' || text[0] == '[') continue;
        const std::size_t eq = text.find('=');
        if (eq == std::string::npos) continue;
        const std::string key = lowercase(trim(text.substr(0, eq)));
        const std::string val = trim(text.substr(eq + 1));
        if (key == "path" || key == "rom") {
            out->path = val;
        } else if (key == "allow_unverified") {
            out->allow_unverified = (val == "1" || lowercase(val) == "true" || lowercase(val) == "yes");
        } else if (key == "sha1") {
            out->unverified_sha1 = lowercase(val);
        }
    }
    return !out->path.empty();
}

bool save_remembered_rom(const std::string& ini_path, const RememberedRom& rom) {
    if (ini_path.empty()) return false;
    const fs::path p = fs_path(ini_path);
    std::error_code ec;
    if (p.has_parent_path()) fs::create_directories(p.parent_path(), ec);
    std::ofstream out(p, std::ios::trunc);
    if (!out) return false;
    out << "# Legacy of Goku II Voxel - remembered ROM file.\n"
        << "[rom]\n"
        << "path = " << rom.path << "\n";
    if (rom.allow_unverified) {
        out << "allow_unverified = 1\n";
        if (!rom.unverified_sha1.empty()) out << "sha1 = " << rom.unverified_sha1 << "\n";
    }
    return static_cast<bool>(out);
}

}  // namespace log2v
