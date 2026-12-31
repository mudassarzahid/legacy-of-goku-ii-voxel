#version 150

in vec2 vUV;
in float vShade;
in vec3 vWorld;

uniform sampler2D uTex;
uniform vec3 uCamera;
uniform vec3 uFogColor;
uniform vec3 uFogZenith;  // fog above eye level takes the sky behind it (sky.frag's gradient)

vec3 sky_fog() {
    float up = max(normalize(vWorld - uCamera).y, 0.0);
    return mix(uFogColor, uFogZenith, pow(clamp(up / 0.28, 0.0, 1.0), 0.78));
}
uniform float uFogDensity;   // 0 disables fog (2D overlay)
uniform float uFogNear;
uniform float uFogFar;
uniform float uAlphaCutoff;
uniform float uAlpha;
uniform float uFade;
uniform vec3 uNearFade;       // (near_lo, near_hi, min_y): dither foreground geometry near a low-pitch lens
uniform vec3 uPalScale;       // active GBA palette fade scale (1 when unfaded)
uniform vec3 uPalBias;        // active GBA palette fade bias (0 when unfaded)

uniform mat4 uShadowMatrix;
uniform sampler2DShadow uShadowMap;
uniform float uShadow;
uniform float uShadowBias;

// 0: unlit (HUD overlay, contact shadows, glowing blended effects);
// 1: dynamic hemisphere + sun/moon + shadow + window glow lighting.
uniform int uLitMode;
uniform vec3 uLightDir;
uniform vec3 uSunColor;
uniform vec3 uSkyColor;
uniform vec3 uGroundColor;
uniform float uWindowGlow;
// The prop's own windows: render-space glass centre xyz, w = its lamp level
// (src/render/WindowLamp.h). A pane takes the lamp of the window it is
// nearest, shading over a few px into the next where one long pane was split
// into two lights, rather than being cut where they meet.
uniform int uWinCount;
uniform vec4 uWinSrc[16];

float pane_lamp() {
    if (uWinCount <= 0) return 1.0;
    float dist[16];
    float best = 1e20;
    for (int i = 0; i < 16; ++i) {
        if (i >= uWinCount) break;
        dist[i] = length(uWinSrc[i].xyz - vWorld);
        best = min(best, dist[i]);
    }
    float sum = 0.0, wsum = 0.0;
    for (int i = 0; i < 16; ++i) {
        if (i >= uWinCount) break;
        float w = exp(-(dist[i] - best) / 3.0);
        sum += w * uWinSrc[i].w;
        wsum += w;
    }
    return sum / wsum;
}

uniform int uPointCount;
uniform vec4 uPointPos[12];
uniform vec4 uPointDir[12];

float sun_light(vec3 N) {
    if (uShadow <= 0.0) return 1.0;
    float ndl = dot(N, uLightDir);
    if (ndl <= 0.02) return 1.0 - uShadow;
    float slope = clamp(1.0 - ndl, 0.0, 1.0);
    vec3 sp = vWorld + N * (uShadowBias * (0.85 + 0.65 * slope)) + uLightDir * (uShadowBias * 0.65);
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

float reveal_visibility() {
    vec3 to_him = uReveal.xyz - uCamera;
    float dist = length(to_him);
    vec3 way = to_him / dist;
    vec3 p = vWorld - uCamera;
    float along = dot(p, way);
    if (along >= dist - 6.0 || vWorld.y <= uRevealFloor) return 1.0;
    float beside = length(p - way * along) * dist / max(along, 1.0);  // as it looks from the eye
    return smoothstep(0.55, 1.0, beside / uReveal.w);
}

out vec4 fragColor;

void main() {
    vec4 texel = texture(uTex, vUV);
    if (texel.a < uAlphaCutoff) discard;
    float fade = clamp(uFade, 0.0, 1.0);
    if (fade < 1.0 || uNearFade.y > 0.0 || uReveal.w > 0.0) {
        int bayer[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
        float threshold = (float(bayer[(int(gl_FragCoord.y) & 3) * 4 + (int(gl_FragCoord.x) & 3)]) + 0.5) / 16.0;
        if (uNearFade.y > 0.0) {
            float near_vis = smoothstep(uNearFade.x, uNearFade.y, length(vWorld - uCamera));
            if (uNearFade.z > -1e4) {
                near_vis = max(near_vis, 1.0 - smoothstep(uNearFade.z, uNearFade.z + 8.0, vWorld.y));
            }
            if (near_vis < threshold) discard;
        }
        if (fade < 1.0 && fade * fade * (3.0 - 2.0 * fade) < threshold) discard;
        if (uReveal.w > 0.0 && reveal_visibility() < threshold) discard;
    }
    float fog = 1.0;
    if (uFogDensity > 0.0) {
        float d = length(vWorld - uCamera);
        fog = clamp((uFogFar - d) / max(uFogFar - uFogNear, 1.0), 0.0, 1.0);
        fog = fog * fog * (3.0 - 2.0 * fog);
        if (fade < 1.0) fog *= 0.5 + 0.5 * fade;
    }
    vec3 lit;
    if (uLitMode == 0) {
        lit = texel.rgb * vShade;
    } else {
        vec3 gN = cross(dFdx(vWorld), dFdy(vWorld));
        float nl = dot(gN, gN);
        vec3 N = (nl > 1e-10) ? gN * inversesqrt(nl) : vec3(0.0, 1.0, 0.0);
        float ndl = dot(N, uLightDir);
        float wrap = clamp((ndl + 0.45) / 1.45, 0.0, 1.0);
        float diff = mix(0.08, 1.0, wrap * wrap * (3.0 - 2.0 * wrap));
        float hemi = clamp(N.y * 0.5 + 0.5, 0.0, 1.0);
        vec3 ambient = mix(uGroundColor, uSkyColor, hemi);
        float shad = sun_light(N);
        lit = texel.rgb * ((ambient + uSunColor * (diff * shad)) * vShade + window_spill(N) + blaze_light(N));
        if (uWindowGlow > 0.001) {
            vec4 emit = texture(uTex, vec2(vUV.x, 0.75));
            if (emit.a > 0.0) {
                // As bright as the room's lamp: a room turned low shows dark glass again.
                float lamp = pane_lamp();
                float g = emit.a * uWindowGlow * min(lamp * 1.25, 1.0);
                lit = mix(lit, emit.rgb * (1.18 * (0.35 + 0.65 * lamp)), g);
            }
        }
    }
    lit = hold_hue(lit) * uPalScale + uPalBias;
    fragColor = vec4(mix(sky_fog(), lit, clamp(fog, 0.0, 1.0)), texel.a * uAlpha);
}
