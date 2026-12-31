#include "app/FileDialog.h"

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <commdlg.h>
#include <SDL_syswm.h>
#include <vector>
#endif

namespace log2v {

std::string pick_rom_file(SDL_Window* parent) {
#if defined(__APPLE__)
    (void)parent;
    return pick_rom_file_mac();
#elif defined(_WIN32)
    HWND hwnd = nullptr;
    if (parent) {
        SDL_SysWMinfo info;
        SDL_VERSION(&info.version);
        if (SDL_GetWindowWMInfo(parent, &info) && info.subsystem == SDL_SYSWM_WINDOWS) {
            hwnd = info.info.win.window;
        }
    }
    std::vector<wchar_t> buf(4096, L'\0');
    OPENFILENAMEW ofn{};
    ofn.lStructSize = sizeof(ofn);
    ofn.hwndOwner = hwnd;
    ofn.lpstrFilter = L"Game Boy Advance ROM (*.gba)\0*.gba\0All Files (*.*)\0*.*\0";
    ofn.lpstrFile = buf.data();
    ofn.nMaxFile = static_cast<DWORD>(buf.size());
    ofn.lpstrTitle = L"Choose your Legacy of Goku II .gba ROM";
    // OFN_NOCHANGEDIR keeps the process working directory unchanged.
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
    if (!GetOpenFileNameW(&ofn)) return {};
    const int bytes = WideCharToMultiByte(CP_UTF8, 0, buf.data(), -1, nullptr, 0, nullptr, nullptr);
    if (bytes <= 1) return {};
    std::string out(static_cast<std::size_t>(bytes - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, buf.data(), -1, out.data(), bytes, nullptr, nullptr);
    return out;
#else
    (void)parent;
    return {};
#endif
}

}  // namespace log2v
