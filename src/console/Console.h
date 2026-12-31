// Translucent bottom command bar (T) with log, history, completion, and bitmap font.
// Pauses the game while open; commands are registered externally via add_command().
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <utility>
#include <vector>

#include "render/Shader.h"

namespace log2v {

class Console {
public:
    enum class Line { Echo, Output, Error };

    struct Command {
        std::string name;          // without the slash
        std::string args;          // usage after the name, e.g. "[realtime|cycle]"
        std::string summary;
        std::vector<std::string> choices;  // first-argument values for Tab
        // Prints its answer through `console`.
        std::function<void(Console&, const std::vector<std::string>&)> run;
    };

    bool init(std::string* error);
    void shutdown();

    bool open() const { return open_; }
    void show();
    void hide();

    void add_command(Command command);

    // SDL_TEXTINPUT: printable text at the caret. Ignored while a binding
    // waits for a key.
    void type(const std::string& utf8);
    // SDL_KEYDOWN. Editing keys, Enter, Esc, Tab and history; `cmd` is Cmd on
    // macOS (Ctrl elsewhere) for paste.
    void key(int keycode, bool repeat, bool cmd, bool ctrl, bool alt, bool shift);
    // Runs the input (Enter); false when it was empty.
    bool submit();

    void print(const std::string& text, Line kind = Line::Output);
    void print_error(const std::string& text) { print(text, Line::Error); }
    void print_echo(const std::string& text) { print(text, Line::Echo); }
    void clear_log();

    // The next unmodified key is bound. Escape cancels; Delete/Backspace (and
    // `on_reset`) restore the default.
    void capture_key(std::function<void(int)> on_key, std::string prompt,
                     std::function<void()> on_reset = {});

    // Draws over the bottom of the game's GL viewport at (game_x, game_y), which
    // is the bottom-left corner in drawable pixels. No-op while closed.
    void draw(int game_x, int game_y, int game_w, int game_h, float scale,
              double now);

    const std::string& input() const { return input_; }
    const std::vector<Command>& commands() const { return commands_; }

private:
    struct Message {
        Line kind = Line::Output;
        std::string text;
    };
    // One row of the candidate list over the input: `fill` is what Tab or
    // Enter puts in the field; `pick` rows can be selected with Up/Down
    // (a usage line cannot).
    struct Suggestion {
        std::string label, summary, fill;
        bool pick = false;
    };
    bool capturing() const { return static_cast<bool>(capture_); }

    void insert(const std::string& utf8);
    void erase_range(std::size_t from, std::size_t to);
    void move_caret(std::size_t to);
    void edit_history(int direction);
    void complete();
    void paste_clipboard();
    // Command names (or first-argument choices) matching the current input.
    std::vector<const Command*> matches() const;
    std::vector<Suggestion> suggestions() const;
    // Up/Down over the candidate list; false when there is none to move in.
    bool select_suggestion(int direction);
    // Puts the selected candidate in the field; false when it already is.
    bool accept_suggestion();
    void input_changed();
    void draw_raster(int width, int height_limit, float scale, bool caret_on);

    bool open_ = false;
    bool dirty_ = true;
    std::string input_;
    std::size_t caret_ = 0;
    std::string history_draft_;
    std::size_t history_index_ = 0;  // history_.size(): editing a fresh line
    bool browsing_history_ = false;  // Up/Down recall lines until the next edit
    std::size_t selected_ = 0;       // candidate list row
    std::size_t list_scroll_ = 0;    // first candidate row shown
    std::vector<std::string> history_;
    std::vector<Message> messages_;
    std::vector<Command> commands_;
    std::function<void(int)> capture_;
    std::function<void()> capture_reset_;
    std::string capture_prompt_;

    // The blocky font's pixel size and the last raster's layout.
    std::vector<std::uint8_t> pixels_;
    float raster_scale_ = 0.0f;
    int raster_w_ = 0, raster_limit_h_ = 0;  // the last raster's inputs
    int tex_w_ = 0, tex_h_ = 0;
    int caret_phase_ = -1;

    ShaderProgram shader_;
    GLuint texture_ = 0, vao_ = 0, vbo_ = 0;
};

}  // namespace log2v
