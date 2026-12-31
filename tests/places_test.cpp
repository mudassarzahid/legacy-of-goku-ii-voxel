#include "app/Places.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>

#include "core/Path.h"

using namespace log2v;

namespace {

namespace fs = std::filesystem;

bool check(bool cond, const char* what) {
    if (!cond) std::fprintf(stderr, "places test failed: %s\n", what);
    return cond;
}

void touch(const fs::path& p) {
    std::error_code ec;
    fs::create_directories(p.parent_path(), ec);
    std::ofstream out(p);
    out << "# test\n";
}

bool test_checkout_layout(const fs::path& root) {
    bool ok = true;
    const fs::path repo = root / "checkout";
    const fs::path pref = root / "pref-dev";
    touch(repo / "CMakeLists.txt");
    touch(repo / "assets" / "pack.ini");
    touch(repo / "roms" / "game.gba");

    PlacesInput in;
    in.cwd = repo;
    in.exe_dir = repo / "build";
    in.pref_dir = pref;
    in.rom_path = utf8_string(repo / "roms" / "game.gba");

    const Places p = resolve_places(in);
    ok &= check(!p.packaged, "checkout is not packaged");
    ok &= check(p.assets_dir == "assets", "checkout assets_dir stays relative assets");
    ok &= check(p.replays_dir == "replays", "checkout replays_dir stays relative replays");
    ok &= check(p.captures_dir == "captures", "checkout captures_dir stays relative captures");
    ok &= check(p.save_path == utf8_string(repo / "roms" / "game.sav"),
                "checkout writable ROM folder keeps save beside ROM");
    ok &= check(p.state_path == utf8_string(repo / "roms" / "game.state"),
                "checkout writable ROM folder keeps state beside ROM");
    ok &= check(p.keybinds_path == utf8_string(pref / "keybinds.ini"),
                "checkout keybinds in pref_dir");
    ok &= check(p.cache_dir == utf8_string(pref / "cache"), "checkout cache in pref_dir");

#if !defined(_WIN32)
    // Read-only ROM folder even from a checkout redirects saves/states to pref_dir.
    const fs::path ro = root / "ro-roms";
    touch(ro / "copy.gba");
    std::error_code ec;
    fs::permissions(ro, fs::perms::owner_read | fs::perms::owner_exec, fs::perm_options::replace, ec);
    in.rom_path = utf8_string(ro / "copy.gba");
    const Places p_ro = resolve_places(in);
    ok &= check(p_ro.save_path == utf8_string(pref / "saves" / "copy.sav"),
                "read-only ROM folder writes save into pref_dir");
    ok &= check(p_ro.state_path == utf8_string(pref / "states" / "copy.state"),
                "read-only ROM folder writes state into pref_dir");
    fs::permissions(ro, fs::perms::owner_all, fs::perm_options::replace, ec);
#endif
    return ok;
}

bool test_macos_bundle_layout(const fs::path& root) {
    bool ok = true;
    const fs::path app = root / "LegacyOfGokuIIVoxel.app" / "Contents";
    const fs::path pref = root / fs_path("pref-\xC3\xA4\xC3\xB6\xC3\xBC");
    const fs::path rom_dir = root / "user-roms";
    touch(app / "Resources" / "assets" / "pack.ini");
    touch(rom_dir / "my-dump.gba");

    PlacesInput in;
    in.cwd = root / "empty-cwd";
    in.exe_dir = app / "MacOS";
    in.pref_dir = pref;
    in.rom_path = utf8_string(rom_dir / "my-dump.gba");

    const Places p = resolve_places(in);
    ok &= check(p.packaged, "bundle layout is packaged");
    ok &= check(p.assets_dir == utf8_string(app / "Resources" / "assets"),
                "bundle finds assets in ../Resources/assets");
    ok &= check(p.save_path == utf8_string(pref / "saves" / "my-dump.sav"),
                "packaged save goes to pref_dir/saves");
    ok &= check(p.state_path == utf8_string(pref / "states" / "my-dump.state"),
                "packaged state goes to pref_dir/states");
    ok &= check(p.replays_dir == utf8_string(pref / "replays"),
                "packaged replays go to pref_dir/replays");
    ok &= check(p.captures_dir == utf8_string(pref / "captures"),
                "packaged captures go to pref_dir/captures");
    ok &= check(p.dump_root == utf8_string(pref / "dumps"),
                "packaged dumps go to pref_dir/dumps, never into bundle");
    ok &= check(p.keybinds_path == utf8_string(pref / "keybinds.ini"),
                "packaged keybinds in pref_dir");
    ok &= check(p.rom_ini == utf8_string(pref / "rom.ini"),
                "rom.ini in pref_dir");
    ok &= check(p.cache_dir == utf8_string(pref / "cache"), "packaged cache in pref_dir");
    return ok;
}

bool test_windows_portable_layout(const fs::path& root) {
    bool ok = true;
    const fs::path pkg = root / "LegacyOfGokuIIVoxel-win";
    const fs::path pref = root / "appdata-log2v";
    const fs::path rom_dir = root / "downloads";
    touch(pkg / "assets" / "pack.ini");
    touch(rom_dir / "log2.gba");

    // Double-clicking a Windows exe sets cwd == exe_dir, which contains assets/.
    // It must still resolve as packaged so nothing writes into the package folder.
    PlacesInput in;
    in.cwd = pkg;
    in.exe_dir = pkg;
    in.pref_dir = pref;
    in.rom_path = utf8_string(rom_dir / "log2.gba");

    const Places p = resolve_places(in);
    ok &= check(p.packaged, "portable exe_dir with assets/ is packaged even when cwd == exe_dir");
    ok &= check(p.assets_dir == utf8_string(pkg / "assets"), "portable finds assets beside exe");
    ok &= check(p.save_path == utf8_string(pref / "saves" / "log2.sav"),
                "portable saves go to pref_dir");
    ok &= check(p.replays_dir == utf8_string(pref / "replays"),
                "portable replays go to pref_dir");
    ok &= check(p.captures_dir == utf8_string(pref / "captures"),
                "portable captures go to pref_dir");

    // Explicit overrides win over defaults.
    in.assets_override = "/custom/assets";
    in.save_override = "/custom/my.sav";
    in.state_override = "/custom/my.state";
    in.record_override = "/custom/rec";
    in.keybinds_override = "/custom/keys.ini";
    in.cache_env_set = true;
    in.cache_override = "";
    const Places ov = resolve_places(in);
    ok &= check(ov.assets_dir == "/custom/assets" && ov.save_path == "/custom/my.sav" &&
                    ov.state_path == "/custom/my.state" && ov.replays_dir == "/custom/rec" &&
                    ov.keybinds_path == "/custom/keys.ini" && ov.cache_dir.empty(),
                "CLI and env overrides take precedence");
    return ok;
}

}  // namespace

int main() {
    const fs::path root = fs::temp_directory_path() / "log2v-places-test";
    std::error_code ec;
    fs::remove_all(root, ec);
    const bool ok = test_checkout_layout(root) && test_macos_bundle_layout(root) &&
                    test_windows_portable_layout(root);
    fs::remove_all(root, ec);
    return ok ? 0 : 1;
}
