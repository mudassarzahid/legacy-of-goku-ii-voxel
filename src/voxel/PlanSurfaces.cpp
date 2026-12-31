// TerrainPlan surface classification, runs, decks, and inter-surface links.
#include "voxel/TerrainPlanInternal.h"

namespace log2v::detail {

// A strip that leads away from wider ground along the face of a cliff, with rock on
// both sides of it, is no cliff's edge but a ledge, though it may climb from corner to
// corner. One that goes down the face is sand in a crack.
void PlanDecoder::keep_ledges(const std::vector<Cell>& was) {
    constexpr int kLong = 4;  // cells
    ledge_.assign(u(n_), 0);
    const auto round = [&](int i, const auto& fn) {
        for (int d = 0; d < 9; ++d) {
            const int x = i % w_ + d % 3 - 1, y = i / w_ + d / 3 - 1;
            if (d != 4 && inside(x, y)) fn(id(x, y));
        }
    };
    const auto in_rock = [&](int i) {
        bool all = true;
        round(i, [&](int k) { all = all && (was[u(k)] == Cell::Rock || was[u(k)] == Cell::Ground); });
        return all;
    };
    std::vector<int> far(u(n_), -1), from(u(n_), -1), queue;
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground) continue;
        far[u(i)] = 0;
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const int i = queue[head];
        round(i, [&](int k) {
            if (far[u(k)] >= 0 || was[u(k)] != Cell::Ground || !in_rock(k)) return;
            far[u(k)] = far[u(i)] + 1;
            from[u(k)] = i;
            queue.push_back(k);
        });
    }
    for (int i = 0; i < n_; ++i) {
        if (far[u(i)] < kLong) continue;
        int start = i;
        while (far[u(start)] > 0) start = from[u(start)];
        if (std::abs(i % w_ - start % w_) < std::abs(i / w_ - start / w_)) continue;
        for (int k = i; far[u(k)] > 0 && ledge_[u(k)] == 0; k = from[u(k)]) {
            ledge_[u(k)] = 1;
            cells_[u(k)] = Cell::Ground;
        }
    }
}

// Clean ground one cell wide that leads from one wider ground to another is the way between them.
std::vector<std::uint8_t> PlanDecoder::find_necks(const std::vector<std::uint8_t>& deep) const {
    constexpr int kStones = 16;  // px of rock in a cell the edge of a cliff runs through
    std::vector<int> wide(u(n_), -1);
    std::vector<std::uint8_t> seen(u(n_), 0), neck(u(n_), 0);
    for (int i = 0, count = 0; i < n_; ++i) {
        if (deep[u(i)] == 0 || seen[u(i)]) continue;
        for (const int k : flood(i, &seen, [&](int q) { return deep[u(q)] != 0; }, [](int) {})) wide[u(k)] = count;
        ++count;
    }
    const auto clean = [&](int i) { return cell(i) == Cell::Ground && deep[u(i)] == 0 && in_.specks[u(i)] < kStones; };
    for (int i = 0; i < n_; ++i) {
        if (!clean(i) || seen[u(i)]) continue;
        int one = -1;
        bool joins = false;
        const std::vector<int> strip = flood(i, &seen, clean, [&](int k) {
            if (wide[u(k)] < 0) return;
            joins = joins || (one >= 0 && one != wide[u(k)]);
            one = wide[u(k)];
        });
        for (const int k : strip) neck[u(k)] = joins;
    }
    return neck;
}

// The rim along a cliff's edge mixes rock and grass, and its tiles fall on
// either side of the line: a strip of ground one cell deep against rock is
// the cliff's own, but where the map ends beside it, for there it may go on. A scrap
// of rock in the middle of blocked ground is a stone painted on it.
void PlanDecoder::settle_rock() {
    const std::vector<Cell> was = cells_;
    const auto shown = [&](int x, int y) { return inside(x, y) && (was[u(id(x, y))] != Cell::Blank || in_.air[u(id(x, y))] != 0); };
    // Whether all of four cells are ground, as far as any map shows them.
    const auto block = [&](int x, int y) {
        int cells = 0;
        for (const auto& [dx, dy] : {std::pair{0, 0}, {1, 0}, {0, 1}, {1, 1}}) {
            if (!shown(x + dx, y + dy)) continue;
            if (was[u(id(x + dx, y + dy))] != Cell::Ground) return false;
            ++cells;
        }
        return cells >= 2;
    };
    std::vector<std::uint8_t> deep(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        const int x = i % w_, y = i / w_;
        deep[u(i)] = was[u(i)] == Cell::Ground && (block(x - 1, y - 1) || block(x, y - 1) || block(x - 1, y) || block(x, y));
    }
    const std::vector<std::uint8_t> neck = find_necks(deep);
    for (int i = 0; i < n_; ++i) {
        if (was[u(i)] != Cell::Ground || deep[u(i)] != 0 || neck[u(i)] != 0) continue;
        around(i, [&](int k) {
            if (was[u(k)] == Cell::Rock) cells_[u(i)] = Cell::Rock;
        });
    }
    // The last cell of such a strip in a corner has only the others beside it.
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground) continue;
        bool strip = false, beside_ground = false;
        around(i, [&](int k) {
            strip = strip || (rock(k) && was[u(k)] == Cell::Ground);
            beside_ground = beside_ground || cell(k) == Cell::Ground || cell(k) == Cell::Object;  // a wood stands on it
        });
        if (strip && !beside_ground) cells_[u(i)] = Cell::Rock;
    }
    keep_ledges(was);
    // An object with nothing but rock round it stands on that: a pine on a
    // ledge of the cliff.
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Object || seen[u(i)]) continue;
        bool on_rock = false, on_ground = false;
        const std::vector<int> object = flood(i, &seen, [&](int k) { return cell(k) == Cell::Object; }, [&](int k) {
            on_rock = on_rock || rock(k);
            on_ground = on_ground || is_surface(cell(k));
        });
        if (!on_rock || on_ground || std::any_of(object.begin(), object.end(), [&](int k) { return in_.sunk[u(k)] != 0; })) continue;
        for (const int k : object) cells_[u(k)] = Cell::Rock;
    }
    std::fill(seen.begin(), seen.end(), std::uint8_t{0});
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || seen[u(i)]) continue;
        bool lone = true;
        const std::vector<int> mass = flood(i, &seen, [&](int k) { return rock(k); }, [&](int k) {
            lone = lone && cell(k) == Cell::Ground;
        });
        if (!lone || static_cast<int>(mass.size()) > kStone) continue;
        for (const int k : mass) cells_[u(k)] = Cell::Ground;
    }
}

// Where he wades, the water is part of the pool. A cell or two of it are the
// shore's own, whose edge runs through them.
void PlanDecoder::find_fords() {
    ford_.assign(u(n_), 0);
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto wades = [&](int i) { return open(i) && in_.wet[u(i)] != 0; };
    for (int i = 0; i < n_; ++i) {
        if (!wades(i) || seen[u(i)]) continue;
        const std::vector<int> patch = flood(i, &seen, wades, [](int) {});
        const bool wide = std::any_of(patch.begin(), patch.end(), [&](int k) {
            return k % w_ + 1 < w_ && k + w_ < n_ && wades(k + 1) && wades(k + w_) && wades(k + w_ + 1);
        });
        if (!wide) continue;
        for (const int k : patch) ford_[u(k)] = 1;
    }
}

// Stones that cover the ground, three by three cells of them and more, with their frayed
// edge: cobbles, as round the nest of 8/59. A brink is drawn as a line.
std::vector<std::uint8_t> PlanDecoder::find_cobbles() const {
    constexpr int kFrayed = 3;  // cells
    std::vector<std::uint8_t> found(u(n_), 0);
    const auto stones = [&](int x, int y) {  // what stands on them too
        return inside(x, y) && (cell(id(x, y)) == Cell::Ground || cell(id(x, y)) == Cell::Object) && in_.rim[u(id(x, y))] != 0;
    };
    for (int i = 0; i < n_; ++i) {
        const int x = i % w_, y = i / w_;
        bool all = true;
        for (int d = 0; d < 9 && all; ++d) all = stones(x + d % 3 - 1, y + d / 3 - 1);
        if (!all) continue;
        for (int dy = -kFrayed; dy <= kFrayed; ++dy) {
            for (int dx = -kFrayed; dx <= kFrayed; ++dx) {
                if (stones(x + dx, y + dy)) found[u(id(x + dx, y + dy))] = 1;
            }
        }
    }
    return found;
}

// Rim stones on blocked ground that run on as a line. A lone cell of them is
// a pebble in a dirt patch.
void PlanDecoder::find_rims() {
    constexpr std::size_t kLine = 4;
    rim_.assign(u(n_), 0);
    const std::vector<std::uint8_t> cobbles = find_cobbles();
    const auto stones = [&](int i) { return cell(i) == Cell::Ground && in_.rim[u(i)] != 0 && cobbles[u(i)] == 0; };
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!stones(i) || seen[u(i)]) continue;
        std::vector<int> line{i};
        seen[u(i)] = 1;
        for (std::size_t head = 0; head < line.size(); ++head) {
            const int x = line[head] % w_, y = line[head] / w_;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (!inside(x + dx, y + dy) || !stones(id(x + dx, y + dy)) || seen[u(id(x + dx, y + dy))]) continue;
                    seen[u(id(x + dx, y + dy))] = 1;
                    line.push_back(id(x + dx, y + dy));
                }
            }
        }
        if (line.size() < kLine) continue;
        for (const int k : line) rim_[u(k)] = 1;
    }
    // A cell the line skips: rim on one side of it, rim or rock on the other.
    const std::vector<std::uint8_t> drawn = rim_;
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground || drawn[u(i)]) continue;
        const int x = i % w_, y = i / w_;
        for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{0, 1}, std::pair{1, 1}, std::pair{1, -1}}) {
            if (!inside(x + dx, y + dy) || !inside(x - dx, y - dy)) continue;
            const int a = id(x + dx, y + dy), b = id(x - dx, y - dy);
            const bool line_a = drawn[u(a)] != 0, line_b = drawn[u(b)] != 0;
            if ((line_a && (line_b || rock(b))) || (line_b && rock(a))) rim_[u(i)] = 1;
        }
    }
    close_lines();
    find_cut_tops();
}

// Where a map ends in the middle of an outcrop, the next one begins with plain ground. The
// outcrop's top, from the rock that ends there up to the stones along its back, ends with it.
void PlanDecoder::find_cut_tops() {
    constexpr int kDeep = 8;  // rows
    cut_.assign(u(n_), 0);
    for (int i = 0; i < n_ && !in_.of_map.empty(); ++i) {
        for (const int dx : {-1, 1}) {
            if (!rock(i) || !inside(i % w_ + dx, i / w_) || cell(i + dx) != Cell::Ground || !parts_maps(i, i + dx)) continue;
            int back = i - w_;
            while (back >= 0 && back > i - kDeep * w_ && cell(back) == Cell::Ground && cell(back + dx) == Cell::Ground && !rim_[u(back)]) back -= w_;
            if (back < 0 || !rim_[u(back)]) continue;
            for (int k = back + w_; k < i; k += w_) cut_[u(k)] = 1;
        }
    }
}

// A line of stones that ends a cell short of the rock it runs to goes on to that.
void PlanDecoder::close_lines() {
    const std::vector<std::uint8_t> lines = rim_;
    for (int i = 0; i < n_; ++i) {
        if (!lines[u(i)]) continue;
        const int x = i % w_, y = i / w_;
        int back_x = 0, back_y = 0, beside = 0;
        bool at_rock = false;
        for (int d = 0; d < 9; ++d) {
            const int dx = d % 3 - 1, dy = d / 3 - 1;
            if (d == 4 || !inside(x + dx, y + dy)) continue;
            at_rock = at_rock || rock(id(x + dx, y + dy));
            if (!lines[u(id(x + dx, y + dy))]) continue;
            back_x += dx;
            back_y += dy;
            ++beside;
        }
        const bool ends = beside > 0 && beside <= 2 && std::max(std::abs(back_x), std::abs(back_y)) == beside;
        if (at_rock || !ends) continue;
        int next = -1, least = 9;
        for (int d = 0; d < 25; ++d) {
            const int dx = d % 5 - 2, dy = d / 5 - 2, far = dx * dx + dy * dy;
            if (far >= least || !inside(x + dx, y + dy) || !rock(id(x + dx, y + dy)) || dx * back_x + dy * back_y > 0) continue;
            if (cell(id(x + dx / 2, y + dy / 2)) != Cell::Ground) continue;
            least = far;
            next = id(x + dx / 2, y + dy / 2);
        }
        if (next >= 0) rim_[u(next)] = 1;
    }
}

// Whether the same floor lies north and south of a cell.
bool PlanDecoder::splits_floor(int i) const {
    return i >= w_ && i + w_ < n_ && is_bank(i - w_) && is_bank(i + w_) && surface_[u(i - w_)] == surface_[u(i + w_)];
}

// Paving he may not enter goes on from that he walks on: the strip a rail or a parapet
// stands on, along the edge of a road.
void PlanDecoder::pave() {
    constexpr int kStrip = 2, kLong = 6;  // cells across, and along
    const auto paving = [&](int i) { return in_.paved[u(i)] != 0 && !rim_[u(i)]; };
    beside_road_.assign(u(n_), -1);
    for (const auto& [dx, dy] : {std::pair{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
        // The cells of a strip that lies beside his floor on this side of it, a row at a time.
        const auto width = [&](int x, int y) {
            if (!inside(x, y) || !open(id(x, y)) || !paving(id(x, y))) return 0;
            int cells = 0;
            while (cells <= kStrip && inside(x + (cells + 1) * dx, y + (cells + 1) * dy)) {
                const int k = id(x + (cells + 1) * dx, y + (cells + 1) * dy);
                if ((cell(k) != Cell::Ground && in_.model[u(k)] == 0) || !paving(k)) break;
                ++cells;
            }
            return cells;
        };
        const int lines = dx != 0 ? w_ : h_, along = dx != 0 ? h_ : w_;
        for (int line = 0; line < lines; ++line) {
            const auto at = [&](int k) { return dx != 0 ? width(line, k) : width(k, line); };
            for (int from = 0; from < along; ++from) {
                int to = from, narrow = 0;
                for (; to < along && at(to) > 0; ++to) narrow += at(to) <= kStrip;
                const int rows = to - from;
                for (int k = from; rows >= kLong && narrow * 5 >= rows * 4 && k < to; ++k) {
                    const int start = dx != 0 ? id(line, k) : id(k, line);
                    for (int n = std::min(at(k), kStrip); n > 0; --n) {
                        const int beside = start + n * (dy * w_ + dx);
                        if (cell(beside) == Cell::Ground) {
                            surface_[u(beside)] = surface_[u(start)];
                            verge_.emplace_back(beside, start);
                        } else {
                            beside_road_[u(beside)] = start;
                        }
                    }
                }
                from = to;
            }
        }
    }
}

// Blocked ground goes on level from his floor where the picture draws no edge between the
// two: no stones, no top over him. Moss over the brink of a cliff, a verge, the ground under
// trees he cannot reach. Not that at the foot of his floor's own cliff, or a beach below it.
void PlanDecoder::join_verges() {
    constexpr int kFew = 3;  // cells of its border
    struct Border {
        int free = 0, drawn = 0;
        int down = 0;  // columns of rock from the floor to it
    };
    std::map<std::pair<int, int>, Border> borders;  // blocked surface, floor
    for (int i = 0; i < n_; ++i) {
        if (!is_bank(i)) continue;
        const bool edge = behind(i) || in_.rim[u(i)] != 0;
        around(i, [&](int k) {
            if (cell(k) != Cell::Ground || surface_[u(k)] < 0) return;
            Border& b = borders[{surface_[u(k)], surface_[u(i)]}];
            ++(edge || in_.rim[u(k)] != 0 ? b.drawn : b.free);
        });
        int foot = i + w_;
        while (foot < n_ && rock(foot)) foot += w_;
        if (foot >= n_ || foot < i + (kMinFaceRows + 1) * w_ || cell(foot) != Cell::Ground || surface_[u(foot)] < 0) continue;
        ++borders[{surface_[u(foot)], surface_[u(i)]}].down;
    }
    std::vector<int> shore(u(surfaces_), 0);  // cells of water beside it, no edge between
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground || surface_[u(i)] < 0 || in_.rim[u(i)] != 0) continue;
        around(i, [&](int k) { shore[u(surface_[u(i)])] += surface_kind(k) == Cell::Water; });
    }
    std::vector<int> into(u(surfaces_), -1), best(u(surfaces_), 0), drawn(u(surfaces_), 0);
    for (const auto& [pair, b] : borders) {
        drawn[u(pair.first)] += b.drawn;
        if (b.free < kFew || b.free <= best[u(pair.first)]) continue;
        if (b.down > 0 && std::max(b.down, shore[u(pair.first)]) >= b.free) continue;
        best[u(pair.first)] = b.free;
        into[u(pair.first)] = pair.second;
    }
    for (int& s : surface_) {
        if (s >= 0 && into[u(s)] >= 0 && best[u(s)] > 2 * drawn[u(s)]) s = into[u(s)];
    }
}

void PlanDecoder::label_surfaces() {
    surface_.assign(u(n_), -1);
    std::vector<std::uint8_t> seen = rim_;
    for (int i = 0; i < n_; ++i) {
        if (!is_surface(cell(i)) || seen[u(i)]) continue;
        const bool water = surface_kind(i) == Cell::Water;  // a pool narrows to a corner between two banks
        const auto same = [&](int j, int from) {
            if (surface_kind(j) != surface_kind(i) || rim_[u(j)]) return false;
            if ((cut_[u(j)] | cut_[u(from)]) != 0 && parts_maps(j, from)) return false;
            return water || j / w_ == from / w_ || j % w_ == from % w_ || (ledge_[u(j)] | ledge_[u(from)]) != 0;
        };
        for (const int k : flood(i, &seen, same, [](int) {}, true)) surface_[u(k)] = surfaces_;
        ++surfaces_;
    }
    pave();
    // A rim is the edge of the higher ground: the ground south of it (the
    // art shows the back edges), else beside it.
    std::vector<int> rims;
    for (int i = n_ - 1; i >= 0; --i) {
        if (rim_[u(i)]) rims.push_back(i);
    }
    const auto grow = [&] {
        for (bool grew = true; grew;) {
            grew = false;
            for (const int i : rims) {
                if (surface_[u(i)] >= 0) continue;
                const int x = i % w_, y = i / w_;
                for (const auto& [dx, dy] : {std::pair{0, 1}, std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, -1}}) {
                    if (!inside(x + dx, y + dy) || cell(id(x + dx, y + dy)) != Cell::Ground) continue;
                    surface_[u(i)] = surface_[u(id(x + dx, y + dy))];
                    if (surface_[u(i)] >= 0) break;
                }
                grew = grew || surface_[u(i)] >= 0;
            }
        }
    };
    grow();
    // A line of stones that runs across one floor is a kerb on it. Any other
    // is the edge of the floor south of it, no blocked ground lying between.
    kerb_.assign(u(n_), 0);
    std::vector<std::uint8_t> lined(u(n_), 0);
    for (const int i : rims) {
        if (surface_[u(i)] >= 0 || lined[u(i)]) continue;
        const std::vector<int> line = flood(i, &lined, [&](int k) { return rim_[u(k)] != 0 && surface_[u(k)] < 0; }, [](int) {}, true);
        if (std::none_of(line.begin(), line.end(), [&](int k) { return splits_floor(k); })) continue;
        for (const int k : line) {
            kerb_[u(k)] = 1;
            surface_[u(k)] = surfaces_;
        }
        ++surfaces_;
    }
    for (const int i : rims) {
        if (surface_[u(i)] < 0 && i + w_ < n_ && is_bank(i + w_)) surface_[u(i)] = surface_[u(i + w_)];
    }
    // Beside trees it is that of the ground on its other side.
    for (const int i : rims) {
        if (surface_[u(i)] >= 0 || i % w_ == 0 || i % w_ + 1 == w_) continue;
        for (const int side : {-1, 1}) {
            if (wood(i - side) && surface_[u(i + side)] >= 0 && surface_kind(i + side) != Cell::Water) surface_[u(i)] = surface_[u(i + side)];
        }
    }
    grow();
    std::fill(lined.begin(), lined.end(), std::uint8_t{0});
    for (const int i : rims) {
        if (surface_[u(i)] >= 0) continue;
        for (const int k : flood(i, &lined, [&](int j) { return rim_[u(j)] != 0 && surface_[u(j)] < 0; }, [](int) {}, true)) surface_[u(k)] = surfaces_;
        ++surfaces_;
    }
    join_verges();
    // A model faces the viewer and stands on the ground before it. Any other object
    // stands on the nearest round it, rather than in water as near, and on that of its own
    // map: only woods go on from one to the next. Trees not on a plateau whose edge stones
    // they only touch: those are drawn before what stands behind it.
    stands_on_.assign(u(n_), -1);
    std::vector<int> queue;
    for (const bool water : {false, true}) {
        for (int i = 0; i < n_; ++i) {
            if (surface_[u(i)] < 0 || (surface_kind(i) == Cell::Water) != water) continue;
            stands_on_[u(i)] = i;
            queue.push_back(i);
        }
    }
    for (int i = 0; i < n_; ++i) {
        if (beside_road_[u(i)] < 0) continue;
        stands_on_[u(i)] = beside_road_[u(i)];
        queue.push_back(i);
    }
    const auto seat_models_from_south = [&] {
        for (int i = n_ - w_ - 1; i >= 0; --i) {
            if (stands_on_[u(i)] >= 0) continue;
            const int before = stands_on_[u(i + w_)];
            if (cell(i) != Cell::Object || in_.model[u(i)] == 0 || before < 0 || parts_maps(i, i + w_) || surface_kind(before) == Cell::Water || rim_[u(before)]) continue;
            if (before != i + w_ && in_.model[u(i + w_)] == 0 && !wood(i + w_)) continue;
            stands_on_[u(i)] = before;
            queue.push_back(i);
        }
    };
    seat_models_from_south();
    // Resolve woods first so a model whose foot stands behind a tree still
    // takes the ground before its foot rather than a plateau touching its top.
    const std::vector<int> grounds = queue;
    for (const bool only_wood : {true, false}) {
        for (const bool brinks : {false, true}) {  // or another map, if there is nothing else
            for (std::size_t head = 0; head < queue.size(); ++head) {
                const int from = stands_on_[u(queue[head])];
                around(queue[head], [&](int k) {
                    if (cell(k) != Cell::Object || stands_on_[u(k)] >= 0) return;
                    if (only_wood && !wood(k)) return;
                    if (!brinks && (wood(k) ? rim_[u(from)] != 0 : parts_maps(from, k))) return;
                    stands_on_[u(k)] = from;
                    queue.push_back(k);
                });
            }
            queue = grounds;
        }
        if (only_wood) {
            seat_models_from_south();
            queue = grounds;
            for (int i = 0; i < n_; ++i) {
                if (stands_on_[u(i)] >= 0 && surface_[u(i)] < 0 && beside_road_[u(i)] < 0) queue.push_back(i);
            }
        }
    }
}

End PlanDecoder::end_at(int x, int y) const {
    if (!inside(x, y)) return End::None;
    const int i = id(x, y);
    if (open(i)) return End::Floor;
    return stands_on_[u(i)] >= 0 ? End::Land : End::None;
}

void PlanDecoder::find_runs() {
    airy_ = find_airy_rock();
    run_of_.assign(u(n_), -1);
    for (int x = 0; x < w_; ++x) {
        for (int y = 0; y < h_; ++y) {
            if (!rock(id(x, y))) continue;
            Run r;
            r.x = x;
            r.top = y;
            while (y + 1 < h_ && rock(id(x, y + 1))) ++y;
            r.bottom = y;
            r.above = end_at(x, r.top - 1);
            if (r.above == End::Floor && behind(id(x, r.top - 1))) r.above = End::Behind;
            r.below = end_at(x, r.bottom + 1);
            r.round = comes_round(r);
            for (int row = r.top; row <= r.bottom; ++row) run_of_[u(id(x, row))] = static_cast<int>(runs_.size());
            if (r.below == End::Floor && !is_foot(r)) r.below = End::Rim;
            if (r.below == End::Land && is_behind_plateau(r)) r.below = End::Rim;
            if (r.below == End::Land && is_before_trees(r)) r.below = End::Wood;
            runs_.push_back(r);
        }
    }
    find_straight_faces();
    end_beside_feet();
    end_falls_behind();
}

// A stone at the foot of a cliff is no brink before it: a column or two that seem to end
// behind one are its foot where that beside them ends on the same floor. Not beside open air.
void PlanDecoder::end_beside_feet() {
    constexpr int kFew = 2, kRows = 2;  // columns; between two feet
    const auto stray = [&](const Run& r) { return r.below == End::Rim && r.bottom + 1 < h_ && open(id(r.x, r.bottom + 1)) && airy_[u(id(r.x, r.bottom))] == 0; };
    const auto next = [&](const Run& r, int dx) {
        for (int y = r.bottom; y >= r.top && inside(r.x + dx, y); --y) {
            const int run = run_of_[u(id(r.x + dx, y))];
            if (run >= 0) return std::abs(runs_[u(run)].bottom - r.bottom) <= kRows ? run : -1;
        }
        return -1;
    };
    std::vector<std::uint8_t> seen(runs_.size(), 0);
    for (std::size_t first = 0; first < runs_.size(); ++first) {
        if (seen[first] || !stray(runs_[first])) continue;
        std::vector<std::size_t> columns{first};
        seen[first] = 1;
        int foot = -1;
        for (std::size_t head = 0; head < columns.size(); ++head) {
            for (const int dx : {-1, 1}) {
                const int k = next(runs_[columns[head]], dx);
                if (k < 0) continue;
                if (runs_[u(k)].below == End::Floor) foot = surface_[u(id(runs_[u(k)].x, runs_[u(k)].bottom + 1))];
                if (seen[u(k)] || !stray(runs_[u(k)])) continue;
                seen[u(k)] = 1;
                columns.push_back(u(k));
            }
        }
        if (foot < 0 || columns.size() > kFew) continue;
        for (const std::size_t k : columns) {
            if (surface_[u(id(runs_[k].x, runs_[k].bottom + 1))] == foot) runs_[k].below = End::Floor;
        }
    }
}

// No water lands on dry ground he walks on. A fall whose foot is most of all such ground
// comes down behind the path, though it may cover the first of that; one that goes on past
// the path falls before it.
void PlanDecoder::end_falls_behind() {
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto falls = [&](int k) { return rock(k) && in_.fall[u(k)] != 0; };
    for (int i = 0; i < n_; ++i) {
        if (!falls(i) || seen[u(i)]) continue;
        std::vector<std::size_t> feet;
        int dry = 0;
        for (const int k : flood(i, &seen, falls, [](int) {})) {
            const auto run = u(run_of_[u(k)]);
            if (k / w_ != runs_[run].bottom || runs_[run].below != End::Floor) continue;
            int foot = k + w_;
            while (foot < n_ && open(foot) && in_.fall[u(foot)] != 0) foot += w_;
            dry += foot < n_ && open(foot) && in_.wet[u(foot)] == 0;
            feet.push_back(run);
        }
        if (2 * dry <= static_cast<int>(feet.size())) continue;
        for (const std::size_t run : feet) runs_[run].below = End::Rim;
    }
}

void PlanDecoder::find_straight_faces() {
    constexpr int kWide = 6;  // columns
    const auto next_to = [&](const Run& r) {
        const int k = r.x + 1 < w_ ? run_of_[u(id(r.x + 1, r.top))] : -1;
        const bool on = k >= 0 && std::abs(runs_[u(k)].top - r.top) <= 1 && std::abs(runs_[u(k)].bottom - r.bottom) <= 1 &&
                        runs_[u(k)].above == r.above && runs_[u(k)].below == r.below;
        return on ? k : -1;
    };
    std::vector<std::uint8_t> seen(runs_.size(), 0);
    for (std::size_t first = 0; first < runs_.size(); ++first) {
        if (seen[first] || runs_[first].above != End::Floor || runs_[first].below != End::Floor) continue;
        std::vector<int> face;
        for (int k = static_cast<int>(first); k >= 0 && !seen[u(k)]; k = next_to(runs_[u(k)])) {
            seen[u(k)] = 1;
            face.push_back(k);
        }
        for (const int k : face) runs_[u(k)].straight = static_cast<int>(face.size()) >= kWide;
    }
}

// Whether the open ground under a rock column is the foot of its cliff, or
// the back rim of a nearer ledge that hides the foot (a bay in a plateau's
// edge). Such a rim is lined with stones, and no blast flies over it; up a
// foot one does, but for walls the map closes to them altogether. Beside open
// air there is no foot: that is the edge of the nearer ground.
bool PlanDecoder::is_foot(const Run& r) const {
    const int bottom = id(r.x, r.bottom);
    if (r.rows() < 2 || (in_.rim[u(bottom)] == 0 && in_.rim[u(bottom + w_)] == 0)) return true;
    return tells_blast(bottom) ? blast(bottom) : !r.round && airy_[u(bottom)] == 0;
}

// Stones line a brink, not the foot of a cliff: those under a column of rock are the back
// edge of a nearer plateau, which hides its foot. A line that only comes up to it from
// below is the side of one, and hides nothing.
bool PlanDecoder::is_behind_plateau(const Run& r) const {
    const int edge = id(r.x, r.bottom + 1);
    if (r.rows() < kMinFaceRows || !rim_[u(edge)] || r.bottom + 3 >= h_) return false;
    const bool goes_across = r.x > 0 && r.x + 1 < w_ && rim_[u(edge - 1)] && rim_[u(edge + 1)];
    if (!goes_across && (in_.rim[u(edge)] == 0 || (rim_[u(edge + w_)] && rim_[u(edge + 2 * w_)]))) return false;
    const auto goes_on = [&](int i) { return cell(i) == Cell::Ground && surface_[u(i)] == surface_[u(edge)]; };
    return goes_on(edge) && goes_on(edge + w_) && goes_on(edge + 2 * w_);
}

// No picture shows the ground under trees. Where the nearest is that at the top of the
// cliff they are painted over, or of one further up behind a ledge, they do not stand on
// that, but at its foot.
bool PlanDecoder::is_before_trees(const Run& r) const {
    const int foot = id(r.x, r.bottom + 1);
    if (r.rows() < kMinFaceRows || r.above == End::None || !wood(foot)) return false;
    const auto ground = [&](int y) { return stands_on_[u(id(r.x, y))] >= 0 ? surface_[u(stands_on_[u(id(r.x, y))])] : -1; };
    const int under = surface_[u(stands_on_[u(foot)])];
    for (int y = r.top - 1; y >= 0;) {
        const int above = ground(y);
        if (above == under) return true;
        while (y >= 0 && above >= 0 && ground(y) == above) --y;
        int rows = 0;
        while (y >= 0 && rock(id(r.x, y))) --y, ++rows;
        if (rows < kMinFaceRows) return false;
    }
    return false;
}

bool PlanDecoder::comes_round(const Run& r) const {
    if (r.above == End::None || r.below == End::None || r.rows() < 2) return false;
    const int from = stands_on_[u(id(r.x, r.top - 1))], to = stands_on_[u(id(r.x, r.bottom + 1))];
    if (surface_[u(from)] != surface_[u(to)]) return false;
    const int far = 2 * r.rows() + 2;
    int ramp = 0;
    return surface_steps(from, to, far, &ramp) <= far && !comes_down(r, ramp);
}

// Whether the ground at a cell is a path between rocks.
bool PlanDecoder::is_narrow(int i) const {
    constexpr float kPath = 2.5f;  // cells from its middle to its side
    bool wide = width_[u(i)] > kPath;
    around(i, [&](int k) { wide = wide || (surface_[u(k)] == surface_[u(i)] && width_[u(k)] > kPath); });
    return !wide;
}

// Steps between two cells of one surface, or limit + 1; and how many of those narrow.
int PlanDecoder::surface_steps(int from, int to, int limit, int* narrow) const {
    if (steps_.size() != u(n_)) steps_.assign(u(n_), -1);
    std::vector<int> queue{from}, before{-1};
    steps_[u(from)] = 0;
    int found = limit + 1;
    for (std::size_t head = 0; head < queue.size() && found > limit; ++head) {
        const int i = queue[head], d = steps_[u(i)];
        if (i == to) {
            found = d;
            *narrow = 0;
            for (int at = static_cast<int>(head); at >= 0; at = before[u(at)]) *narrow += is_narrow(queue[u(at)]);
        }
        if (d >= limit) continue;
        around(i, [&](int k) {
            if (surface_[u(k)] != surface_[u(from)] || steps_[u(k)] >= 0) return;
            steps_[u(k)] = d + 1;
            queue.push_back(k);
            before.push_back(static_cast<int>(head));
        });
    }
    for (const int i : queue) steps_[u(i)] = -1;
    return found;
}

void PlanDecoder::find_decks() {
    if (in_.below.empty()) return;
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto on_deck = [&](int i) { return in_.below[u(i)].deck != PlanMap::Deck::None; };
    for (int i = 0; i < n_; ++i) {
        if (!on_deck(i) || seen[u(i)]) continue;
        Deck& deck = decks_.emplace_back();
        deck.cells = flood(i, &seen, on_deck, [](int) {});
        for (const int c : deck.cells) {
            if (in_.below[u(c)].deck != PlanMap::Deck::Walked) continue;
            around(c, [&](int k) {
                if (open(k)) deck.banks.push_back(k);
            });
        }
    }
}

void PlanDecoder::link_surfaces() {
    // Both ends of a bridge are as high as its deck, whatever else they join,
    // and that as high above the water as its front is tall.
    for (const Deck& d : decks_) {
        for (std::size_t k = 1; k < d.banks.size(); ++k) links_.push_back({d.banks[0], d.banks[k], 0.0f, 40.0f});
        const auto water = std::find_if(d.cells.begin(), d.cells.end(), [&](int c) { return cell(c) == Cell::Water; });
        if (d.banks.empty() || water == d.cells.end() || in_.below[u(*water)].rise == 0) continue;
        links_.push_back({d.banks[0], *water, static_cast<float>(in_.below[u(*water)].rise), 40.0f});
    }
    for (const Run& r : runs_) {
        const bool top = r.above == End::Floor || r.above == End::Land;
        const bool foot = r.below == End::Floor || r.below == End::Land;
        if (!top || !foot || r.round || r.rows() < 2 || r.rows() > (r.straight ? kMaxStraightRows : kMaxFaceRows)) continue;
        links_.push_back({stands_on_[u(id(r.x, r.top - 1))], stands_on_[u(id(r.x, r.bottom + 1))],
                          static_cast<float>(r.rows()), r.rows() >= kMinFaceRows ? 8.0f : 1.0f,
                          Link::Bound::AtMost, false, static_cast<float>(covered_rows(r))});
    }
    for (int i = 0; i < n_; ++i) {
        if (!behind(i)) continue;
        around(i, [&](int k) {
            // North of him it would hide nothing.
            if (k == i - w_ || cell(k) != Cell::Ground) return;
            links_.push_back({k, i, kBehindRise, 2.0f, Link::Bound::About, true});
        });
    }
    for (int i = 0; i < n_; ++i) {
        if (!ford_[u(i)]) continue;
        around(i, [&](int k) {
            if (is_bank(k)) links_.push_back({k, i, 0.0f, 8.0f});
        });
    }
    link_basins();
    // A rail may part the strip past it from the road.
    for (const auto& [strip, road] : verge_) links_.push_back({strip, road, 0.0f, 8.0f});
    // Ground he may not enter lies level with that he walks on where the picture draws no
    // edge between them: no stones, and no top over him.
    for (int i = 0; i < n_; ++i) {
        if (!is_bank(i) || behind(i) || in_.rim[u(i)] != 0) continue;
        around(i, [&](int k) {
            if (cell(k) == Cell::Ground && !rim_[u(k)] && in_.rim[u(k)] == 0 && surface_[u(k)] >= 0 && surface_[u(k)] != surface_[u(i)]) links_.push_back({k, i, 0.0f, kNoEdge});
        });
    }
    // So are two floors he walks on where only a few cells of such ground part them: his way
    // is barred there for now. Bright pixels draw no edge on earth as bright.
    for (int i = 0; i < n_; ++i) {
        constexpr int kThin = 3, kBright = 16, kRock = 8;  // cells; pixels
        const auto floor = [&](int k) { return is_bank(k) && !behind(k) && in_.rim[u(k)] == 0; };
        const auto bar = [&](int k) {
            const bool bright = in_.lit[u(i)] >= kBright && in_.specks[u(k)] - in_.lit[u(k)] < kRock;
            return cell(k) == Cell::Ground && !rim_[u(k)] && in_.rim[u(k)] == 0 && (in_.specks[u(k)] < 2 || bright);
        };
        for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{0, 1}}) {
            int x = i % w_ + dx, y = i / w_ + dy, thick = 0;
            while (floor(i) && thick <= kThin && inside(x, y) && bar(id(x, y))) {
                ++thick;
                x += dx;
                y += dy;
            }
            if (thick == 0 || thick > kThin || !inside(x, y) || !floor(id(x, y)) || surface_[u(id(x, y))] == surface_[u(i)]) continue;
            links_.push_back({id(x, y), i, 0.0f, kOneFloor});
        }
    }
    // What lies over an arch leaves him room on his way up to the ground behind it.
    for (int i = w_; i < n_; ++i) {
        constexpr float kRoom = 5.5f, kMust = 2000.0f;  // tiles: his four, and some rock
        if (in_.mouth[u(i)] == PlanMap::kArch && cell(i) == Cell::Ground && open(i - w_)) links_.push_back({i, i - w_, kRoom, kMust, Link::Bound::AtLeast});
    }
    // The ground before the mouth of a cave is that he comes from, though a gate bars it.
    for (int i = 0; i + w_ < n_; ++i) {
        if (in_.mouth[u(i)] == 0 || in_.mouth[u(i)] == PlanMap::kArch || in_.mouth[u(i + w_)] != 0) continue;
        int k = i + w_;
        while (k < n_ && cell(k) == Cell::Ground && !rim_[u(k)]) k += w_;
        if (k > i + w_ && k < n_ && open(k)) links_.push_back({i + w_, k, 0.0f, 8.0f});
    }
    // A gate he cannot pass, or a stone, stands on the path that goes on behind it: no
    // rock lies before it, and no edge stones behind.
    const std::vector<std::uint8_t> gate = find_gates();
    for (int i = w_; i < n_; ++i) {
        constexpr int kDeep = 4;  // rows of it
        if (!is_bank(i)) continue;
        const auto bars = [&](int k) { return k >= 0 && gate[u(k)] != 0; };
        int rows = 0;
        while (rows <= kDeep && bars(i - (rows + 1) * w_)) ++rows;
        const int back = i - (rows + 1) * w_;
        if (rows == 0 || rows > kDeep || back < 0 || !is_bank(back) || behind(back) || in_.rim[u(back)] != 0) continue;
        for (int k = back; k < i; k += w_) {
            if (surface_[u(k)] >= 0 && surface_[u(k)] != surface_[u(i)]) links_.push_back({k, i, 0.0f, 2.0f});
        }
    }
    // The ground behind a rim lies lower than the edge it draws, trees on it or
    // none. Water by more where a terrace further down has its edge on it too. A few cells
    // that stones cut off draw no plateau's.
    const std::vector<std::uint8_t> patch = find_patches();
    const Edgings edging = find_edgings();
    for (int i = w_; i < n_; ++i) {
        if (!rim_[u(i)] || kerb_[u(i)] || !(is_surface(cell(i - w_)) || wood(i - w_))) continue;
        if (patch[u(surface_[u(i)])] || edging.scrap[u(surface_[u(i)])]) continue;
        const int back = stands_on_[u(i - w_)];
        if (back < 0 || surface_[u(back)] == surface_[u(i)]) continue;
        const bool water = surface_kind(back) == Cell::Water;
        links_.push_back({i, back, kBehindRise, 1.0f, water ? Link::Bound::AtLeast : Link::Bound::About, !water});
    }
    // No water stands above its shore.
    for (int i = 0; i < n_; ++i) {
        if (surface_kind(i) != Cell::Water) continue;
        around(i, [&](int k) {
            if (surface_[u(k)] >= 0 && surface_kind(k) != Cell::Water) links_.push_back({k, i, 0.0f, 4.0f, Link::Bound::NotBelow});
        });
    }
    level_shores();
    level_seas();
    lower_ground_behind_stones();
    // A cliff that goes on past the map stands in the water beside it there.
    for (const Run& r : runs_) {
        const int pool = pool_at_foot(r);
        if (pool < 0 || r.rows() < kMinFaceRows || (r.above != End::Floor && r.above != End::Land)) continue;
        links_.push_back({stands_on_[u(id(r.x, r.top - 1))], pool, unseen_height(r), 1.0f, Link::Bound::AtLeast});
    }
    find_strips();
    for (const Strip& s : strips_) {
        if (s.higher == 0) continue;
        links_.push_back({s.higher > 0 ? s.east : s.west, s.higher > 0 ? s.west : s.east,
                          static_cast<float>(s.least), 1.0f, Link::Bound::AtLeast});
    }
    level_patches(patch);
}

// A basin lies as far below the floor beyond its rail as its wall is tall, and the rail stands on
// the upper one. Where nothing parts the two there is the stair.
void PlanDecoder::link_basins() {
    constexpr int kRail = 4;          // cells
    constexpr float kSure = 40.0f;
    for (int i = 0; i < n_; ++i) {
        if (in_.basin[u(i)] == 0 || surface_[u(i)] < 0) continue;
        // Over its wall, and as far as a stair opens beside that: the whole way down lies on the stair.
        if (const int top = i - (in_.basin[u(i)] + 1) * w_; top >= 0 && rock(i - w_) && open(top)) {
            constexpr int kStair = 6;        // cells
            constexpr float kFirm = 600.0f;  // than the widest floor is stiff
            links_.push_back({top, i, static_cast<float>(in_.basin[u(i)]), kFirm});
            for (const int step : {-1, 1}) {
                for (int k = 1; k <= kStair && inside(i % w_ + k * step, 0) && open(top + k * step) && open(top + k * step + w_); ++k) {
                    links_.push_back({top + k * step, i, static_cast<float>(in_.basin[u(i)]), kFirm});
                }
            }
        }
        for (const auto& [dx, dy] : {std::pair{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
            int bars = 0, x = i % w_ + dx, y = i / w_ + dy;
            const auto bar = [&] { return inside(x, y) && in_.basin[u(id(x, y))] == 0 && !open(id(x, y)) && !rock(id(x, y)) && surface_kind(id(x, y)) != Cell::Water; };
            for (; bars <= kRail && bar(); x += dx, y += dy) ++bars;
            if (bars == 0 || bars > kRail || !inside(x, y) || !open(id(x, y)) || in_.basin[u(id(x, y))] != 0) continue;
            const int floor = id(x, y);
            links_.push_back({floor, i, static_cast<float>(in_.basin[u(i)]), kSure});
            for (int k = 1; k <= bars; ++k) {
                const int rail = stands_on_[u(id(x - k * dx, y - k * dy))];
                if (rail >= 0 && surface_[u(rail)] != surface_[u(floor)] && in_.basin[u(rail)] == 0) links_.push_back({rail, floor, 0.0f, kSure});
            }
        }
    }
}

// Ground with no edge drawn along most of the shore it shares with a pool is a beach, level
// with that; with stones along most of it a bank over the water. A few of any bank's stones
// go unseen, and what a bridge hides of a shore says nothing.
void PlanDecoder::level_shores() {
    constexpr std::size_t kFew = 2;
    constexpr float kBank = 2.0f;  // tiles, at the least
    struct Shore {
        std::vector<std::pair<int, int>> edged, bare;  // ground, water
    };
    std::map<std::pair<int, int>, Shore> shores;  // by the surfaces of the two
    for (int i = 0; i < n_; ++i) {
        if (surface_kind(i) != Cell::Water || under_bridge(i)) continue;
        around(i, [&](int k) {
            if (surface_[u(k)] < 0 || surface_kind(k) == Cell::Water) return;
            Shore& s = shores[{surface_[u(k)], surface_[u(i)]}];
            const bool edge = in_.rim[u(k)] != 0 || in_.rim[u(i)] != 0 || behind(k);
            (edge ? s.edged : s.bare).emplace_back(k, i);
        });
    }
    for (const auto& [_, s] : shores) {
        if (std::max(s.bare.size(), s.edged.size()) <= kFew) continue;
        if (s.bare.size() > s.edged.size()) {
            for (const auto& [ground, water] : s.bare) links_.push_back({ground, water, 0.0f, kNoEdge});
        } else {
            for (const auto& [ground, water] : s.edged) links_.push_back({ground, water, kBank, 1.0f, Link::Bound::AtLeast});
        }
    }
}

// The game paints the face of every step that looks at the viewer. Where a line of stones is
// all it shows between his floor and wide blocked ground behind that, those are the edge of
// the floor and the ground lies lower.
void PlanDecoder::lower_ground_behind_stones() {
    constexpr std::size_t kLong = 6;  // cells of the line
    constexpr int kDeep = 4;          // cells of ground behind it: before a field of corn are fewer
    constexpr float kEdge = 2.0f;     // tiles, at the least
    std::map<std::pair<int, int>, std::vector<int>> lines;  // by the surfaces of floor and ground: cells of the floor
    for (int i = kDeep * w_; i < n_; ++i) {
        const int k = i - w_;
        if (!is_bank(i) || behind(i) || (in_.rim[u(i)] | in_.rim[u(k)]) == 0) continue;
        bool wide = surface_[u(k)] >= 0;
        for (int d = 0; d < kDeep; ++d) wide = wide && cell(k - d * w_) == Cell::Ground && surface_[u(k - d * w_)] == surface_[u(k)];
        if (wide) lines[{surface_[u(i)], surface_[u(k)]}].push_back(i);
    }
    for (const auto& [_, line] : lines) {
        if (line.size() < kLong) continue;
        for (const int i : line) links_.push_back({i, i - w_, kEdge, 4.0f, Link::Bound::NotBelow});
    }
}

// Water that runs off the map along a long stretch of its edge is the sea, and that is
// level wherever it is seen: a river leaves over a few cells.
void PlanDecoder::level_seas() {
    constexpr int kLong = 40;  // cells
    std::vector<int> edge(u(surfaces_), 0), first(u(surfaces_), -1);
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Water || surface_[u(i)] < 0 || !out_of_sight(i)) continue;
        if (edge[u(surface_[u(i)])]++ == 0) first[u(surface_[u(i)])] = i;
    }
    int sea = -1;
    for (std::size_t s = 0; s < edge.size(); ++s) {
        if (edge[s] < kLong) continue;
        if (sea >= 0) links_.push_back({first[s], sea, 0.0f, 40.0f});
        sea = first[s];
    }
}

// Per surface: whether it is only a cell or two of blocked ground.
std::vector<std::uint8_t> PlanDecoder::find_patches() const {
    constexpr int kFewest = 3;
    std::vector<int> bare(u(surfaces_), 0);  // cells nothing stands on
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && cell(i) != Cell::Object) bare[u(surface_[u(i)])] += cell(i) == Cell::Ground ? 1 : kFewest;
    }
    std::vector<std::uint8_t> patch(u(surfaces_), 0);
    for (std::size_t s = 0; s < patch.size(); ++s) patch[s] = bare[s] < kFewest;
    return patch;
}

// Such a patch lies level with his ground beside it, unless a face says otherwise. With
// that at one cell, or it would tie two floors to each other.
void PlanDecoder::level_patches(std::vector<std::uint8_t> patch) {
    constexpr float kKerb = 2.0f;  // tiles
    for (const Link& l : links_) {
        if (l.rise <= kKerb && l.weight < 2.0f) continue;
        patch[u(surface_[u(l.b)])] = 0;
        if (l.bound != Link::Bound::AtMost) patch[u(surface_[u(l.a)])] = 0;  // a face under it says no more than how high it may lie
    }
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground || surface_[u(i)] < 0 || !patch[u(surface_[u(i)])]) continue;
        int beside = -1;
        around(i, [&](int k) {
            if (beside < 0 && open(k)) beside = k;
        });
        if (beside < 0) continue;
        links_.push_back({i, beside, 0.0f, 4.0f});
        level_with_.emplace_back(surface_[u(i)], beside);
        patch[u(surface_[u(i)])] = 0;
    }
}

// Cells of a gate, or of a stone: a few blocked ones that join up, an object of them.
std::vector<std::uint8_t> PlanDecoder::find_gates() const {
    constexpr int kMost = 40;
    std::vector<std::uint8_t> gate(u(n_), 0), seen(u(n_), 0);
    const auto bars = [&](int k) { return !rim_[u(k)] && (cell(k) == Cell::Ground || (cell(k) == Cell::Object && !wood(k))); };
    for (int i = 0; i < n_; ++i) {
        if (!bars(i) || seen[u(i)]) continue;
        const std::vector<int> patch = flood(i, &seen, bars, [](int) {});
        if (static_cast<int>(patch.size()) > kMost || std::none_of(patch.begin(), patch.end(), [&](int k) { return cell(k) == Cell::Object; })) continue;
        for (const int k : patch) gate[u(k)] = 1;
    }
    return gate;
}

// A model before a cliff is drawn over its foot: up to so many rows more of it.
int PlanDecoder::covered_rows(const Run& r) const {
    int rows = 0;
    while (r.bottom + 1 + rows < h_ && in_.model[u(id(r.x, r.bottom + 1 + rows))] != 0) ++rows;
    return std::max(0, rows - 1);
}

// An overlap is as deep whatever the height, so where a plateau shows its face
// elsewhere, that says how tall it is. No more than a wall out of sight, though: it would
// hide that much of the path behind it.
void PlanDecoder::believe_faces() {
    constexpr int kTall = 3, kFew = 6;  // rows; columns
    std::vector<int> faces(u(surfaces_), 0);
    for (const Link& l : links_) faces[u(surface_[u(l.a)])] += !l.overlap && l.bound == Link::Bound::AtMost && l.rise >= static_cast<float>(kTall);
    for (Link& l : links_) {
        if (l.overlap && faces[u(surface_[u(l.a)])] >= kFew) l.bound = Link::Bound::AtLeast;
    }
}

// The top of a plateau is level: of the 156 that show a face and hide ground behind them
// one height fits all but two. Those stand along a path that climbs many tiles, and lean
// with it, or they would hide the lower end of that far down.
bool PlanDecoder::choose_leaning() {
    constexpr int kWide = 90;       // cells
    constexpr float kFalls = 6.0f;  // tiles
    const std::vector<std::vector<float>> behind = levels_behind();
    std::vector<int> size(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && cell(i) == Cell::Ground) ++size[u(surface_[u(i)])];
    }
    bool any = false;
    for (std::size_t s = 0; s < behind.size(); ++s) {
        if (size[s] < kWide || share_of(behind[s], 0.9f) - share_of(behind[s], 0.1f) < kFalls) continue;
        leans_[s] = 1;
        any = true;
    }
    return any;
}

PlanDecoder::Edgings PlanDecoder::find_edgings() const {
    constexpr int kFew = 10;  // cells
    std::vector<int> stones(u(surfaces_), 0), plain(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0) ++(rim_[u(i)] != 0 ? stones : plain)[u(surface_[u(i)])];
    }
    Edgings found{std::vector<std::uint8_t>(u(surfaces_), 0), std::vector<std::uint8_t>(u(surfaces_), 0)};
    for (std::size_t s = 0; s < stones.size(); ++s) {
        found.line[s] = plain[s] * 2 < stones[s];
        found.scrap[s] = plain[s] < kFew && stones[s] > 0;
    }
    return found;
}

// Per plateau he never walks on: how high the ground lies that it hides, cell by cell.
std::vector<std::vector<float>> PlanDecoder::levels_behind() const {
    std::vector<std::uint8_t> walked(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (open(i)) walked[u(surface_[u(i)])] = 1;
    }
    const Edgings edging = find_edgings();
    std::vector<std::vector<float>> levels(u(surfaces_));
    for (const Link& l : links_) {
        const auto above = u(surface_[u(l.a)]), behind = u(surface_[u(l.b)]);
        if (l.overlap && walked[above] == 0 && !edging.line[above] && !edging.line[behind]) levels[above].push_back(height_[u(l.b)]);
    }
    return levels;
}

float PlanDecoder::share_of(std::vector<float> values, float share) {
    if (values.empty()) return 0.0f;
    const auto at = values.begin() + static_cast<std::ptrdiff_t>(share * static_cast<float>(values.size() - 1) + 0.5f);
    std::nth_element(values.begin(), at, values.end());
    return *at;
}

// Whether a blast would reach this rock if it rose from the ground beside it.
// It flies up to three rows up the foot of a wall: only where that ground
// comes round below the rock does the blast map tell a wall from a drop.
bool PlanDecoder::blast_tells(int x, int y) const {
    for (int d = 1; d <= 3 && inside(x, y + d); ++d) {
        if (open(id(x, y + d))) return true;
        if (!rock(id(x, y + d))) return false;
    }
    return false;
}

// A side is judged over its whole length, all rows that part the same two
// surfaces together. Stones line the edge it comes down from. Without any the
// blast map says whether it rises from ground a shot can cross; else the light
// does.
void PlanDecoder::find_strips() {
    constexpr int kColumns = 6, kSpur = 5;
    for (int y = 0; y < h_; ++y) {
        for (int x = 1; x + 1 < w_; ++x) {
            if (!rock(id(x, y)) || rock(id(x - 1, y))) continue;
            Strip s;
            s.y = y;
            s.from = x;
            while (x + 1 < w_ && rock(id(x + 1, y))) ++x;
            s.to = x;
            if (x + 1 >= w_ || s.to - s.from >= kColumns) continue;
            s.west = stands_on_[u(id(s.from - 1, y))];
            s.east = stands_on_[u(id(s.to + 1, y))];
            if (s.west < 0 || s.east < 0 || surface_[u(s.west)] == surface_[u(s.east)]) continue;
            // Seen from the side a cliff is longer down the map than across. A wide one that goes
            // up out of sight is a spur of the mountain there, with a face to either side.
            const Run& r = runs_[u(run_of_[u(id((s.from + s.to) / 2, y))])];
            const int wide = s.to - s.from + 1;
            if (r.rows() > 2 * wide && (r.above != End::None || wide < kSpur)) strips_.push_back(s);
        }
    }
    std::map<std::pair<int, int>, std::vector<std::size_t>> sides;  // surfaces parted -> strips
    for (std::size_t k = 0; k < strips_.size(); ++k) {
        sides[{surface_[u(strips_[k].west)], surface_[u(strips_[k].east)]}].push_back(k);
    }
    for (const auto& [parted, rows] : sides) {
        if (static_cast<int>(rows.size()) < kMinFaceRows) continue;
        int crossed = 0, east_rises = 0, west_rises = 0, dark = 0, lit = 0, west_stones = 0, east_stones = 0;
        for (const std::size_t k : rows) {
            const Strip& s = strips_[k];
            // A boulder may shine as they do, and in rock one cell wide it is on neither side.
            const bool wide = s.from != s.to;
            west_stones += (wide && in_.rim[u(id(s.from, s.y))] != 0) || in_.rim[u(id(s.from - 1, s.y))] != 0;
            east_stones += (wide && in_.rim[u(id(s.to, s.y))] != 0) || in_.rim[u(id(s.to + 1, s.y))] != 0;
            if (tells_blast(id(s.from, s.y)) && open(id(s.from - 1, s.y)) && blast_tells(s.from, s.y)) {
                ++crossed;
                ++(blast(id(s.from, s.y)) ? east_rises : west_rises);
            }
            if (tells_blast(id(s.to, s.y)) && open(id(s.to + 1, s.y)) && blast_tells(s.to, s.y)) {
                ++crossed;
                ++(blast(id(s.to, s.y)) ? west_rises : east_rises);
            }
            for (int x = s.from; x <= s.to; ++x) {
                dark += in_.dark[u(id(x, s.y))];
                lit += in_.lit[u(id(x, s.y))];
            }
        }
        const auto lined = [&](int stones, int others) {
            return 2 * stones >= static_cast<int>(rows.size()) && stones >= 3 * others;
        };
        int higher = 0;
        if (lined(east_stones, west_stones)) {
            higher = 1;
        } else if (lined(west_stones, east_stones)) {
            higher = -1;
        } else if (crossed >= kMinFaceRows) {
            higher = 3 * east_rises >= 2 * crossed ? 1 : 3 * west_rises >= 2 * crossed ? -1 : 0;
        } else if (dark + lit >= kEnoughLight) {
            // Shaded, it faces east: the west side is the higher one.
            higher = facing(dark, lit) > 0 ? -1 : 1;
        }
        // Where it ends its face takes up as many rows as it is tall.
        for (const std::size_t k : rows) {
            strips_[k].higher = higher;
            strips_[k].least = std::min(kMinUnseenRise, static_cast<int>(rows.size()));
        }
    }
}

// Each surface cell's distance to the surface's edge, capped: past it a
// surface counts as wide.
void PlanDecoder::measure_width() {
    constexpr float kWide = 6.0f;
    width_.assign(u(n_), kWide);
    const auto pass = [&](int from, int to, int step, std::array<std::pair<int, int>, 4> back) {
        for (int i = from; i != to; i += step) {
            if (surface_[u(i)] < 0) continue;
            const int x = i % w_, y = i / w_;
            float best = width_[u(i)];
            for (const auto& [dx, dy] : back) {
                const float far = dx != 0 && dy != 0 ? 1.41f : 1.0f;
                const bool same = inside(x + dx, y + dy) && surface_[u(id(x + dx, y + dy))] == surface_[u(i)];
                best = std::min(best, same ? width_[u(id(x + dx, y + dy))] + far : 1.0f);
            }
            width_[u(i)] = best;
        }
    };
    pass(0, n_, 1, {{{-1, 0}, {-1, -1}, {0, -1}, {1, -1}}});
    pass(n_ - 1, -1, -1, {{{1, 0}, {1, 1}, {0, 1}, {-1, 1}}});
}

// A wall whose top no map shows rises as far as the map's fully drawn cliffs.
void PlanDecoder::measure_unseen_rise() {
    std::vector<int> faces;
    for (const Run& r : runs_) {
        const bool top = r.above == End::Floor || r.above == End::Land;
        const bool foot = r.below == End::Floor || r.below == End::Land;
        if (top && foot && !r.round && r.rows() >= kMinFaceRows) faces.push_back(r.rows());
    }
    unseen_rise_ = faces.size() >= 6 ? static_cast<int>(percentile(faces, 0.5f)) : kMinUnseenRise;
    unseen_rise_ = std::clamp(unseen_rise_, kMinUnseenRise, kMaxUnseenRise);
}

}  // namespace log2v::detail
