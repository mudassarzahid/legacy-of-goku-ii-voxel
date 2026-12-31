// The game's start unseen: language select, legal text, logos and film run at full speed and
// without sound until the title is up. They are ordinary frames to the replay recorder.
#include <chrono>
#include <cstdio>

#include "app/AppInput.h"
#include "app/AppSession.h"
#include "gba/GameMenu.h"
#include "input/GbaKeys.h"

namespace log2v {

// A plain start in a window; headless and scripted runs, which count frames, only when asked.
bool AppSession::should_skip_intro() const {
    if (!options_.resume_dir.empty() || !options_.replay_dir.empty()) return false;
    if (options_.skip_intro) return true;
    return !headless_ && options_.smoke_frames <= 0 && options_.press_spec.empty() && !options_.full_intro;
}

void AppSession::skip_intro() {
    constexpr int kMost = 2400;             // frames; then what there is is shown
    constexpr int kHold = 3, kEvery = 13;   // frames a key is held, and from one press to the next
    const auto begun = std::chrono::steady_clock::now();
    MenuBook book;
    host_.capture_snapshot();
    book.read(host_.snapshot().rom, host_.snapshot().rom_size);

    const auto step = [&](std::uint32_t keys) {
        ++game_frames_;
        recorder_.intent({keys, 0.0f, false, voxel_enabled_});
        host_.set_keys(keys);
        host_.run_frame();
        drain_audio(host_);
    };
    host_.draw_frames(false);
    int ran = 0;
    bool title = false, seen_title = false;
    for (; ran < kMost && !title; ++ran) {
        host_.capture_snapshot();
        GameMenu menu;
        const bool up = book.valid() && read_game_menu(host_.snapshot(), book, &menu);
        seen_title |= up && menu.page == MenuPage::Title;
        title = up && menu.page == MenuPage::Title && menu.light >= 0.99f && menu.shown >= 0.99f;
        // A takes the language offered, which the title's options change; Start skips the rest.
        const bool asks = up && menu.page == MenuPage::Language;
        const bool press = !seen_title && ran % kEvery < kHold && (!asks || menu.light >= 0.99f);
        step(!press ? 0u : asks ? kKeyA : kKeyStart);
    }
    host_.draw_frames(true);
    step(0u);
    host_.capture_snapshot();
    if (title) renderer_.start_title(host_.snapshot().frame);
    scene_ = decode_frame(host_);
    world_.reset();
    have_scene_ = true;
    resync_pacer_ = true;
    if (audio_enabled_) audio_.clear();
    if (!headless_) {  // keys struck meanwhile are not meant for the title
        SDL_PumpEvents();
        SDL_FlushEvents(SDL_KEYDOWN, SDL_TEXTINPUT);
        pressed_.clear();
    }
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - begun).count();
    std::printf("[app] %s after %d frames unseen (%lld ms)\n", title ? "title" : "no title", ran, static_cast<long long>(ms));
}

}  // namespace log2v
