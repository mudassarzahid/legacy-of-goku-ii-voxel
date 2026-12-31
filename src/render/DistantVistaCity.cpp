#include "render/DistantVistaMesh.h"

#include <algorithm>
#include <cmath>

namespace log2v::vista {
namespace {

constexpr Color kWhite = 0xfffaf2, kTile = 0xe9e5db, kStreet = 0x9cc8df;
constexpr Color kGlass = 0x3154cf, kSky = 0x4ca6f5, kTrim = 0x79789a;
constexpr Color kRed = 0xef2739, kViolet = 0xa264ee, kBlue = 0x4141eb;
constexpr float kBlock = 112;

// Trace just the exposed edges of a disc, with a second stair for the
// large silhouettes. Leave out the hidden lids between equal rings.
void drum(const Mesh& m, float x, float y, float z, float r, float h, Color paint, float shade = 1,
          bool lid = true) {
    const bool large = r > 15;
    const float a = r * (large ? 0.34f : 0.55f), b = r * (large ? 0.79f : 1);
    if (lid) m.top(x, y + h, z, a, r, paint, shade);
    for (int s : {-1, 1}) {
        m.side(x + s * r, z, y, y + h, a, s, paint, shade);
        m.side(x, z + s * r, y, y + h, a, 2 * s, paint, shade);
        if (lid) {
            m.top(x + s * (a + b) / 2, y + h, z, (b - a) / 2, large ? b : a, paint, shade);
            if (large) m.top(x + s * (b + r) / 2, y + h, z, (r - b) / 2, a, paint, shade);
        }
        const float edge = large ? b : a;
        for (int t : {-1, 1}) {
            m.side(x + s * a, z + t * (edge + r) / 2, y, y + h, (r - edge) / 2, s, paint, shade * 0.88f);
            m.side(x + t * (edge + r) / 2, z + s * a, y, y + h, (r - edge) / 2, 2 * s, paint, shade * 0.88f);
            if (large) {
                m.side(x + s * b, z + t * (a + b) / 2, y, y + h, (b - a) / 2, s, paint, shade * 0.95f);
                m.side(x + t * (a + b) / 2, z + s * b, y, y + h, (b - a) / 2, 2 * s, paint, shade * 0.95f);
            }
        }
    }
}

void dome(const Mesh& m, float x, float y, float z, float r, Color roof, bool near) {
    drum(m, x, y, z, r, 0.42f * r, kWhite, 0.88f, false);
    drum(m, x, y + 0.42f * r, z, r, 0.29f * r, kSky, -0.94f, false);
    drum(m, x, y + 0.71f * r, z, r, 0.30f * r, kWhite);
    drum(m, x, y + 1.01f * r, z, 0.86f * r, 0.24f * r, kWhite);
    drum(m, x, y + 1.25f * r, z, 0.69f * r, 0.21f * r, roof);
    drum(m, x, y + 1.46f * r, z, 0.44f * r, 0.11f * r, roof, 1.08f);
    if (!near) return;
    m.box(x, y, z + r, 0.27f * r, 0.65f * r, 0.20f * r, kWhite);
    m.box(x, y, z + 1.21f * r, 0.18f * r, 0.52f * r, 0.02f * r, 0x443650);
    m.top(x, y + 0.12f, z + 1.46f * r, 0.18f * r, 0.21f * r, kWhite);
    for (int s : {-1, 1}) {
        m.box(x + s * 0.28f * r, y + 0.36f * r, z + r, 0.046f * r, 0.42f * r, 0.025f * r, kWhite);
        m.box(x + s * r, y + 0.36f * r, z, 0.03f * r, 0.43f * r, 0.06f * r, kWhite);
    }
}

void orb(const Mesh& m, float x, float y, float z, float r, float h) {
    drum(m, x, y, z, r * 0.48f, h, kWhite, 0.9f, false);
    y += h;
    constexpr float radii[] = {0.62f, 0.81f, 0.94f, 1, 1, 0.97f, 0.88f, 0.73f, 0.52f, 0.28f};
    for (int i = 0; i < 10; ++i) {
        const float step = 0.19f * r;
        drum(m, x, y, z, r * radii[i], step, i == 3 ? kSky : kWhite, i == 3 ? -0.95f : std::min(0.71f + i * 0.054f, 1.0f), i >= 4);
        y += step;
    }
}

void office(const Mesh& m, float x, float y, float z, float w, float d, int floors, Color roof, bool near) {
    m.box(x, y, z, w, 8, d, kWhite, 0.86f);
    if (near) {
        m.box(x, y, z + d, 5, 7, 1, kGlass, -0.78f);
        m.box(x, y + 7, z + d, 7, 1.5f, 3, roof);
    }
    y += 8;
    for (int i = 0; i < floors; ++i) {
        const float light = 0.72f + 0.25f * sample(i, floors, 11);
        m.box(x, y, z, w, 3.8f, d, kGlass, i%4 == 2 ? 0.98f : -light);
        m.box(x, y + 3.8f, z, w + 0.45f, 5.2f, d + 0.45f, kWhite);
        y += 9;
    }
    m.box(x, y, z, w + 1, 2.4f, d + 1, roof);
    if (floors >= 9) {
        m.box(x + 5, y + 2.4f, z, 2.2f, 4, 2.2f, kWhite);
        m.box(x + 5, y + 6.4f, z, 0.68f, 11, 0.68f, kTrim);
        m.box(x + 5, y + 17.4f, z, 1, 1.4f, 1, kRed, -1);
    }
    if (!near) return;
    m.box(x - w * 0.5f, y + 2.4f, z - d * 0.44f, 4, 3, 3, kTile);
    m.box(x - w * 0.5f, y + 5.4f, z - d * 0.44f, 3, 0.6f, 2, kTrim);
    for (int s : {-1, 1}) {
        m.box(x + s * w * 0.73f, y - 9 * floors, z + d + 0.52f, 0.75f, 9 * floors, 0.36f, kWhite);
    }
}

void palm(const Mesh& m, float x, float y, float z, float h) {
    m.box(x, y, z, 2.8f, 1.4f, 2.8f, kTrim);
    m.box(x, y + 1.4f, z, 1.05f, h, 1.05f, kBark);
    y += h;
    for (int s : {-1, 1}) {
        m.box(x + s * 3, y, z, 3, 2, 1.45f, kLeaf);
        m.box(x + s * 6, y - 2, z, 1.4f, 3, 1.18f, 0x13843d);
        m.box(x, y - 0.8f, z + s * 3, 1.35f, 2.6f, 3, 0x24a933);
        m.box(x, y - 3, z + s * 6, 1.2f, 3, 1.3f, 0x086939);
    }
    m.box(x, y + 1, z, 1.75f, 2, 1.75f, 0x69c839);
}

void streets(const Mesh& m, float x, float y, float z, bool near) {
    m.box(x, y, z, 45, 1.2f, 45, kTile);
    m.box(x, y + 1.2f, z, 39, 0.7f, 39, kGrass);
    for (int k = -2; k <= 2; ++k) {
        m.top(x + 13 * k, y + 0.22f, z - 56, 4, 0.54f, kWhite);
        m.top(x - 56, y + 0.22f, z + 13 * k, 0.54f, 4, kWhite);
    }
    if (!near) return;
    for (int k = -3; k <= 3; ++k) {
        m.top(x + 2 * k + 36, y + 0.29f, z - 56, 0.61f, 10, kWhite);
        m.top(x - 56, y + 0.29f, z + 2 * k + 36, 10, 0.61f, kWhite);
    }
    for (int s : {-1, 1}) {
        m.box(x + s * 38, y + 1.9f, z, 1, 2, 38, kWhite);
        m.box(x + s * 38, y + 3.9f, z, 1, 1, 38, 0xe68837);
    }
}

void district(const Mesh& m, int i, int j, float x, float y, float z, bool coast) {
    const bool near = x * x + z * z < 460 * 460;
    streets(m, x, y, z, near);
    y += 1.9f;
    constexpr Color roofs[] = {kRed, kBlue, kViolet, 0x21b7a5, 0xff796d};
    const int pick = static_cast<int>(sample(i, j, 4) * 5);
    const Color roof = coast ? kRed : roofs[pick];
    const int floors = 3 + static_cast<int>(sample(i, j, 5) * (near || coast ? 7 : 12));
    const int type = (i + 2 * j + 60)%3 + (sample(i, j, 6) < 0.51f ? 3 : 0);
    if (!coast && i == -1 && j == -2) {
        dome(m, x, y, z - 4, 31, kViolet, true);
    } else if (type == 3 && pick < 2) {
        m.top(x, y + 0.22f, z, 4, 39, kTile);
        m.top(x, y + 0.24f, z, 39, 4, kTile);
        for (int k = 0; k < 8; ++k) {
            const float dx = (k%2 ? 1 : -1) * (14 + sample(k, i, 3) * 13);
            const float dz = (k%4 < 2 ? 1 : -1) * (11 + sample(k, j, 7) * 11);
            m.tree(x + dx, y, z + dz, 7 + sample(k, i, 9) * 5, -4);
        }
    } else if (type == 0) {
        orb(m, x - 9, y, z - 4, 20, 43 + floors * 4);
        dome(m, x + 22, y, z + 17, 10, roof, near);
    } else if (type == 1) {
        m.top(x, y + 0.26f, z, 3, 39, kWhite);
        m.top(x, y + 0.28f, z, 35, 3, kWhite);
        for (int s : {-1, 1}) {
            for (int t : {-1, 1}) {
                dome(m, x + s * 19, y, z + t * 19, 12, roofs[(pick + 2 + s + t)%5], near);
            }
        }
    } else if (type == 2) {
        office(m, x, y, z - 8, 20, 16, floors, roof, near);
        office(m, x + 15, y, z + 17, 16, 9, 2, roof, near);
    } else if (type == 3) {
        dome(m, x, y, z - 7, 26, roof, near);
    } else if (type == 4) {
        office(m, x - 13, y, z - 12, 16, 17, floors + 2, roof, near);
        office(m, x + 19, y, z + 10, 12, 16, floors - 1, roof, near);
    } else {
        const float r = 13 + 5 * sample(i, j, 2);
        for (int k = 0; k < floors; ++k) {
            drum(m, x + 6, y + k * 10, z - 7, r, 6, kWhite, 1, false);
            drum(m, x + 6, y + k * 10 + 6, z - 7, r, 4, kSky, k%3 ? -0.82f : 1, false);
        }
        drum(m, x + 6, y + floors * 10, z - 7, r + 1, 3, roof);
        drum(m, x + 6, y + floors * 10 + 3, z - 7, r * 0.56f, 4, kWhite);
    }
    if (type != 1) {
        for (int k = 0; k < (near ? 4 : 2); ++k) {
            const float dx = -28 + k * 11;
            m.tree(x + dx, y, z + 29, 5 + sample(i, j, k) * 3, -4);
        }
    }
    if (near) {
        for (int s : {-1, 1}) {
            palm(m, x + s * 42, y - 0.7f, z + 27, 16 + sample(i, j, 7) * 7);
            palm(m, x + s * 42, y - 0.7f, z - 25, 18);
        }
    }
}

}  // namespace

void Mesh::city(const ParallaxVista& area) const {
    const bool coast = area.kind == VistaKind::CoastalCity;
    const float y = coast ? -230 : -191;
    const float north = coast ? area.map_z0 - cz + 40 : -6.5f * kBlock;
    const int first = coast ? -1 : -6;
    const float w = (area.map_x1 - area.map_x0) * 0.5f;
    const float d = (area.map_z1 - area.map_z0) * 0.5f;
    for (int j = first; j <= 6; ++j) {
        for (int i = -6; i <= 6; ++i) {
            const float x = i * kBlock, z = (j - first + 0.5f) * kBlock + north;
            top(x, y, z, 56, 56, kStreet);
            if (j == first || j == 6) {
                const int dir = j == first ? -1 : 1;
                side(x, z + dir * 56, -256, y, 56, dir * 2, kTile);
                box(x, y, z + dir * 54, 55, 2, 1, kWhite);
            }
            if (std::abs(i) == 6) side(x + i * 56 / 6, z, -256, y, 56, i / 6, kTile);
            if (!coast && std::abs(x) < w + 45 && std::abs(z) < d + 45) continue;
            district(*this, i, j, x, y, z, coast);
        }
    }
    if (!coast && w > 4 && d > 4) {
        box(0, y, 0, w - 4, -y - 2, d - 4, kWhite);
        box(0, -11, 0, w - 1, 3, d - 1, kTrim);
        for (float h = -28; h > y; h -= 25) box(0, h, 0, w - 3, 10, d - 3, kSky, -0.82f);
        for (int i = -4; i <= 4; ++i) {
            for (int dir : {-1, 1}) box(w * i / 5, y, dir * (d - 3), 2, -y - 3, 2, kWhite);
        }
    }
    for (int i = 0; i < 580; ++i) {
        const float x = (sample(i, 0, 1) - 0.5f) * 1580;
        const float z = north - 12 - sample(i, 0, 2) * (coast ? 700 : 128);
        top(x, -255, z, 2 + sample(i, 0, 3) * 9, 1, 0x9cdfff);
    }
}

}  // namespace log2v::vista
