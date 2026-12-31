#include "console/ConsoleCommands.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <string>
#include <string_view>
#include <vector>

#include <SDL.h>

#include "console/Console.h"
#include "input/Keybinds.h"
#include "render/DayCycle.h"
#include "render/Renderer.h"

namespace log2v {
namespace {

struct DistanceLevel {
    const char* name;
    int mesh_radius;
    int relief_radius;
    const char* note;
};

// Mesh radius in tiles round the view's centre, which the renderer's window
// grows to hold (176 tiles across up to medium), and the fog closes before.
// At the default camera the screen shows about 50 tiles, so low cuts the view
// visibly; high and max matter when the camera looks towards the horizon.
constexpr DistanceLevel kDistanceLevels[] = {
    {"low", 32, 12, "near detail, the cheapest"},
    {"medium", 80, 24, "mid-range detail, faster rebuilds"},
    {"high", 128, 32, "far terrain, slower rebuilds"},
    {"max", 192, 48, "the whole area round you, the default"},
};

std::string lowercase(std::string_view text) {
    std::string out;
    out.reserve(text.size());
    for (const char ch : text) {
        out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(ch))));
    }
    return out;
}

std::string trim(const std::string& text) {
    const std::size_t begin = text.find_first_not_of(" \t\r\n");
    if (begin == std::string::npos) return {};
    const std::size_t end = text.find_last_not_of(" \t\r\n");
    return text.substr(begin, end - begin + 1);
}

std::string join(const std::vector<std::string>& words, std::size_t from) {
    std::string out;
    for (std::size_t i = from; i < words.size(); ++i) {
        if (!out.empty()) out += ' ';
        out += words[i];
    }
    return out;
}

std::string minutes_text(float minutes) {
    char text[16];
    if (std::fabs(minutes - std::round(minutes)) < 0.05f) {
        std::snprintf(text, sizeof text, "%.0f", minutes);
    } else {
        std::snprintf(text, sizeof text, "%.1f", minutes);
    }
    return text;
}

std::string time_label(const DayClock& clock) {
    switch (clock.mode()) {
        case DayClock::Mode::RealTime:
            return "following the real-world clock (now " +
                   format_hour(current_local_hour()) + ")";
        case DayClock::Mode::Cycle:
            return "a full day every " + minutes_text(clock.cycle_minutes()) +
                   " minutes of play (now " + format_hour(clock.hour()) + ")";
        case DayClock::Mode::Fixed:
            return "fixed at " + format_hour(clock.hour());
    }
    return "unknown";
}

// "20", "20-mins", "20m", "20-minutes": minutes for one full 24-hour day.
bool parse_minutes(const std::string& text, float* minutes) {
    std::string value = lowercase(trim(text));
    const char* suffixes[] = {"-minutes", "-minute", "-mins", "-min", "minutes", "minute",
                              "mins", "min", "-m", "m"};
    for (const char* suffix : suffixes) {
        const std::size_t length = std::strlen(suffix);
        if (value.size() > length && value.compare(value.size() - length, length, suffix) == 0) {
            value.resize(value.size() - length);
            break;
        }
    }
    if (value.empty()) return false;
    char* end = nullptr;
    const float parsed = std::strtof(value.c_str(), &end);
    if (end == value.c_str() || *end != '\0' || !std::isfinite(parsed) || parsed <= 0.0f) {
        return false;
    }
    *minutes = std::clamp(parsed, 1.0f, 1440.0f);
    return true;
}

bool minutes_word(const std::string& text) {
    const std::string lower = lowercase(text);
    return lower == "min" || lower == "mins" || lower == "minute" || lower == "minutes" ||
           lower == "m";
}

const DistanceLevel* find_distance(const std::string& name) {
    const std::string lower = lowercase(name);
    for (const DistanceLevel& level : kDistanceLevels) {
        if (lower == level.name) return &level;
    }
    return nullptr;
}

int current_distance_level(const RenderOptions& render) {
    for (int i = 0; i < static_cast<int>(std::size(kDistanceLevels)); ++i) {
        if (render.terrain.mesh_radius == kDistanceLevels[i].mesh_radius &&
            render.terrain.relief_radius == kDistanceLevels[i].relief_radius) {
            return i;
        }
    }
    return -1;
}

std::string distance_label(const RenderOptions& render) {
    const int level = current_distance_level(render);
    if (level < 0) {
        return "custom (terrain " + std::to_string(render.terrain.mesh_radius) +
               " tiles, relief " + std::to_string(render.terrain.relief_radius) + ")";
    }
    return std::string(kDistanceLevels[level].name) + " (terrain " +
           std::to_string(render.terrain.mesh_radius) + " tiles, relief " +
           std::to_string(render.terrain.relief_radius) + ")";
}

bool find_action(const std::string& name, Action* action) {
    return Keybinds::action_from_name(name, action);
}

// Keys the app reads itself in poll_events: binding one to a GBA button would
// double-trigger (T opens this bar, P pauses, ...), so the command refuses.
bool app_key(SDL_Keycode key) {
    switch (key) {
        case SDLK_ESCAPE:
        case SDLK_t:
        case SDLK_v:
        case SDLK_c:
        case SDLK_f:
        case SDLK_p:
        case SDLK_TAB:
        case SDLK_F5:
        case SDLK_F6:
        case SDLK_F8:
        case SDLK_F11:
        case SDLK_F12:
        case SDLK_LEFTBRACKET:
        case SDLK_RIGHTBRACKET:
        case SDLK_SEMICOLON:
        case SDLK_QUOTE:
        case SDLK_MINUS:
        case SDLK_EQUALS:
        case SDLK_PLUS:
        case SDLK_KP_MINUS:
        case SDLK_KP_PLUS:
            return true;
        default:
            return false;
    }
}

std::string keys_text(const Keybinds& keybinds, Action action) {
    std::string out;
    for (const SDL_Keycode key : keybinds.keys(action)) {
        if (!out.empty()) out += '/';
        out += SDL_GetKeyName(key);
    }
    return out.empty() ? "(none)" : out;
}

bool save_bindings(Console& console, const Keybinds& keybinds) {
    std::string error;
    if (keybinds.save(&error)) return true;
    console.print_error("Could not save the key bindings: " + error);
    return false;
}

void bind_key(Console& console, Keybinds& keybinds, Action action, SDL_Keycode key) {
    const std::string label = Keybinds::action_label(action);
    const std::string name = SDL_GetKeyName(key);
    if (app_key(key)) {
        console.print_error(name +
                            " is an app key (T, V, C, F, P, Tab, Esc, camera/zoom and the "
                            "function keys stay with the app). Choose another key.");
        return;
    }
    if (!keybinds.rebind(action, key)) {
        console.print_error("Cannot bind " + name + " to " + label + ".");
        return;
    }
    if (save_bindings(console, keybinds)) {
        console.print("Bound " + label + " to " + name + " and saved the bindings.");
    }
    std::string unbound;
    for (int i = 0; i < kActionCount; ++i) {
        const Action other = static_cast<Action>(i);
        if (!keybinds.keys(other).empty()) continue;
        if (!unbound.empty()) unbound += ", ";
        unbound += Keybinds::action_label(other);
    }
    if (!unbound.empty()) {
        console.print("No key is left for " + unbound +
                      ". Rebind it with /key-bindings ACTION, or reset the defaults.");
    }
}

void register_help(Console& console) {
    console.add_command(
        {"help", "[command]", "list commands or explain one",
         {"time", "set-time", "render-distance", "key-bindings", "clear"},
         [](Console& c, const std::vector<std::string>& args) {
             if (!args.empty()) {
                 const std::string name = lowercase(args[0]);
                 for (const Console::Command& command : c.commands()) {
                     if (lowercase(command.name) != name) continue;
                     std::string usage = "/" + command.name;
                     if (!command.args.empty()) usage += " " + command.args;
                     c.print(usage);
                     c.print(command.summary);
                     if (!command.choices.empty()) {
                         std::string choices;
                         for (const std::string& choice : command.choices) {
                             if (!choices.empty()) choices += ", ";
                             choices += choice;
                         }
                         c.print("Values: " + choices + ".");
                     }
                     return;
                 }
                 c.print_error("No command '" + args[0] + "'.");
                 return;
             }
             for (const Console::Command& command : c.commands()) {
                 std::string usage = "/" + command.name;
                 if (!command.args.empty()) usage += " " + command.args;
                 c.print(usage + "  -  " + command.summary);
             }
         }});
}

void register_time(Console& console, DayClock& clock) {
    console.add_command(
        {"time", "[realtime|cycle [minutes]|20-mins]",
         "real clock or a compressed day-night cycle",
         {"realtime", "cycle", "20-mins"},
         [&clock](Console& c, const std::vector<std::string>& args) {
             if (args.empty()) {
                 c.print("Time is " + time_label(clock) + ".");
                 c.print("Use /time realtime, /time cycle [minutes], or /time 20-mins.");
                 return;
             }
             const std::string mode = lowercase(args[0]);
             if (mode == "realtime" || mode == "real" || mode == "clock" || mode == "auto" ||
                 mode == "now") {
                 clock.set_real_time();
                 c.print("Time follows your computer's clock (now " +
                         format_hour(current_local_hour()) + ").");
                 return;
             }
             float minutes = 20.0f;
             if (mode == "cycle" || mode == "loop") {
                 if (args.size() >= 2 && !parse_minutes(args[1], &minutes)) {
                     c.print_error("Usage: /time cycle [minutes] (for example /time cycle 20).");
                     return;
                 }
                 if (args.size() > 2) {
                     c.print_error("Usage: /time cycle [minutes].");
                     return;
                 }
             } else {
                 if (!parse_minutes(args[0], &minutes)) {
                     c.print_error("Usage: /time [realtime|cycle [minutes]|20-mins].");
                     return;
                 }
                 // "/time 20 mins" reads naturally too.
                 if (args.size() > 1 &&
                     !(args.size() == 2 && minutes_word(args[1]))) {
                     c.print_error("Usage: /time [realtime|cycle [minutes]|20-mins].");
                     return;
                 }
             }
             clock.set_cycle(minutes);
             c.print("Time cycles: a full 24-hour day every " +
                     minutes_text(clock.cycle_minutes()) + " minutes of play (now " +
                     format_hour(clock.hour()) + ").");
             c.print("Stays in effect until /time or /set-time changes it.");
         }});
}

void register_set_time(Console& console, DayClock& clock) {
    console.add_command(
        {"set-time", "[day|sunset|night|dawn|dusk|HH:MM]",
         "hold one hour until /time or /set-time changes it",
         {"day", "sunset", "night", "dawn", "dusk", "noon", "midnight"},
         [&clock](Console& c, const std::vector<std::string>& args) {
             if (args.empty()) {
                 if (clock.mode() == DayClock::Mode::Fixed) {
                     c.print("Time is fixed at " + format_hour(clock.hour()) +
                             ". It stays until /time or /set-time changes it.");
                 } else {
                     c.print("Time is " + time_label(clock) + ".");
                 }
                 c.print("Use /set-time day, /set-time sunset, /set-time night or an hour.");
                 return;
             }
             if (args.size() > 1) {
                 c.print_error("Usage: /set-time [day|sunset|night|dawn|dusk|HH:MM].");
                 return;
             }
             float hour = 0.0f;
             if (!parse_time_of_day(args[0], &hour)) {
                 c.print_error(
                     "Usage: /set-time [day|sunset|night|dawn|dusk|HH:MM] (for example "
                     "/set-time sunset).");
                 return;
             }
             if (hour < 0.0f) {
                 clock.set_real_time();
                 c.print("Time follows your computer's clock (now " +
                         format_hour(current_local_hour()) + ").");
                 return;
             }
             clock.set_fixed(hour);
             c.print("Time fixed at " + format_hour(clock.hour()) +
                     ". It stays until /time or /set-time changes it.");
         }});
}

void register_render_distance(Console& console, RenderOptions& render) {
    console.add_command(
        {"render-distance", "[low|medium|high|max]",
         "how far terrain is meshed and detailed",
         {"low", "medium", "high", "max"},
         [&render](Console& c, const std::vector<std::string>& args) {
             if (args.empty()) {
                 c.print("Render distance is " + distance_label(render) + ".");
                 std::string levels;
                 for (const DistanceLevel& level : kDistanceLevels) {
                     if (!levels.empty()) levels += " | ";
                     levels += std::string(level.name) + " " +
                               std::to_string(level.mesh_radius) + "/" +
                               std::to_string(level.relief_radius);
                 }
                 c.print(levels + " (terrain tiles / relief tiles).");
                 c.print("Use /render-distance low, medium, high or max.");
                 return;
             }
             const DistanceLevel* level =
                 args.size() == 1 ? find_distance(args[0]) : nullptr;
             if (!level) {
                 c.print_error("Usage: /render-distance [low|medium|high|max].");
                 return;
             }
             render.terrain.mesh_radius = level->mesh_radius;
             render.terrain.relief_radius = level->relief_radius;
             c.print("Render distance: " + std::string(level->name) + " - terrain " +
                     std::to_string(level->mesh_radius) + " tiles, relief " +
                     std::to_string(level->relief_radius) + " (" + level->note + ").");
         }});
}

void register_key_bindings(Console& console, Keybinds& keybinds) {
    std::vector<std::string> choices{"reset"};
    for (int i = 0; i < kActionCount; ++i) {
        choices.emplace_back(Keybinds::action_name(static_cast<Action>(i)));
    }
    console.add_command(
        {"key-bindings", "[action [key]] | reset", "show or change the GBA button keys",
         choices,
         [&keybinds](Console& c, const std::vector<std::string>& args) {
             if (args.empty()) {
                 c.print("Key bindings (T, V, C, F, P, Tab and Esc are app keys):");
                 std::string line;
                 for (int i = 0; i < kActionCount; ++i) {
                     const Action action = static_cast<Action>(i);
                     if (i) line += "  ";
                     line += Keybinds::action_label(action);
                     line += '=';
                     line += keys_text(keybinds, action);
                 }
                 c.print(line);
                 c.print("Use /key-bindings ACTION (then press a key) or /key-bindings "
                         "ACTION KEY. /key-bindings reset restores the defaults.");
                 return;
             }
             if (lowercase(args[0]) == "reset") {
                 keybinds.reset_defaults();
                 if (save_bindings(c, keybinds)) c.print("Restored the default key bindings.");
                 return;
             }
             Action action = Action::Count;
             if (!find_action(args[0], &action)) {
                 c.print_error("Unknown action '" + args[0] +
                              "'. Actions: up, down, left, right, a, b, start, select, l, r.");
                 return;
             }
             if (args.size() >= 2) {
                 const std::string name = join(args, 1);
                 const SDL_Keycode key = SDL_GetKeyFromName(name.c_str());
                 if (key == SDLK_UNKNOWN) {
                     c.print_error("No SDL key named '" + name +
                                   "'. Try W, Space, Left Shift or Return.");
                     return;
                 }
                 bind_key(c, keybinds, action, key);
                 return;
             }
             const std::string label = Keybinds::action_label(action);
             Console* self = &c;
             c.capture_key(
                 [self, &keybinds, action](int key) {
                     bind_key(*self, keybinds, action, static_cast<SDL_Keycode>(key));
                 },
                 "Press the new key for " + label + ". Esc cancels, Delete restores the default.",
                 [self, &keybinds, action]() {
                     keybinds.reset_action(action);
                     if (save_bindings(*self, keybinds)) {
                         self->print(std::string("Restored ") + Keybinds::action_label(action) +
                                     " to " + keys_text(keybinds, action) + ".");
                     }
                 });
         }});
}

void register_clear(Console& console) {
    console.add_command({"clear", "", "clear the command log", {},
                         [](Console& c, const std::vector<std::string>&) { c.clear_log(); }});
}

}  // namespace

void register_console_commands(Console& console, DayClock& clock, RenderOptions& render,
                               Keybinds& keybinds) {
    register_help(console);
    register_time(console, clock);
    register_set_time(console, clock);
    register_render_distance(console, render);
    register_key_bindings(console, keybinds);
    register_clear(console);
}

}  // namespace log2v
