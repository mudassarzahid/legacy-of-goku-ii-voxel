// The command bar's text editing, command dispatch, completion and software
// rasterizer (a 5x8 built-in font into a translucent RGBA strip).
#include "console/Console.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include <SDL.h>

#include "console/ConsoleFont.h"
#include "shaders_embedded.h"

namespace log2v {
namespace {

constexpr int kMaxHistory = 50;
constexpr int kMaxMessages = 200;
constexpr int kMaxSuggestions = 8;  // visible rows; the list scrolls
constexpr int kMaxMessageRows = 8;

struct Rgba {
    std::uint8_t r, g, b, a;
};

constexpr Rgba kPanel{8, 10, 14, 200};
constexpr Rgba kInput{22, 27, 36, 214};
constexpr Rgba kBorder{88, 100, 118, 200};
constexpr Rgba kText{230, 233, 238, 255};
constexpr Rgba kEcho{246, 207, 110, 255};
constexpr Rgba kError{255, 150, 140, 255};
constexpr Rgba kMuted{150, 157, 170, 255};
constexpr Rgba kPrompt{120, 180, 255, 255};
constexpr Rgba kSelect{52, 74, 112, 230};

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

// Keeps a trailing space: "/time " must suggest arguments, not the command.
std::string trim_leading(const std::string& text) {
    const std::size_t begin = text.find_first_not_of(" \t");
    return begin == std::string::npos ? std::string() : text.substr(begin);
}

bool starts_with_ci(const std::string& text, const std::string& prefix) {
    if (prefix.size() > text.size()) return false;
    return lowercase(text.substr(0, prefix.size())) == lowercase(prefix);
}

std::vector<std::string> split_words(const std::string& text) {
    std::vector<std::string> words;
    std::istringstream stream(text);
    std::string word;
    while (stream >> word) words.push_back(word);
    return words;
}

std::size_t prev_char(const std::string& text, std::size_t index) {
    if (index == 0) return 0;
    --index;
    while (index > 0 && (static_cast<unsigned char>(text[index]) & 0xC0u) == 0x80u) --index;
    return index;
}

std::size_t next_char(const std::string& text, std::size_t index) {
    if (index >= text.size()) return text.size();
    ++index;
    while (index < text.size() && (static_cast<unsigned char>(text[index]) & 0xC0u) == 0x80u) ++index;
    return index;
}

std::size_t char_index(const std::string& text, std::size_t byte) {
    if (byte > text.size()) byte = text.size();
    std::size_t count = 0;
    for (std::size_t i = 0; i < byte; ++count) i = next_char(text, i);
    return count;
}

std::size_t byte_index(const std::string& text, std::size_t characters) {
    std::size_t i = 0;
    for (std::size_t n = 0; n < characters && i < text.size(); ++n) i = next_char(text, i);
    return i;
}

std::string common_prefix(const std::vector<std::string>& values) {
    if (values.empty()) return {};
    std::string prefix = values.front();
    for (const std::string& value : values) {
        std::size_t i = 0;
        while (i < prefix.size() && i < value.size() &&
               std::tolower(static_cast<unsigned char>(prefix[i])) ==
                   std::tolower(static_cast<unsigned char>(value[i]))) {
            ++i;
        }
        prefix.resize(i);
        if (prefix.empty()) break;
    }
    return prefix;
}

std::vector<std::string> wrap_text(const std::string& text, std::size_t columns) {
    std::vector<std::string> lines;
    if (columns < 4) columns = 4;
    std::string line;
    std::size_t line_chars = 0;
    auto push_line = [&]() {
        while (!line.empty() && line.back() == ' ') line.pop_back();
        lines.push_back(line);
        line.clear();
        line_chars = 0;
    };
    for (std::size_t i = 0; i < text.size();) {
        const std::size_t next = next_char(text, i);
        const std::string unit = text.substr(i, next - i);
        if (unit == "\n") {
            push_line();
            i = next;
            continue;
        }
        const bool space = unit == " ";
        if (space && line_chars > 0 && line.back() == ' ') {
            i = next;
            continue;
        }
        if (line_chars + 1 > columns) {
            // Break at the last space in the line when there is one.
            const std::size_t at = line.find_last_of(' ');
            if (at != std::string::npos && at > 0) {
                std::string rest = line.substr(at + 1);
                line.resize(at);
                push_line();
                line = rest;
                line_chars = rest.size();
            } else {
                push_line();
            }
        }
        line += unit;
        ++line_chars;
        i = next;
    }
    if (!line.empty() || lines.empty()) push_line();
    return lines;
}

bool is_modifier_key(SDL_Keycode key) {
    switch (key) {
        case SDLK_LSHIFT:
        case SDLK_RSHIFT:
        case SDLK_LCTRL:
        case SDLK_RCTRL:
        case SDLK_LALT:
        case SDLK_RALT:
        case SDLK_LGUI:
        case SDLK_RGUI:
        case SDLK_CAPSLOCK:
        case SDLK_NUMLOCKCLEAR:
            return true;
        default:
            return false;
    }
}

class Raster {
public:
    Raster(std::vector<std::uint8_t>& pixels, int width, int height, int font)
        : px_(pixels), w_(width), h_(height), font_(font) {}

    void fill(int x, int y, int w, int h, Rgba c) {
        const int x0 = std::max(0, x), y0 = std::max(0, y);
        const int x1 = std::min(w_, x + w), y1 = std::min(h_, y + h);
        for (int yy = y0; yy < y1; ++yy) {
            for (int xx = x0; xx < x1; ++xx) {
                std::uint8_t* p = px_.data() + (static_cast<std::size_t>(yy) * w_ + xx) * 4;
                p[0] = c.r;
                p[1] = c.g;
                p[2] = c.b;
                p[3] = c.a;
            }
        }
    }

    void glyph(int x, int y, char ch, Rgba c) {
        const console_font::Glyph& g = console_font::glyph(ch);
        const int scale = font_;
        for (int row = 0; row < console_font::kHeight; ++row) {
            for (int col = 0; col < console_font::kWidth; ++col) {
                if ((g.rows[row] & (1u << (console_font::kWidth - 1 - col))) == 0) continue;
                fill(x + col * scale, y + row * scale, scale, scale, c);
            }
        }
    }

    // Draws `text` from (x, y), one line, at most `max_chars` characters.
    void text(int x, int y, const std::string& text, Rgba c, int max_chars = -1) {
        int count = 0;
        for (std::size_t i = 0; i < text.size() && (max_chars < 0 || count < max_chars);) {
            const std::size_t next = next_char(text, i);
            const unsigned char ch = static_cast<unsigned char>(text[i]);
            char shown = (next - i == 1 && ch >= 32 && ch < 127) ? static_cast<char>(ch) : '?';
            glyph(x, y, shown, c);
            x += console_font::kAdvance * font_;
            ++count;
            i = next;
        }
    }

private:
    std::vector<std::uint8_t>& px_;
    int w_, h_, font_;
};

}  // namespace

bool Console::init(std::string* error) {
    if (!shader_.build(shaders::kScreenVert, shaders::kScreenFrag, "console", error)) {
        return false;
    }
    glGenTextures(1, &texture_);
    glBindTexture(GL_TEXTURE_2D, texture_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    // v = 0 at the top: the raster's first row is what the player sees first.
    const float quad[] = {-1, -1, 0, 1, 1, -1, 1, 1, -1, 1, 0, 0, 1, 1, 1, 0};
    glGenVertexArrays(1, &vao_);
    glGenBuffers(1, &vbo_);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    glBufferData(GL_ARRAY_BUFFER, sizeof(quad), quad, GL_STATIC_DRAW);
    const GLint pos = glGetAttribLocation(shader_.id(), "aPos");
    const GLint uv = glGetAttribLocation(shader_.id(), "aUV");
    glEnableVertexAttribArray(static_cast<GLuint>(pos));
    glVertexAttribPointer(static_cast<GLuint>(pos), 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), nullptr);
    glEnableVertexAttribArray(static_cast<GLuint>(uv));
    glVertexAttribPointer(static_cast<GLuint>(uv), 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float),
                          reinterpret_cast<const void*>(2 * sizeof(float)));
    glBindVertexArray(0);
    glBindBuffer(GL_ARRAY_BUFFER, 0);
    return true;
}

void Console::shutdown() {
    if (texture_) glDeleteTextures(1, &texture_);
    if (vbo_) glDeleteBuffers(1, &vbo_);
    if (vao_) glDeleteVertexArrays(1, &vao_);
    texture_ = vbo_ = vao_ = 0;
    shader_.destroy();
}

void Console::add_command(Command command) {
    commands_.push_back(std::move(command));
    dirty_ = true;
}

void Console::show() {
    if (open_) return;
    open_ = true;
    input_.clear();
    caret_ = 0;
    history_index_ = history_.size();
    history_draft_.clear();
    input_changed();
}

void Console::input_changed() {
    browsing_history_ = false;
    selected_ = 0;
    list_scroll_ = 0;
    dirty_ = true;
}

void Console::hide() {
    if (!open_) return;
    open_ = false;
    capture_ = nullptr;
    capture_reset_ = nullptr;
    capture_prompt_.clear();
    dirty_ = true;
}

void Console::print(const std::string& text, Line kind) {
    std::size_t begin = 0;
    while (begin <= text.size()) {
        const std::size_t end = text.find('\n', begin);
        const std::string line =
            end == std::string::npos ? text.substr(begin) : text.substr(begin, end - begin);
        if (!line.empty() || end != std::string::npos) {
            messages_.push_back({kind, line});
        }
        if (end == std::string::npos) break;
        begin = end + 1;
    }
    if (messages_.size() > static_cast<std::size_t>(kMaxMessages)) {
        messages_.erase(messages_.begin(),
                        messages_.begin() + static_cast<long>(messages_.size() - kMaxMessages));
    }
    dirty_ = true;
}

void Console::clear_log() {
    messages_.clear();
    dirty_ = true;
}

void Console::capture_key(std::function<void(int)> on_key, std::string prompt,
                          std::function<void()> on_reset) {
    capture_ = std::move(on_key);
    capture_reset_ = std::move(on_reset);
    capture_prompt_ = std::move(prompt);
    dirty_ = true;
}

void Console::type(const std::string& utf8) {
    if (!open_ || capturing() || utf8.empty()) return;
    insert(utf8);
}

void Console::insert(const std::string& utf8) {
    if (utf8.empty()) return;
    input_.insert(caret_, utf8);
    caret_ += utf8.size();
    input_changed();
}

void Console::erase_range(std::size_t from, std::size_t to) {
    from = std::min(from, input_.size());
    to = std::min(std::max(to, from), input_.size());
    if (to == from) return;
    input_.erase(from, to - from);
    caret_ = from;
    input_changed();
}

void Console::move_caret(std::size_t to) {
    caret_ = std::min(to, input_.size());
    dirty_ = true;
}

void Console::edit_history(int direction) {
    if (history_.empty()) return;
    if (history_index_ >= history_.size()) {
        history_index_ = history_.size();
        history_draft_ = input_;
    }
    if (direction < 0) {
        if (history_index_ > 0) --history_index_;
    } else if (history_index_ < history_.size()) {
        ++history_index_;
    }
    input_ = history_index_ == history_.size() ? history_draft_ : history_[history_index_];
    caret_ = input_.size();
    selected_ = 0;
    list_scroll_ = 0;
    browsing_history_ = true;
    dirty_ = true;
}

void Console::paste_clipboard() {
    char* text = SDL_GetClipboardText();
    if (!text) return;
    std::string paste;
    for (const char ch : std::string(text)) {
        const unsigned char byte = static_cast<unsigned char>(ch);
        if (ch == '\r' || ch == '\n' || ch == '\t') paste += ' ';
        else if (byte >= 32) paste += ch;
    }
    SDL_free(text);
    insert(paste);
}

std::vector<const Console::Command*> Console::matches() const {
    std::vector<const Command*> out;
    const std::string text = trim_leading(input_);
    if (text.empty() || text[0] != '/') return out;
    const std::string body = text.substr(1);
    if (body.find(' ') != std::string::npos) return out;
    const std::string prefix = lowercase(body);
    for (const Command& command : commands_) {
        if (starts_with_ci(command.name, prefix)) out.push_back(&command);
    }
    return out;
}

std::vector<Console::Suggestion> Console::suggestions() const {
    std::vector<Suggestion> out;
    const std::string text = trim_leading(input_);
    if (text.empty() || text[0] != '/') return out;
    const std::string body = text.substr(1);
    const std::size_t space = body.find(' ');
    if (space == std::string::npos) {
        for (const Command* command : matches()) {
            std::string usage = "/" + command->name;
            if (!command->args.empty()) usage += " " + command->args;
            // A command without arguments runs on the next Enter.
            std::string fill = "/" + command->name;
            if (!command->args.empty()) fill += " ";
            out.push_back({std::move(usage), command->summary, std::move(fill), true});
        }
        return out;
    }
    const std::string name = body.substr(0, space);
    const Command* found = nullptr;
    for (const Command& command : commands_) {
        if (lowercase(command.name) == lowercase(name)) {
            found = &command;
            break;
        }
    }
    if (!found) return out;
    const std::string rest = trim_leading(body.substr(space + 1));
    const std::size_t last_space = rest.find_last_of(' ');
    const std::string word =
        last_space == std::string::npos ? rest : rest.substr(last_space + 1);
    const std::string before =
        "/" + found->name + " " + (last_space == std::string::npos ? std::string()
                                                                   : rest.substr(0, last_space + 1));
    // Choices are first-argument values: past it only the usage helps.
    if (last_space == std::string::npos) {
        for (const std::string& choice : found->choices) {
            if (starts_with_ci(choice, word)) out.push_back({choice, {}, before + choice, true});
        }
    }
    if (out.empty()) {
        out.push_back({"/" + found->name + " " + found->args, found->summary, {}, false});
    }
    return out;
}

bool Console::select_suggestion(int direction) {
    if (browsing_history_) return false;
    const std::vector<Suggestion> list = suggestions();
    if (list.empty() || !list.front().pick) return false;
    const std::size_t n = list.size();
    selected_ = direction < 0 ? (selected_ + n - 1) % n : (selected_ + 1) % n;
    dirty_ = true;
    return true;
}

bool Console::accept_suggestion() {
    const std::vector<Suggestion> list = suggestions();
    if (list.empty() || !list.front().pick) return false;
    const Suggestion& pick = list[std::min(selected_, list.size() - 1)];
    if (lowercase(trim(pick.fill)) == lowercase(trim(input_))) return false;
    input_ = pick.fill;
    caret_ = input_.size();
    input_changed();
    return true;
}

void Console::complete() {
    const std::string text = trim_leading(input_);
    if (text.empty() || text[0] != '/') return;
    const std::string body = text.substr(1);
    const std::size_t space = body.find(' ');
    if (space == std::string::npos) {
        std::vector<std::string> names;
        for (const Command* command : matches()) names.push_back(command->name);
        if (names.empty()) return;
        std::string prefix = common_prefix(names);
        if (prefix.empty()) return;
        input_ = "/" + prefix;
        if (names.size() == 1) input_ += " ";
        caret_ = input_.size();
        input_changed();
        return;
    }
    const std::string name = body.substr(0, space);
    const Command* found = nullptr;
    for (const Command& command : commands_) {
        if (lowercase(command.name) == lowercase(name)) {
            found = &command;
            break;
        }
    }
    if (!found || found->choices.empty()) return;
    std::string rest = trim(body.substr(space + 1));
    const std::size_t last_space = rest.find_last_of(' ');
    const std::string word =
        last_space == std::string::npos ? rest : rest.substr(last_space + 1);
    std::vector<std::string> choices;
    for (const std::string& choice : found->choices) {
        if (starts_with_ci(choice, word)) choices.push_back(choice);
    }
    if (choices.empty()) return;
    std::string prefix = common_prefix(choices);
    if (prefix.empty()) return;
    if (last_space == std::string::npos) {
        input_ = "/" + name + " " + prefix;
    } else {
        input_ = "/" + name + " " + rest.substr(0, last_space + 1) + prefix;
    }
    if (choices.size() == 1) input_ += " ";
    caret_ = input_.size();
    input_changed();
}

void Console::key(int keycode, bool repeat, bool cmd, bool ctrl, bool alt, bool shift) {
    if (!open_) return;
    const SDL_Keycode key = static_cast<SDL_Keycode>(keycode);
    if (capturing()) {
        if (key == SDLK_ESCAPE) {
            capture_ = nullptr;
            capture_reset_ = nullptr;
            capture_prompt_.clear();
            print("Key binding cancelled.");
            dirty_ = true;
            return;
        }
        if (key == SDLK_BACKSPACE || key == SDLK_DELETE) {
            if (capture_reset_) {
                auto reset = std::move(capture_reset_);
                capture_ = nullptr;
                capture_reset_ = nullptr;
                capture_prompt_.clear();
                reset();
            }
            dirty_ = true;
            return;
        }
        if (cmd || ctrl || alt || is_modifier_key(key) || key == SDLK_UNKNOWN) return;
        auto bind = std::move(capture_);
        capture_ = nullptr;
        capture_reset_ = nullptr;
        capture_prompt_.clear();
        if (bind) bind(keycode);
        dirty_ = true;
        return;
    }
    if ((cmd || ctrl) && key == SDLK_v) {
        paste_clipboard();
        return;
    }
    if (repeat) {
        switch (key) {
            case SDLK_BACKSPACE:
            case SDLK_DELETE:
            case SDLK_LEFT:
            case SDLK_RIGHT:
            case SDLK_UP:
            case SDLK_DOWN:
            case SDLK_HOME:
            case SDLK_END:
                break;
            default:
                return;
        }
    }
    switch (key) {
        case SDLK_RETURN:
        case SDLK_KP_ENTER:
            // A half-typed name or value takes the selected candidate first;
            // a complete one runs.
            if (!accept_suggestion()) submit();
            break;
        case SDLK_ESCAPE:
            hide();
            break;
        case SDLK_BACKSPACE:
            if (caret_ > 0) erase_range(prev_char(input_, caret_), caret_);
            break;
        case SDLK_DELETE:
            erase_range(caret_, next_char(input_, caret_));
            break;
        case SDLK_LEFT:
            move_caret(prev_char(input_, caret_));
            break;
        case SDLK_RIGHT:
            move_caret(next_char(input_, caret_));
            break;
        case SDLK_HOME:
            move_caret(0);
            break;
        case SDLK_END:
            move_caret(input_.size());
            break;
        case SDLK_UP:
            if (!select_suggestion(-1)) edit_history(-1);
            break;
        case SDLK_DOWN:
            if (!select_suggestion(1)) edit_history(1);
            break;
        case SDLK_TAB:
            if (shift) {
                select_suggestion(-1);
            } else if (!browsing_history_ && suggestions().size() > 1 && selected_ > 0) {
                accept_suggestion();
            } else {
                complete();
            }
            break;
        default:
            break;
    }
}

bool Console::submit() {
    if (!open_ || capturing()) return false;
    const std::string line = trim(input_);
    if (line.empty()) return false;
    if (history_.empty() || history_.back() != line) {
        history_.push_back(line);
        if (history_.size() > static_cast<std::size_t>(kMaxHistory)) history_.erase(history_.begin());
    }
    history_index_ = history_.size();
    history_draft_.clear();
    print_echo("> " + line);
    input_.clear();
    caret_ = 0;
    input_changed();
    if (line[0] != '/') {
        print_error("Commands start with / - type /help.");
        return true;
    }
    const std::vector<std::string> words = split_words(line.substr(1));
    if (words.empty()) {
        print_error("Type a command after the slash - /help lists them.");
        return true;
    }
    const Command* found = nullptr;
    for (const Command& command : commands_) {
        if (lowercase(command.name) == lowercase(words.front())) {
            found = &command;
            break;
        }
    }
    if (!found) {
        print_error("Unknown command '" + words.front() + "'. Type /help.");
        return true;
    }
    std::vector<std::string> args(words.begin() + 1, words.end());
    if (found->run) found->run(*this, args);
    return true;
}

void Console::draw_raster(int width, int height_limit, float scale, bool caret_on) {
    int font = static_cast<int>(std::lround(scale * 1.5f));
    font = std::max(2, font);
    const int line_h = (console_font::kHeight + 1) * font;
    const int pad_y = 2 * font;
    const int margin_x = std::max(3 * font, width / 40);
    const int margin_bottom = 3 * font;
    const int pad_x = 2 * font;
    const int text_x = margin_x + pad_x;
    const int text_right = width - margin_x - pad_x;
    const int advance = console_font::kAdvance * font;
    const int columns = std::max(8, (text_right - text_x) / advance);

    // What sits between the log and the input: a capture prompt, a hint, or
    // the command / argument candidates, one row each so the selection can
    // walk them.
    struct Row {
        std::string label, summary;
        Rgba colour = kMuted;
        bool selected = false;
    };
    std::vector<Row> hints;
    std::size_t total = 0;  // candidates, when the list scrolls
    if (capturing()) {
        for (const std::string& line : wrap_text(capture_prompt_, static_cast<std::size_t>(columns))) {
            hints.push_back({line, {}, kEcho, false});
        }
    } else if (!input_.empty() && trim_leading(input_)[0] != '/') {
        hints.push_back({"Commands start with / - type /help.", {}, kMuted, false});
    } else if (input_.empty()) {
        hints.push_back({"Type / for commands. Up/Down select, Tab completes, Esc closes.", {},
                         kMuted, false});
    } else {
        const std::vector<Suggestion> list = suggestions();
        total = list.size();
        const bool pickable = !list.empty() && list.front().pick && !browsing_history_;
        if (selected_ >= total) selected_ = 0;
        const std::size_t visible = std::min<std::size_t>(total, kMaxSuggestions);
        if (selected_ < list_scroll_) list_scroll_ = selected_;
        if (selected_ >= list_scroll_ + visible) list_scroll_ = selected_ + 1 - visible;
        list_scroll_ = std::min(list_scroll_, total - visible);
        for (std::size_t i = list_scroll_; i < list_scroll_ + visible; ++i) {
            hints.push_back({list[i].label, list[i].summary, list[i].pick ? kText : kMuted,
                             pickable && i == selected_});
        }
    }

    // The log, oldest to newest, word-wrapped; only the newest rows that fit
    // are shown.
    std::vector<std::pair<std::string, Rgba>> log;
    for (const Message& message : messages_) {
        Rgba colour = kText;
        if (message.kind == Line::Echo) colour = kEcho;
        else if (message.kind == Line::Error) colour = kError;
        for (const std::string& line :
             wrap_text(message.text, static_cast<std::size_t>(columns))) {
            log.emplace_back(line, colour);
        }
    }
    if (log.size() > static_cast<std::size_t>(kMaxMessageRows)) {
        log.erase(log.begin(), log.begin() + static_cast<long>(log.size() - kMaxMessageRows));
    }

    const int max_rows = std::max(1, (height_limit - 2 * pad_y - margin_bottom) / line_h);
    const int hint_rows = std::min(static_cast<int>(hints.size()), std::max(0, max_rows - 1));
    const int log_rows = std::min(static_cast<int>(log.size()),
                                  std::max(0, max_rows - 1 - hint_rows));
    const int panel_h =
        std::min(height_limit - margin_bottom, 2 * pad_y + line_h * (1 + hint_rows + log_rows));
    const int tex_h = panel_h + margin_bottom;

    // Top to bottom: log, candidates, then the input line on the bottom edge
    // (row 0 of the raster is the top of the strip).
    pixels_.assign(static_cast<std::size_t>(width) * tex_h * 4, 0);
    Raster raster(pixels_, width, tex_h, font);
    const int panel_w = std::max(0, width - 2 * margin_x);
    raster.fill(margin_x, 0, panel_w, panel_h, kPanel);
    raster.fill(margin_x, 0, panel_w, 1, kBorder);
    const int input_top = panel_h - pad_y - line_h;
    raster.fill(margin_x, input_top - pad_y / 2, panel_w, panel_h - input_top + pad_y / 2, kInput);
    raster.fill(margin_x, input_top - pad_y / 2, panel_w, 1, kBorder);
    raster.fill(margin_x, panel_h - 1, panel_w, 1, kBorder);

    int y = pad_y;
    if (log_rows > 0) {
        const std::size_t first_log = log.size() - static_cast<std::size_t>(log_rows);
        for (int i = 0; i < log_rows; ++i) {
            const auto& item = log[first_log + static_cast<std::size_t>(i)];
            raster.text(text_x, y, item.first, item.second, columns);
            y += line_h;
        }
        if (hint_rows > 0) {
            raster.fill(text_x, y - font / 2, std::max(0, text_right - text_x), 1, kBorder);
        }
    }
    // The candidate count, right-aligned, when not every row fits.
    std::string counter;
    if (total > static_cast<std::size_t>(hint_rows) && hint_rows > 0) {
        counter = std::to_string(selected_ + 1) + "/" + std::to_string(total);
    }
    for (int i = 0; i < hint_rows; ++i) {
        const Row& row = hints[static_cast<std::size_t>(i)];
        if (row.selected) {
            raster.fill(margin_x + font, y - font / 2, panel_w - 2 * font, line_h, kSelect);
        }
        int room = columns;
        if (i == 0 && !counter.empty()) room -= static_cast<int>(counter.size()) + 2;
        const std::string label = row.selected ? "> " + row.label : "  " + row.label;
        const int label_chars = static_cast<int>(std::min<std::size_t>(
            char_index(label, label.size()), static_cast<std::size_t>(std::max(0, room))));
        raster.text(text_x, y, label, row.selected ? kEcho : row.colour, label_chars);
        if (!row.summary.empty() && label_chars + 4 < room) {
            raster.text(text_x + (label_chars + 3) * advance, y, row.summary, kMuted,
                        room - label_chars - 3);
        }
        if (i == 0 && !counter.empty()) {
            raster.text(text_right - static_cast<int>(counter.size()) * advance, y, counter,
                        kMuted);
        }
        y += line_h;
    }

    // Input line: "> " then the field, scrolled so the caret stays visible.
    y = input_top;
    raster.text(text_x, y, "> ", kPrompt);
    const int input_x = text_x + 2 * advance;
    const int input_columns = std::max(4, columns - 3);
    const std::size_t caret_chars = char_index(input_, caret_);
    const std::size_t first =
        caret_chars > static_cast<std::size_t>(input_columns)
            ? caret_chars - static_cast<std::size_t>(input_columns)
            : 0;
    const std::size_t first_byte = byte_index(input_, first);
    raster.text(input_x, y, input_.substr(first_byte), kText, input_columns);
    if (caret_on) {
        const int caret_x = input_x + static_cast<int>((caret_chars - first)) * advance;
        raster.fill(caret_x, y, font, console_font::kHeight * font, kText);
    }
    raster_scale_ = scale;
    tex_w_ = width;
    tex_h_ = tex_h;
}

void Console::draw(int game_x, int game_y, int game_w, int game_h, float scale, double now) {
    if (!open_ || game_w <= 0 || game_h <= 0 || !texture_) return;
    const int phase = static_cast<int>(now * 1.6) & 1;
    if (phase != caret_phase_) {
        caret_phase_ = phase;
        dirty_ = true;
    }
    if (dirty_ || raster_scale_ != scale || raster_w_ != game_w ||
        raster_limit_h_ != game_h) {
        draw_raster(game_w, game_h, scale, phase == 0);
        raster_w_ = game_w;
        raster_limit_h_ = game_h;
        glBindTexture(GL_TEXTURE_2D, texture_);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, tex_w_, tex_h_, 0, GL_RGBA,
                     GL_UNSIGNED_BYTE, pixels_.data());
        dirty_ = false;
    }
    if (tex_w_ <= 0 || tex_h_ <= 0) return;

    const GLboolean depth = glIsEnabled(GL_DEPTH_TEST);
    const GLboolean blend = glIsEnabled(GL_BLEND);
    const GLboolean cull = glIsEnabled(GL_CULL_FACE);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glViewport(game_x, game_y, game_w, tex_h_);
    shader_.use();
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, texture_);
    glUniform1i(shader_.uniform("uTex"), 0);
    glBindVertexArray(vao_);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    glBindVertexArray(0);
    glViewport(game_x, game_y, game_w, game_h);
    if (!blend) glDisable(GL_BLEND);
    if (cull) glEnable(GL_CULL_FACE);
    if (depth) glEnable(GL_DEPTH_TEST);
}

}  // namespace log2v
