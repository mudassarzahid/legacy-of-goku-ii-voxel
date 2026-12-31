// Reads pause, switch, title, options, and file-select menus from work RAM and ROM.
//
// Layout on ALFE and ALFP (docs/game-format.md):
//   - Pause pages are EWRAM heap objects holding button records {class, page,
//     state | id<<8, vram_tile, rom_art} for ids 3, 4 (L/R), 1, 2 (page), then
//     open tab, next page (0xFF none, 0 field, 1 prev, 2 next), list {class,
//     chosen}, buttons 5, 6 (U/D), and entries. Button state: 0 idle, 1 pressed, 2 grey.
//   - Party data is six 28-byte IWRAM records (Gohan..Hercule); options sit
//     0x14 bytes before it on ALFE or 0x158 bytes after it on ALFP.
//   - BG2 draws the page, BG1 rails and buttons, BG3 clouds, BG0 confirm prompts.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include "gba/FrameSnapshot.h"

namespace log2v {

constexpr int kFighters = 6;  // Gohan, Piccolo, Vegeta, Trunks, Goku, Hercule
constexpr int kMovesEach = 3;  // the melee technique, the energy attack, the special one
constexpr int kSaveSlots = 3;

// The strings of the cartridge's table that the menu needs, by their place in it.
namespace menu_text {
constexpr int kYes = 0, kNo = 1, kStart = 2, kOptions = 3, kSelectGame = 4, kDeleteGame = 5, kNewGame = 6,
              kDeleteGameQ = 7, kLanguage = 8, kTextSpeed = 9, kSoundVolume = 10, kMusicVolume = 11, kCredits = 12,
              kJournal = 13, kExit = 14, kStatus = 15, kItems = 16, kSleep = 17, kSave = 18, kSwitch = 19,
              kCancel = 20, kSwitchCharacters = 21, kQuests = 22, kFinished = 23, kLevel = 24,
              kHealth = 25, kEnergy = 26, kStrength = 27, kPower = 28, kEndurance = 29, kExp = 30, kNext = 31,
              kInventoryEmpty = 43, kUse = 44, kNoQuestsOpen = 45, kNoQuestsDone = 46, kFighterNames = 53,
              kNoMelee = 151, kNotYet = 152, kNoEnergy = 153;
}  // namespace menu_text

// What of the menu does not change: the cartridge's fonts, texts, pictures and tables.
class MenuBook {
public:
    struct Glyph {
        int width = 0;
        std::array<std::uint16_t, 32> columns{};  // bit y: the pixel in row y
    };
    using Font = std::array<Glyph, 256>;  // by Latin-1 character
    enum FontId { kSmall, kText, kTitle, kFontCount };  // small capitals, dialogue, slanted headings

    struct Item {
        int name = -1, about = -1;   // texts
        int most = 0;                // he can carry
        std::uint32_t sprite = 0;    // record of the 16x16 sprite it has on the field
        bool usable = false;
    };

    // False where the cartridge holds no such menu. Cheap to call again for the same one.
    bool read(const std::uint8_t* rom, std::size_t size);
    bool valid() const { return valid_; }

    const Font& font(FontId id) const { return fonts_[id]; }
    int languages() const { return languages_; }
    std::string language_name(int language) const;
    std::string text(int id, int language) const;
    std::string text_at(std::uint32_t address) const;  // a quest's
    int area_name_id(int region, int sub) const;       // text id for (region, sub), or -1
    const Item* item(std::uint32_t address) const;     // of the entry a page points at
    // The exp a level begins with, from 1 on; past the last one the last again.
    std::uint32_t level_exp(int level) const;
    int level_of(std::uint32_t exp) const;
    // The faces of the status page, 64x64 palette indices: 18 of them, a fighter in all his clothes
    // and shapes one after another.
    static constexpr int kFaces = 18, kFaceSize = 64;
    const std::vector<std::uint8_t>& face(int index) const { return faces_[static_cast<std::size_t>(index)]; }

private:
    bool find_fonts();
    bool find_texts();
    void find_language_names();
    void find_area_names();
    bool find_items();
    bool find_levels();
    bool find_faces();
    std::uint32_t word(std::size_t at) const;

    const std::uint8_t* rom_ = nullptr;
    std::size_t size_ = 0;
    bool valid_ = false;
    std::array<Font, kFontCount> fonts_{};
    std::size_t texts_ = 0;  // pointer table: a text's languages beside each other
    int text_count_ = 0;
    int languages_ = 1;
    std::array<std::string, 5> language_names_{{"English", "", "", "", ""}};
    std::unordered_map<std::uint16_t, int> area_names_;  // (region << 8) | sub -> text id
    std::size_t items_ = 0;
    std::vector<Item> item_list_;
    std::vector<std::uint32_t> levels_;
    std::array<std::vector<std::uint8_t>, kFaces> faces_;
};

enum class MenuPage : std::uint8_t {
    None,
    Journal,
    Status,
    Items,
    Options,
    Bare,
    Switch,
    Title,
    TitleOptions,
    FileSelect,
    Language,
};

struct GameMenu {
    struct Fighter {
        int hp = 0, hp_most = 0, ep = 0, ep_most = 0;
        int strength = 0, power = 0, endurance = 0;
        std::uint32_t exp = 0;
        std::array<bool, kMovesEach> knows{};
    };
    struct SwitchSlot {
        int fighter = 0;              // 0..kFighters-1 (Gohan..Hercule)
        std::uint16_t char_id = 0;    // ROM CharacterDef id for current clothes/form
        bool locked = false;          // unavailable in story (standing turned away)
    };
    struct SaveSlot {
        bool used = false;
        int active_fighter = 0;       // 0..kFighters-1
        int active_level = 0;
        int region = 0, sub = 0;
        int area_name = -1;           // MenuBook text id, or -1 if dynamic/unknown
        std::vector<SwitchSlot> party;
    };
    struct Held {
        const MenuBook::Item* item = nullptr;
        int count = 0;
    };
    struct Quest {
        std::uint32_t text = 0;
        bool main = false;  // the golden star: what the story waits for
    };
    enum Button : std::uint8_t { kPageBack = 1, kPageOn, kLeft, kRight, kUp, kDown, kButtons };
    static constexpr std::uint8_t kAccept = 1, kCancel = 2;  // on Switch: A Switch, B Cancel

    MenuPage page = MenuPage::None;  // Bare: the clouds with a text on them, the credits
    std::uint32_t object = 0;        // tells one opening of a page from the next
    bool leaving = false;            // it gives way to another, or to the field
    int turn = 0;                    // then: 1 on to the one right of it, -1 back
    int tab = 0;      // Status: the fighter in the row of `party`; Journal: 1 is what is done
    int chosen = 0;   // Status: 0 the figures, then his moves; Options/Title/FileSelect: chosen row/slot
    std::array<std::uint8_t, kButtons> buttons{};  // 0 there to press, 1 pressed, 2 grey

    std::vector<int> party;  // the fighters there are, by their number
    std::vector<SwitchSlot> switch_slots;  // Switch Characters slots in display order
    std::array<SaveSlot, kSaveSlots> save_slots{};  // File Select slots
    bool delete_mode = false;                       // File Select: Delete Game vs Select Game
    std::uint32_t title_backdrop = 0;               // Title: EWRAM address of 240x160 backdrop bitmap
    std::array<Fighter, kFighters> fighters{};
    std::vector<Held> items;
    std::array<std::vector<Quest>, 2> quests;  // to do, done
    std::array<int, 3> options{};              // text speed, sounds, music: 0 to 8
    int language = 0;
    int face = -1;    // of MenuBook::face, where the page shows one

    bool asks = false;       // whether to use the item chosen, or delete the selected save
    float question = 0.0f;   // how far that has come up, 0..1
    float light = 1.0f;      // of the whole screen, as it opens and closes
    float shown = 1.0f;      // of the page over the clouds, as one gives way to the next
};

constexpr int kOptionMost = 8;

struct TitleArt {
    int logo_w = 0, logo_h = 0;
    std::vector<std::uint8_t> logo_rgba;  // straight alpha
};

// False when the menu is not up, or not one we know: the game's own picture is right then.
bool read_game_menu(const FrameSnapshot& snapshot, const MenuBook& book, GameMenu* out);

// Cuts the game's own logo cleanly out of the live title screen bitmap
// (either the clean EWRAM backdrop buffer or BG2 VRAM).
bool extract_title_art(const FrameSnapshot& snapshot, std::uint32_t backdrop_addr, TitleArt* out);

// The page's own pixels, for a Bare one: 240x160 palette indices of BG2, 0 where it is clear.
std::vector<std::uint8_t> menu_page_pixels(const FrameSnapshot& snapshot);

}  // namespace log2v
