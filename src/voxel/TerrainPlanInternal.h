// Internal shared decoder state and helpers for TerrainPlan (TerrainPlan.cpp,
// PlanSurfaces.cpp, PlanSolve.cpp, PlanRock.cpp, PlanCliffs.cpp). Host-agnostic.
#pragma once

#include "voxel/TerrainPlan.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <type_traits>
#include <utility>
#include <vector>

namespace log2v::detail {


using Cell = PlanMap::Cell;
using Kind = PlanCell::Kind;

// A wall whose top the map never shows rises as far as the map's own fully
// drawn cliffs do, within these (tiles).
constexpr int kMinUnseenRise = 8, kMaxUnseenRise = 12;
// The rows a taller surface overlaps the ground behind it, whatever its height
// (2..4 on 91% of the columns measured): all the art says of a plateau whose
// south face is not drawn.
constexpr float kBehindRise = 3.0f;
// Longer columns of rock are a map edge's rock mass, not a face to measure, unless a
// whole row of them side by side begins and ends level.
constexpr int kMaxFaceRows = 24, kMaxStraightRows = 48;
// Shorter ones are a kerb or a lone stone.
constexpr int kMinFaceRows = 3;
// How high rock stands that no map says anything about.
constexpr int kLoneRise = 3;
constexpr std::array<std::pair<int, int>, 4> kNeighbours{{{0, -1}, {0, 1}, {-1, 0}, {1, 0}}};

// What a column of rock ends in.
enum class End : std::uint8_t {
    None,     // the map's edge, or no art
    Floor,    // walkable ground
    Behind,   // walkable ground under this rock's own top
    Rim,      // walkable ground whose back edge hides the foot of a drop
    Wood,     // trees that stand before its foot and hide that
    Land,     // blocked ground, water, or an object standing on either
};

struct Run {
    int x = 0, top = 0, bottom = 0;
    End above = End::None, below = End::None;
    // The ground above comes round to the ground below in too few steps to have
    // come down the rock's height: an outcrop, or a bay in a plateau's edge.
    bool round = false;
    bool straight = false;  // one of many side by side from the same row to the same row
    int rows() const { return bottom - top + 1; }
};

// "a stands `rise` tiles above b." NotBelow: or any higher, all the same.
struct Link {
    enum class Bound : std::uint8_t { About, AtMost, AtLeast, NotBelow };
    int a = 0, b = 0;  // cells
    float rise = 0.0f, weight = 1.0f;
    Bound bound = Bound::About;
    bool overlap = false;  // all it says is that a's top hides the ground behind it
    float spare = 0.0f;    // AtMost: may be so much more than `rise`, but nothing says that it is
};

// Rock between two surfaces side by side in one row: a cliff seen from its side,
// where the picture shows no height.
struct Strip {
    int y = 0, from = 0, to = 0;  // columns, inclusive
    int west = 0, east = 0;       // the surface cells on either side
    int higher = 0;               // 1: the east side is, -1: the west, 0: not known
    int least = 0;                // tiles by which it is, at the least
};

struct Edge {
    int a = 0, b = 0;  // unknowns
    float weight = 0.0f, rise = 0.0f;
};

void solve_differences(const std::vector<Edge>& edges, std::vector<float>* x_io, int max_steps);
float median(std::vector<float> values);
float percentile(std::vector<int> values, float share);

class PlanDecoder {
public:
    explicit PlanDecoder(const PlanMap& map) : in_(map), w_(map.w), h_(map.h), n_(map.w * map.h), cells_(map.cells) {}
    const std::vector<int>& torn() const { return torn_; }
    TerrainPlan run();

private:
    static constexpr int kStone = 6;  // cells of rock at the most that are no cliff
    // The decks of bridges, and the open ground each is reached from.
    struct Deck {
        std::vector<int> cells, banks;
    };
    static constexpr float kNoEdge = 1.0f;
    static constexpr float kOneFloor = 40.0f;
    // Surfaces that are little more than a line of edge stones, and those of a few cells between
    // two such lines: how high one lies says nothing of the plateaus beside it.
    struct Edgings {
        std::vector<std::uint8_t> line, scrap;
    };
    struct Spur {
        std::vector<int> rock, stones;
        float field = 0.0f;
    };
    static constexpr int kNoDeck = -1000;
    static constexpr float kFree = -1e9f;
    static constexpr int kSweeps = 90;
    static constexpr std::size_t kNorth = 0, kSouth = 1;  // of kNeighbours
    // Tiles a slope of unknown height climbs a row.
    static constexpr float kSteep = 1.3f;
    static constexpr int kWallDepth = 5;      // cells into the rock a side wall is pinned at
    // The ground that rock comes down from, or that it goes down to. Taken one by one its
    // columns tear a cliff up: one may end on the path round the corner where the next comes
    // down from the field above. So each cell belongs to one ground, that most of what is said
    // round it speaks for: level tops, and an upright wall from one to the next.
    struct GroundOfRock {
        // No map shows it; nor what a side wall goes up to, or a column the map cuts off; there is
        // none, only a ridge; less by a cell: the pool beside the map's end.
        static constexpr int kUnseen = -1, kSide = -2, kCutOff = -3, kRidge = -4, kPool = -5;
        struct Say {
            float level = 0.0f, weight = 0.0f, firmest = 0.0f;
            int from = kUnseen;  // a cell of that ground
            bool heard = false;  // from the cells beside it, not said of its own
        };
        using Says = std::array<Say, 4>;
        std::vector<Says> says;    // by its own column and row
        std::vector<float> level;  // of the ground it belongs to
        std::vector<int> from;     // and the cell of it that speaks loudest there
        std::vector<int> far;      // cells to the nearest that something is said of, -1: none is

        explicit GroundOfRock(std::size_t n) : says(n), level(n, 0.0f), from(n, kUnseen), far(n, -1) {}
        void say(std::size_t i, float at, float firmly, int cell) { add(&says[i], {at, firmly, firmly, cell}); }
        bool said(std::size_t i) const { return says[i][0].weight > 0.0f; }
        bool near(std::size_t i) const { return far[i] >= 0 && far[i] <= kReach && from[i] != kRidge; }
        bool shown(std::size_t i) const { return far[i] >= 0 && from[i] >= 0; }

        // The loudest is the first.
        static void add(Says* to, const Say& s) {
            constexpr float kOne = 1.0f;  // tiles two levels of one ground are apart
            std::size_t at = 0;
            while (at < to->size() && (*to)[at].weight > 0.0f && (std::abs((*to)[at].level - s.level) >= kOne || ((*to)[at].from == kRidge) != (s.from == kRidge))) ++at;
            if (at == to->size()) {
                if ((*to)[--at].weight >= s.weight) return;
                (*to)[at] = s;
            } else if ((*to)[at].weight > 0.0f) {
                Say& t = (*to)[at];
                t.weight += s.weight;
                // Ground that leans is as high there as its own cells say.
                if ((!s.heard || t.heard) && s.firmest > t.firmest) {
                    t.level = s.level;
                    t.from = s.from;
                    t.firmest = s.firmest;
                }
            } else {
                (*to)[at] = s;
            }
            for (; at > 0 && (*to)[at].weight > (*to)[at - 1].weight; --at) std::swap((*to)[at], (*to)[at - 1]);
        }

        static constexpr int kReach = 6;  // cells a cliff goes on past what shows its ground
    };
    struct SideWall {
        int floor = 0, dx = 0, deep = 0;  // the cell he sees it from, which way it lies, and so many cells of it
        float level = 0.0f;               // that it goes up to
        int from = GroundOfRock::kSide;   // a cell of the ground there
    };
    static constexpr float kWallSlope = 1.9f;
    static constexpr int kEnoughLight = 40;
    struct StretchEnd {
        float level = kFree;
        int from = GroundOfRock::kUnseen;
    };
    // A stretch of rock, a column or a row of it, between two grounds: it comes down from the
    // higher one and is about as long as that is tall, or else runs along the cliff. With as
    // much on both sides it is where a cliff runs out. In a row the higher one may lie across
    // the top of a mountain, that its columns come down from: then it is not theirs.
    static constexpr float kLonger = 1.5f, kMore = 3.0f;  // rows a cliff is painted over, for each tile it is tall; and as many more
    static constexpr float kWall = 1.5f;  // tiles between two grounds beside each other that are no slope
    static constexpr float kFront = kLonger * static_cast<float>(kMaxUnseenRise) + kMore;  // rows of the tallest cliff
    static constexpr float kEndRise = 1.25f;  // tiles
    // Of a cliff's height, what its brow rises and what an outcrop's shoulder falls.
    static constexpr float kBrow = 0.25f, kShoulder = 0.3f;
    static constexpr float kBlocked = 1000.0f;  // marks a foot he does not walk at, until raise_unseen_tops
    static constexpr float kUpright = 5.0f;  // tiles a wall goes up, for one that it leans

    int id(int x, int y) const { return y * w_ + x; }
    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < w_ && y < h_; }
    static std::size_t u(int i) { return static_cast<std::size_t>(i); }
    Cell cell(int i) const { return cells_[u(i)]; }
    bool open(int i) const { return cell(i) == Cell::Open; }
    bool wood(int i) const { return cell(i) == Cell::Object && in_.wood[u(i)] != 0; }
    bool rock(int i) const { return cell(i) == Cell::Rock; }
    static bool is_surface(Cell c) { return c == Cell::Open || c == Cell::Ground || c == Cell::Water; }
    bool behind(int i) const { return open(i) && !in_.behind.empty() && in_.behind[u(i)] != 0; }
    bool under_bridge(int i) const { return !in_.below.empty() && (in_.below[u(i)].dx | in_.below[u(i)].dy) != 0; }
    // Whether the map says of a cell if a blast can enter it; and whether one can.
    bool tells_blast(int i) const { return !in_.blast.empty() && in_.blast[u(i)] != PlanMap::kUnsaid; }
    bool blast(int i) const { return tells_blast(i) && in_.blast[u(i)] != 0; }
    // Whether two cells are of two maps laid side by side.
    bool parts_maps(int a, int b) const { return !in_.of_map.empty() && in_.of_map[u(a)] != in_.of_map[u(b)]; }
    template <typename Fn>
    void around(int i, Fn fn) const {
        const int x = i % w_, y = i / w_;
        for (const auto& [dx, dy] : kNeighbours) {
            if (inside(x + dx, y + dy)) fn(id(x + dx, y + dy));
        }
    }
    // Open ground beside a ford, or anywhere else.
    bool is_bank(int i) const { return open(i) && !ford_[u(i)]; }
    // The 4-connected cells from `start` that `same` accepts, by themselves or beside
    // the one before, across `corners` too if asked; `border` sees every neighbour it
    // does not.
    template <typename Same, typename Border>
    std::vector<int> flood(int start, std::vector<std::uint8_t>* seen, Same same, Border border, bool corners = false) const {
        std::vector<int> found{start};
        (*seen)[u(start)] = 1;
        for (std::size_t head = 0; head < found.size(); ++head) {
            const int from = found[head];
            const auto accepts = [&](int k) {
                if constexpr (std::is_invocable_v<Same, int, int>) return same(k, from);
                else return same(k);
            };
            const auto visit = [&](int k) {
                if (!accepts(k)) {
                    border(k);
                } else if (!(*seen)[u(k)]) {
                    (*seen)[u(k)] = 1;
                    found.push_back(k);
                }
            };
            const int x = found[head] % w_, y = found[head] / w_;
            around(found[head], visit);
            for (int d = 0; d < 4 && corners; ++d) {
                const int cx = x + (d % 2 == 0 ? -1 : 1), cy = y + (d < 2 ? -1 : 1);
                if (inside(cx, cy)) visit(id(cx, cy));
            }
        }
        return found;
    }
    Cell surface_kind(int i) const { return ford_[u(i)] ? Cell::Water : cell(i); }
    // How far down that is, at the least.
    static float drop_to_trees(const Run& r) { return static_cast<float>(std::min(r.rows(), kMinUnseenRise)); }
    // A way beside a tall face that is narrow for as long as that is tall comes down all of it.
    static bool comes_down(const Run& r, int narrow) { return r.rows() > kMaxFaceRows && 4 * narrow >= 3 * r.rows(); }
    // Whether it ties two floors that a few blocked cells part to one height.
    bool is_one_floor(const Link& l) const { return l.weight == kOneFloor && l.bound == Link::Bound::About && l.rise == 0.0f && open(l.a) && open(l.b); }
    // Ground of a map that was decoded before stays where that has it.
    bool holds_known() const { return !in_.known.empty(); }
    bool known(int i) const { return holds_known() && surface_[u(i)] >= 0 && in_.known[u(i)] != PlanMap::kUnknown; }
    bool leans(int i) const { return surface_[u(i)] >= 0 && leans_[u(surface_[u(i)])] != 0; }
    template <typename Fn>
    void all_round(int i, Fn fn) const {
        for (int d = 0; d < 9; ++d) {
            const int x = i % w_ + d % 3 - 1, y = i / w_ + d / 3 - 1;
            if (d != 4 && inside(x, y)) fn(id(x, y));
        }
    }
    bool stones_at(int i) const { return i >= 0 && i < n_ && in_.rim[u(i)] != 0; }
    PlanCell& out(int i) { return (*out_)[u(i)]; }
    static std::uint8_t bit(std::size_t side) { return static_cast<std::uint8_t>(1u << side); }
    int beside(int i, std::size_t side) const {
        const int x = i % w_ + kNeighbours[side].first, y = i / w_ + kNeighbours[side].second;
        return inside(x, y) ? id(x, y) : -1;
    }
    // The ground at a cell or under what stands there, which slopes where that does.
    float ground_at(int i) const {
        return cell(i) == Cell::Object ? even_[u(i)] : height_[u(stands_on_[u(i)])];
    }
    // Whether a column is the front of one cliff so tall. Longer it leads along a mountain, over
    // several maps maybe, and the ground at its one end says nothing about the other.
    static bool is_front(const Run& r, float tall) { return static_cast<float>(r.rows()) <= kLonger * tall + kMore; }
    // Open cells along an edge of so many rows that `counts`, be it a slanting one of a row or two
    // a column. A bare one has few stones on it: they line his floor at a brink.
    template <typename Counts>
    std::vector<std::uint8_t> find_sides(int dx, int rows, bool bare, Counts counts) const {
        constexpr std::ptrdiff_t kStones = 4;  // one cell in so many of a bare one may hold some
        std::vector<std::uint8_t> found(u(n_), 0), seen(u(n_), 0);
        const auto edge = [&](int k) { return open(k) && inside(k % w_ + dx, k / w_) && counts(k); };
        for (int i = 0; i < n_; ++i) {
            if (!edge(i) || seen[u(i)]) continue;
            const std::vector<int> side = flood(i, &seen, edge, [](int) {}, true);
            const auto [first, last] = std::minmax_element(side.begin(), side.end());
            const auto stones = std::count_if(side.begin(), side.end(), [&](int k) { return (in_.rim[u(k)] | in_.rim[u(k + dx)]) != 0; });
            if (*last / w_ - *first / w_ + 1 < rows || (bare && stones * kStones > std::ssize(side))) continue;
            for (const int k : side) found[u(k)] = 1;
        }
        return found;
    }
    static int facing(int dark, int lit) { return static_cast<float>(dark) > 0.68f * static_cast<float>(dark + lit) ? 1 : -1; }
    // Nor does it go down past that ground.
    bool ends_below(int i, const StretchEnd& low) const { return foot_beside_[u(i)] >= 0 && low.level < ground_at(foot_beside_[u(i)]) - 1.0f; }

    // PlanSurfaces.cpp
    void keep_ledges(const std::vector<Cell>& was);
    std::vector<std::uint8_t> find_necks(const std::vector<std::uint8_t>& deep) const;
    void settle_rock();
    void find_fords();
    std::vector<std::uint8_t> find_cobbles() const;
    void find_rims();
    void find_cut_tops();
    void close_lines();
    bool splits_floor(int i) const;
    void pave();
    void join_verges();
    void label_surfaces();
    End end_at(int x, int y) const;
    void find_runs();
    void end_beside_feet();
    void end_falls_behind();
    void find_straight_faces();
    bool is_foot(const Run& r) const;
    bool is_behind_plateau(const Run& r) const;
    bool is_before_trees(const Run& r) const;
    bool comes_round(const Run& r) const;
    bool is_narrow(int i) const;
    int surface_steps(int from, int to, int limit, int* narrow) const;
    void find_decks();
    void link_surfaces();
    void link_basins();
    void level_shores();
    void lower_ground_behind_stones();
    void level_seas();
    std::vector<std::uint8_t> find_patches() const;
    void level_patches(std::vector<std::uint8_t> patch);
    std::vector<std::uint8_t> find_gates() const;
    int covered_rows(const Run& r) const;
    void believe_faces();
    bool choose_leaning();
    Edgings find_edgings() const;
    std::vector<std::vector<float>> levels_behind() const;
    static float share_of(std::vector<float> values, float share);
    bool blast_tells(int x, int y) const;
    void find_strips();
    void measure_width();
    void measure_unseen_rise();

    // PlanSolve.cpp
    void solve_heights();
    void solve_surfaces();
    void hold_known();
    std::vector<std::uint8_t> known_surfaces() const;
    void even_out();
    template <typename Which>
    void smooth_out(Which which, int rounds);
    void raise_ledges();
    std::vector<float> levels_before() const;
    void raise_rims();
    void raise_lined_ground();
    void level_round_objects();
    void calm_scraps();
    void fill_pits();
    void raise_spurs();
    std::vector<int> longest_line_at(const std::vector<int>& cells) const;
    void raise_spur(const Spur& spur);
    void lean_to_neighbours();
    bool goes_on_level(int i, int step, int cells) const;
    void rest_on_whole_levels();
    std::vector<int> gather_blocks(const std::vector<int>& unknown, int count, int* blocks) const;
    static std::vector<Edge> merge_edges(std::vector<Edge> edges);
    void flatten_floors();
    float middle_of(const std::vector<int>& cells) const;
    std::vector<std::uint8_t> leave_inner_cliffs(std::vector<std::vector<int>>* fields, const std::vector<float>& solved) const;
    template <typename Loose>
    std::vector<std::uint8_t> find_dead_ends(const std::vector<float>& solved, Loose loose) const;
    template <typename Bending>
    std::vector<float> level_fields(const std::vector<std::vector<int>>& fields, const std::vector<float>& solved, const Bending& bending) const;
    void follow_floors(const std::vector<float>& solved);
    template <typename Root>
    void keep_below(const std::vector<std::uint8_t>& held, Root root);
    template <typename Now>
    std::vector<float> keep_shares(const std::vector<float>& solved, Now now) const;
    float steepest(int i, int k) const;
    void limit_slopes();

    // PlanRock.cpp
    void shape_rock();
    void measure_outcrops();
    float top_of_outcrop(const std::vector<std::size_t>& group, float rise) const;
    bool over_ground(int x, int y) const;
    void hide_round_corner(int i, int nearer);
    void pin_run(const Run& r, int outcrop_rise, float outcrop_level);
    float shown_beside(const Run& r) const;
    float unseen_height(const Run& r) const;
    int pool_at_foot(const Run& r) const;
    float highest_beside(int x, int y) const;
    float drop_of(const Run& r) const;
    void pin_unseen();
    void lay_tops();
    float top_level(const Run& r) const;
    void start_rock();
    void relax_rock(int sweeps);
    void relax_cells(const std::vector<int>& cells, int sweeps);
    void pin_side_walls();
    int faces(int x, int from, int to, int dx) const;

    // PlanCliffs.cpp
    void read_stretch(int first, int step, int cells, const StretchEnd& a, const StretchEnd& b, float firmly);
    bool rises_from(int i, const StretchEnd& high) const;
    static float fading(int far, float tall);
    void find_feet_beside();
    void read_grounds();
    std::vector<float> most_over_grounds() const;
    void settle_grounds(GroundOfRock* of, const std::vector<float>& most) const;
    void stand_cliffs();
    void fill_notches();
    void fill_slots();
    void join_falls(const std::vector<int>& cells);
    void carry_brows(const std::vector<int>& wooded);
    void stand_beside(const std::vector<int>& cells);
    std::vector<std::uint8_t> find_mountainsides(const std::vector<std::uint8_t>& walked, const std::vector<std::uint8_t>& seen) const;
    void find_long_runs();
    void lower_slivers(const std::vector<float>& least);
    std::vector<std::uint8_t> find_unseen_tops() const;
    static float whole(float level);
    void stand_level_rock(const std::vector<int>& cells, const std::vector<float>& room);
    std::vector<float> over_mouths() const;
    std::vector<std::uint8_t> find_airy_rock() const;
    void raise_unseen_tops(const std::vector<float>& room);
    bool go_on_from_shown_tops();
    bool out_of_sight(int i) const;
    std::vector<float> room_in_rock() const;
    std::vector<std::uint8_t> find_ledges_above() const;
    std::vector<std::uint8_t> near_open_ground() const;
    void lean_walls();
    void lower_spikes();
    std::vector<float> nearest_level(float sign) const;
    bool joins(int i, int dx, int dy) const;
    void borrow(int i, int lender);
    bool flood_with(int i, int pool);
    void lay_terraces();

    // TerrainPlan.cpp
    void place_surfaces();
    void slope_woods();
    void stand_small_models();
    void slope_under_models();
    void sink_forests();
    int rebase();

    const PlanMap& in_;
    int w_, h_, n_;
    std::vector<Cell> cells_;
    std::vector<PlanCell>* out_ = nullptr;
    int surfaces_ = 0;
    std::vector<int> surface_;    // per cell: its surface, -1 where it is none
    std::vector<int> stands_on_;  // per cell: the surface cell it stands on
    std::vector<int> ground_of_;  // per surface: itself, or that an object parts it from
    std::vector<std::uint8_t> rim_, kerb_, ford_;
    std::vector<std::uint8_t> cut_;     // of an outcrop's top that ends where its map does
    std::vector<Deck> decks_;
    std::vector<int> deck_level_;  // of each
    std::vector<Edge> ties_;  // between cells of two surfaces, as firm as the solve left them
    std::vector<int> torn_;
    std::vector<int> beside_road_;  // per cell of a model on a strip of paving: his floor beside it, or -1
    mutable std::vector<int> steps_;  // scratch of surface_steps
    std::vector<Run> runs_;
    std::vector<int> run_of_;  // per rock cell: its run
    std::vector<std::uint8_t> long_;  // per run: whether it goes down a mountainside
    std::vector<Strip> strips_;
    std::vector<Link> links_;
    std::vector<std::uint8_t> bends_, leans_;  // per surface
    std::vector<std::pair<int, int>> level_with_;  // small patches, and the cell each lies level with
    std::vector<std::pair<int, int>> verge_;       // cells of the strip along a road, and his floor beside each
    std::vector<float> width_, height_;
    std::vector<std::uint8_t> ramp_;
    std::vector<int> top_;              // per cell: its level
    std::vector<float> even_;           // of a surface, unrounded
    std::vector<float> rock_;           // per rock cell: its height
    std::vector<float> pin_;            // what a column says that height is, or kFree
    std::vector<std::uint8_t> sheer_;   // sides on which it does not join the ground beside it
    std::vector<std::uint8_t> ledge_;   // ground one cell wide that leads through rock
    std::vector<std::uint8_t> crest_;   // rock cells an outcrop's top is laid on
    std::vector<float> terrace_;        // per rock cell: the level beyond the wall it is part of
    std::vector<std::uint8_t> wall_, brow_;  // rock cells of such a wall; of the brow above one
    std::vector<int> laid_;             // rock cells that are ground beyond it
    std::vector<int> lender_;           // per rock cell: one of that ground, -1 where the map shows none
    std::vector<int> pool_;             // of a cliff cut off by the map: the pool it stands in, or -1
    std::vector<SideWall> side_walls_;
    std::vector<int> foot_beside_;      // per rock cell: one of the ground it rises from in its row, or -1
    std::vector<std::uint8_t> airy_;    // rock that hangs over open air (find_airy_rock)
    GroundOfRock upper_{0}, lower_{0};
    std::vector<float> unseen_;         // of rock whose top no map shows: the level of its foot, or kFree
    // The rock cell at an end of a column the map does not show, how low or high
    // that goes by itself, and how high it can be at the most.
    struct UnseenEnd {
        int cell = 0;
        float level = 0.0f, most = 0.0f;
    };
    std::vector<UnseenEnd> drops_, rises_;
    std::vector<int> outcrop_rise_;     // per run whose top hides the ground behind it
    std::vector<float> outcrop_level_;  // the same: of the plateau it is the end of, or kFree
    std::vector<int> outcrop_ground_;   // and a cell of that, or GroundOfRock::kUnseen
    std::vector<float> goes_down_from_;  // per rock cell: the higher ground at an end of its row, kFree: it has none
    int unseen_rise_ = kMinUnseenRise;
};

}  // namespace log2v::detail
