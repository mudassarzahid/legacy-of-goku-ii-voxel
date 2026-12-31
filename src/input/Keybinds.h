// Rebindable SDL keycode controls (layout-aware key labels, not scancodes).
// Stored in the per-user app folder (Places::keybinds_path) and created with
// defaults on first run.
#pragma once

#include <array>
#include <string>
#include <string_view>
#include <unordered_set>
#include <vector>

#include <SDL.h>

namespace log2v {

enum class Action {
    Up,
    Down,
    Left,
    Right,
    A,
    B,
    Start,
    Select,
    L,
    R,
    Count,
};

constexpr int kActionCount = static_cast<int>(Action::Count);

class Keybinds {
public:
    Keybinds();

    // Loads `path`, or writes the defaults there when it does not exist yet. A line that cannot be
    // read leaves its default.
    void load(const std::string& path);

    bool down(Action action,
              const std::unordered_set<SDL_Keycode>& pressed) const;

    const std::vector<SDL_Keycode>& keys(Action action) const {
        return keys_[static_cast<int>(action)];
    }
    // Replaces the action's keys with `key` and removes it from every other
    // action (one key drives one GBA button). False for an unknown key; the
    // caller saves the file afterwards.
    bool rebind(Action action, SDL_Keycode key);
    void reset_action(Action action);
    void reset_defaults();
    bool save(std::string* error) const;

    // "up" and "Up": the keybinds.ini name and its display label.
    static const char* action_name(Action action);
    static const char* action_label(Action action);
    static bool action_from_name(std::string_view name, Action* action);

    std::string describe() const;
    const std::string& path() const { return path_; }

private:
    std::array<std::vector<SDL_Keycode>, kActionCount> keys_;
    std::string path_;
};

}  // namespace log2v
