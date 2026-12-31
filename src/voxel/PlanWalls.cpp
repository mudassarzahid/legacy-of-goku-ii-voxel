#include "voxel/PlanWalls.h"

#include <algorithm>
#include <cstddef>
#include <functional>
#include <utility>

namespace log2v {
namespace {

class Walls {
public:
    Walls(int w, int h, const std::vector<WallCell>& cells) : w_(w), h_(h), cells_(cells), height_(cells.size(), 0) {}

    std::vector<WallPart> find() {
        std::vector<int> wall = fronts();
        join(&wall);
        std::sort(wall.begin(), wall.end(), std::greater<>());
        std::vector<int> foot(cells_.size(), 0);
        std::vector<WallPart> found;
        for (const int i : wall) {
            foot[u(i)] = height_at(i + w_) != 0 ? foot[u(i + w_)] : i / w_;
            if (!in_tower(i, foot[u(i)])) found.push_back({i, height_at(i), foot[u(i)]});
        }
        return found;
    }

private:
    static constexpr int kWide = 4;   // columns of a front side by side
    static constexpr int kTower = 2;  // rows a tower is deep

    static std::size_t u(int i) { return static_cast<std::size_t>(i); }
    int height_at(int i) const { return i >= 0 && i < w_ * h_ ? height_[u(i)] : 0; }

    // How many rows of a front end at a cell, 0 if none do.
    int rows_above(int i) const {
        const auto front = [&](int k) { return k >= 0 && k < w_ * h_ && cells_[u(k)].masonry; };
        if (!front(i) || cells_[u(i)].open || front(i + w_)) return 0;
        int rows = 1;
        while (front(i - rows * w_)) ++rows;
        // What the map's north edge cuts off, the row of its coping with it, stands on the
        // map beside this one.
        const int coping = i - rows * w_;
        return coping >= 0 && cells_[u(coping)].known ? rows : 0;
    }

    std::vector<int> fronts() {
        std::vector<int> wall;
        for (int y = 0; y < h_; ++y) {
            for (int x = 0, end = 0; x < w_; x = std::max(end, x + 1)) {
                const int rows = rows_above(y * w_ + x);
                for (end = x; rows > 0 && end < w_ && rows_above(y * w_ + end) == rows; ++end) {
                }
                if (end - x < kWide) continue;
                for (int i = (y - rows + 1) * w_ + x; i <= y * w_ + x; i += w_) {
                    for (int k = i; k < i + end - x; ++k) {
                        height_[u(k)] = rows;
                        wall.push_back(k);
                    }
                }
            }
        }
        return wall;
    }

    // What is built on to a wall is as high.
    void join(std::vector<int>* wall) {
        for (std::size_t head = 0; head < wall->size(); ++head) {
            const int i = (*wall)[head];
            for (const auto& [dx, dy] : {std::pair{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
                const int x = i % w_ + dx, y = i / w_ + dy, k = y * w_ + x;
                if (x < 0 || y < 0 || x >= w_ || y >= h_ || height_[u(k)] != 0 || !cells_[u(k)].built) continue;
                height_[u(k)] = height_[u(i)];
                wall->push_back(k);
            }
        }
    }

    // A tower stands before the end of a wall, not on it; within one the wall goes on.
    bool in_tower(int i, int foot) const {
        if (!cells_[u(i)].model) return false;
        int north = i;
        while (height_at(north) != 0 && cells_[u(north)].model) north -= w_;
        return height_at(north) == 0 || i / w_ + height_at(i) > foot - kTower;
    }

    const int w_, h_;
    const std::vector<WallCell>& cells_;
    std::vector<int> height_;  // per cell of a wall: how high that is
};

}  // namespace

std::vector<WallPart> find_walls(int w, int h, const std::vector<WallCell>& cells) { return Walls(w, h, cells).find(); }

}  // namespace log2v
