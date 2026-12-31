#include "input/Keybinds.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>

#include "core/Path.h"

namespace log2v {
namespace {

struct DefaultBinding {
    Action action;
    const char* names;
};

const DefaultBinding kDefaults[] = {
    {Action::Up, "Up,W"},
    {Action::Down, "Down,S"},
    {Action::Left, "Left,A"},
    {Action::Right, "Right,D"},
    {Action::A, "Y,Space,J"},
    {Action::B, "X,K"},
    {Action::Start, "Return,Keypad Enter"},
    {Action::Select, "Backspace,Right Shift"},
    {Action::L, "Q"},
    {Action::R, "E"},
};

const char* kFileHeader =
    "# Legacy of Goku II Voxel - keyboard bindings.\n"
    "#\n"
    "# Names are SDL key names for the layout your OS is using\n"
    "# (so 'Z' means the key that types Z on your keyboard). Several\n"
    "# alternatives may be separated with commas; an empty value leaves\n"
    "# the action unbound. Delete this file to restore the defaults, or\n"
    "# run /key-bindings reset in the game's command bar (T).\n"
    "#\n"
    "# In game: arrows/WASD below, V = voxel toggle, F = free look, C = auto camera,\n"
    "# [ ] ; ' = camera, - + = zoom, P = pause, Tab = fast forward,\n"
    "# T = command bar, Left Shift with the arrows = turn at any angle.\n"
    "\n"
    "[keys]\n";

std::string trim(const std::string& value) {
    const std::size_t begin = value.find_first_not_of(" \t\r\n");
    if (begin == std::string::npos) return {};
    const std::size_t end = value.find_last_not_of(" \t\r\n");
    return value.substr(begin, end - begin + 1);
}

std::vector<SDL_Keycode> parse_keys(const std::string& value) {
    std::vector<SDL_Keycode> keys;
    std::stringstream stream(value);
    std::string token;
    while (std::getline(stream, token, ',')) {
        token = trim(token);
        if (token.empty()) continue;
        const SDL_Keycode key = SDL_GetKeyFromName(token.c_str());
        if (key != SDLK_UNKNOWN) keys.push_back(key);
    }
    return keys;
}

const char* const kActionKeys[] = {
    "up", "down", "left", "right", "a", "b", "start", "select", "l", "r",
};

const char* const kActionLabels[] = {
    "Up", "Down", "Left", "Right", "A", "B", "Start", "Select", "L", "R",
};

std::string lowercase(std::string_view text) {
    std::string out;
    out.reserve(text.size());
    for (const char ch : text) {
        out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(ch))));
    }
    return out;
}

}  // namespace

Keybinds::Keybinds() { reset_defaults(); }

void Keybinds::reset_defaults() {
    for (const DefaultBinding& binding : kDefaults) {
        keys_[static_cast<int>(binding.action)] = parse_keys(binding.names);
    }
}

void Keybinds::load(const std::string& path) {
    path_ = path;
    std::ifstream input(fs_path(path));
    if (!input) {
        std::error_code ec;
        if (std::filesystem::exists(fs_path(path), ec)) {
            std::fprintf(stderr, "[keys] cannot read %s\n", path.c_str());
            return;
        }
        // First run: write the defaults, for the player to edit.
        std::string write_error;
        if (save(&write_error)) {
            std::printf("[keys] wrote default bindings to %s\n", path.c_str());
        } else {
            std::fprintf(stderr, "[keys] cannot write %s: %s\n", path.c_str(),
                         write_error.c_str());
        }
        return;
    }

    std::string line;
    int line_number = 0;
    while (std::getline(input, line)) {
        ++line_number;
        const std::string text = trim(line);
        if (text.empty() || text[0] == '#' || text[0] == '[') continue;
        const std::size_t equals = text.find('=');
        if (equals == std::string::npos) continue;
        const std::string name = trim(text.substr(0, equals));
        const std::string value = trim(text.substr(equals + 1));
        Action action = Action::Count;
        if (!action_from_name(name, &action)) {
            std::fprintf(stderr, "[keys] %s:%d: unknown action '%s'\n",
                         path.c_str(), line_number, name.c_str());
            continue;
        }
        if (value.empty()) {
            // An explicit empty binding unbinds the action (rebinding a key
            // another action held leaves that one without keys).
            keys_[static_cast<int>(action)].clear();
            continue;
        }
        const std::vector<SDL_Keycode> parsed = parse_keys(value);
        if (parsed.empty()) {
            std::fprintf(stderr,
                         "[keys] %s:%d: no valid key names for '%s', keeping "
                         "defaults\n",
                         path.c_str(), line_number, name.c_str());
            continue;
        }
        keys_[static_cast<int>(action)] = parsed;
    }
}

bool Keybinds::down(Action action,
                    const std::unordered_set<SDL_Keycode>& pressed) const {
    if (pressed.empty()) return false;
    for (const SDL_Keycode key : keys_[static_cast<int>(action)]) {
        if (pressed.count(key)) return true;
    }
    return false;
}

bool Keybinds::rebind(Action action, SDL_Keycode key) {
    const int index = static_cast<int>(action);
    if (index < 0 || index >= kActionCount || key == SDLK_UNKNOWN) return false;
    for (int i = 0; i < kActionCount; ++i) {
        std::vector<SDL_Keycode>& keys = keys_[static_cast<std::size_t>(i)];
        keys.erase(std::remove(keys.begin(), keys.end(), key), keys.end());
    }
    keys_[static_cast<std::size_t>(index)] = {key};
    return true;
}

void Keybinds::reset_action(Action action) {
    const int index = static_cast<int>(action);
    if (index < 0 || index >= kActionCount) return;
    for (const DefaultBinding& binding : kDefaults) {
        if (binding.action == action) {
            keys_[static_cast<std::size_t>(index)] = parse_keys(binding.names);
            return;
        }
    }
}

bool Keybinds::save(std::string* error) const {
    if (path_.empty()) {
        if (error) *error = "no bindings file path";
        return false;
    }
    const std::filesystem::path target = fs_path(path_);
    std::error_code ec;
    if (target.has_parent_path()) std::filesystem::create_directories(target.parent_path(), ec);
    std::ofstream output(target, std::ios::trunc);
    if (!output) {
        if (error) *error = "cannot open " + path_;
        return false;
    }
    output << kFileHeader;
    for (int i = 0; i < kActionCount; ++i) {
        output << kActionKeys[i] << " = ";
        bool first = true;
        for (const SDL_Keycode key : keys_[static_cast<std::size_t>(i)]) {
            const char* name = SDL_GetKeyName(key);
            if (!name || !*name || SDL_strcasecmp(name, "unknown") == 0) continue;
            if (!first) output << ", ";
            output << name;
            first = false;
        }
        output << "\n";
    }
    if (!output) {
        if (error) *error = "cannot write " + path_;
        return false;
    }
    if (error) error->clear();
    return true;
}

const char* Keybinds::action_name(Action action) {
    const int index = static_cast<int>(action);
    return index >= 0 && index < kActionCount ? kActionKeys[index] : "";
}

const char* Keybinds::action_label(Action action) {
    const int index = static_cast<int>(action);
    return index >= 0 && index < kActionCount ? kActionLabels[index] : "";
}

bool Keybinds::action_from_name(std::string_view name, Action* action) {
    const std::string text = lowercase(name);
    for (int i = 0; i < kActionCount; ++i) {
        if (text == lowercase(kActionKeys[i]) || text == lowercase(kActionLabels[i])) {
            if (action) *action = static_cast<Action>(i);
            return true;
        }
    }
    return false;
}

std::string Keybinds::describe() const {
    std::string out;
    for (int i = 0; i < kActionCount; ++i) {
        if (!out.empty()) out += ' ';
        out += kActionLabels[i];
        out += '=';
        const std::vector<SDL_Keycode>& keys = keys_[static_cast<std::size_t>(i)];
        if (keys.empty()) out += "(none)";
        for (std::size_t k = 0; k < keys.size(); ++k) {
            if (k) out += '/';
            out += SDL_GetKeyName(keys[k]);
        }
    }
    return out;
}

}  // namespace log2v
