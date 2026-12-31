// The command bar's game commands: /help, /time, /set-time,
// /render-distance, /key-bindings and /clear. Split from Console so the bar
// stays a generic text field and log.
#pragma once

namespace log2v {

class Console;
class DayClock;
class Keybinds;
struct RenderOptions;

void register_console_commands(Console& console, DayClock& clock, RenderOptions& render,
                               Keybinds& keybinds);

}  // namespace log2v
