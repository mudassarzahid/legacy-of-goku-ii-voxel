#include "voxel/PlanLand.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <numeric>
#include <utility>

namespace log2v {
namespace {

using Kind = PlanCell::Kind;
using Place = LandSheet::Place;

constexpr int kLoose = 1;   // cells two maps may each be placed off the other's word
constexpr int kAround = 48;  // cells of the maps beside a sheet that are read with it

// A map on a piece of land, and its plan if that stands already.
struct Piece {
    const PlanMap* map = nullptr;
    int x = 0, y = 0;
    const TerrainPlan* known = nullptr;
    const std::vector<std::uint8_t>* open = nullptr;  // where even so nothing is known
};

struct Box {
    int x0 = std::numeric_limits<int>::max(), y0 = x0, x1 = std::numeric_limits<int>::min(), y1 = x1;
    void add(int x, int y, int w, int h) {
        x0 = std::min(x0, x);
        y0 = std::min(y0, y);
        x1 = std::max(x1, x + w);
        y1 = std::max(y1, y + h);
    }
    int w() const { return x1 - x0; }
    int h() const { return y1 - y0; }
};

bool is_ground(const PlanCell& c) { return (c.kind == Kind::Floor || c.kind == Kind::Land) && c.deck < 0; }

// All that a map says of its cell i, for cell k of another.
void copy_cell(const PlanMap& from, std::size_t i, PlanMap* to, std::size_t k) {
    to->cells[k] = from.cells[i];
    for (const auto field : {&PlanMap::behind, &PlanMap::fall, &PlanMap::wet, &PlanMap::over_pool, &PlanMap::rim, &PlanMap::wood, &PlanMap::model, &PlanMap::sunk, &PlanMap::basin,
                             &PlanMap::dark, &PlanMap::lit, &PlanMap::specks, &PlanMap::paved, &PlanMap::hidden, &PlanMap::mouth, &PlanMap::air}) {
        (to->*field)[k] = (from.*field)[i];
    }
    to->drawn[k] = from.drawn[i];
    if (!to->blast.empty()) to->blast[k] = from.blast.empty() ? PlanMap::kUnsaid : from.blast[i];
    if (!to->below.empty()) to->below[k] = from.below.empty() ? PlanMap::Below{} : from.below[i];
}

// Copies a piece onto `to`, whose cell (0, 0) lies at (x0, y0), where nothing lies yet.
void lay_piece(const Piece& piece, std::uint8_t number, int x0, int y0, PlanMap* to) {
    const PlanMap& from = *piece.map;
    for (int y = std::max(0, y0 - piece.y); y < std::min(from.h, y0 + to->h - piece.y); ++y) {
        for (int x = std::max(0, x0 - piece.x); x < std::min(from.w, x0 + to->w - piece.x); ++x) {
            const std::size_t i = from.at(x, y), k = to->at(piece.x + x - x0, piece.y + y - y0);
            if (to->of_map[k] != 0) continue;
            if (from.cells[i] == PlanMap::Cell::Blank) {
                to->air[k] |= from.air[i];
                continue;
            }
            to->of_map[k] = number;
            copy_cell(from, i, to, k);
            if (!piece.known || (piece.open && (*piece.open)[i] != 0)) continue;
            const PlanCell& c = piece.known->at(x, y);
            if (is_ground(c) || c.kind == Kind::Water) to->known[k] = c.height + static_cast<float>(piece.known->zero);
        }
    }
}

// All pieces as one map, the first of those that lie over each other on top.
PlanMap lay_down(const std::vector<Piece>& pieces, const Box& box) {
    PlanMap land;
    land.resize(box.w(), box.h());
    const auto all = [&](auto has) { return std::all_of(pieces.begin(), pieces.end(), has); };
    if (!all([](const Piece& p) { return p.map->blast.empty(); })) land.blast.assign(land.cells.size(), PlanMap::kUnsaid);
    if (!all([](const Piece& p) { return p.map->below.empty(); })) land.below.assign(land.cells.size(), PlanMap::Below{});
    if (!all([](const Piece& p) { return p.known == nullptr; })) land.known.assign(land.cells.size(), PlanMap::kUnknown);
    land.of_map.assign(land.cells.size(), 0);
    for (std::size_t k = 0; k < pieces.size(); ++k) lay_piece(pieces[k], static_cast<std::uint8_t>(k % 255 + 1), box.x0, box.y0, &land);
    return land;
}

void raise(PlanCell* c, int by) {
    if (c->kind == Kind::Void) return;
    const float up = static_cast<float>(by);
    c->height += up;
    c->terrace += up;
    c->under += up;
    c->level = static_cast<std::int8_t>(std::clamp(static_cast<int>(std::floor(c->height + 0.5f)), 0, 127));
    if (c->deck >= 0) c->deck = static_cast<std::int8_t>(std::clamp(c->deck + by, 0, 127));
}

// What a map has of the land it lies on, down to its own lowest.
TerrainPlan cut_out(const TerrainPlan& land, int x0, int y0, int w, int h) {
    TerrainPlan plan;
    plan.w = w;
    plan.h = h;
    float lowest = std::numeric_limits<float>::max();
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const PlanCell& c = land.at(x0 + x, y0 + y);
            plan.cells.push_back(c);
            if (c.kind != Kind::Void) lowest = std::min({lowest, c.height, c.kind == Kind::Rock ? c.terrace : c.height});
        }
    }
    const int sinks = lowest > 1e6f ? 0 : static_cast<int>(std::floor(lowest + 0.01f));
    for (PlanCell& c : plan.cells) raise(&c, -sinks);
    plan.zero = land.zero + sinks;
    return plan;
}

// The cells of the map at (x, y) go on past the edge of a plan.
void look_past(TerrainPlan* plan, const TerrainPlan& other, int x, int y) {
    constexpr int kWide = PlanBorder::kWide;
    for (int cy = std::max(-kWide, y); cy < std::min(plan->h + kWide, y + other.h); ++cy) {
        for (int cx = std::max(-kWide, x); cx < std::min(plan->w + kWide, x + other.w); ++cx) {
            PlanCell* const past = plan->past.find(cx, cy);
            if (!past || past->kind != Kind::Void) continue;
            *past = other.at(cx - x, cy - y);
            raise(past, other.zero - plan->zero);
        }
    }
}

float middle(std::vector<float> values) {
    const auto at = values.begin() + static_cast<std::ptrdiff_t>(values.size() / 2);
    std::nth_element(values.begin(), at, values.end());
    return *at;
}

// How much higher the ground of a map at `p` lies on a piece of land than its plan has it.
int rise_of(const Place& p, const TerrainPlan& plan, const TerrainPlan& land, const Box& box) {
    std::vector<float> floors, all;
    for (int y = 0; y < plan.h; ++y) {
        for (int x = 0; x < plan.w; ++x) {
            const int lx = p.x + x - box.x0, ly = p.y + y - box.y0;
            if (!land.inside(lx, ly)) continue;
            const PlanCell &here = land.at(lx, ly), &there = plan.at(x, y);
            if (!is_ground(there) || here.kind != there.kind) continue;
            (there.kind == Kind::Floor ? floors : all).push_back(here.height + static_cast<float>(land.zero) - there.height - static_cast<float>(plan.zero));
        }
    }
    if (floors.empty() && all.empty()) return 0;
    return static_cast<int>(std::lround(middle(floors.empty() ? std::move(all) : std::move(floors))));
}

}  // namespace

LandDecoder::LandDecoder(std::vector<LandMap> maps) : maps_(std::move(maps)), plans_(maps_.size()) {
    std::vector<std::size_t> hangs_with(maps_.size(), kNone);  // per map: a name for all whose heights are from the same zero
    std::vector<std::size_t> last(maps_.size(), kNone);        // the sheet that says how high it lies
    for (LandSheet& land : lay_out(maps_)) {
        const std::size_t own = sheets_.size();
        Sheet sheet;
        sheet.land = std::move(land);
        sheet.beside = find_beside(sheet.land);
        std::size_t one = kNone;
        for (std::size_t k = 0; k < sheet.beside.size(); ++k) {
            const std::size_t map = sheet.beside[k].map;
            if (one == kNone && hangs_with[map] != kNone) {
                one = hangs_with[map];
                sheet.first = k;
            }
            sheet.known.push_back(hangs_with[map] == kNone ? std::uint8_t{0} : hangs_with[map] == one ? kStays : kMoves);
            if (last[map] != kNone) sheet.needs.push_back(last[map]);
        }
        for (std::size_t k = 0; k < sheet.beside.size(); ++k) {
            const std::size_t other = hangs_with[sheet.beside[k].map];
            if (other == kNone || other == one) continue;
            Join join{k, {}};
            for (std::size_t m = 0; m < maps_.size(); ++m) {
                if (hangs_with[m] != other) continue;
                join.maps.push_back(m);
                hangs_with[m] = one;
                last[m] = own;
            }
            sheet.joins.push_back(std::move(join));
        }
        if (!sheet.joins.empty()) {  // none may still read what it moves
            sheet.needs.resize(own);
            std::iota(sheet.needs.begin(), sheet.needs.end(), std::size_t{0});
        }
        std::sort(sheet.needs.begin(), sheet.needs.end());
        sheet.needs.erase(std::unique(sheet.needs.begin(), sheet.needs.end()), sheet.needs.end());
        for (const Place& p : sheet.land.maps) {
            hangs_with[p.map] = one == kNone ? sheet.land.maps.front().map : one;
            last[p.map] = own;
        }
        sheets_.push_back(std::move(sheet));
    }
    needs_of_.resize(maps_.size());
    for (const Sheet& sheet : sheets_) {
        for (const Place& p : sheet.land.maps) {
            plans_[p.map].around = lies_round(p, sheet);
            std::vector<std::size_t>& needs = needs_of_[p.map];
            needs.push_back(last[p.map]);
            for (const LandMap::Beside& b : plans_[p.map].around) needs.push_back(last[b.map]);
            std::sort(needs.begin(), needs.end());
            needs.erase(std::unique(needs.begin(), needs.end()), needs.end());
        }
    }
}

void LandDecoder::decode(std::size_t at, const BuildCache& cache) {
    const Sheet& sheet = sheets_[at];
    // The maps of the sheet with those beside it, of which some stay where they are.
    Box box;
    const auto decode_with = [&](bool joined) {
        std::vector<Piece> pieces;
        Box own;
        for (const Place& p : sheet.land.maps) {
            pieces.push_back({maps_[p.map].cells, p.x, p.y, nullptr});
            own.add(p.x, p.y, maps_[p.map].cells->w, maps_[p.map].cells->h);
        }
        box = own;
        for (const bool known : {true, false}) {
            for (std::size_t k = 0; k < sheet.beside.size(); ++k) {
                const Place& b = sheet.beside[k];
                if ((sheet.known[k] == kStays || (joined && sheet.known[k] == kMoves)) != known) continue;
                const PlanMap& cells = *maps_[b.map].cells;
                pieces.push_back({&cells, b.x, b.y, known ? &plans_[b.map].plan : nullptr});
                const int x0 = std::max(b.x, own.x0 - kAround), y0 = std::max(b.y, own.y0 - kAround);
                const int x1 = std::min(b.x + cells.w, own.x1 + kAround), y1 = std::min(b.y + cells.h, own.y1 + kAround);
                if (x1 > x0 && y1 > y0) box.add(x0, y0, x1 - x0, y1 - y0);
            }
        }
        return solve_sheet(lay_down(pieces, box), cache);
    };
    int east = 0, south = 0;  // where the sheet's own zero lies on the land of the first beside it
    if (sheet.first != kNone) {
        const Place& b = sheet.beside[sheet.first];
        east = plans_[b.map].plan.land_x - b.x;
        south = plans_[b.map].plan.land_y - b.y;
    }
    TerrainPlan land = decode_with(false);
    for (const Join& join : sheet.joins) {
        const Place& b = sheet.beside[join.beside];
        const TerrainPlan& there = plans_[b.map].plan;
        const int up = rise_of(b, there, land, box), dx = east + b.x - there.land_x, dy = south + b.y - there.land_y;
        for (const std::size_t m : join.maps) {
            TerrainPlan& moved = plans_[m].plan;
            moved.land_x += dx;
            moved.land_y += dy;
            moved.zero += up;
        }
    }
    if (!sheet.joins.empty()) land = decode_with(true);
    for (const Place& p : sheet.land.maps) {
        const PlanMap& cells = *maps_[p.map].cells;
        plans_[p.map].plan = cut_out(land, p.x - box.x0, p.y - box.y0, cells.w, cells.h);
        plans_[p.map].plan.land_x = east + p.x;
        plans_[p.map].plan.land_y = south + p.y;
    }
}

void LandDecoder::add_past(LandPlan* plan) const {
    plan->plan.past.resize(plan->plan.w, plan->plan.h);
    for (const LandMap::Beside& b : plan->around) look_past(&plan->plan, plans_[b.map].plan, b.x, b.y);
}

std::vector<LandPlan> LandDecoder::take() {
    for (LandPlan& p : plans_) add_past(&p);
    return std::move(plans_);
}

LandPlan LandDecoder::plan_of(std::size_t map) const {
    LandPlan found = plans_[map];
    add_past(&found);
    return found;
}

// What of a sheet and the maps beside that lies near one of them.
std::vector<LandMap::Beside> LandDecoder::lies_round(const Place& p, const Sheet& sheet) const {
    const PlanMap& own = *maps_[p.map].cells;
    std::vector<LandMap::Beside> found = maps_[p.map].beside;
    std::erase_if(found, [&](const LandMap::Beside& b) { return maps_[b.map].cells == nullptr; });
    for (const std::vector<Place>* places : {&sheet.land.maps, &sheet.beside}) {
        for (const Place& q : *places) {
            const PlanMap& map = *maps_[q.map].cells;
            const int x = q.x - p.x, y = q.y - p.y;
            const bool near = x < own.w + kAround && y < own.h + kAround && x + map.w > -kAround && y + map.h > -kAround;
            const bool there = q.map == p.map || std::any_of(found.begin(), found.end(), [&](const LandMap::Beside& b) { return b.map == q.map; });
            if (near && !there) found.push_back({q.map, x, y});
        }
    }
    return found;
}

// The maps stitched to those of a sheet that lie on another; also those that only lead
// here, where there is room for them: else they are other versions of what lies here.
std::vector<Place> LandDecoder::find_beside(const LandSheet& sheet) const {
    std::vector<Place> found;
    const auto among = [](const std::vector<Place>& places, const Place& p) {
        return std::any_of(places.begin(), places.end(), [&](const Place& q) { return q.map == p.map; });
    };
    const auto over = [&](const std::vector<Place>& places, const Place& p) {
        const PlanMap& map = *maps_[p.map].cells;
        return std::any_of(places.begin(), places.end(), [&](const Place& q) {
            const PlanMap& other = *maps_[q.map].cells;
            const int wide = std::min(p.x + map.w, q.x + other.w) - std::max(p.x, q.x), high = std::min(p.y + map.h, q.y + other.h) - std::max(p.y, q.y);
            return wide > 0 && high > 0 && 2 * wide * high > std::min(map.w * map.h, other.w * other.h);
        });
    };
    for (const Place& p : sheet.maps) {
        for (const LandMap::Beside& b : maps_[p.map].beside) {
            const Place place{b.map, p.x + b.x, p.y + b.y};
            if (maps_[b.map].cells && !among(sheet.maps, place) && !among(found, place)) found.push_back(place);
        }
    }
    for (const Place& p : sheet.maps) {
        for (std::size_t m = 0; m < maps_.size(); ++m) {
            for (const LandMap::Beside& b : maps_[m].beside) {
                const Place place{m, p.x - b.x, p.y - b.y};
                if (b.map != p.map || !maps_[m].cells || among(sheet.maps, place) || among(found, place) || over(sheet.maps, place) || over(found, place)) continue;
                found.push_back(place);
            }
        }
    }
    return found;
}

PlanMap crop_plan(const PlanMap& map, int x, int y, int w, int h) {
    Box box;
    box.add(x, y, w, h);
    return lay_down({{&map, 0, 0, nullptr}}, box);
}

std::vector<LandSheet> lay_out(const std::vector<LandMap>& maps) {
    const auto agree = [](int ax, int ay, int bx, int by) { return std::abs(ax - bx) <= kLoose && std::abs(ay - by) <= kLoose; };
    const auto leads_back = [&](std::size_t from, const LandMap::Beside& to) {
        const auto& back = maps[to.map].beside;
        return std::any_of(back.begin(), back.end(), [&](const LandMap::Beside& b) { return b.map == from && agree(b.x, b.y, -to.x, -to.y); });
    };
    const auto knows = [&](std::size_t map, std::size_t other) {
        const auto& links = maps[map].beside;
        return std::any_of(links.begin(), links.end(), [&](const LandMap::Beside& b) { return b.map == other; });
    };
    std::vector<std::size_t> order;
    std::vector<std::uint8_t> loose(maps.size(), 0);  // one beside it knows nothing of it
    for (std::size_t m = 0; m < maps.size(); ++m) {
        if (!maps[m].cells) continue;
        order.push_back(m);
        for (const LandMap::Beside& b : maps[m].beside) loose[m] |= maps[b.map].cells && !knows(b.map, m);
    }
    std::stable_sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
        return std::pair{loose[a], -maps[a].cells->w * maps[a].cells->h} < std::pair{loose[b], -maps[b].cells->w * maps[b].cells->h};
    });
    // Each sheet grows from the first map that is on none.
    std::vector<LandSheet> sheets;
    std::vector<int> sheet_of(maps.size(), -1);
    const auto fits = [&](const std::vector<Place>& sheet, const Place& p) {
        const PlanMap& map = *maps[p.map].cells;
        return std::none_of(sheet.begin(), sheet.end(), [&](const Place& q) {
            const PlanMap& other = *maps[q.map].cells;
            const bool over = p.x < q.x + other.w && q.x < p.x + map.w && p.y < q.y + other.h && q.y < p.y + map.h;
            const auto elsewhere = [&](const Place& from, const Place& to) {
                const auto& links = maps[from.map].beside;
                return std::any_of(links.begin(), links.end(), [&](const LandMap::Beside& b) { return b.map == to.map && !agree(from.x + b.x, from.y + b.y, to.x, to.y); });
            };
            return over || elsewhere(p, q) || elsewhere(q, p);
        });
    };
    for (const std::size_t start : order) {
        if (sheet_of[start] >= 0) continue;
        std::vector<Place> sheet{{start, 0, 0}};
        sheet_of[start] = static_cast<int>(sheets.size());
        for (std::size_t head = 0; head < sheet.size(); ++head) {
            const Place from = sheet[head];
            for (const LandMap::Beside& b : maps[from.map].beside) {
                const Place place{b.map, from.x + b.x, from.y + b.y};
                if (!maps[b.map].cells || sheet_of[b.map] >= 0 || !leads_back(from.map, b) || !fits(sheet, place)) continue;
                sheet_of[b.map] = static_cast<int>(sheets.size());
                sheet.push_back(place);
            }
        }
        sheets.push_back({std::move(sheet)});
    }
    // A link that only one of two maps has may still be the one beside it, with no way back.
    // Then all of one sheet has room on the other. Another version of a map has none: its
    // place is taken.
    for (bool any = true; any;) {
        any = false;
        for (const std::size_t m : order) {
            for (const LandMap::Beside& b : maps[m].beside) {
                if (!maps[b.map].cells || sheet_of[b.map] == sheet_of[m]) continue;
                std::vector<Place>&onto = sheets[static_cast<std::size_t>(sheet_of[m])].maps, &from = sheets[static_cast<std::size_t>(sheet_of[b.map])].maps;
                const auto place_of = [](const std::vector<Place>& all, std::size_t map) { return *std::find_if(all.begin(), all.end(), [&](const Place& p) { return p.map == map; }); };
                const Place here = place_of(onto, m), there = place_of(from, b.map);
                std::vector<Place> moved = from;
                for (Place& p : moved) p = {p.map, p.x + here.x + b.x - there.x, p.y + here.y + b.y - there.y};
                if (!std::all_of(moved.begin(), moved.end(), [&](const Place& p) { return fits(onto, p); })) continue;
                for (const Place& p : moved) sheet_of[p.map] = sheet_of[m];
                onto.insert(onto.end(), moved.begin(), moved.end());
                from.clear();
                any = true;
            }
        }
    }
    // Those a sheet is stitched to that know nothing of it come first, if they can.
    std::vector<LandSheet> sorted;
    std::vector<std::uint8_t> done(sheets.size(), 0);
    const auto ready = [&](std::size_t s) {
        return std::all_of(sheets[s].maps.begin(), sheets[s].maps.end(), [&](const Place& p) {
            const auto& links = maps[p.map].beside;
            return std::all_of(links.begin(), links.end(), [&](const LandMap::Beside& b) {
                const int other = sheet_of[b.map];
                return other < 0 || other == static_cast<int>(s) || done[static_cast<std::size_t>(other)] != 0 || knows(b.map, p.map);
            });
        });
    };
    const auto cells = [&](std::size_t s) {
        int sum = 0;
        for (const Place& p : sheets[s].maps) sum += maps[p.map].cells->w * maps[p.map].cells->h;
        return sum;
    };
    for (std::size_t s = 0; s < sheets.size(); ++s) done[s] = sheets[s].maps.empty();
    for (;;) {
        std::size_t next = sheets.size();
        for (const bool wait : {true, false}) {
            for (std::size_t s = 0; s < sheets.size(); ++s) {
                if (done[s] == 0 && (!wait || ready(s)) && (next == sheets.size() || cells(s) > cells(next))) next = s;
            }
            if (next != sheets.size()) break;
        }
        if (next == sheets.size()) break;
        done[next] = 1;
        sorted.push_back(sheets[next]);
    }
    return sorted;
}

bool keep_changes(const PlanMap& cartridge, PlanMap* shown) {
    constexpr int kNear = 3;  // cells: what is painted there may count for those round it
    if (shown->w != cartridge.w || shown->h != cartridge.h) return true;
    std::vector<std::uint8_t> near(shown->cells.size(), 0);
    bool any = false;
    for (std::size_t i = 0; i < near.size(); ++i) {
        if (shown->drawn[i] == cartridge.drawn[i]) continue;
        any = true;
        const int x = static_cast<int>(i) % shown->w, y = static_cast<int>(i) / shown->w;
        for (int ty = std::max(0, y - kNear); ty <= std::min(shown->h - 1, y + kNear); ++ty) {
            for (int tx = std::max(0, x - kNear); tx <= std::min(shown->w - 1, x + kNear); ++tx) near[shown->at(tx, ty)] = 1;
        }
    }
    if (shown->below.empty() && !cartridge.below.empty()) shown->below.assign(near.size(), PlanMap::Below{});
    for (std::size_t i = 0; i < near.size(); ++i) {
        if (near[i] == 0) copy_cell(cartridge, i, shown, i);
    }
    return any;
}

TerrainPlan decode_changed(const PlanMap& cartridge, const TerrainPlan& plan, const PlanMap& shown, const std::vector<KnownMap>& around) {
    constexpr int kContext = 16;  // cells round a change that say how high the ground lies there
    // Only the changed cells themselves are open. So small a piece says less than the whole land
    // did: ground round them, decoded again with them, came to lie up to five tiles off.
    std::vector<std::uint8_t> open(shown.cells.size(), 0);
    Box box;
    for (int y = 0; y < shown.h; ++y) {
        for (int x = 0; x < shown.w; ++x) {
            if (shown.drawn[shown.at(x, y)] == cartridge.drawn[cartridge.at(x, y)]) continue;
            open[shown.at(x, y)] = 1;
            box.add(x - kContext, y - kContext, 1 + 2 * kContext, 1 + 2 * kContext);
        }
    }
    TerrainPlan out = plan;
    if (box.x1 < box.x0) return out;
    std::vector<Piece> pieces{{&shown, 0, 0, &plan, &open}};
    for (const KnownMap& b : around) pieces.push_back({b.cells, b.x, b.y, b.plan});
    const TerrainPlan now = decode_terrain_plan(lay_down(pieces, box));

    const int up = now.zero - plan.zero;
    float lowest = 0.0f;
    const auto each_open = [&](auto what) {
        for (int y = 0; y < shown.h; ++y) {
            for (int x = 0; x < shown.w; ++x) {
                if (open[shown.at(x, y)] != 0) what(out.cells[out.index(x, y)], now.at(x - box.x0, y - box.y0));
            }
        }
    };
    each_open([&](const PlanCell&, const PlanCell& c) {
        if (c.kind != Kind::Void) lowest = std::min({lowest, c.height + static_cast<float>(up), (c.kind == Kind::Rock ? c.terrace : c.height) + static_cast<float>(up)});
    });
    // Where it goes down further than anything did, all is counted from there.
    const int sinks = static_cast<int>(std::floor(lowest + 0.01f));
    if (sinks < 0) {
        for (PlanCell& c : out.cells) raise(&c, -sinks);
        for (PlanCell& c : out.past.cells) raise(&c, -sinks);
        out.zero += sinks;
    }
    each_open([&](PlanCell& to, const PlanCell& c) {
        to = c;
        raise(&to, up - sinks);
    });
    return out;
}

}  // namespace log2v
