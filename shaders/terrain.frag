#version 150

in vec2 vUV;
in float vShade;
flat in float vLayer;
in float vFade;
in vec3 vWorld;

uniform sampler2DArray uTiles;
uniform vec3 uCamera;
uniform vec3 uFogColor;
uniform vec3 uFogZenith;  // fog above eye level takes the sky behind it (sky.frag's gradient)

vec3 sky_fog() {
    float up = max(normalize(vWorld - uCamera).y, 0.0);
    return mix(uFogColor, uFogZenith, pow(clamp(up / 0.28, 0.0, 1.0), 0.78));
}
uniform float uFogNear;
uniform float uFogFar;
uniform vec3 uBackdrop;      // BG palette entry 0
uniform float uAlphaCutoff;
// The BG fade's bias/scale (FieldPalette: faded = unfaded * scale + bias).
uniform vec3 uPalScale;
uniform vec3 uPalBias;
// 1: the frontier fade dissolves geometry (ordered dither); 0: it only tints
// towards the haze (the filler ground, which has nothing behind it).
uniform float uDither;
// (near_lo, near_hi, min_y): dither foreground geometry near a low-pitch lens.
uniform vec3 uNearFade;
// Light pass (a layer the PPU alpha-blends over the picture): x = EVA/16,
// y = EVB/16. x < 0: the normal pass.
uniform vec2 uLight;
uniform vec3 uLightTint;

// The sun/moon shadow map (render space -> [0,1]^3 of the map).
uniform mat4 uShadowMatrix;
uniform sampler2DShadow uShadowMap;
uniform float uShadow;
uniform float uShadowBias;

// Time-of-day outdoor lighting (0 indoors keeps classic room shading).
uniform float uOutdoors;
uniform vec3 uLightDir;
uniform vec3 uSunColor;
uniform vec3 uSkyColor;
uniform vec3 uGroundColor;

// Night window glow, lighting the glass panes of stood buildings; each
// 24 px world cell of glass has a lamp of its own (window_lamp below).
uniform float uWindowGlow;
uniform float uGlowTime;
uniform vec3 uWorldOrigin;  // render space -> world px

// Mirrors src/render/WindowLamp.h (same hash, same terms) so a pane and the
// spill light found for its cell CPU-side keep one rhythm.
uint lamp_mix(uint x) {
    x ^= x >> 16u;
    x *= 0x7feb352du;
    x ^= x >> 15u;
    x *= 0x846ca68bu;
    x ^= x >> 16u;
    return x;
}
float lamp_rnd(uint seed, uint k) {
    return float(lamp_mix(seed + k * 0x9e3779b9u) >> 8u) * (1.0 / 16777216.0);
}
float lamp_dimmed(uint seed, float s) {
    return lamp_rnd(seed ^ lamp_mix(uint(int(s))), 12u) < 0.12 ? 0.22 : 1.0;
}
float lamp_cell(ivec3 c) {
    uint seed = lamp_mix(uint(c.x) * 73856093u ^
                         lamp_mix(uint(c.y) * 19349663u ^ lamp_mix(uint(c.z) * 83492791u)));
    const float kTau = 6.2831853;
    float t = uGlowTime;
    float v = 0.70 + 0.30 * lamp_rnd(seed, 0u);
    v += 0.055 * sin(t * kTau / (9.0 + 18.0 * lamp_rnd(seed, 1u)) + kTau * lamp_rnd(seed, 2u));
    v += 0.030 * sin(t * kTau / (5.0 + 7.0 * lamp_rnd(seed, 3u)) + kTau * lamp_rnd(seed, 4u));
    if (lamp_rnd(seed, 5u) < 0.33) {
        float p = kTau * lamp_rnd(seed, 6u);
        v += 0.06 * sin(t * (7.1 + 3.0 * lamp_rnd(seed, 7u)) + p) *
                 sin(t * (12.3 + 4.0 * lamp_rnd(seed, 8u)) + 2.0 * p) +
             0.025 * sin(t * (23.0 + 6.0 * lamp_rnd(seed, 9u)) + 3.0 * p);
    }
    float period = 45.0 + 65.0 * lamp_rnd(seed, 10u);
    float x = t / period + lamp_rnd(seed, 11u);
    float slot = floor(x);
    float e = smoothstep(0.0, 1.0, (x - slot) * period / 0.5);
    float before = lamp_dimmed(seed, slot - 1.0);
    return v * mix(before, lamp_dimmed(seed, slot), e);
}
// Each cell's lamp holds across the cell and hands over to the next within
// 4 px of their border, so a long pane crossing cells shades from one room
// to the next instead of being cut. Cell centres keep the cell's own lamp,
// the one its spill light uses.
float window_lamp(vec3 world) {
    vec3 u = world / 24.0 - 0.5;
    vec3 i = floor(u);
    vec3 w = smoothstep(0.5 - 4.0 / 24.0, 0.5 + 4.0 / 24.0, u - i);
    float sum = 0.0;
    for (int k = 0; k < 8; ++k) {
        vec3 b = vec3(float(k & 1), float((k >> 1) & 1), float((k >> 2) & 1));
        vec3 ww = mix(1.0 - w, w, b);
        float wk = ww.x * ww.y * ww.z;
        if (wk < 1e-4) continue;
        sum += wk * lamp_cell(ivec3(i + b));
    }
    return sum;
}

uniform int uPointCount;
uniform vec4 uPointPos[12];
uniform vec4 uPointDir[12];

float sun_light_simple() {
    if (uShadow <= 0.0) return 1.0;
    vec4 s = uShadowMatrix * vec4(vWorld, 1.0);
    if (any(lessThan(s.xyz, vec3(0.0))) || any(greaterThan(s.xyz, vec3(1.0)))) return 1.0;
    vec2 texel = 1.0 / vec2(textureSize(uShadowMap, 0));
    float lit = 0.0;
    lit += texture(uShadowMap, vec3(s.xy + vec2(-0.5, -0.5) * texel, s.z));
    lit += texture(uShadowMap, vec3(s.xy + vec2(0.5, -0.5) * texel, s.z));
    lit += texture(uShadowMap, vec3(s.xy + vec2(-0.5, 0.5) * texel, s.z));
    lit += texture(uShadowMap, vec3(s.xy + vec2(0.5, 0.5) * texel, s.z));
    return 1.0 - uShadow * (1.0 - lit * 0.25);
}

float sun_light(vec3 N) {
    if (uShadow <= 0.0) return 1.0;
    float ndl = dot(N, uLightDir);
    if (ndl <= 0.02) return 1.0 - uShadow;
    float slope = clamp(1.0 - ndl, 0.0, 1.0);
    vec3 sp = vWorld + N * (uShadowBias * (0.85 + 0.65 * slope)) + uLightDir * (uShadowBias * 0.55);
    vec4 s = uShadowMatrix * vec4(sp, 1.0);
    if (any(lessThan(s.xyz, vec3(0.0))) || any(greaterThan(s.xyz, vec3(1.0)))) return 1.0;
    vec2 texel = 1.0 / vec2(textureSize(uShadowMap, 0));
    float lit = 0.0;
    lit += texture(uShadowMap, vec3(s.xy + vec2(-0.5, -0.5) * texel, s.z));
    lit += texture(uShadowMap, vec3(s.xy + vec2(0.5, -0.5) * texel, s.z));
    lit += texture(uShadowMap, vec3(s.xy + vec2(-0.5, 0.5) * texel, s.z));
    lit += texture(uShadowMap, vec3(s.xy + vec2(0.5, 0.5) * texel, s.z));
    float vis = (lit * 0.25) * smoothstep(0.02, 0.14, ndl);
    return 1.0 - uShadow * (1.0 - vis);
}

// Light brighter than the picture can show keeps the painted hue: a pale blue street under the noon
// sun stays blue and does not run into white.
vec3 hold_hue(vec3 c) {
    float most = max(c.r, max(c.g, c.b));
    return most > 1.0 ? mix(min(c, vec3(1.0)), c / most, 0.8) : c;
}

// The energy attacks (src/render/EnergyShow.h) light what is round them, each along its line.
uniform int uBlazes;
uniform vec4 uBlazeA[8];  // xyz, w = reach
uniform vec4 uBlazeB[8];
uniform vec3 uBlazeColour[8];

vec3 blaze_light(vec3 N) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 8; ++i) {
        if (i >= uBlazes) break;
        vec3 a = uBlazeA[i].xyz, line = uBlazeB[i].xyz - a;
        float t = clamp(dot(vWorld - a, line) / max(dot(line, line), 1e-4), 0.0, 1.0);
        vec3 to_l = a + line * t - vWorld;
        float x2 = dot(to_l, to_l) / (uBlazeA[i].w * uBlazeA[i].w);
        if (x2 >= 1.0) continue;
        float ndl = clamp(dot(N, normalize(to_l + vec3(0.0, 1e-3, 0.0))) * 0.7 + 0.3, 0.1, 1.0);
        // Flames round a body light it from outside, though their light stands within it.
        ndl = mix(0.85, ndl, smoothstep(8.0, 22.0, length(to_l)));
        sum += uBlazeColour[i] * ((1.0 - x2) * (1.0 - x2) * ndl);
    }
    return sum;
}

vec3 window_spill(vec3 N) {
    if (uPointCount <= 0) return vec3(0.0);
    vec3 sum = vec3(0.0);
    vec3 warm = vec3(1.0, 0.72, 0.34);
    for (int i = 0; i < 12; ++i) {
        if (i >= uPointCount) break;
        vec3 to_l = uPointPos[i].xyz - vWorld;
        float dist2 = dot(to_l, to_l);
        float rad = uPointPos[i].w;
        if (dist2 >= rad * rad) continue;
        vec3 L = to_l * inversesqrt(max(dist2, 1e-6));
        // A soft, wide pool: full by the glass, easing out to nothing at the
        // radius, so the lamplight lies on the ground in front of the window.
        float x2 = dist2 / (rad * rad);
        float atten = (1.0 - x2) * (1.0 - x2);
        // Light leaves through the glass: strongest out and down in front of
        // the window, faint to its sides, hardly any behind its wall.
        float front = mix(0.10, 1.0, smoothstep(-0.25, 0.65, dot(-L, uPointDir[i].xyz)));
        float ndl = clamp(dot(N, L) * 0.65 + 0.35, 0.15, 1.0);
        sum += warm * (atten * front * ndl * uPointDir[i].w);
    }
    return sum;
}

// The player behind a cliff: his middle in render space, and w the radius in px
// of the hole that opens round him in what stands before him (0: he is in the
// open). Nothing at or below uRevealFloor goes, so the ground he walks on stays.
uniform vec4 uReveal;
uniform float uRevealFloor;

// How far off that hole's middle a fragment looks to be from the eye, 1 at its edge.
float reveal_beside(out float before) {
    vec3 to_him = uReveal.xyz - uCamera;
    float dist = length(to_him);
    vec3 way = to_him / dist;
    vec3 p = vWorld - uCamera;
    float along = dot(p, way);
    before = dist - along;
    return length(p - way * along) * dist / max(along, 1.0) / uReveal.w;
}
float reveal_visibility() {
    float before;
    float beside = reveal_beside(before);
    if (before <= 6.0 || vWorld.y <= uRevealFloor) return 1.0;
    return smoothstep(0.55, 1.0, beside);
}

out vec4 fragColor;

void main() {
    int bayer[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
    float threshold = (float(bayer[(int(gl_FragCoord.y) & 3) * 4 + (int(gl_FragCoord.x) & 3)]) + 0.5) / 16.0;
    // What lies inside a cliff is seen through that hole alone, wherever the cliff is not.
    float shade = abs(vShade);
    if (vShade < 0.0) {
        float before;
        if (uReveal.w <= 0.0 || smoothstep(0.55, 1.0, reveal_beside(before)) >= threshold) discard;
        if (before > 6.0 && vWorld.y > uRevealFloor) discard;  // before him it opens like all else
        if (shade > 0.9) {  // kInsideShade: nothing but dark
            fragColor = vec4(0.065, 0.045, 0.035, 1.0);
            return;
        }
    }
    // Bit 4096 marks vertical faces of stood outdoor buildings (their glass
    // spills point lights, found CPU-side). Below that: >= 2048 solid rock, >= 1024 opaque ground,
    // < 1024 alpha-tested decoration.
    float layer = floor(vLayer + 0.5);
    bool pool = layer >= 8192.0;
    if (pool) layer -= 8192.0;
    float building = floor(layer / 4096.0);
    layer -= building * 4096.0;
    float mode = floor(layer / 1024.0);
    layer -= mode * 1024.0;
    vec4 texel = texture(uTiles, vec3(vUV, layer));
    if (mode == 1.0) {
        texel.rgb = mix(uBackdrop, texel.rgb, texel.a);
    } else if (mode == 0.0 && texel.a < uAlphaCutoff) {
        discard;
    }
    float d = length(vWorld - uCamera);
    float fog = clamp((uFogFar - d) / max(uFogFar - uFogNear, 1.0), 0.0, 1.0);
    fog = fog * fog * (3.0 - 2.0 * fog);
    float fade = clamp(vFade, 0.0, 1.0);
    if (uDither > 0.5 && fade < 1.0) {
        if (fade * fade * (3.0 - 2.0 * fade) < threshold) discard;
        fog *= 0.5 + 0.5 * fade;
    } else {
        fog *= fade * fade * (3.0 - 2.0 * fade);
    }
    if (uNearFade.y > 0.0 && uLight.x < 0.0) {
        float near_vis = smoothstep(uNearFade.x, uNearFade.y, d);
        if (uNearFade.z > -1e4) {
            near_vis = max(near_vis, 1.0 - smoothstep(uNearFade.z, uNearFade.z + 8.0, vWorld.y));
        }
        if (near_vis < threshold) discard;
    }
    if (uReveal.w > 0.0 && reveal_visibility() < threshold) discard;
    if (uLight.x >= 0.0) {
        if (pool) {
            // The same bright streak flashes on every repeated tile. Spread
            // the crest across the pool in world space, even as the ring scrolls.
            vec2 p = (vWorld + uWorldOrigin).xz;
            float a = sin(dot(p, vec2(0.115, 0.37)) - 1.7 * uGlowTime);
            float b = sin(dot(p, vec2(-0.19, 0.22)) + 1.13 * uGlowTime + 0.55 * a);
            float crest = smoothstep(0.88, 1.95, a + b);
            float glint = smoothstep(0.65, 0.98, texel.r);
            texel.rgb = mix(texel.rgb, vec3(0.29, 0.82, 0.88), glint * (0.62 - 0.45 * crest));
            texel.rgb += vec3(0.15, 0.10, 0.07) * crest + 0.026 * (a + b);
        }
        vec3 lt = (uPalScale.x < -0.5) ? texel.rgb : (texel.rgb * uPalScale + uPalBias);
        fragColor = vec4(sky_fog() * (1.0 - fog) * (1.0 - uLight.y) + lt * uLightTint * (uLight.x * fog), 1.0);
        return;
    }
    if (uOutdoors < 0.5) {
        vec3 base_in = (uPalScale.x < -0.5) ? (texel.rgb - uPalBias) : (texel.rgb * uPalScale);
        fragColor = vec4(mix(sky_fog(), base_in * (shade * sun_light_simple()) + uPalBias, fog), 1.0);
        return;
    }

    vec3 gN = cross(dFdx(vWorld), dFdy(vWorld));
    float nl = dot(gN, gN);
    vec3 N = (nl > 1e-10) ? gN * inversesqrt(nl) : vec3(0.0, 1.0, 0.0);

    float ndl = dot(N, uLightDir);
    float wrap = clamp((ndl + 0.45) / 1.45, 0.0, 1.0);
    float diff = mix(0.08, 1.0, wrap * wrap * (3.0 - 2.0 * wrap));
    float hemi = clamp(N.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 ambient = mix(uGroundColor, uSkyColor, hemi);
    float shad = sun_light(N);
    float ao = (N.y > 0.5) ? shade : mix(1.0, shade, 0.55);

    vec3 base = (uPalScale.x < -0.5) ? max(texel.rgb - uPalBias, vec3(0.0)) : (texel.rgb * uPalScale);
    vec3 lit = base * ((ambient + uSunColor * (diff * shad)) * ao + window_spill(N) + blaze_light(N));
    if (building > 0.5 && uWindowGlow > 0.001) {
        // The same blue/cyan glass test that places the spill lights
        // (RendererFrame.cpp), softened at its edges: lit rooms behind the
        // panes, so the light visibly comes from the windows.
        vec3 c = texel.rgb;
        float lum = dot(c, vec3(0.299, 0.587, 0.114));
        float glass = smoothstep(0.12, 0.22, c.b - c.r) * smoothstep(0.05, 0.13, c.b - c.g) *
                      smoothstep(0.30, 0.38, c.b) * smoothstep(0.18, 0.26, lum);
        // Warm lamplight keeping the pane art's highlights, as bright as
        // the room's lamp: a room turned low shows its dark glass again.
        float lamp = window_lamp(vWorld + uWorldOrigin);
        vec3 emit = mix(c, vec3(1.0, 0.78, 0.42), 0.62) * (0.80 + 0.45 * lum) * (0.35 + 0.65 * lamp);
        lit = mix(lit, emit, clamp(glass * uWindowGlow * min(lamp * 1.25, 1.0), 0.0, 1.0));
    }

    fragColor = vec4(mix(sky_fog(), hold_hue(lit) + uPalBias, fog), 1.0);
}
