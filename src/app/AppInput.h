// SDL-side input and audio for the windowed loop: app keys, GBA keys from the
// keyboard and a game controller, scripted smoke-test keys, and audio output.
#pragma once

#include <cstdint>
#include <unordered_set>
#include <vector>

#include <SDL.h>

#include "app/SoundStream.h"

namespace log2v {

class Console;
class Keybinds;
class MgbaHost;

// App keys pressed during one poll.
struct RuntimeInput {
    bool quit = false;
    bool toggle_voxel = false;
    bool toggle_pause = false;
    bool toggle_free_look = false;
    bool toggle_auto_camera = false;
    bool toggle_fullscreen = false;
    bool save_state = false;
    bool load_state = false;
    bool screenshot = false;
    bool resized = false;
    bool dump_assets = false;
    bool open_console = false;
    bool escape = false;
    bool click = false, release = false;  // of the left mouse button, over the game
    float wheel = 0.0f;                   // up: nearer
};

// A controller's sticks, -1..1, right and down positive.
struct Sticks {
    float left_x = 0.0f, left_y = 0.0f, right_x = 0.0f, right_y = 0.0f;
};
Sticks read_sticks(SDL_GameController* controller);

// The open command bar owns the keyboard. Held game keys accumulate in pressed.
RuntimeInput poll_events(std::unordered_set<SDL_Keycode>* pressed, Console* console);

// The GBA KEYINPUT mask for the held keys and controller buttons.
std::uint32_t read_gba_keys(const std::unordered_set<SDL_Keycode>& pressed, const Keybinds& keybinds,
                            SDL_GameController* controller);

double display_refresh_hz(SDL_Window* window);

// LOG2V_SMOKE_KEYS="FRAME:KEY,FROM-TO:KEY,..." (KEY an SDL key name with
// optional "cmd+"/"shift+" prefixes): presses a key at that loop frame, or
// holds it from FROM until TO, so a --smoke-frames run can drive app keys or
// walk (docs/debugging.md).
class ScriptedKeys {
public:
    void parse(const char* spec);
    // Pushes the SDL key events due at loop frame `frame`.
    void push(std::uint64_t frame) const;

private:
    struct Key {
        std::uint64_t frame = 0, release = 0;
        SDL_Keycode key = SDLK_UNKNOWN;
        Uint16 mod = KMOD_NONE;
    };
    std::vector<Key> keys_;
};

class AudioDevice {
public:
    bool open(unsigned sample_rate);
    void close();
    // Takes the host's new samples, and gives the device what it has room for.
    void queue_frames(MgbaHost& host);
    void clear();
    // The game runs ahead of the pictures: its sound is all played, and caught up with afterwards.
    void hold(bool on) { stream_.hold(on); }

private:
    SDL_AudioDeviceID device_ = 0;
    SDL_AudioSpec have_{};
    unsigned frequency_ = 32768;
    SoundStream stream_;
};

// Reads and discards the host's pending audio (frames whose sound is skipped).
void drain_audio(MgbaHost& host);

}  // namespace log2v
