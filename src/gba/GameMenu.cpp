#include "gba/GameMenu.h"

#include <algorithm>
#include <cstring>
#include <queue>
#include <unordered_set>

#include "gba/FieldChunks.h"
#include "gba/FieldMemory.h"

namespace log2v {
namespace {

constexpr std::uint32_t kRom = 0x08000000u, kEwram = 0x02000000u, kVram = 0x06000000u;
constexpr int kMinTexts = 186;  // up to the last move's description
constexpr int kMaxTexts = 400;  // covers area names (186..258) as well

std::uint16_t half(const std::uint8_t* p) { return static_cast<std::uint16_t>(p[0] | (p[1] << 8)); }
std::uint32_t full(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

bool rom_ptr(std::uint32_t p, std::size_t rom_size) {
    return p >= kRom && (p & 3u) == 0u && static_cast<std::size_t>(p - kRom) + 4u <= rom_size;
}

}  // namespace

std::uint32_t MenuBook::word(std::size_t at) const { return at + 4 <= size_ ? full(rom_ + at) : 0u; }

// A font is 256 offsets, counted in halfwords from the table's own start and the first glyph's
// being 256, one for each character. A glyph is its width, a halfword a column, and a zero.
bool MenuBook::find_fonts() {
    std::array<bool, kFontCount> found{};
    for (std::size_t at = 64; at + 1024 <= size_; at += 2) {
        if (half(rom_ + at) != 256) continue;
        const std::size_t base = at - 64;  // of character 0; the first drawn one is the space
        Font font;
        int fit = 0;
        for (std::size_t c = 32, next = 256; c < 256; ++c, ++fit) {
            const std::size_t offset = half(rom_ + base + 2 * c), glyph = base + 2 * offset;
            if (offset != next || glyph + 2 > size_) break;
            const std::size_t width = half(rom_ + glyph);
            if (width == 0 || width > 32 || glyph + 2 + 2 * width > size_) break;
            font[c].width = static_cast<int>(width);
            for (std::size_t x = 0; x < width; ++x) font[c].columns[x] = half(rom_ + glyph + 2 + 2 * x);
            next = offset + width + 2;
        }
        if (fit < 200) continue;
        // The headings are broad; the small one draws its lower case as capitals.
        const FontId id = font['A'].width >= 12 ? kTitle : font['a'].columns == font['A'].columns ? kSmall : kText;
        if (!found[id]) fonts_[id] = font;
        found[id] = true;
        if (found[kSmall] && found[kText] && found[kTitle]) return true;
    }
    return false;
}

// The texts begin with Yes, No, Start, Options, in English first. The European cartridge has its five
// languages side by side, so the next text lies five pointers on.
bool MenuBook::find_texts() {
    auto says = [&](std::size_t at, const char* what) {
        const std::uint32_t p = word(at);
        const std::size_t length = std::strlen(what) + 1;
        return p >= kRom && p - kRom + length <= size_ && std::memcmp(rom_ + (p - kRom), what, length) == 0;
    };
    for (std::size_t at = 0; at + 4 * kMinTexts <= size_; at += 4) {
        if (word(at) < kRom || word(at) - kRom >= size_ || rom_[word(at) - kRom] != 'Y' || !says(at, "Yes")) continue;
        for (const int step : {1, 5}) {
            const auto s = static_cast<std::size_t>(4 * step);
            if (!says(at + s, "No") || !says(at + 2 * s, "Start") || !says(at + 3 * s, "Options") ||
                !says(at + s * menu_text::kStatus, "Status") || !says(at + s * menu_text::kUse, "Use %s?")) continue;
            texts_ = at;
            languages_ = step;
            int count = 0;
            while (count < kMaxTexts && texts_ + static_cast<std::size_t>(count + 1) * s <= size_) {
                const std::uint32_t p = word(texts_ + static_cast<std::size_t>(count) * s);
                if (p < kRom || p - kRom >= size_) break;
                ++count;
            }
            text_count_ = count;
            return text_count_ >= kMinTexts;
        }
    }
    return false;
}

void MenuBook::find_language_names() {
    language_names_ = {"English", "", "", "", ""};
    if (languages_ <= 1) return;
    auto says = [&](std::size_t at, const char* what) {
        const std::uint32_t p = word(at);
        const std::size_t length = std::strlen(what) + 1;
        return p >= kRom && p - kRom + length <= size_ && std::memcmp(rom_ + (p - kRom), what, length) == 0;
    };
    for (std::size_t at = 0; at + 20 <= size_; at += 4) {
        if (!says(at, "English") || !says(at + 4, "Fran\xe7" "ais") || !says(at + 8, "Deutsch") ||
            !says(at + 12, "Italiano") || !says(at + 16, "Espa\xf1" "ol")) {
            continue;
        }
        for (int i = 0; i < 5; ++i) {
            language_names_[static_cast<std::size_t>(i)] = text_at(word(at + 4u * static_cast<std::size_t>(i)));
        }
        return;
    }
}

void MenuBook::find_area_names() {
    area_names_.clear();
    constexpr std::size_t kStride = 0x38u;
    constexpr std::uint32_t kWalkMapBytes = static_cast<std::uint32_t>(kWalkBytes);
    constexpr std::uint32_t kTileBankBytes = 0x4000u;

    auto looks_like_fmap = [&](std::uint32_t fm) {
        if (!rom_ptr(fm, size_) || static_cast<std::size_t>(fm - kRom) + 0x50u > size_) return false;
        const std::size_t fo = fm - kRom;
        const std::uint32_t p34 = word(fo + 0x34u), p38 = word(fo + 0x38u);
        const std::uint32_t p48 = word(fo + 0x48u), p4c = word(fo + 0x4Cu);
        if (!rom_ptr(p34, size_) || !rom_ptr(p38, size_) || !rom_ptr(p48, size_) || !rom_ptr(p4c, size_)) return false;
        if (word(p34 - kRom) > 2u || word(p34 - kRom + 4u) != kWalkMapBytes) return false;
        if (word(p38 - kRom) > 2u || word(p38 - kRom + 4u) != kWalkMapBytes) return false;
        const std::uint32_t b0 = word(p4c - kRom);
        if (!rom_ptr(b0, size_) || word(b0 - kRom) > 2u || word(b0 - kRom + 4u) != kTileBankBytes) return false;
        for (std::size_t bg = 0; bg < 4; ++bg) {
            if (rom_[fo + 4u + bg] > 3u) return false;
        }
        return true;
    };

    std::unordered_set<std::uint32_t> fmaps;
    fmaps.reserve(512);
    for (std::size_t off = 0; off + 0x50u <= size_; off += 4u) {
        const std::uint32_t addr = kRom + static_cast<std::uint32_t>(off);
        if (looks_like_fmap(addr)) fmaps.insert(addr);
    }
    if (fmaps.empty()) return;

    std::unordered_set<std::uint32_t> wrappers;
    wrappers.reserve(512);
    for (std::size_t off = 0; off + 4u <= size_; off += 4u) {
        const std::uint32_t v = word(off);
        if (fmaps.count(v)) wrappers.insert(kRom + static_cast<std::uint32_t>(off));
    }

    std::vector<std::size_t> hits;
    std::array<int, kStride> mod_counts{};
    for (std::size_t off = 0; off + kStride <= size_; off += 4u) {
        if (wrappers.count(word(off))) {
            hits.push_back(off);
            ++mod_counts[off % kStride];
        }
    }
    if (hits.empty()) return;
    std::size_t best_mod = 0;
    for (std::size_t m = 1; m < kStride; ++m) {
        if (mod_counts[m] > mod_counts[best_mod]) best_mod = m;
    }
    for (const std::size_t off : hits) {
        if (off % kStride != best_mod) continue;
        const std::uint32_t w3 = word(off + 0x0Cu);
        const int region = static_cast<int>(w3 & 0xFFu);
        const int sub = static_cast<int>((w3 >> 8) & 0xFFu) - 1;
        const std::uint32_t name = word(off + 0x18u);
        if (region < 0 || sub < 0 || name == 0u || name > static_cast<std::uint32_t>(text_count_)) continue;
        const auto key = static_cast<std::uint16_t>(((region & 0xFF) << 8) | (sub & 0xFF));
        area_names_.try_emplace(key, static_cast<int>(name) - 1);
    }
}

// 56 bytes an item: flags with the most he can carry, name and description (texts, counted from 1),
// its two sprites on the field {w, h, shape, record}, its two pictures in the menu, what using it does.
bool MenuBook::find_items() {
    constexpr std::size_t kSize = 56;
    auto entry = [&](std::size_t at, Item* item) {
        if (at + kSize > size_ || rom_[at + 3] == 0) return false;
        const int name = half(rom_ + at + 4), about = half(rom_ + at + 6);
        if (about != name + 1 || name < 1 || name >= kMinTexts || word(at + 8) != 16 || word(at + 12) != 16) return false;
        const std::uint32_t sprite = word(at + 20), use = word(at + 48);
        if (sprite != 0 && (sprite < kRom || sprite - kRom >= size_)) return false;
        if (item) *item = {name - 1, about - 1, rom_[at + 3], sprite, use != 0};
        return true;
    };
    for (std::size_t at = 0; at + 8 * kSize <= size_; at += 4) {
        if (word(at + 8) != 16 || word(at + 12) != 16 || !entry(at, nullptr)) continue;
        std::vector<Item> list;
        Item item;
        for (std::size_t p = at; entry(p, &item); p += kSize) list.push_back(item);
        if (list.size() < 30) continue;
        items_ = at;
        item_list_ = std::move(list);
        return true;
    }
    return false;
}

// What each level begins with: rising from 0, with 50 for the second one, and by more every time.
bool MenuBook::find_levels() {
    for (std::size_t at = 0; at + 4 * 50 <= size_; at += 4) {
        if (word(at) != 0 || word(at + 4) != 50 || word(at + 8) != 150) continue;
        std::vector<std::uint32_t> levels{0, 50};
        for (std::size_t p = at + 8; word(p) > levels.back() && word(p) - levels.back() >= levels.back() - levels[levels.size() - 2]; p += 4)
            levels.push_back(word(p));
        if (levels.size() < 40) continue;
        levels_ = std::move(levels);
        return true;
    }
    return false;
}

// Over a hundred pointers in a row to packed pictures of 64x64; the menu's faces are the first.
bool MenuBook::find_faces() {
    auto picture = [&](std::size_t at) {
        const std::uint32_t p = word(at);
        return p >= kRom && (p & 3u) == 0 && p - kRom + 8 <= size_ && word(p - kRom) <= 2 && word(p - kRom + 4) == kFaceSize * kFaceSize;
    };
    for (std::size_t at = 0; at + 4 <= size_; at += 4) {
        if (!picture(at)) continue;
        std::size_t end = at;
        while (picture(end)) end += 4;
        if (end - at < 100 * 4) {
            at = end;
            continue;
        }
        for (int i = 0; i < kFaces; ++i)
            if (!decode_rom_record(rom_, size_, word(at + 4 * static_cast<std::size_t>(i)), kFaceSize * kFaceSize, &faces_[static_cast<std::size_t>(i)])) return false;
        return true;
    }
    return false;
}

bool MenuBook::read(const std::uint8_t* rom, std::size_t size) {
    if (rom == rom_ && size == size_) return valid_;
    rom_ = rom;
    size_ = rom ? size : 0;
    valid_ = rom && find_fonts() && find_texts() && find_items() && find_levels() && find_faces();
    if (valid_) {
        find_language_names();
        find_area_names();
    }
    return valid_;
}

std::string MenuBook::language_name(int language) const {
    if (!valid_) return {};
    const int idx = std::clamp(language, 0, std::max(0, languages_ - 1));
    return language_names_[static_cast<std::size_t>(idx)];
}

std::string MenuBook::text_at(std::uint32_t address) const {
    if (address < kRom || address - kRom >= size_) return {};
    const char* begin = reinterpret_cast<const char*>(rom_ + (address - kRom));
    return {begin, strnlen(begin, std::min<std::size_t>(512, size_ - (address - kRom)))};
}

std::string MenuBook::text(int id, int language) const {
    if (!valid_ || id < 0 || id >= text_count_) return {};
    return text_at(word(texts_ + 4 * static_cast<std::size_t>(id * languages_ + std::clamp(language, 0, languages_ - 1))));
}

int MenuBook::area_name_id(int region, int sub) const {
    if (!valid_ || region < 0 || sub < 0) return -1;
    const auto key = static_cast<std::uint16_t>(((region & 0xFF) << 8) | (sub & 0xFF));
    const auto it = area_names_.find(key);
    return it == area_names_.end() ? -1 : it->second;
}

const MenuBook::Item* MenuBook::item(std::uint32_t address) const {
    const std::size_t at = static_cast<std::size_t>(address) - kRom;
    if (!valid_ || address < kRom + items_ || (at - items_) % 56 != 0 || (at - items_) / 56 >= item_list_.size()) return nullptr;
    return &item_list_[(at - items_) / 56];
}

std::uint32_t MenuBook::level_exp(int level) const {
    if (levels_.empty()) return 0;
    return levels_[static_cast<std::size_t>(std::clamp(level - 1, 0, static_cast<int>(levels_.size()) - 1))];
}

int MenuBook::level_of(std::uint32_t exp) const {
    return static_cast<int>(std::upper_bound(levels_.begin(), levels_.end(), exp) - levels_.begin());
}

namespace {

class Reader {
public:
    Reader(const FrameSnapshot& s, const MenuBook& book, GameMenu* out) : s_(s), book_(book), out_(out) {}

    bool page() {
        for (std::size_t i = 0; i + 41 < kWords; ++i) {
            if (!button(i, GameMenu::kLeft, 0) || !button(i + 5, GameMenu::kRight, word(i + 1)) ||
                !button(i + 10, GameMenu::kPageBack, word(i + 1)) || !button(i + 17, GameMenu::kPageOn, word(i + 1)) || (word(i + 25) != 0xFF && word(i + 25) > 2)) continue;
            at_ = i;
            out_->object = word(i + 1);
            out_->tab = static_cast<int>(word(i + 24));
            out_->leaving = word(i + 25) != 0xFF;
            out_->turn = word(i + 25) == 2 ? 1 : word(i + 25) == 1 ? -1 : 0;
            for (const std::size_t b : {i, i + 5, i + 10, i + 17}) press(b);
            const std::uint32_t list = kEwram + static_cast<std::uint32_t>(4 * (i + 26));
            if (button(i + 28, GameMenu::kUp, word(i + 1)) && button(i + 34, GameMenu::kDown, word(i + 1)) && word(i + 33) == list) {
                out_->chosen = static_cast<int>(word(i + 27));
                press(i + 28);
                press(i + 34);
                return out_->tab >= 0 && out_->chosen >= 0 && (journal() || items() || status());
            }
            out_->page = MenuPage::Options;
            out_->chosen = static_cast<int>(word(i + 26));
            return out_->chosen >= 0;
        }
        return false;
    }

    // Switch Characters: EWRAM block (0xD8..0x120 B) with {vtable, pad, count,
    // 6*{fighter_id, actor_ptr}, chosen, chosen_actor}, MenuPageBase at +0x50,
    // and four buttons (ids 1..4) at +0x88. Actor facing 1 means locked.
    bool switch_page() {
        constexpr std::size_t kBtnOffsetWords = 0x88u / 4u;
        constexpr std::size_t kPageOffsetWords = 0x50u / 4u;
        for (std::size_t i = kBtnOffsetWords + 2u; i + 20u <= kWords; ++i) {
            if (!button(i, GameMenu::kAccept, 0)) continue;
            const std::uint32_t pg = word(i + 1u);
            if (!button(i + 5u, GameMenu::kCancel, pg) || !button(i + 10u, GameMenu::kLeft, pg) ||
                !button(i + 15u, GameMenu::kRight, pg)) {
                continue;
            }
            const std::size_t obj = i - kBtnOffsetWords;
            if (pg != kEwram + static_cast<std::uint32_t>(4u * (obj + kPageOffsetWords))) continue;

            // Require an allocated, intact EWRAM heap block so freed instances never match.
            const std::size_t blk = obj - 2u;
            const std::uint32_t nxt = word(blk) & 0xFFFFu;
            if ((word(blk + 1u) & 0x00FF0000u) != 0x00010000u || nxt <= blk + 54u ||
                nxt > blk + 80u || nxt + 1u >= kWords || (word(nxt + 1u) & 0xFFFFu) != blk) {
                continue;
            }
            if (!rom(word(obj))) continue;

            const std::uint32_t count = word(obj + 2u);
            const std::uint32_t chosen = word(obj + 15u);
            const std::uint32_t chosen_actor = word(obj + 16u);
            if (count == 0u || count > kFighters || chosen >= count || !ram(chosen_actor)) continue;

            std::array<bool, kFighters> seen{};
            std::vector<GameMenu::SwitchSlot> slots;
            slots.reserve(count);
            bool ok = true;
            for (std::uint32_t k = 0; k < count; ++k) {
                const std::uint32_t fid = word(obj + 3u + 2u * k);
                const std::uint32_t act = word(obj + 4u + 2u * k);
                if (fid >= kFighters || seen[fid] || !ram(act) || (act & 3u) != 0u) {
                    ok = false;
                    break;
                }
                if (k == chosen && act != chosen_actor) {
                    ok = false;
                    break;
                }
                seen[fid] = true;
                const std::size_t ao = static_cast<std::size_t>(act - kEwram) / 4u;
                if (ao + 20u > kWords || !rom(word(ao))) {
                    ok = false;
                    break;
                }
                const std::uint8_t facing = s_.ewram[static_cast<std::size_t>(act - kEwram) + 0x10u];
                const std::uint32_t cdef = word(ao + 18u);
                const std::uint16_t cid = rom(cdef) ? rom_char_id(s_.rom, s_.rom_size, cdef) : 0u;
                if (facing >= 4u || cid == 0u) {
                    ok = false;
                    break;
                }
                slots.push_back({static_cast<int>(fid), cid, facing == 1u});
            }
            if (!ok) continue;

            out_->page = MenuPage::Switch;
            out_->object = kEwram + static_cast<std::uint32_t>(4u * obj);
            out_->chosen = static_cast<int>(chosen);
            out_->switch_slots = std::move(slots);
            for (const std::size_t b : {i, i + 5u, i + 10u, i + 15u}) press(b);
            return true;
        }
        return false;
    }

    // Title screen: allocated EWRAM heap object of 0xBC (ALFE) or 0xB8 (ALFP) bytes holding
    // {vtable, phase, chosen|timer, ...} followed by {0x78, 0x87, font_ptr} and three 14-word
    // bitmap surfaces: working 240x160, clean backdrop 240x160, and 32x32 cursor.
    bool title_page() {
        for (std::size_t obj = 2u; obj + 46u <= kWords; ++obj) {
            std::size_t sz_words = 0;
            if (!heap_block(obj, 44u, 52u, &sz_words)) continue;
            const std::size_t c0 = sz_words == 46u ? obj + 8u : obj + 9u;
            if (c0 + 38u > obj + sz_words) continue;
            if (word(c0 - 3u) != 0x78u || word(c0 - 2u) != 0x87u || !rom(word(c0 - 1u))) continue;
            std::uint32_t backdrop = 0;
            if (!surface(c0, 240u, 160u, nullptr) || !surface(c0 + 14u, 240u, 160u, &backdrop) ||
                !surface(c0 + 28u, 32u, 32u, nullptr)) {
                continue;
            }
            const std::uint32_t chosen = word(obj + 2u) & 0xFFu;
            if (chosen > 1u) continue;
            out_->page = MenuPage::Title;
            out_->object = kEwram + static_cast<std::uint32_t>(4u * obj);
            out_->chosen = static_cast<int>(chosen);
            out_->title_backdrop = backdrop;
            return true;
        }
        return false;
    }

    // Options screen entered from the title: allocated 0xF4-byte heap object holding chosen row
    // at +0x08, three 5-word slider controls (ids 0..2) at +0xB4..+0xEC, and the three live
    // slider values (0..8) packed in the last word at +0xF0.
    bool title_options() {
        for (std::size_t obj = 2u; obj + 61u <= kWords; ++obj) {
            std::size_t sz_words = 0;
            if (!heap_block(obj, 61u, 61u, &sz_words)) continue;
            const std::uint32_t obj_addr = kEwram + static_cast<std::uint32_t>(4u * obj);
            const std::uint32_t owner = obj_addr + 0x0Cu;
            const std::uint32_t surf = obj_addr + 0x44u;
            bool sliders_ok = rom(word(obj + 6u));
            for (std::uint32_t k = 0; k < 3u && sliders_ok; ++k) {
                const std::size_t s = obj + 45u + 5u * k;
                sliders_ok = rom(word(s)) && word(s + 1u) == owner && word(s + 2u) == surf &&
                             (word(s + 3u) & 0xFFFF0000u) == kVram && word(s + 4u) == k;
            }
            if (!sliders_ok) continue;
            const std::uint32_t vals = word(obj + 60u);
            const std::array<int, 3> opts{static_cast<int>(vals & 0xFFu), static_cast<int>((vals >> 8) & 0xFFu),
                                          static_cast<int>((vals >> 16) & 0xFFu)};
            if (opts[0] > kOptionMost || opts[1] > kOptionMost || opts[2] > kOptionMost) continue;
            const std::uint32_t chosen = word(obj + 2u);
            const std::uint32_t max_row = book_.languages() > 1 ? 5u : 4u;
            if (chosen > max_row) continue;
            out_->page = MenuPage::TitleOptions;
            out_->object = obj_addr;
            out_->chosen = static_cast<int>(chosen);
            out_->options = opts;
            return true;
        }
        return false;
    }

    // File Select / Delete Game screen: allocated 0x5E4-byte heap object holding mode (0 Select,
    // 1 Delete) at +0x08, chosen slot (0..2) at +0x10, three 0x164-byte save slot records from
    // +0x14, L/R buttons (ids 1, 2) at +0x488/+0x49C, and 3x6 live preview Actor* at +0x598.
    bool file_select() {
        constexpr std::size_t kObjWords = 0x5E4u / 4u;
        constexpr std::size_t kBtnL = 0x488u / 4u;
        constexpr std::size_t kBtnR = 0x49Cu / 4u;
        for (std::size_t obj = 2u; obj + kObjWords <= kWords; ++obj) {
            std::size_t sz_words = 0;
            if (!heap_block(obj, kObjWords, kObjWords, &sz_words)) continue;
            const std::uint32_t pg = kEwram + static_cast<std::uint32_t>(4u * obj + 0x558u);
            if (!button(obj + kBtnL, GameMenu::kPageBack, pg) || !button(obj + kBtnR, GameMenu::kPageOn, pg)) {
                continue;
            }
            const std::uint32_t mode = word(obj + 2u) & 0xFFu;
            const std::uint32_t chosen = word(obj + 4u);
            if (mode > 1u || chosen >= static_cast<std::uint32_t>(kSaveSlots)) continue;

            out_->page = MenuPage::FileSelect;
            out_->object = kEwram + static_cast<std::uint32_t>(4u * obj);
            out_->delete_mode = mode == 1u;
            out_->chosen = static_cast<int>(chosen);
            press(obj + kBtnL);
            press(obj + kBtnR);

            for (int s = 0; s < kSaveSlots; ++s) {
                GameMenu::SaveSlot& slot = out_->save_slots[static_cast<std::size_t>(s)];
                const std::size_t base = 4u * obj + 0x14u + static_cast<std::size_t>(s) * 0x164u;
                const std::uint8_t active = s_.ewram[base];
                const std::uint8_t valid = s_.ewram[base + 1u];
                if (valid == 0u) continue;
                slot.used = true;
                slot.active_fighter = active < kFighters ? static_cast<int>(active) : 0;
                slot.region = static_cast<int>(s_.ewram[base + 2u]);
                slot.sub = static_cast<int>(s_.ewram[base + 3u]);
                slot.area_name = book_.area_name_id(slot.region, slot.sub);

                std::size_t actor_idx = 0;
                for (int f = 0; f < kFighters; ++f) {
                    const std::size_t fb = base + 12u + static_cast<std::size_t>(f) * 28u;
                    const std::uint32_t exp = full(s_.ewram.data() + fb + 16u);
                    const std::uint32_t moves = full(s_.ewram.data() + fb + 20u);
                    if ((moves & 1u) == 0u) continue;
                    std::uint16_t cid = 0u;
                    bool locked = false;
                    if (actor_idx < kFighters) {
                        const std::uint32_t act = word(obj + (0x598u + static_cast<std::size_t>(s) * 0x18u) / 4u + actor_idx);
                        if (ram(act) && (act & 3u) == 0u) {
                            const std::size_t ao = static_cast<std::size_t>(act - kEwram) / 4u;
                            if (ao + 20u <= kWords && rom(word(ao))) {
                                const std::uint32_t cdef = word(ao + 18u);
                                if (rom(cdef)) cid = rom_char_id(s_.rom, s_.rom_size, cdef);
                                locked = s_.ewram[static_cast<std::size_t>(act - kEwram) + 0x10u] == 1u;
                            }
                        }
                    }
                    ++actor_idx;
                    slot.party.push_back({f, cid, locked});
                    if (f == slot.active_fighter) slot.active_level = book_.level_of(exp);
                }
                if (slot.active_level == 0 && !slot.party.empty()) {
                    const std::size_t fb = base + 12u + static_cast<std::size_t>(slot.party[0].fighter) * 28u;
                    slot.active_level = book_.level_of(full(s_.ewram.data() + fb + 16u));
                }
            }
            return true;
        }
        return false;
    }

    // Boot language selector (European cartridge): allocated 0x40-byte heap object holding
    // {0x78, 0x7A, font_ptr} and a single 240x160 surface; chosen language lives in IWRAM.
    bool language_page() {
        if (book_.languages() <= 1) return false;
        for (std::size_t obj = 2u; obj + 16u <= kWords; ++obj) {
            std::size_t sz_words = 0;
            if (!heap_block(obj, 16u, 16u, &sz_words)) continue;
            if (word(obj + 3u) != 0x78u || word(obj + 4u) != 0x7Au || !rom(word(obj + 5u))) continue;
            if (!surface(obj + 6u, 240u, 160u, nullptr)) continue;
            out_->page = MenuPage::Language;
            out_->object = kEwram + static_cast<std::uint32_t>(4u * obj);
            return true;
        }
        return false;
    }

    // Six records that all hold up as fighters: no other bytes of the 32 KB do.
    bool party(bool keep_options = false) {
        constexpr std::size_t kRecord = 28, kOptionsBefore = 0x14, kOptionsAfter = 0x158;
        const std::uint8_t* ram = s_.iwram.data();
        for (std::size_t at = kOptionsBefore; at + kOptionsAfter + 4 <= s_.iwram.size(); at += 4) {
            bool all = true;
            for (int k = 0; k < kFighters && all; ++k) all = fighter(ram + at + kRecord * static_cast<std::size_t>(k), &out_->fighters[static_cast<std::size_t>(k)]);
            if (!all) continue;
            // The European build keeps the options behind the party, with the language as a fourth;
            // the American one before it (and leaves +0x158 zeroed before a save is loaded).
            const std::uint8_t* first_try = ram + at + (book_.languages() > 1 ? kOptionsAfter : -kOptionsBefore);
            const std::uint8_t* second_try = ram + at + (book_.languages() > 1 ? -kOptionsBefore : kOptionsAfter);
            auto fits = [&](const std::uint8_t* o) {
                return o[0] <= kOptionMost && o[1] <= kOptionMost && o[2] <= kOptionMost && o[3] < book_.languages();
            };
            const std::uint8_t* options = fits(first_try) ? first_try : (fits(second_try) ? second_try : nullptr);
            if (!options) continue;
            if (!keep_options) {
                for (std::size_t k = 0; k < 3; ++k) out_->options[k] = options[k];
            }
            out_->fighters.back().knows.fill(false);  // the cartridge names no moves for Hercule
            out_->language = book_.languages() > 1 ? options[3] : 0;
            return true;
        }
        return false;
    }

private:
    static constexpr std::size_t kWords = kEwramSize / 4;

    std::uint32_t word(std::size_t i) const { return i < kWords ? full(s_.ewram.data() + 4 * i) : 0u; }
    static bool rom(std::uint32_t p) { return p >= kRom && p < kRom + 0x02000000u; }
    static bool ram(std::uint32_t p) { return p >= kEwram && p < kEwram + kEwramSize; }

    // Intact allocated EWRAM heap block whose payload starts at word `obj`.
    bool heap_block(std::size_t obj, std::size_t min_words, std::size_t max_words, std::size_t* sz_words) const {
        const std::size_t blk = obj - 2u;
        const std::uint32_t nxt = word(blk) & 0xFFFFu;
        if ((word(blk + 1u) & 0x00FF0000u) != 0x00010000u || nxt < obj + min_words || nxt > obj + max_words ||
            nxt + 1u >= kWords || (word(nxt + 1u) & 0xFFFFu) != blk || !rom(word(obj))) {
            return false;
        }
        if (sz_words) *sz_words = nxt - obj;
        return true;
    }

    // Embedded 8bpp bitmap surface: {0, 0, w, h, rom_fn, ewram_buf, flags, w, h, w*h}.
    bool surface(std::size_t at, std::uint32_t cw, std::uint32_t ch, std::uint32_t* buf_out) const {
        if (at + 10u > kWords) return false;
        if (word(at) != 0u || word(at + 1u) != 0u || word(at + 2u) != cw || word(at + 3u) != ch) return false;
        if (!rom(word(at + 4u)) || !ram(word(at + 5u))) return false;
        if (word(at + 7u) != cw || word(at + 8u) != ch || word(at + 9u) != cw * ch) return false;
        const std::uint32_t buf = word(at + 5u);
        if (buf - kEwram + cw * ch > kEwramSize) return false;
        if (buf_out) *buf_out = buf;
        return true;
    }

    bool button(std::size_t i, int id, std::uint32_t page) const {
        const std::uint32_t state = word(i + 2);
        return ((state >> 8) & 0xFF) == static_cast<std::uint32_t>(id) && (state & 0xFF) <= 2 && rom(word(i)) && ram(word(i + 1)) &&
               (page == 0 || word(i + 1) == page) && (word(i + 3) & 0xFFFF0000u) == kVram && rom(word(i + 4));
    }
    void press(std::size_t i) { out_->buttons[(word(i + 2) >> 8) & 0xFF] = static_cast<std::uint8_t>(word(i + 2) & 0xFF); }

    // A count of {how many, the item, its number}.
    bool items() {
        const std::uint32_t count = word(at_ + 40);
        if (count > 64) return false;
        std::vector<GameMenu::Held> held;
        for (std::uint32_t k = 0; k < count; ++k) {
            const std::size_t e = at_ + 41 + 3 * k;
            const MenuBook::Item* item = book_.item(word(e + 1));
            if (!item || word(e) > 255) return false;
            held.push_back({item, static_cast<int>(word(e))});
        }
        // Empty, it has but one tab to tell it by, where the journal can go left or right.
        if (count == 0 && (out_->buttons[GameMenu::kLeft] != 2 || out_->buttons[GameMenu::kRight] != 2)) return false;
        out_->items = std::move(held);
        out_->page = MenuPage::Items;
        return true;
    }

    // Two lists of up to 43 {text, star or tick}, to do and done.
    bool journal() {
        constexpr std::size_t kRoom = 43;
        std::array<std::vector<GameMenu::Quest>, 2> lists;
        std::uint32_t star = 0;
        for (std::size_t l = 0; l < 2; ++l) {
            const std::size_t head = at_ + 40 + l * (1 + 2 * kRoom);
            const std::uint32_t count = word(head);
            if (count > kRoom) return false;
            for (std::uint32_t k = 0; k < count; ++k) {
                const std::uint32_t text = word(head + 1 + 2 * k), mark = word(head + 2 + 2 * k);
                if (!rom(text) || !rom(mark) || book_.item(mark)) return false;
                if (l == 0 && k == 0) star = mark;
                // The first on the list is the story's, and other marks than its own are errands.
                lists[l].push_back({text, l == 0 && mark == star});
            }
        }
        if (lists[0].empty() && lists[1].empty() && out_->buttons[GameMenu::kLeft] == 2 && out_->buttons[GameMenu::kRight] == 2) return false;
        out_->quests = std::move(lists);
        out_->page = MenuPage::Journal;
        return true;
    }

    bool status() {
        const std::uint32_t count = word(at_ + 40);
        if (count == 0 || count > kFighters || out_->tab >= static_cast<int>(count) || out_->chosen > kMovesEach) return false;
        for (std::uint32_t k = 0; k < count; ++k) {
            if (word(at_ + 41 + k) >= kFighters) return false;
            out_->party.push_back(static_cast<int>(word(at_ + 41 + k)));
        }
        out_->page = MenuPage::Status;
        if (out_->chosen == 0) out_->face = face_shown();
        return true;
    }

    // Which face the page has drawn: its clothes and shape tell what he stands there in.
    int face_shown() const {
        constexpr int kX = 160, kY = 36;
        const std::vector<std::uint8_t> page = menu_page_pixels(s_);
        for (int f = 0; f < MenuBook::kFaces; ++f) {
            const std::vector<std::uint8_t>& face = book_.face(f);
            bool same = true;
            for (int y = 8; y < MenuBook::kFaceSize - 8 && same; ++y)
                same = std::memcmp(page.data() + (kY + y) * kScreenWidth + kX + 8, face.data() + y * MenuBook::kFaceSize + 8, MenuBook::kFaceSize - 16) == 0;
            if (same) return f;
        }
        return -1;
    }

    bool fighter(const std::uint8_t* p, GameMenu::Fighter* out) const {
        GameMenu::Fighter f;
        f.hp = half(p);
        f.hp_most = half(p + 2);
        f.ep = half(p + 4);
        f.ep_most = half(p + 6);
        f.strength = p[11];
        f.power = p[13];
        f.endurance = p[15];
        f.exp = full(p + 16);
        const std::uint32_t moves = full(p + 20);
        auto figure = [](int v) { return v >= 1 && v <= 100; };
        if (f.hp_most == 0 || f.hp > f.hp_most || f.hp_most > 9999 || f.ep_most == 0 || f.ep > f.ep_most || f.ep_most > 9999 ||
            !figure(f.strength) || !figure(f.power) || !figure(f.endurance) || f.exp > 99999999u || moves > 0xFFF) return false;
        for (std::size_t m = 0; m < kMovesEach; ++m) f.knows[m] = ((moves >> (2 + m)) & 1u) != 0;
        *out = f;
        return true;
    }

    const FrameSnapshot& s_;
    const MenuBook& book_;
    GameMenu* out_;
    std::size_t at_ = 0;
};

}  // namespace

std::vector<std::uint8_t> menu_page_pixels(const FrameSnapshot& s) {
    std::vector<std::uint8_t> out(static_cast<std::size_t>(kScreenWidth) * kScreenHeight, 0);
    const std::size_t map = static_cast<std::size_t>((s.bg[2].cnt >> 8) & 31) * 0x800;
    const std::size_t tiles = static_cast<std::size_t>((s.bg[2].cnt >> 2) & 3) * 0x4000;
    for (int y = 0; y < kScreenHeight; ++y) {
        for (int x = 0; x < kScreenWidth; ++x) {
            const std::uint16_t e = half(s.vram.data() + map + 2 * static_cast<std::size_t>((y / 8) * 32 + x / 8));
            const int px = (e & 0x400) ? 7 - (x & 7) : (x & 7), py = (e & 0x800) ? 7 - (y & 7) : (y & 7);
            const std::size_t at = tiles + static_cast<std::size_t>((e & 1023) * 64 + py * 8 + px);
            if (at < 0x10000) out[static_cast<std::size_t>(y * kScreenWidth + x)] = s.vram[at];
        }
    }
    return out;
}

bool read_game_menu(const FrameSnapshot& s, const MenuBook& book, GameMenu* out) {
    *out = GameMenu{};
    // Pause menu: BG1..BG3, no sprites (BG0 joins for a question).
    // Switch Characters / File Select: BG1..BG3 with OBJ enabled (BG0 joins for Delete Game?).
    // Title / Title Options / Language Select: BG2 and BG3 only, no BG1 or OBJ.
    const bool pause_mode = (s.dispcnt & 0x1E07) == 0x0E00;
    const bool obj_mode = (s.dispcnt & 0x1E07) == 0x1E00;
    const bool title_mode = (s.dispcnt & 0x1F07) == 0x0C00;
    if (!book.valid() || (!pause_mode && !obj_mode && !title_mode)) return false;
    Reader reader(s, book, out);
    bool ok = false;
    if (pause_mode) {
        ok = reader.page();
    } else if (obj_mode) {
        ok = ((s.dispcnt & 0x1F07) == 0x1E00 && reader.switch_page()) || reader.file_select();
    } else {
        ok = reader.title_page() || reader.title_options() || reader.language_page();
    }
    const bool keep_opts = out->page == MenuPage::TitleOptions;
    if (!ok || !reader.party(keep_opts)) {
        *out = GameMenu{};
        return false;
    }
    const int first = s.bldcnt & 63;
    const int second = (s.bldcnt >> 8) & 63;
    const float eva = static_cast<float>(std::min(s.bldalpha & 31, 16)) / 16.0f;
    const bool blends = ((s.bldcnt >> 6) & 3) == 1;
    const bool clouds = (first & 8) != 0, page = (first & 4) != 0;
    const bool to_black = (second & 32) != 0;
    const bool front_menu = out->page == MenuPage::Title || out->page == MenuPage::TitleOptions ||
                            out->page == MenuPage::FileSelect || out->page == MenuPage::Language;
    if (blends && clouds && (first & 1) == 0 && (s.bg[0].cnt & 3) == 0 && eva < 1.0f) {
        // All behind BG0 goes down to a half as the question comes up.
        const bool item_q = out->page == MenuPage::Items && out->chosen < static_cast<int>(out->items.size());
        const bool del_q = out->page == MenuPage::FileSelect && out->delete_mode &&
                           out->save_slots[static_cast<std::size_t>(out->chosen)].used;
        out->asks = item_q || del_q;
        out->question = out->asks ? std::min(1.0f, (1.0f - eva) * 2.0f) : 0.0f;
    } else if (blends && front_menu) {
        // Front-end screens fade to black when Backdrop is a second target (0x284D, 0x3E5F),
        // and cross-fade their page over the moving clouds when BG3 is (0x085F, 0x0C5F).
        if (to_black) out->light = eva;
        else if (page) out->shown = eva;
    } else if (blends && clouds) {
        out->light = eva;
    } else if (blends && page) {
        out->shown = eva;
    }
    if (pause_mode) {
        // Without its rails the menu is only clouds and what is written on them.
        const std::size_t rails = static_cast<std::size_t>((s.bg[1].cnt >> 8) & 31) * 0x800;
        bool bare = true;
        for (std::size_t x = 0; x < 30 && bare; ++x) {
            const std::size_t tile = static_cast<std::size_t>(half(s.vram.data() + rails + 2 * (17 * 32 + x)) & 1023) * 64;
            for (std::size_t p = 0; p < 64 && bare; ++p) bare = tile + p >= 0x10000 || s.vram[tile + p] == 0;
        }
        if (bare && out->page == MenuPage::Options) out->page = MenuPage::Bare;
    }
    return true;
}

bool extract_title_art(const FrameSnapshot& s, std::uint32_t backdrop_addr, TitleArt* out) {
    if (!out) return false;
    *out = TitleArt{};
    constexpr int kW = kScreenWidth, kH = kScreenHeight, kLogoH = 104;
    std::vector<std::uint8_t> fallback;
    const std::uint8_t* src = nullptr;
    if (backdrop_addr >= kEwram && backdrop_addr - kEwram + static_cast<std::size_t>(kW) * kH <= kEwramSize) {
        src = s.ewram.data() + (backdrop_addr - kEwram);
    } else {
        fallback = menu_page_pixels(s);
        src = fallback.data();
    }

    std::array<RgbaColor, 256> pal{};
    for (int i = 0; i < 256; ++i) pal[static_cast<std::size_t>(i)] = rgb555(half(s.palette.data() + 2 * i));

    auto is_warm = [](const RgbaColor& c) {
        return (c.r >= 165 && c.b <= 85 && c.r - c.b >= 120) ||
               (c.r >= 100 && c.g <= 75 && c.b <= 40 && c.r - c.b >= 75);
    };
    auto is_black = [](const RgbaColor& c) { return c.r == 0 && c.g == 0 && c.b == 0; };

    // 1. Vivid warm pixels of the logo, dropping small stray pieces (e.g. Android 17's scarf).
    std::vector<std::uint8_t> warm(static_cast<std::size_t>(kW) * kLogoH, 0);
    for (int y = 0; y < kLogoH; ++y) {
        for (int x = 0; x < kW; ++x) {
            if (is_warm(pal[src[static_cast<std::size_t>(y * kW + x)]])) warm[static_cast<std::size_t>(y * kW + x)] = 1;
        }
    }
    std::vector<std::uint8_t> visited(static_cast<std::size_t>(kW) * kLogoH, 0);
    std::vector<std::uint8_t> keep_warm(static_cast<std::size_t>(kW) * kLogoH, 0);
    std::vector<int> comp;
    std::queue<int> q;
    int warm_total = 0;
    for (int y = 0; y < kLogoH; ++y) {
        for (int x = 0; x < kW; ++x) {
            const int start = y * kW + x;
            if (!warm[static_cast<std::size_t>(start)] || visited[static_cast<std::size_t>(start)]) continue;
            comp.clear();
            visited[static_cast<std::size_t>(start)] = 1;
            q.push(start);
            long sum_x = 0, sum_y = 0;
            while (!q.empty()) {
                const int cur = q.front();
                q.pop();
                comp.push_back(cur);
                const int cx = cur % kW, cy = cur / kW;
                sum_x += cx;
                sum_y += cy;
                for (int dy = -1; dy <= 1; ++dy) {
                    for (int dx = -1; dx <= 1; ++dx) {
                        const int nx = cx + dx, ny = cy + dy;
                        if (nx < 0 || nx >= kW || ny < 0 || ny >= kLogoH) continue;
                        const int ni = ny * kW + nx;
                        if (warm[static_cast<std::size_t>(ni)] && !visited[static_cast<std::size_t>(ni)]) {
                            visited[static_cast<std::size_t>(ni)] = 1;
                            q.push(ni);
                        }
                    }
                }
            }
            const int n = static_cast<int>(comp.size());
            const float avg_x = static_cast<float>(sum_x) / static_cast<float>(n);
            const float avg_y = static_cast<float>(sum_y) / static_cast<float>(n);
            if (n >= 40 && !(avg_x > 202.0f && avg_y > 75.0f && n < 250)) {
                for (const int idx : comp) keep_warm[static_cast<std::size_t>(idx)] = 1;
                warm_total += n;
            }
        }
    }
    if (warm_total < 500) return false;

    // 2. Flood-fill exterior background from the border through non-warm pixels (once allowing
    // black to distinguish true enclosed letter interiors from stray background shadows, and once
    // blocking black to catch the white highlight enclosed inside the Dragon Ball).
    std::vector<std::uint8_t> out_warm(static_cast<std::size_t>(kW) * kLogoH, 0);
    auto try_out_warm = [&](int x, int y) {
        const int idx = y * kW + x;
        if (out_warm[static_cast<std::size_t>(idx)] || keep_warm[static_cast<std::size_t>(idx)]) return;
        out_warm[static_cast<std::size_t>(idx)] = 1;
        q.push(idx);
    };
    for (int x = 0; x < kW; ++x) {
        try_out_warm(x, 0);
        try_out_warm(x, kLogoH - 1);
    }
    for (int y = 0; y < kLogoH; ++y) {
        try_out_warm(0, y);
        try_out_warm(kW - 1, y);
    }
    while (!q.empty()) {
        const int cur = q.front();
        q.pop();
        const int cx = cur % kW, cy = cur / kW;
        if (cx > 0) try_out_warm(cx - 1, cy);
        if (cx + 1 < kW) try_out_warm(cx + 1, cy);
        if (cy > 0) try_out_warm(cx, cy - 1);
        if (cy + 1 < kLogoH) try_out_warm(cx, cy + 1);
    }

    std::vector<std::uint8_t> ext(static_cast<std::size_t>(kW) * kLogoH, 0);
    auto try_ext = [&](int x, int y) {
        const int idx = y * kW + x;
        if (ext[static_cast<std::size_t>(idx)] || keep_warm[static_cast<std::size_t>(idx)]) return;
        if (is_black(pal[src[static_cast<std::size_t>(idx)]])) return;
        ext[static_cast<std::size_t>(idx)] = 1;
        q.push(idx);
    };
    for (int x = 0; x < kW; ++x) {
        try_ext(x, 0);
        try_ext(x, kLogoH - 1);
    }
    for (int y = 0; y < kLogoH; ++y) {
        try_ext(0, y);
        try_ext(kW - 1, y);
    }
    while (!q.empty()) {
        const int cur = q.front();
        q.pop();
        const int cx = cur % kW, cy = cur / kW;
        if (cx > 0) try_ext(cx - 1, cy);
        if (cx + 1 < kW) try_ext(cx + 1, cy);
        if (cy > 0) try_ext(cx, cy - 1);
        if (cy + 1 < kLogoH) try_ext(cx, cy + 1);
    }

    // 3. Black outline within 2 px of warm pixels, plus enclosed black letters and Dragon Ball shine.
    std::vector<std::int8_t> bdist(static_cast<std::size_t>(kW) * kLogoH, -1);
    for (int i = 0; i < kW * kLogoH; ++i) {
        if (keep_warm[static_cast<std::size_t>(i)]) {
            bdist[static_cast<std::size_t>(i)] = 0;
            q.push(i);
        }
    }
    while (!q.empty()) {
        const int cur = q.front();
        q.pop();
        const std::int8_t d0 = bdist[static_cast<std::size_t>(cur)];
        if (d0 >= 2) continue;
        const int cx = cur % kW, cy = cur / kW;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                const int nx = cx + dx, ny = cy + dy;
                if (nx < 0 || nx >= kW || ny < 0 || ny >= kLogoH) continue;
                const int ni = ny * kW + nx;
                if (bdist[static_cast<std::size_t>(ni)] >= 0) continue;
                if (is_black(pal[src[static_cast<std::size_t>(ni)]])) {
                    bdist[static_cast<std::size_t>(ni)] = static_cast<std::int8_t>(d0 + 1);
                    q.push(ni);
                }
            }
        }
    }

    std::vector<std::uint8_t> keep_enc(static_cast<std::size_t>(kW) * kLogoH, 0);
    std::fill(visited.begin(), visited.end(), 0);
    for (int y = 0; y < kLogoH; ++y) {
        for (int x = 0; x < kW; ++x) {
            const int start = y * kW + x;
            if (visited[static_cast<std::size_t>(start)] || ext[static_cast<std::size_t>(start)] ||
                keep_warm[static_cast<std::size_t>(start)] || is_black(pal[src[static_cast<std::size_t>(start)]])) {
                continue;
            }
            comp.clear();
            visited[static_cast<std::size_t>(start)] = 1;
            q.push(start);
            int bright = 0;
            while (!q.empty()) {
                const int cur = q.front();
                q.pop();
                comp.push_back(cur);
                const RgbaColor c = pal[src[static_cast<std::size_t>(cur)]];
                if (c.r > 210 && c.g > 180) ++bright;
                const int cx = cur % kW, cy = cur / kW;
                const int nbrs[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                for (const auto& d : nbrs) {
                    const int nx = cx + d[0], ny = cy + d[1];
                    if (nx < 0 || nx >= kW || ny < 0 || ny >= kLogoH) continue;
                    const int ni = ny * kW + nx;
                    if (!visited[static_cast<std::size_t>(ni)] && !ext[static_cast<std::size_t>(ni)] &&
                        !keep_warm[static_cast<std::size_t>(ni)] && !is_black(pal[src[static_cast<std::size_t>(ni)]])) {
                        visited[static_cast<std::size_t>(ni)] = 1;
                        q.push(ni);
                    }
                }
            }
            if (bright >= 3) {
                for (const int idx : comp) keep_enc[static_cast<std::size_t>(idx)] = 1;
            }
        }
    }

    // 4. Trim and pack the logo RGBA (including ® and ™ in the upper-right near the logo).
    int x0 = kW, y0 = kLogoH, x1 = -1, y1 = -1;
    std::vector<std::uint8_t> keep(static_cast<std::size_t>(kW) * kLogoH, 0);
    for (int y = 0; y < kLogoH; ++y) {
        for (int x = 0; x < kW; ++x) {
            const std::size_t i = static_cast<std::size_t>(y * kW + x);
            const RgbaColor c = pal[src[i]];
            const int hi = std::max({c.r, c.g, c.b}), lo = std::min({c.r, c.g, c.b});
            const bool mark = x >= 200 && y < 78 && lo >= 180 && hi - lo <= 24;
            if (keep_warm[i] || bdist[i] > 0 || keep_enc[i] || mark || (!out_warm[i] && is_black(c))) {
                keep[i] = 1;
                x0 = std::min(x0, x);
                y0 = std::min(y0, y);
                x1 = std::max(x1, x);
                y1 = std::max(y1, y);
            }
        }
    }
    if (x1 < x0 || y1 < y0) return false;
    out->logo_w = x1 - x0 + 1;
    out->logo_h = y1 - y0 + 1;
    out->logo_rgba.assign(static_cast<std::size_t>(out->logo_w) * static_cast<std::size_t>(out->logo_h) * 4u, 0);
    for (int y = y0; y <= y1; ++y) {
        for (int x = x0; x <= x1; ++x) {
            const std::size_t i = static_cast<std::size_t>(y * kW + x);
            if (!keep[i]) continue;
            const RgbaColor c = pal[src[i]];
            const std::size_t dst = (static_cast<std::size_t>(y - y0) * static_cast<std::size_t>(out->logo_w) +
                                     static_cast<std::size_t>(x - x0)) * 4u;
            out->logo_rgba[dst + 0] = c.r;
            out->logo_rgba[dst + 1] = c.g;
            out->logo_rgba[dst + 2] = c.b;
            out->logo_rgba[dst + 3] = 255;
        }
    }
    return true;
}

}  // namespace log2v
