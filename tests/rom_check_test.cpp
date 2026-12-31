#include "app/RomCheck.h"

#include <array>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "core/Path.h"

using namespace log2v;

namespace {

namespace fs = std::filesystem;

std::array<std::uint8_t, 256> make_gba_header(const char* title, const char* code) {
    std::array<std::uint8_t, 256> hdr{};
    const std::size_t tlen = std::strlen(title);
    std::memcpy(hdr.data() + 0xA0, title, tlen < 12 ? tlen : 12);
    std::memcpy(hdr.data() + 0xAC, code, 4);
    hdr[0xB2] = 0x96;
    std::uint8_t sum = 0;
    for (std::size_t i = 0xA0; i <= 0xBC; ++i) sum = static_cast<std::uint8_t>(sum + hdr[i]);
    hdr[0xBD] = static_cast<std::uint8_t>(-(sum + 0x19));
    return hdr;
}

bool check(bool cond, const char* what) {
    if (!cond) std::fprintf(stderr, "rom_check test failed: %s\n", what);
    return cond;
}

bool test_classify_cases() {
    bool ok = true;
    const auto alfe = make_gba_header("DBZ LEGACY 2", "ALFE");
    const auto alfp = make_gba_header("DBZ LEGACY 2", "ALFP");
    const auto other = make_gba_header("POKEMON EMER", "BPEE");

    // Known USA & Europe dumps accepted regardless of filename.
    {
        const RomVerdict v = classify_rom("totally-unrelated-name.bin", alfe.data(), alfe.size(),
                                          kExpectedRomSize, kSha1Usa);
        ok &= check(v.status == RomStatus::AcceptedUsa && v.accepted() && !v.can_play_anyway(),
                    "accept USA dump with arbitrary filename");
    }
    {
        const RomVerdict v = classify_rom("my_eu_copy.gba", alfp.data(), alfp.size(),
                                          kExpectedRomSize, kSha1Europe);
        ok &= check(v.status == RomStatus::AcceptedEurope && v.accepted(), "accept Europe dump");
    }

    // ZIP containing a .gba file is explicitly refused.
    {
        std::vector<std::uint8_t> zip(40, 0);
        zip[0] = 'P';
        zip[1] = 'K';
        zip[2] = 0x03;
        zip[3] = 0x04;
        const char* name = "game.gba";
        zip[26] = static_cast<std::uint8_t>(std::strlen(name));
        std::memcpy(zip.data() + 30, name, std::strlen(name));
        const RomVerdict v = classify_rom("game.zip", zip.data(), zip.size(), 4096, "0000");
        ok &= check(v.status == RomStatus::ZipUnsupported && !v.accepted() && !v.can_play_anyway(),
                    "refuse ZIP with .gba inside");
        ok &= check(v.summary.find("ZIP") != std::string::npos && v.summary.find(".gba") != std::string::npos,
                    "ZIP message explains .gba inside is unsupported");
    }

    // Other GBA game is named by title + code and refused without Play anyway.
    {
        const RomVerdict v = classify_rom("emerald.gba", other.data(), other.size(),
                                          16u * 1024u * 1024u, "deadbeef");
        ok &= check(v.status == RomStatus::OtherGame && !v.accepted() && !v.can_play_anyway(),
                    "refuse other GBA game");
        ok &= check(v.game_code == "BPEE" && v.summary.find("BPEE") != std::string::npos &&
                        v.summary.find("POKEMON EMER") != std::string::npos,
                    "other game names code and title");
    }

    // Modified ALFE/ALFP dumps are refused by default, with Play anyway enabled.
    {
        const RomVerdict v = classify_rom("patched.gba", alfe.data(), alfe.size(),
                                          kExpectedRomSize, "1111111111111111111111111111111111111111");
        ok &= check(v.status == RomStatus::ModifiedAllowed && !v.accepted() && v.can_play_anyway(),
                    "modified ALFE allows Play anyway");
        ok &= check(v.summary.find("ALFE") != std::string::npos, "modified ALFE names code");
    }
    {
        const RomVerdict v = classify_rom("trimmed.gba", alfp.data(), alfp.size(),
                                          4u * 1024u * 1024u, "2222222222222222222222222222222222222222");
        ok &= check(v.status == RomStatus::ModifiedAllowed && v.can_play_anyway(),
                    "wrong-size ALFP allows Play anyway");
        ok &= check(v.summary.find("wrong size") != std::string::npos, "wrong-size ALFP mentions size");
    }

    // Non-GBA wrong size and 8 MB non-GBA files are refused without Play anyway.
    {
        const std::array<std::uint8_t, 64> junk{};
        const RomVerdict v = classify_rom("notes.txt", junk.data(), junk.size(), 64, "3333");
        ok &= check(v.status == RomStatus::WrongSize && !v.can_play_anyway(), "wrong-size non-ROM");
    }
    {
        const std::array<std::uint8_t, 256> junk{};
        const RomVerdict v = classify_rom("zeroes.gba", junk.data(), junk.size(), kExpectedRomSize, "4444");
        ok &= check(v.status == RomStatus::InvalidFile && !v.can_play_anyway(), "8MB without GBA header");
    }
    return ok;
}

bool test_files_and_ini_utf8() {
    bool ok = true;
    const fs::path root = fs::temp_directory_path() / "log2v-rom-check-test";
    std::error_code ec;
    fs::remove_all(root, ec);

    // UTF-8 path with umlauts verifies file reading and rom.ini persistence.
    const fs::path dir = root / fs_path("M\xC3\xBCnchen-\xC3\xA4\xC3\xB6\xC3\xBC");
    fs::create_directories(dir, ec);
    const fs::path rom_file = dir / fs_path("\xC3\xBC" "ber-hack.gba");
    {
        const auto hdr = make_gba_header("DBZ LEGACY 2", "ALFE");
        std::ofstream out(rom_file, std::ios::binary);
        out.write(reinterpret_cast<const char*>(hdr.data()), static_cast<std::streamsize>(hdr.size()));
    }

    const RomVerdict v = check_rom_file(utf8_string(rom_file));
    ok &= check(v.status == RomStatus::ModifiedAllowed && v.can_play_anyway() && v.sha1.size() == 40,
                "check_rom_file on UTF-8 path");

    const RomVerdict missing = check_rom_file(utf8_string(dir / "missing.gba"));
    ok &= check(missing.status == RomStatus::Missing, "check_rom_file on missing file");

    const RomVerdict folder = check_rom_file(utf8_string(dir));
    ok &= check(folder.status == RomStatus::InvalidFile, "check_rom_file refuses directory");

    const std::string ini_path = utf8_string(dir / "rom.ini");
    RememberedRom saved;
    saved.path = utf8_string(rom_file);
    saved.allow_unverified = true;
    saved.unverified_sha1 = v.sha1;
    ok &= check(save_remembered_rom(ini_path, saved), "save_remembered_rom");

    RememberedRom loaded;
    ok &= check(load_remembered_rom(ini_path, &loaded), "load_remembered_rom");
    ok &= check(loaded.path == saved.path && loaded.allow_unverified && loaded.unverified_sha1 == saved.unverified_sha1,
                "remembered ROM round-trip with UTF-8 path");

    fs::remove_all(root, ec);
    return ok;
}

}  // namespace

int main() { return test_classify_cases() && test_files_and_ini_utf8() ? 0 : 1; }
