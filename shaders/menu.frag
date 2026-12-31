#version 150

// Everything flat in the pause menu. Colours leave premultiplied: with no alpha they only add light.
in vec2 vLocal;
in vec2 vFloor;
flat in vec2 vSize;
flat in vec4 vParam;
flat in vec4 vInk;
flat in vec4 vEdge;
flat in int vKind;

uniform sampler2D uGlyphs;  // coverage, linear
uniform sampler2D uFaces;   // the fighters' pictures, one under the other
uniform sampler2D uPage;    // a page's own pixels
uniform sampler2D uClouds;  // the clouds, drawn small
uniform sampler2D uArt;     // the title's logo, premultiplied RGBA
uniform float uTime;        // seconds

out vec4 fragColor;

const int kSky = 0, kPanel = 1, kGlyph = 2, kGauge = 3, kTicks = 4, kFace = 5, kGlow = 6, kStage = 7, kAura = 8, kArrow = 9, kPage = 10,
          kStreak = 11, kClouds = 12, kArt = 13, kArena = 14, kShadow = 15, kRay = 16, kFloorGlow = 17;

float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

float cloud(vec2 p, int octaves) {
    float sum = 0.0, gain = 0.5;
    for (int i = 0; i < octaves; ++i) {
        sum += gain * noise(p);
        p = mat2(1.62, 1.18, -1.18, 1.62) * p + 7.3;
        gain *= 0.5;
    }
    return sum;
}

vec3 stars(vec2 p, float cell, float share, vec2 drift) {
    p += drift * uTime;
    vec2 id = floor(p / cell);
    float seed = hash(id);
    if (seed > share) return vec3(0.0);
    vec2 at = (id + 0.2 + 0.6 * vec2(hash(id + 3.1), hash(id + 8.7))) * cell - p;
    float big = pow(hash(id + 1.7), 5.0);
    float twinkle = 0.62 + 0.38 * sin(uTime * (0.9 + 3.0 * hash(id + 5.5)) + seed * 400.0);
    float core = exp(-dot(at, at) / (0.055 + 0.22 * big));
    float ray = big * (exp(-abs(at.x) * 9.0) * exp(-abs(at.y) * 0.9) + exp(-abs(at.y) * 9.0) * exp(-abs(at.x) * 0.9));
    vec3 tint = mix(vec3(0.75, 0.82, 1.0), vec3(1.0, 0.78, 0.95), hash(id + 2.2));
    return tint * twinkle * (core * (0.45 + 0.9 * big) + 0.34 * ray);
}

// The game's own purple clouds, but deep, slowly turning into each other, with light in them.
// The alpha is how much they hide of the stars.
vec4 clouds(vec2 p) {
    vec2 q = (p + vSize) / 118.0;
    float t = uTime;
    vec2 bend = vec2(cloud(q * 1.15 + vec2(t * 0.021, -t * 0.013), 4), cloud(q * 1.15 + vec2(5.2 - t * 0.017, 1.3 + t * 0.019), 4));
    float mass = cloud(q * 1.35 + 2.1 * bend + vec2(-t * 0.014, t * 0.009), 5);
    float veil = cloud(q * 2.7 - 1.5 * bend + vec2(t * 0.024, t * 0.011), 5);
    vec3 a = vInk.rgb, b = vEdge.rgb;
    vec3 c = mix(vec3(0.028, 0.008, 0.062), a * 0.34, smoothstep(0.24, 0.56, mass));
    c += a * 0.95 * pow(smoothstep(0.40, 0.78, mass), 1.7);
    c += b * 0.85 * pow(smoothstep(0.42, 0.80, veil), 2.2) * smoothstep(0.28, 0.62, mass);
    c *= 0.42 + 0.85 * smoothstep(0.26, 0.60, bend.x);
    vec2 centre = (p - vec2(120.0, 80.0)) / vec2(190.0, 130.0);
    return vec4(c * (1.0 - 0.42 * dot(centre, centre)), 0.75 * smoothstep(0.45, 0.75, mass));
}

vec3 sky(vec2 p) {
    float t = uTime;
    vec4 far = texture(uClouds, vParam.xy + p * vParam.zw);
    float dim = 1.0 - far.a;
    vec3 c = far.rgb;
    c += stars(p + vSize * 0.55, 6.5, 0.36, vec2(0.35, 0.12)) * 0.55 * (0.25 + 0.75 * dim);
    c += stars(p + vSize * 0.85 + 17.0, 11.0, 0.40, vec2(0.6, 0.2)) * 0.85 * (0.3 + 0.7 * dim);
    c += stars(p + vSize * 1.20 + 31.0, 23.0, 0.45, vec2(1.0, 0.33)) * (0.5 + 0.5 * dim);
    // Occasional shooting star.
    float turn = floor(t / 7.0), go = fract(t / 7.0) * 7.0;
    if (go < 1.1) {
        vec2 from = vec2(40.0 + 200.0 * hash(vec2(turn, 1.0)), -8.0 + 60.0 * hash(vec2(turn, 2.0)));
        vec2 way = normalize(vec2(-1.0, 0.42 + 0.3 * hash(vec2(turn, 3.0))));
        vec2 rel = p - (from + way * go * 190.0);
        float along = -dot(rel, way), off = abs(dot(rel, vec2(-way.y, way.x)));
        if (along > 0.0) c += vec3(0.85, 0.8, 1.0) * exp(-along / 16.0) * exp(-off * off * 3.5) * smoothstep(1.1, 0.5, go);
    }
    return c + (hash(gl_FragCoord.xy) - 0.5) / 255.0;  // no steps in the dark
}

float box(vec2 p, vec2 extent, float r) {
    vec2 d = abs(p) - extent + r;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r;
}

vec4 over(vec4 top, vec4 under) { return top + under * (1.0 - top.a); }
vec4 paint(vec3 rgb, float a) { return vec4(rgb * a, a); }

vec4 panel() {
    vec2 p = vLocal;
    float d = box(p, vSize, vParam.x), aa = max(fwidth(d), 0.001);
    float in_shape = 1.0 - smoothstep(-aa * 0.5, aa * 0.5, d);
    float v = clamp((p.y + vSize.y) / (2.0 * vSize.y), 0.0, 1.0), h = clamp((p.x + vSize.x) / (2.0 * vSize.x), 0.0, 1.0);
    vec3 glass = vInk.rgb * (1.35 - 0.85 * v);
    glass += vInk.rgb * 0.55 * smoothstep(0.10, 0.0, abs(h + 0.35 * v - 0.32)) * (1.0 - v);  // a broad gleam across it
    vec4 c = paint(glass, vInk.a * in_shape);
    // The rim: lit from the top left, dark below, with a fine line of light along its inside.
    float rim = in_shape * smoothstep(-vParam.y - aa * 0.5, -vParam.y + aa * 0.5, d);
    float lit = clamp(1.15 - 0.75 * v - 0.25 * h, 0.0, 1.0);
    c = over(paint(vEdge.rgb * (0.35 + 0.95 * lit), vEdge.a * rim), c);
    float line = in_shape * exp(-abs(d + vParam.y + 0.7) * 3.2) * 0.35 * (1.0 - rim);
    c.rgb += vEdge.rgb * line * vEdge.a;
    // Round it: a shadow below, and light where it shines.
    float out_shape = 1.0 - in_shape;
    float shadow = exp(-max(box(p - vec2(0.0, 1.6), vSize, vParam.x), 0.0) * 0.55) * 0.55 * out_shape * vInk.a;
    c = over(c, vec4(0.0, 0.0, 0.0, shadow));
    c.rgb += vEdge.rgb * vParam.z * exp(-max(d, 0.0) * 0.42) * out_shape * vEdge.a;
    return c;
}

float coverage(vec2 texel) {
    // Sharp at any size: the filter only works across the edge of a texel.
    vec2 i = floor(texel - 0.5), f = texel - 0.5 - i;
    vec2 w = max(fwidth(texel), 1e-4);
    f = clamp((f - 0.5) / w + 0.5, 0.0, 1.0);
    return texture(uGlyphs, (i + f + 0.5) / vec2(textureSize(uGlyphs, 0))).r;
}

vec4 gauge(bool ticks) {
    // Slanted ends, as fighting games draw them.
    float slant = 0.42 * (vSize.y - vLocal.y);
    float w = vSize.x - 0.42 * vSize.y, x = vLocal.x - slant;
    float aa = fwidth(x) + 0.001, ay = fwidth(vLocal.y);
    float inside = smoothstep(-aa, 0.0, x) * smoothstep(-aa, 0.0, w - x) * smoothstep(0.0, ay, vLocal.y) * smoothstep(0.0, ay, vSize.y - vLocal.y);
    float u = clamp(x / w, 0.0, 1.0), v = clamp(vLocal.y / vSize.y, 0.0, 1.0);
    float full = smoothstep(aa / w, -aa / w, u - vParam.x);
    vec3 hot = vInk.rgb;
    if (ticks) hot = mix(vInk.rgb, vEdge.rgb, u);
    vec3 fill = hot * (1.18 - 0.62 * v) + 0.45 * smoothstep(0.42, 0.12, abs(v - 0.24)) * (0.35 + hot * 0.5);
    float sweep = fract(uTime * 0.23 + vParam.z);
    fill += hot * 0.55 * exp(-pow((u - sweep * 1.5) * 9.0, 2.0));
    fill += (0.6 + hot) * 0.7 * exp(-abs(u - vParam.x) * w * 0.9) * step(0.004, vParam.x);
    vec3 empty = mix(hot * 0.10, vec3(0.03, 0.03, 0.08), 0.55) + 0.05 * v;
    float gone = full + (1.0 - full) * smoothstep(aa / w, -aa / w, u - vParam.y);  // what was there a moment ago
    vec3 c = mix(mix(empty, vec3(0.85, 0.80, 0.72), clamp(gone - full, 0.0, 1.0) * 0.8), fill, full);
    float a = inside;
    if (ticks) {
        float n = vParam.w, cell = fract(u * n) * w / n;
        a *= smoothstep(0.0, aa, cell) * smoothstep(0.0, aa, w / n - 0.75 - cell);
        c = mix(mix(empty * 1.2 + vec3(0.10, 0.09, 0.17), vec3(0.85, 0.80, 0.72), clamp(gone - full, 0.0, 1.0) * 0.8), fill, step((floor(u * n) + 0.5) / n, vParam.x));
    }
    return paint(c, a * vInk.a);
}

vec4 aura() {
    // Rising flames of light: vLocal -1..1, y up.
    vec2 p = vLocal;
    float t = uTime * vParam.x;
    float lick = cloud(vec2(p.x * 2.6, p.y * 1.5 - t * 1.7), 4) - 0.47;
    float body = length(vec2(p.x * (1.15 + 0.30 * p.y), (p.y + 0.16) * 0.80)) + lick * (0.42 + 0.5 * max(p.y, 0.0));
    float glow = smoothstep(0.92, 0.22, body), rim = exp(-pow((body - 0.60) * 7.0, 2.0));
    float streak = 0.55 + 0.45 * cloud(vec2(p.x * 9.0, p.y * 1.3 - t * 3.1), 3);
    float a = (0.42 * glow + 0.75 * rim * streak) * smoothstep(-1.0, -0.72, p.y) * smoothstep(1.0, 0.55, p.y) * smoothstep(1.0, 0.7, abs(p.x));
    return vec4(vInk.rgb * a * vInk.a, 0.0);
}

vec4 stage() {
    // The disc a model stands on, seen flat: vLocal -1..1 over its ellipse.
    float r = length(vLocal), aa = fwidth(r), turn = atan(vLocal.y, vLocal.x) / 6.2831853;
    float disc = 1.0 - smoothstep(1.0 - aa, 1.0, r);
    vec3 c = mix(vec3(0.05, 0.05, 0.12), vInk.rgb * 0.26, smoothstep(0.2, 1.0, r));
    float ring = exp(-pow((r - 0.93) / 0.030, 2.0)) + 0.5 * exp(-pow((r - 0.60) / 0.020, 2.0));
    float mark = step(0.62, fract(turn * 24.0 + uTime * 0.25)) * step(0.70, r) * step(r, 0.84);
    c += vInk.rgb * (ring * 1.15 + mark * 0.42 + 0.26 * exp(-r * r * 3.0));
    return paint(c, disc * 0.86 * vInk.a) + vec4(vInk.rgb * 0.35 * exp(-max(r - 1.0, 0.0) * 9.0) * (1.0 - disc) * vInk.a, 0.0);
}

// Floating 3D stone tournament arena: square stone slabs on top, chiseled violet bevels on the
// four sides, warm gold outer curb catching the nebula light from any orbit angle.
vec4 arena() {
    int face = int(vParam.w + 0.5);
    if (face == 0) {
        vec2 grid = vLocal / 22.0;
        vec2 cell = fract(grid), edge = min(cell, 1.0 - cell);
        vec2 aa = fwidth(grid);
        vec2 seam = 1.0 - smoothstep(vec2(0.008), aa + 0.018, edge);
        float grain = hash(floor(grid)) - 0.5;
        vec2 norm = vLocal / max(vSize, vec2(1.0));
        float radial = clamp(length(norm), 0.0, 1.0);
        vec3 stone = mix(vec3(0.87, 0.83, 0.93), vec3(0.51, 0.46, 0.70), 0.78 * radial);
        stone += grain * 0.070 + 0.11 * (1.0 - smoothstep(0.012, 0.055, min(cell.x, cell.y)));
        stone += vec3(0.14, 0.08, 0.02) * exp(-dot(vLocal, vLocal) / 9500.0);
        stone *= 1.0 - 0.45 * max(seam.x, seam.y);
        float edge_dist = min(vSize.x - abs(vLocal.x), vSize.y - abs(vLocal.y));
        float stripe = smoothstep(1.1, 0.25, abs(edge_dist - 7.5));
        stone = mix(stone, vec3(0.95, 0.84, 0.68), 0.26 * stripe);
        float curb = smoothstep(1.8, 0.35, edge_dist);
        stone = mix(stone, vec3(1.0, 0.89, 0.72), curb);
        return paint(stone, vInk.a);
    }
    if (face == 5) {
        return paint(vec3(0.13, 0.08, 0.23), vInk.a);
    }
    float sg = vLocal.x / 22.0;
    float sc = fract(sg), se = min(sc, 1.0 - sc);
    float seam_x = 1.0 - smoothstep(0.008, fwidth(sg) + 0.018, se);
    float shade = face == 1 ? 1.00 : (face == 4 ? 0.88 : (face == 3 ? 0.78 : 0.68));
    float lip = clamp(vLocal.y / max(vSize.y, 0.001), 0.0, 1.0);
    vec3 stone = vec3(0.32, 0.24, 0.46) * shade * (1.0 - 0.52 * seam_x) * (1.0 - 0.48 * lip);
    if (vLocal.y < 0.85) stone = mix(vec3(1.0, 0.89, 0.71), stone, smoothstep(0.35, 0.85, vLocal.y));
    if (lip > 0.82) stone *= 0.62;
    return paint(stone, vInk.a);
}

void main() {
    vec4 c = vec4(0.0);
    if (vKind == kSky) {
        c = vec4(sky(vLocal), 1.0);
    } else if (vKind == kClouds) {
        c = clouds(vLocal);
    } else if (vKind == kPanel) {
        c = panel();
    } else if (vKind == kGlyph) {
        c = paint(vInk.rgb, vInk.a * coverage(vLocal));
    } else if (vKind == kGauge || vKind == kTicks) {
        c = gauge(vKind == kTicks);
    } else if (vKind == kFace) {
        vec2 p = vLocal - 0.5;
        float d = box(p, vec2(0.5), 0.12), aa = fwidth(d);
        vec2 at = vec2((2.5 + 59.0 * vLocal.x) / 64.0, (vParam.x * 64.0 + 2.5 + 59.0 * vLocal.y) / float(textureSize(uFaces, 0).y));
        vec3 face = texture(uFaces, at).rgb;
        face = mix(vec3(dot(face, vec3(0.3, 0.55, 0.15))) * vec3(0.62, 0.60, 0.85), face, vParam.y);
        c = paint(face * vInk.rgb, vInk.a * (1.0 - smoothstep(-aa, 0.0, d)));
        c = over(paint(vEdge.rgb, vEdge.a * smoothstep(-0.075 - aa, -0.075, d) * (1.0 - smoothstep(-aa, 0.0, d))), c);
    } else if (vKind == kGlow) {
        float r = length(vLocal);
        float a = pow(max(1.0 - r, 0.0), vParam.x) + vParam.y * exp(-pow((r - vParam.z) * 16.0, 2.0));
        c = vec4(vInk.rgb * a * vInk.a, 0.0);
    } else if (vKind == kArena) {
        c = arena();
    } else if (vKind == kShadow) {
        float on_deck = smoothstep(vSize.x, vSize.x - 2.0, abs(vFloor.x)) * smoothstep(vSize.y, vSize.y - 2.0, abs(vFloor.y));
        c = paint(vInk.rgb, vInk.a * on_deck * (1.0 - smoothstep(0.12, 1.0, length(vLocal))));
    } else if (vKind == kFloorGlow) {
        float on_deck = smoothstep(vSize.x, vSize.x - 2.0, abs(vFloor.x)) * smoothstep(vSize.y, vSize.y - 2.0, abs(vFloor.y));
        float r = length(vLocal);
        float a = pow(max(1.0 - r, 0.0), vEdge.x) + vEdge.y * exp(-pow((r - vEdge.z) * 16.0, 2.0));
        c = vec4(vInk.rgb * a * vInk.a * on_deck, 0.0);
    } else if (vKind == kRay) {
        float along = max(abs(dot(vLocal, vParam.xy)) - vSize.x, 0.0);
        float across = dot(vLocal, vec2(-vParam.y, vParam.x));
        float r = length(vec2(along, across)) / vSize.y;
        c = vec4(vInk.rgb * vInk.a * (1.0 - smoothstep(0.0, 1.0, r)), 0.0);
    } else if (vKind == kStage) {
        c = stage();
    } else if (vKind == kAura) {
        c = aura();
    } else if (vKind == kArrow) {
        // Points along +y of its own square.
        vec2 p = vLocal;
        float d = max(abs(p.x) * 0.80 + p.y * 0.60 - 0.42, -p.y - 0.52), aa = fwidth(d);
        c = paint(vInk.rgb * (1.1 - 0.35 * p.y), vInk.a * (1.0 - smoothstep(-aa, 0.0, d)));
        c.rgb += vInk.rgb * vParam.x * exp(-max(d, 0.0) * 5.0) * vInk.a * 0.6;
    } else if (vKind == kPage) {
        vec4 t = texture(uPage, vLocal);
        c = vec4(t.rgb * t.a, t.a) * vInk.a;
    } else if (vKind == kStreak) {
        // A line of light that fades to both ends.
        float a = exp(-pow(vLocal.y * 3.2, 2.0)) * smoothstep(1.0, 0.35, abs(vLocal.x));
        c = vec4(vInk.rgb * a * vInk.a, 0.0);
    } else if (vKind == kArt) {
        // Sharp at any size: bilinear filter only across the sub-pixel texel boundary.
        vec2 texel = vLocal;
        vec2 i = floor(texel - 0.5), f = texel - 0.5 - i;
        vec2 w = max(fwidth(texel), 1e-4);
        f = clamp((f - 0.5) / w + 0.5, 0.0, 1.0);
        vec4 t = texture(uArt, (i + f + 0.5) / vec2(textureSize(uArt, 0)));
        c = vec4(t.rgb * vInk.rgb, t.a) * vInk.a;
    }
    fragColor = c;
}
