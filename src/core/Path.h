// UTF-8 path helpers so file I/O handles non-ASCII paths on Windows and POSIX alike.
#pragma once

#include <cstdio>
#include <filesystem>
#include <string>
#include <string_view>

namespace log2v {

// C++20 u8string_view forces UTF-8 decoding on Windows instead of the active ANSI codepage.
inline std::filesystem::path fs_path(std::string_view utf8) {
    return std::filesystem::path(
        std::u8string_view(reinterpret_cast<const char8_t*>(utf8.data()), utf8.size()));
}

inline std::string utf8_string(const std::filesystem::path& path) {
    const std::u8string u8 = path.u8string();
    return std::string(reinterpret_cast<const char*>(u8.data()), u8.size());
}

inline std::FILE* open_file(const std::string& utf8, const char* mode) {
    const std::filesystem::path path = fs_path(utf8);
#ifdef _WIN32
    std::wstring wmode;
    for (const char* m = mode; *m; ++m) wmode.push_back(static_cast<wchar_t>(*m));
    return _wfopen(path.c_str(), wmode.c_str());
#else
    return std::fopen(path.c_str(), mode);
#endif
}

}  // namespace log2v
