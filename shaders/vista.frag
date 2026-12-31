#version 150
in vec3 vLight, vHaze, vWorld;
in vec2 vRelief;
flat in int vKind;
out vec4 fragColor;

// Fixed five-ink ramps. The last three are green, rust and gold crowns.
const int grass = 0, olive = 1, clay = 2, rock = 3, stone = 4, wood = 5, water = 6;
const int sand = 7, peaks = 8, leaves = 9;
const int inks[60] = int[60](
    0x185127,0x307e2b,0x47ac29,0x80cc36,0xbede45,
    0x4e6818,0x798819,0x9ca925,0xbdca39,0xe5e563,
    0x643524,0x975234,0xc17a51,0xdb9f70,0xf7ce99,
    0x492b21,0x743c26,0xa65c36,0xd78e58,0xffcd94,
    0x3e4151,0x565762,0x726f70,0x998e81,0xd1c4ad,
    0x172b22,0x25481b,0x417522,0x6a9928,0x9ac436,
    0x227eae,0x319dbf,0x55bfd0,0x8fe1de,0xd4fff0,
    0x9c5e33,0xc78548,0xe3ab68,0xf7cb84,0xffe6ac,
    0x344772,0x435f91,0x6086ae,0x88afcf,0xc4e4f6,
    0x122b22,0x13542b,0x218031,0x44b62d,0x9adb3f,
    0x2d2320,0x712917,0xb52c0e,0xf0550d,0xffb620,
    0x382820,0x943411,0xd95009,0xff9511,0xffe257
);

vec3 ink(int material, float tone) {
    int rgb = inks[material * 5 + int(clamp(tone, 0.0, 4.0))];
    return vec3(rgb >> 16, (rgb >> 8) & 255, rgb & 255) / 255.0;
}

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(.1031,.1030,.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float patch(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}

vec3 rgb(int c) { return vec3(c >> 16, (c >> 8) & 255, c & 255) / 255.0; }

// How much of `level` shows at a pixel: the game goes from one ink to the next through a
// chequered seam. Too far off to see single pixels it is that much of a blend.
float seam(vec3 dot_at, float level, float fine) {
    float at = mod(dot_at.x + dot_at.y + dot_at.z, 2.0) < 0.5 ? 0.34 : 0.66;
    return mix(smoothstep(0.2, 0.8, level), step(at + (hash(dot_at.xz + dot_at.y * vec2(7, 3)) - 0.5) * 0.22, level), fine);
}

// The canyon in the inks of the game's own picture of it: pale tan rock, from whose lips darker
// streaks hang down and thin out, rust red at heart.
vec3 canyon(vec3 p, float cell, float fine) {
    const int tan_rock = 0xcead94, streak = 0xa5846b, heart = 0xad6342, deep = 0x846b52, lip = 0xdec6b5;
    vec3 d = floor(p / cell + 0.5);  // the dots it is painted in
    float up = vRelief.x;
    float steep = smoothstep(0.86, 0.62, up);
    // The beds end at three heights.
    float edge = p.y > -62.0 ? -28.0 : p.y > -106.0 ? -62.0 : -106.0;
    vec3 paint = rgb(tan_rock);
    if (steep > 0.0) {
        // Along the face, whichever way that looks: what hangs down it does not lean.
        vec3 n = cross(dFdx(vWorld), dFdy(vWorld));
        float along = abs(n.x) + 0.35 * abs(n.x) * (hash(d.xz + d.y) - 0.5) > abs(n.z) ? p.z + 311.0 : p.x;
        along += 5.0 * sin(p.y / 31.0 + along / 47.0);
        float wide = patch(vec2(along / 17.0, p.y / 210.0));
        float thin = patch(vec2(along / 6.0, p.y / 120.0));
        float hang = 0.66 * wide + 0.34 * thin;
        // How far below the lip it hangs from; low down only swathes of it are left.
        float below = (edge - p.y) / (26.0 + 74.0 * wide);
        float shade = steep * max(hang * 1.95 - 0.40 - 0.50 * below, hang * 0.72 - 0.10 - 0.16 * sin(p.x / 53.0 + p.y / 71.0));
        paint = mix(paint, rgb(streak), seam(d, shade * 1.7, fine));
        paint = mix(paint, rgb(thin > 0.45 ? heart : deep), seam(d, (shade + 0.5 * (thin - 0.5) - 0.62) * 2.4, fine));
    }
    // The rim, and the ground of the gorge.
    float rim = max(1.0 - abs(p.y - edge + 3.0) / 7.0, 0.0) * smoothstep(0.35, 0.7, up) * (1.0 - smoothstep(780.0, 960.0, length(p.xz)));
    if (p.y < -214.0) rim = smoothstep(0.7, 0.95, up) * (0.67 * patch(p.xz / vec2(90.0, 34.0)));
    if (rim > 0.0) paint = mix(paint, rgb(lip), seam(d, 1.5 * rim, fine));
    // Grass on the tops thins out towards their edge.
    if (p.y > -103.0 && up > 0.70) {
        float tuft = patch(p.xz / 5.0), field = patch(p.xz / 38.0);
        float grown = smoothstep(0.74, 0.95, up) + 0.35 * (tuft - 0.5), lush = 0.62 * field + 0.55 * tuft;
        vec3 grass_ink = mix(rgb(0x9ca563), rgb(0xada542), seam(d, 1.7 * tuft - 0.4, fine));
        grass_ink = mix(grass_ink, rgb(0x7ba542), seam(d.zxy + vec3(1, 0, 0), 2.2 * lush - 0.72, fine));
        grass_ink = mix(grass_ink, rgb(0x8cb529), seam(d, 2.4 * lush - 1.15, fine));
        grass_ink = mix(grass_ink, rgb(0xadce63), seam(d.yzx, 2.2 * (field - tuft) - 0.6, fine));
        paint = mix(paint, mix(rgb(0xbdc68c), grass_ink, seam(d, 1.8 * grown - 0.75, fine)), seam(d, 1.6 * grown - 0.25, fine));
    }
    // The light falls from the left.
    return paint * (0.93 + 0.17 * vRelief.y);
}

vec3 landscape(vec3 p, float grain, float stipple, float span) {
    float up = vRelief.x;
    float r = length(p.xz);
    vec3 near_by = vec3(0);
    if (vKind == 1 && r < 1450.0) {
        // Its dots grow with the distance, or they would melt into one tone.
        float cell = exp2(clamp(ceil(log2(span * 0.9)), 0.0, 3.0));
        near_by = canyon(floor(vWorld / cell) * cell, cell, 1.0 - smoothstep(5.0, 9.0, span));
        if (r < 1100.0) return near_by;
    }
    float field = patch(p.xz / 48.0);
    float clump = patch((p.xz + p.y * vec2(.37,.21)) / 7.0);
    float tone = 2.45 + vRelief.y * 1.15 + (clump-.5)*1.3 + grain + stipple;
    if ((vKind == 2 && r < 924.0 && p.y < -164.0) || (vKind == 3 && p.y < -252.0)) {
        float line = hash(vec2(floor(p.x/14.0),floor(p.z + 2.0*field)));
        return ink(water, 1.65 + field + stipple + (line > .94 ? 2.2 : 0.0));
    }
    vec3 far = ink(peaks, tone + (p.y > 220.0 + 98.0*field ? 2.6 : -.85));
    // The mountains take over behind the first ridge, not in the middle of a slope.
    float distant = smoothstep(1130.0, 1420.0, r + 60.0*(field-.5));
    if (distant >= 1.0) return far;
    if (vKind == 1) return mix(near_by, far, distant);
    if (distant > 0.0) return mix(ink(up < .86 || p.y > -80.0 ? stone : wood, tone-.4), far, distant);
    if (vKind == 3 && p.y < -212.0) return ink(sand, tone);
    if (r > 932.0 + 95.0*field)
        return ink(up < .86 || p.y > -80.0 ? stone : wood, tone-.4);
    if (p.y < -159.0 || abs(field-.50) < .018) return ink(sand, tone);
    if (r < 535.0 && patch(p.xz / 82.0 + 13.0) > .3) return ink(wood, tone-.8);
    return ink(field > .62 ? olive : grass, tone + .65*field);
}

void main() {
    vec3 footprint = fwidth(vWorld);
    float span = max(footprint.x, max(footprint.y, footprint.z));
    float fine = 1.0 - smoothstep(.62, 2.3, span);
    vec3 paint = vec3(1);
    if (vKind != 0) {
        vec3 p = floor(vWorld);
        vec2 pixel = p.xz + p.y * vec2(3,5);
        float grain = (hash(pixel)-.5) * fine;
        float stipple = .5 + (mod(p.x+p.y+p.z, 2.0)-.5)*.8*fine;
        if (vKind == 7) {
            // The heart of the cliff he stands on, where its own rock leaves a gap: stones like those.
            float along = abs(vRelief.x) == 1.0 ? p.z : p.x;
            float lump = patch(vec2(along / 5.0, p.y / 7.0)) + 0.5 * patch(vec2(along / 2.2, p.y / 9.0));
            paint = 0.62 * ink(rock, 3.3 * lump - 0.7 + grain + stipple * 0.6);  // in the shade of the rim
        } else if (vKind >= 4) {
            vec2 q = p.xz + p.y * vec2(.41,.57);
            float lump = patch(q/3.6);
            float tone = 2.9*vRelief.y + 1.2*vRelief.x + 3.2*(lump-.59);
            paint = ink(leaves+vKind-4, tone + grain + stipple);
        } else {
            paint = landscape(p, grain, stipple, span);
        }
    }
    fragColor = vec4(vLight * paint + vHaze, 1.0);
}
