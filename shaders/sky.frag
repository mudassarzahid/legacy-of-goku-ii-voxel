#version 150

// Outdoor sky backdrop drawn behind the diorama. At and below the horizon
// (rd.y <= 0) it matches uHorizonColor identically so filler ground and far
// terrain dissolve seamlessly with zero seam; above the horizon it rises into
// the time-of-day zenith sky with a soft sun/moon glow and subtle night stars.
in vec2 vUV;

uniform vec3 uCamForward;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec3 uHorizonColor;
uniform vec3 uZenithColor;
uniform vec3 uSunDir;
uniform vec3 uSunGlowColor;
uniform float uSunGlowStrength;
uniform float uStarStrength;
uniform vec3 uPalScale;
uniform vec3 uPalBias;
// Space (SpaceBackdrop): a black void starred all round, the sun as a disc,
// and the planet the GBA backdrop shows as a lit sphere in uPlanetDir.
uniform vec3 uClouds;  // the eye, world px; z: a field floats over clouds
uniform float uDrift;  // px the wind has moved the clouds overhead
uniform float uSpace;
uniform vec3 uPlanetDir;
uniform vec3 uPlanetLight;
uniform vec3 uPlanetDark;
uniform vec3 uLava;
out vec4 fragColor;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
               mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x), f.y);
}

vec3 star_layer(vec3 rd, float scale, float density, float size) {
    vec2 ang = vec2(atan(rd.z, rd.x), asin(clamp(rd.y, -1.0, 1.0)));
    vec2 grid = ang * scale;
    vec2 cell = floor(grid);
    vec2 f = fract(grid) - 0.5;
    if (hash21(cell) < density) return vec3(0.0);
    vec2 jitter = (vec2(hash21(cell + 17.3), hash21(cell + 41.7)) - 0.5) * 0.6;
    float d = length(f - jitter);
    float star = smoothstep(size, size * 0.15, d) * (0.35 + 0.65 * hash21(cell + 93.1));
    vec3 tint = mix(vec3(0.78, 0.86, 1.0), vec3(1.0, 0.92, 0.80), hash21(cell + 5.9));
    return tint * star;
}

// A fissure tapers away from its junction. Distances are in the planet's
// surface coordinates, so the branches foreshorten towards the limb.
float fissure(vec2 p, vec2 a, vec2 b, float tip) {
    vec2 ab = b - a;
    float t = clamp(dot(p - a, ab) / dot(ab, ab), 0.0, 1.0);
    return length(p - a - ab * t) / mix(1.0, tip, t);
}

vec3 molten_cracks(vec2 p, vec3 rock) {
    // Break the two forks and the longer fault into jagged, fixed edges.
    p += 0.055 * (vec2(value_noise(p * 21.0), value_noise(p * 21.0 + 7.0)) - 0.5);
    p += 0.018 * (vec2(value_noise(p * 64.0), value_noise(p * 64.0 + 3.0)) - 0.5);
    vec2 west = vec2(-0.33, 0.16);
    vec2 east = vec2(0.27, 0.24);
    vec2 bend = vec2(0.16, 0.01);
    float d = fissure(p, west, vec2(-0.39, 0.51), 0.17);
    d = min(d, fissure(p, west, vec2(-0.60, -0.02), 0.20));
    d = min(d, fissure(p, west, vec2(-0.08, 0.31), 0.12));
    d = min(d, fissure(p, west, vec2(-0.24, -0.10), 0.15));
    d = min(d, fissure(p, east, vec2(0.01, 0.31), 0.15));
    d = min(d, fissure(p, east, vec2(0.58, 0.32), 0.18));
    d = min(d, fissure(p, east, bend, 0.70));
    d = min(d, fissure(p, bend, vec2(-0.15, -0.10), 0.12));
    d = min(d, fissure(p, bend, vec2(0.62, -0.31), 0.20));

    // The game's red embers brighten to yellow at the junctions first.
    float heat = uLava.g;
    float core = 1.0 - smoothstep(0.006 + 0.009 * heat, 0.016 + 0.012 * heat, d);
    float glow = exp(-d * 24.0);
    vec3 crust = rock * smoothstep(0.012, 0.034, d);
    return mix(crust, uLava, core) + vec3(1.0, 0.25, 0.04) * glow * (0.18 + 0.62 * heat);
}

vec3 space_sky(vec3 rd) {
    vec3 col = vec3(0.004, 0.004, 0.016);
    // A faint band of dust across the sky, tinted by the planet.
    float band = exp(-pow(dot(rd, normalize(vec3(0.35, 0.82, -0.45))) * 3.2, 2.0));
    float dust = value_noise(vec2(atan(rd.z, rd.x), rd.y) * 7.0) * value_noise(vec2(atan(rd.z, rd.x), rd.y) * 19.0);
    col += mix(vec3(0.05, 0.04, 0.10), uPlanetDark * 0.10, 0.5) * band * (0.35 + 0.9 * dust);
    col += star_layer(rd, 150.0, 0.982, 0.20) * 0.95;
    col += star_layer(rd, 60.0, 0.990, 0.12) * 1.25;
    col += star_layer(rd, 330.0, 0.975, 0.26) * 0.45;

    vec3 sun = normalize(uSunDir);
    float sd = max(dot(rd, sun), 0.0);
    col += vec3(1.0, 0.95, 0.86) * (smoothstep(0.9993, 0.9996, sd) * 2.0 + pow(sd, 900.0) * 0.8 +
                                    pow(sd, 60.0) * 0.12);

    // The planet: a sphere of angular radius kR, lit by the sun, with bands
    // swirled by noise like the backdrop's, and a thin glowing rim.
    const float kR = 0.15;
    vec3 pd = normalize(uPlanetDir);
    float c = dot(rd, pd);
    float ang = acos(clamp(c, -1.0, 1.0));
    if (ang < kR * 1.12 && dot(uPlanetLight, vec3(1.0)) > 0.0) {
        vec3 px = normalize(cross(pd, vec3(0.0, 1.0, 0.0)));
        vec3 py = cross(px, pd);
        vec2 q = vec2(dot(rd, px), dot(rd, py)) / sin(kR);
        float r2 = dot(q, q);
        if (r2 < 1.0) {
            vec3 n = normalize(q.x * px + q.y * py - sqrt(1.0 - r2) * pd);
            float lit = clamp(dot(n, sun) * 0.9 + 0.18, 0.0, 1.0);
            vec2 surface = q / (1.0 + sqrt(1.0 - r2));
            vec2 uv = surface * vec2(1.4, 1.0);
            float swirl = value_noise(uv * 5.0 + vec2(value_noise(uv * 3.0) * 2.0, 0.0));
            float bands = 0.5 + 0.5 * sin(uv.y * 13.0 + swirl * 4.0);
            vec3 surf = mix(uPlanetDark, uPlanetLight, bands * 0.8 + swirl * 0.2);
            surf = mix(surf, vec3(0.95, 0.97, 1.0), smoothstep(0.80, 0.95, value_noise(uv * 9.0 + 3.0)) * 0.5);
            col = surf * (0.08 + 0.92 * lit);
            if (uLava.r > 0.0) col = molten_cracks(surface, col);
            col += uPlanetLight * pow(r2, 6.0) * 0.45 * (0.3 + lit);
        } else {
            float halo = 1.0 - (ang - kR) / (kR * 0.12);
            col += uPlanetLight * clamp(halo, 0.0, 1.0) * 0.30;
        }
    }
    return col;
}

void main() {
    vec2 ndc = vUV * 2.0 - 1.0;
    vec3 rd = normalize(uCamForward +
                        uCamRight * (ndc.x * uAspect * uTanHalfFov) +
                        uCamUp * (ndc.y * uTanHalfFov));

    if (uSpace > 0.5) {
        fragColor = vec4(clamp(space_sky(rd) * uPalScale + uPalBias, 0.0, 1.0), 1.0);
        return;
    }

    float elev = max(rd.y, 0.0);
    float grad = pow(clamp(elev / 0.28, 0.0, 1.0), 0.78);
    vec3 col = mix(uHorizonColor, uZenithColor, grad);
    if (rd.y > 0.02) {
        // Fair-weather clouds overhead, on a sheet far above him: seen out of his own eyes.
        vec2 p = (uClouds.xy + vec2(uDrift, uDrift * 0.4) + rd.xz * 1500.0 / (rd.y + 0.10)) / 620.0;
        float density = value_noise(p) * 0.55 + value_noise(p * 2.3 + 11.0) * 0.27 + value_noise(p * 5.1 + 5.0) * 0.12 + value_noise(p * 12.0) * 0.06;
        // Thicker away from the sun: their undersides are in shade.
        float thick = smoothstep(0.52, 0.80, density);
        vec3 lit = mix(vec3(1.0), uHorizonColor * 0.92, thick * 0.55);
        vec3 cloud = mix(lit, uHorizonColor * 1.15, uStarStrength);
        col = mix(col, cloud, smoothstep(0.50, 0.60, density) * smoothstep(0.02, 0.16, rd.y) * mix(0.92, 0.35, uStarStrength));
    }

    if (uClouds.z > 0.5 && rd.y < 0.0) {
        // Two banks at different depths under a floating platform. Project
        // through the eye to keep the near clouds moving faster on a walk.
        vec3 bank = mix(uZenithColor, uHorizonColor, 0.38);
        for (int i = 0; i < 2; ++i) {
            vec2 p = (uClouds.xy + rd.xz * (800.0 - float(i) * 400.0) / max(-rd.y, 0.05)) / 230.0;
            p.y *= 1.6;
            float density = value_noise(p) * 0.7 + value_noise(p * 3.2) * 0.2 + value_noise(p * 9.0) * 0.1;
            float light = smoothstep(0.52, 0.73, density);
            vec3 cloud = mix(uHorizonColor, vec3(1.0), light * (1.0 - uStarStrength));
            bank = mix(bank, cloud, smoothstep(0.45, 0.58, density));
        }
        col = mix(col, bank, smoothstep(0.02, 0.37, -rd.y));
    }

    if (uSunGlowStrength > 0.001) {
        float sd = max(dot(rd, normalize(uSunDir)), 0.0);
        float halo = pow(sd, 6.0) * 0.24 + pow(sd, 40.0) * 0.38 + pow(sd, 240.0) * 0.60;
        col += uSunGlowColor * (halo * uSunGlowStrength * smoothstep(-0.04, 0.08, rd.y));
    }

    // The moon that lights the night: a disc with its dark seas, a little darker at its rim.
    if (uStarStrength > 0.01 && uSunGlowStrength > 0.001) {
        const float kMoon = 0.045;  // rad
        vec3 to = normalize(uSunDir);
        float off = acos(clamp(dot(rd, to), -1.0, 1.0)) / kMoon;
        if (off < 1.1) {
            vec3 across = normalize(cross(to, vec3(0.0, 1.0, 0.0)));
            vec2 q = vec2(dot(rd, across), dot(rd, cross(across, to))) / kMoon;
            float seas = smoothstep(0.46, 0.66, value_noise(q * 1.7 + 4.3) * 0.7 + value_noise(q * 4.6 + 1.1) * 0.3);
            vec3 face = mix(vec3(0.98, 0.98, 0.92), vec3(0.70, 0.75, 0.84), seas) * (1.0 - 0.18 * off * off);
            col = mix(col, face, (1.0 - smoothstep(0.94, 1.04, off)) * uStarStrength * smoothstep(-0.02, 0.03, rd.y));
        }
    }

    if (uStarStrength > 0.01 && elev > 0.03) {
        vec2 ang = vec2(atan(rd.z, rd.x), asin(clamp(rd.y, -1.0, 1.0)));
        vec2 grid = ang * 115.0;
        vec2 cell = floor(grid);
        vec2 f = fract(grid) - 0.5;
        float r = hash21(cell);
        if (r > 0.986) {
            vec2 jitter = (vec2(hash21(cell + 17.3), hash21(cell + 41.7)) - 0.5) * 0.55;
            float d = length(f - jitter);
            float star = smoothstep(0.18, 0.02, d) * (0.45 + 0.55 * hash21(cell + 93.1));
            float horizon_fade = smoothstep(0.03, 0.20, elev);
            vec3 star_col = mix(vec3(0.80, 0.88, 1.0), vec3(1.0, 0.95, 0.84), hash21(cell + 5.9));
            col += star_col * (star * uStarStrength * horizon_fade * 0.85);
        }
    }

    col = clamp(col * uPalScale + uPalBias, 0.0, 1.0);
    fragColor = vec4(col, 1.0);
}
