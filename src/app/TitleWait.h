// The title stays up. Left alone for 26 seconds the game goes over to its film again; a key starts
// that wait anew, and L means nothing on the title.
#pragma once

#include <cstdint>

#include "gba/GameMenu.h"
#include "input/GbaKeys.h"

namespace log2v {

class TitleWait {
public:
    // What to hold besides the player's own keys in this frame of the game; `now` is the one before.
    std::uint32_t keys(const FrameSnapshot& now, std::uint64_t frame) {
        constexpr std::uint64_t kEvery = 300, kHeld = 3;  // frames
        if (frame % kEvery == 0) {
            GameMenu menu;
            waits_ = book_.read(now.rom, now.rom_size) && read_game_menu(now, book_, &menu) && menu.page == MenuPage::Title;
        }
        return waits_ && frame % kEvery < kHeld ? kKeyL : 0u;
    }

private:
    MenuBook book_;
    bool waits_ = false;
};

}  // namespace log2v
