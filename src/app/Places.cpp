#include "app/Places.h"

#include <string>
#include <vector>

#if defined(__APPLE__)
#include <mach-o/dyld.h>
#elif defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <io.h>
#endif

#include "core/Path.h"

namespace log2v {
namespace {

namespace fs = std::filesystem;

bool has_pack_dir(const fs::path& dir) {
    std::error_code ec;
    return !dir.empty() && fs::is_regular_file(dir / "pack.ini", ec);
}

bool is_checkout_dir(const fs::path& dir) {
    std::error_code ec;
    return !dir.empty() && fs::is_regular_file(dir / "CMakeLists.txt", ec);
}

std::string replace_suffix(const std::string& path, const char* suffix) {
    const std::size_t dot = path.find_last_of('.');
    const std::size_t slash = path.find_last_of("/\\");
    if (dot != std::string::npos && (slash == std::string::npos || dot > slash)) {
        return path.substr(0, dot) + suffix;
    }
    return path + suffix;
}

std::string rom_stem(const std::string& rom_path) {
    const fs::path p = fs_path(rom_path);
    const std::string stem = utf8_string(p.stem());
    return stem.empty() ? "game" : stem;
}

}  // namespace

bool dir_writable(const fs::path& dir) {
    std::error_code ec;
    if (dir.empty() || !fs::is_directory(dir, ec)) return false;
#if defined(_WIN32)
    return _waccess(dir.c_str(), 2) == 0;
#else
    const fs::perms p = fs::status(dir, ec).permissions();
    if (ec) return false;
    return (p & (fs::perms::owner_write | fs::perms::group_write | fs::perms::others_write)) !=
           fs::perms::none;
#endif
}

fs::path executable_dir(const std::string& argv0) {
    std::error_code ec;
#if defined(__APPLE__)
    std::uint32_t size = 0;
    _NSGetExecutablePath(nullptr, &size);
    if (size > 0) {
        std::vector<char> buf(size);
        if (_NSGetExecutablePath(buf.data(), &size) == 0) {
            const fs::path canon = fs::weakly_canonical(fs_path(buf.data()), ec);
            if (!ec && !canon.empty()) return canon.parent_path();
        }
    }
#elif defined(_WIN32)
    std::vector<wchar_t> buf(MAX_PATH);
    for (;;) {
        const DWORD n = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
        if (n == 0) break;
        if (n < buf.size() - 1) {
            return fs::path(std::wstring(buf.data(), n)).parent_path();
        }
        buf.resize(buf.size() * 2);
    }
#else
    const fs::path self = fs::read_symlink("/proc/self/exe", ec);
    if (!ec && !self.empty()) return self.parent_path();
#endif
    if (!argv0.empty()) {
        const fs::path p = fs::weakly_canonical(fs_path(argv0), ec);
        if (!ec && !p.empty()) return p.parent_path();
    }
    return fs::current_path(ec);
}

Places resolve_places(const PlacesInput& in) {
    Places out;
    const fs::path bundle_assets =
        in.exe_dir.empty() ? fs::path() : (in.exe_dir / ".." / "Resources" / "assets").lexically_normal();
    const fs::path beside_assets = in.exe_dir.empty() ? fs::path() : (in.exe_dir / "assets");
    const fs::path cwd_assets = in.cwd.empty() ? fs::path("assets") : (in.cwd / "assets");

    const bool exe_has_bundle = has_pack_dir(bundle_assets);
    const bool exe_has_beside = has_pack_dir(beside_assets) && !is_checkout_dir(in.exe_dir);
    const bool cwd_has_assets = has_pack_dir(cwd_assets);

    // Packaged layout wins over CWD when the executable sits inside a bundle or
    // portable directory; otherwise missing assets/ in CWD marks a packaged start.
    out.packaged = exe_has_bundle || exe_has_beside || !cwd_has_assets;

    if (!in.assets_override.empty()) {
        out.assets_dir = in.assets_override;
    } else if (!out.packaged) {
        out.assets_dir = "assets";
    } else if (exe_has_bundle) {
        out.assets_dir = utf8_string(bundle_assets);
    } else if (exe_has_beside) {
        out.assets_dir = utf8_string(beside_assets);
    } else {
        out.assets_dir = "assets";
    }

    const fs::path pref = in.pref_dir;
    out.pref_dir = utf8_string(pref);
    out.rom_ini = pref.empty() ? "rom.ini" : utf8_string(pref / "rom.ini");

    if (!in.keybinds_override.empty()) {
        out.keybinds_path = in.keybinds_override;
    } else if (!pref.empty()) {
        out.keybinds_path = utf8_string(pref / "keybinds.ini");
    } else {
        out.keybinds_path = "keybinds.ini";
    }

    if (in.cache_env_set) {
        out.cache_dir = in.cache_override;
    } else if (!in.headless && !pref.empty()) {
        out.cache_dir = utf8_string(pref / "cache");
    }

    if (!in.record_override.empty()) {
        out.replays_dir = in.record_override;
    } else if (out.packaged && !pref.empty()) {
        out.replays_dir = utf8_string(pref / "replays");
    } else {
        out.replays_dir = "replays";
    }

    out.captures_dir = (out.packaged && !pref.empty()) ? utf8_string(pref / "captures") : "captures";
    out.dump_root = (out.packaged && !pref.empty()) ? utf8_string(pref / "dumps")
                                                    : (out.assets_dir + "/dump");

    const fs::path rom_parent = in.rom_path.empty() ? fs::path() : fs_path(in.rom_path).parent_path();
    const fs::path rom_dir =
        in.rom_path.empty() ? fs::path() : (rom_parent.empty() ? (in.cwd.empty() ? fs::path(".") : in.cwd) : rom_parent);
    const bool rom_dir_ok = !rom_dir.empty() && dir_writable(rom_dir);
    const std::string stem = rom_stem(in.rom_path);

    if (!in.save_override.empty()) {
        out.save_path = in.save_override;
    } else if (in.has_replay) {
        out.save_path.clear();
    } else if (in.headless && !in.resume_dir.empty()) {
        out.save_path = in.resume_dir + "/scratch.sav";
    } else if (!in.rom_path.empty()) {
        if (!out.packaged && rom_dir_ok) {
            out.save_path = replace_suffix(in.rom_path, ".sav");
        } else if (!pref.empty()) {
            out.save_path = utf8_string(pref / "saves" / fs_path(stem + ".sav"));
        } else {
            out.save_path = replace_suffix(in.rom_path, ".sav");
        }
    }

    if (!in.state_override.empty()) {
        out.state_path = in.state_override;
    } else if (!in.rom_path.empty()) {
        if (!out.packaged && rom_dir_ok) {
            out.state_path = replace_suffix(in.rom_path, ".state");
        } else if (!pref.empty()) {
            out.state_path = utf8_string(pref / "states" / fs_path(stem + ".state"));
        } else {
            out.state_path = replace_suffix(in.rom_path, ".state");
        }
    }

    return out;
}

}  // namespace log2v
