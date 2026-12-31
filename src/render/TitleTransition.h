#pragma once

#include "gba/GameMenu.h"

namespace log2v {

// The outgoing page is freed before the PPU has finished fading it. Both 8-bit
// surfaces use the same tile bank and priority. The film uses a different bank.
inline bool title_transition(const FrameSnapshot& s, const GameMenu* last, GameMenu* page) {
    const auto mode = s.dispcnt & 0x1F87;
    const bool files = mode == 0x1E00;
    if (!files && mode != 0x0C00) return false;
    if ((s.bg[2].cnt & 0x8F) != 0x83 || (s.bg[3].cnt & 0x8F) != 0x83) return false;
    const int eva = s.bldalpha & 31;
    const int evb = (s.bldalpha >> 8) & 31;
    const bool clouds = (s.bldcnt == 0x0C5F || s.bldcnt == 0x085F) && eva + evb == 16;
    const bool black = files && s.bldcnt == 0x3F5F && eva == 0 && evb == 0;
    if (!clouds && !black) return false;
    if (files && last && last->page == MenuPage::FileSelect) {
        *page = *last;
    } else if (eva != 0 && !files) {
        return false;
    }
    page->shown = static_cast<float>(eva) / 16;
    page->light = black ? 0.0f : 1.0f;
    return true;
}

}  // namespace log2v
