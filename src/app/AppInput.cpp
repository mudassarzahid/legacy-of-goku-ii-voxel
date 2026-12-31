#include "app/AppInput.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <string>

#include "console/Console.h"
#include "host/mgba/MgbaHost.h"
#include "input/GbaKeys.h"
#include "input/Keybinds.h"

namespace log2v {

RuntimeInput poll_events(std::unordered_set<SDL_Keycode>* pressed, Console* console) {
    RuntimeInput input;
    SDL_Event event;
    // SDL sends the opening T's TEXTINPUT after its KEYDOWN: drop that one
    // character, but only until the key is released (a later real "t" types).
    bool console_opening = false;
    bool console_opening_text = false;
    while (SDL_PollEvent(&event)) {
        if (event.type == SDL_QUIT) {
            input.quit = true;
            continue;
        }
        if (event.type == SDL_WINDOWEVENT) {
            if (event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED ||
                event.window.event == SDL_WINDOWEVENT_RESIZED) {
                input.resized = true;
            } else if (event.window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
                pressed->clear();
                input.release = true;
            }
            continue;
        }
        if (console && console->open()) {
            // The command bar owns the keyboard while it is up; other events
            // (quit, window focus, the mouse) still reach the app.
            if (event.type == SDL_TEXTINPUT) {
                const std::string text = event.text.text;
                if (console_opening && !console_opening_text) {
                    console_opening_text = true;
                    if (text == "t" || text == "T") continue;
                }
                console->type(text);
                continue;
            }
            if (event.type == SDL_TEXTEDITING) continue;
            if (event.type == SDL_KEYDOWN) {
                const SDL_Keysym& keysym = event.key.keysym;
                console->key(keysym.sym, event.key.repeat,
                             (keysym.mod & KMOD_GUI) != 0, (keysym.mod & KMOD_CTRL) != 0,
                             (keysym.mod & KMOD_ALT) != 0, (keysym.mod & KMOD_SHIFT) != 0);
                continue;
            }
            if (event.type == SDL_KEYUP) {
                console_opening = false;
                pressed->erase(event.key.keysym.sym);
                continue;
            }
        }
        if (event.type == SDL_DROPFILE) {
            if (event.drop.file) SDL_free(event.drop.file);
            continue;
        }
        switch (event.type) {
            case SDL_KEYDOWN: {
                pressed->insert(event.key.keysym.sym);
                if (event.key.repeat) break;
                switch (event.key.keysym.sym) {
                    case SDLK_t:
                        if ((event.key.keysym.mod & (KMOD_GUI | KMOD_CTRL | KMOD_ALT)) == 0) {
                            input.open_console = true;
                            // Open now, so text typed in this same poll keeps
                            // going to the bar rather than the game.
                            if (console) {
                                console->show();
                                console_opening = true;
                                console_opening_text = false;
                            }
                        }
                        break;
                    case SDLK_ESCAPE: input.escape = true; break;
                    case SDLK_v: input.toggle_voxel = true; break;
                    case SDLK_p: input.toggle_pause = true; break;
                    case SDLK_f:
                        if ((event.key.keysym.mod & KMOD_GUI) == 0) input.toggle_free_look = true;
                        break;
                    case SDLK_F11: input.toggle_fullscreen = true; break;
                    case SDLK_F5: input.save_state = true; break;
                    case SDLK_F8: input.load_state = true; break;
                    case SDLK_F12: input.screenshot = true; break;
                    case SDLK_F6: input.dump_assets = true; break;
                    case SDLK_c:
                        if ((event.key.keysym.mod & KMOD_GUI) == 0) input.toggle_auto_camera = true;
                        break;
                    default: break;
                }
                break;
            }
            case SDL_KEYUP:
                pressed->erase(event.key.keysym.sym);
                break;
            case SDL_MOUSEBUTTONDOWN:
                if (event.button.button == SDL_BUTTON_LEFT) input.click = true;
                break;
            case SDL_MOUSEBUTTONUP:
                if (event.button.button == SDL_BUTTON_LEFT) input.release = true;
                break;
            case SDL_MOUSEWHEEL:
                input.wheel += event.wheel.preciseY;
                break;
            default:
                break;
        }
    }
    return input;
}

std::uint32_t read_gba_keys(const std::unordered_set<SDL_Keycode>& pressed,
                            const Keybinds& keybinds, SDL_GameController* controller) {
    std::uint32_t mask = 0;
    if (keybinds.down(Action::Up, pressed)) mask |= kKeyUp;
    if (keybinds.down(Action::Down, pressed)) mask |= kKeyDown;
    if (keybinds.down(Action::Left, pressed)) mask |= kKeyLeft;
    if (keybinds.down(Action::Right, pressed)) mask |= kKeyRight;
    if (keybinds.down(Action::A, pressed)) mask |= kKeyA;
    if (keybinds.down(Action::B, pressed)) mask |= kKeyB;
    if (keybinds.down(Action::Start, pressed)) mask |= kKeyStart;
    if (keybinds.down(Action::Select, pressed)) mask |= kKeySelect;
    if (keybinds.down(Action::L, pressed)) mask |= kKeyL;
    if (keybinds.down(Action::R, pressed)) mask |= kKeyR;

    if (controller) {
        auto button = [controller](SDL_GameControllerButton b) {
            return SDL_GameControllerGetButton(controller, b) != 0;
        };
        if (button(SDL_CONTROLLER_BUTTON_DPAD_UP)) mask |= kKeyUp;
        if (button(SDL_CONTROLLER_BUTTON_DPAD_DOWN)) mask |= kKeyDown;
        if (button(SDL_CONTROLLER_BUTTON_DPAD_LEFT)) mask |= kKeyLeft;
        if (button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)) mask |= kKeyRight;
        if (button(SDL_CONTROLLER_BUTTON_A)) mask |= kKeyA;
        if (button(SDL_CONTROLLER_BUTTON_B)) mask |= kKeyB;
        if (button(SDL_CONTROLLER_BUTTON_START)) mask |= kKeyStart;
        if (button(SDL_CONTROLLER_BUTTON_BACK)) mask |= kKeySelect;
        if (button(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)) mask |= kKeyL;
        if (button(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)) mask |= kKeyR;
    }
    return mask;
}

Sticks read_sticks(SDL_GameController* controller) {
    Sticks s;
    if (!controller) return s;
    const auto axis = [controller](SDL_GameControllerAxis a) {
        return std::clamp(static_cast<float>(SDL_GameControllerGetAxis(controller, a)) / 32767.0f, -1.0f, 1.0f);
    };
    s.left_x = axis(SDL_CONTROLLER_AXIS_LEFTX);
    s.left_y = axis(SDL_CONTROLLER_AXIS_LEFTY);
    s.right_x = axis(SDL_CONTROLLER_AXIS_RIGHTX);
    s.right_y = axis(SDL_CONTROLLER_AXIS_RIGHTY);
    return s;
}

double display_refresh_hz(SDL_Window* window) {
    SDL_DisplayMode mode{};
    const int index = SDL_GetWindowDisplayIndex(window);
    if (index < 0 || SDL_GetCurrentDisplayMode(index, &mode) != 0) return 0.0;
    return mode.refresh_rate;
}

void ScriptedKeys::parse(const char* spec) {
    keys_.clear();
    if (!spec) return;
    const std::string text = spec;
    std::size_t at = 0;
    while (at < text.size()) {
        const std::size_t end = text.find(',', at);
        const std::string item = text.substr(at, end == std::string::npos ? std::string::npos : end - at);
        const std::size_t colon = item.find(':');
        if (colon != std::string::npos) {
            Key k;
            char* dash = nullptr;
            k.frame = std::strtoull(item.c_str(), &dash, 10);
            k.release = dash && *dash == '-' ? std::strtoull(dash + 1, nullptr, 10) : k.frame;
            std::string name = item.substr(colon + 1);
            for (std::size_t plus; (plus = name.find('+')) != std::string::npos; name.erase(0, plus + 1)) {
                const std::string modifier = name.substr(0, plus);
                if (modifier == "cmd") k.mod |= KMOD_LGUI;
                if (modifier == "shift") k.mod |= KMOD_LSHIFT;
            }
            k.key = SDL_GetKeyFromName(name.c_str());
            if (k.key != SDLK_UNKNOWN) keys_.push_back(k);
        }
        if (end == std::string::npos) break;
        at = end + 1;
    }
}

void ScriptedKeys::push(std::uint64_t frame) const {
    for (const Key& k : keys_) {
        for (const Uint32 type : {static_cast<Uint32>(SDL_KEYDOWN), static_cast<Uint32>(SDL_KEYUP)}) {
            if ((type == SDL_KEYDOWN ? k.frame : k.release) != frame) continue;
            SDL_Event event{};
            event.type = type;
            event.key.state = type == SDL_KEYDOWN ? SDL_PRESSED : SDL_RELEASED;
            event.key.keysym.sym = k.key;
            event.key.keysym.scancode = SDL_GetScancodeFromKey(k.key);
            event.key.keysym.mod = k.mod;
            SDL_PushEvent(&event);
        }
    }
}

bool AudioDevice::open(unsigned sample_rate) {
    if (SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) return false;
    SDL_AudioSpec want{};
    want.freq = static_cast<int>(sample_rate);
    want.format = AUDIO_S16SYS;
    want.channels = 2;
    want.samples = 1024;
    want.callback = nullptr;
    device_ = SDL_OpenAudioDevice(nullptr, 0, &want, &have_, 0);
    if (!device_) {
        std::fprintf(stderr, "[audio] SDL_OpenAudioDevice failed: %s\n", SDL_GetError());
        return false;
    }
    frequency_ = have_.freq ? have_.freq : sample_rate;
    stream_ = SoundStream(frequency_);
    SDL_PauseAudioDevice(device_, 0);
    return true;
}

void AudioDevice::close() {
    if (device_) SDL_CloseAudioDevice(device_);
    device_ = 0;
}

void AudioDevice::queue_frames(MgbaHost& host) {
    if (!device_) return;
    constexpr std::size_t kFrame = 4;  // bytes: left and right
    std::int16_t samples[8192];
    constexpr std::size_t kMost = sizeof(samples) / kFrame;
    while (const std::size_t got = host.read_audio(samples, kMost)) stream_.add(samples, got);
    const std::size_t queued = SDL_GetQueuedAudioSize(device_) / kFrame;
    stream_.catch_up(queued);
    const std::size_t full = frequency_ / (stream_.behind() ? 16 : 8);
    const std::size_t next = stream_.take(samples, std::min(kMost, full - std::min(full, queued)));
    if (next > 0) SDL_QueueAudio(device_, samples, static_cast<std::uint32_t>(next * kFrame));
}

void AudioDevice::clear() {
    if (device_) SDL_ClearQueuedAudio(device_);
    stream_.clear();
}

void drain_audio(MgbaHost& host) {
    std::int16_t drain[4096];
    while (host.read_audio(drain, sizeof(drain) / 4) > 0) {
    }
}

}  // namespace log2v
