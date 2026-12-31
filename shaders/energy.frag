#version 150

// Light that has a body: hot cores, the glow round them, chips and flames. Colours leave
// multiplied by their cover, so one blend both adds light and hides what is behind it.
in vec3 vWorld;
in vec3 vNormal;
in vec4 vStreak;
in vec4 vColour;
in vec3 vCore;
in vec3 vAxis;

uniform vec3 uCamera;
uniform float uTime;      // frames
uniform vec3 uPalScale;   // the game's own fades
uniform vec3 uPalBias;

out vec4 fragColor;

const float kGlow = 1.0, kChip = 2.0, kFlame = 3.0, kVoxel = 4.0;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p, float wide) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    vec2 a = vec2(mod(i.x, wide), i.y), b = vec2(mod(i.x + 1.0, wide), i.y);
    return mix(mix(hash(a), hash(b), f.x), mix(hash(a + vec2(0.0, 1.0)), hash(b + vec2(0.0, 1.0)), f.x), f.y);
}

void main() {
    float kind = floor(vStreak.z + 0.5);
    vec3 n = normalize(vNormal);
    // 1 where the body faces the eye, 0 at its rim: how deep the look goes through it.
    vec3 eye = normalize(uCamera - vWorld);
    float down = abs(dot(eye, vAxis));  // a look along a beam, out of the eyes of who fires it
    eye = normalize(eye - vAxis * dot(eye, vAxis) + n * 1e-4);
    float facing = dot(n, eye);
    float deep = abs(facing);
    // Streaks run along it in steps of the picture's own pixels.
    float along = floor(vStreak.x * 1.5) / 1.5;
    float streak = noise(vec2(floor(vStreak.y * 24.0) / 3.0, along * 0.22 - uTime * 0.34), 8.0);
    vec3 colour;
    float cover;
    // Of a glow only its far half is drawn: it shows round the hot core, never over it, and an eye
    // inside it sees it too.
    if (kind == kGlow && facing > 0.0) discard;
    if (kind == kChip) {
        colour = vColour.rgb * (0.85 + 0.3 * n.y) + 0.12;
        cover = 1.0;
    } else if (kind == kVoxel) {
        // Flat-coloured voxel cube with crisp directional face contrast and no smooth shading.
        float face = clamp(0.88 + 0.15 * n.y + 0.05 * n.x + 0.04 * n.z, 0.72, 1.05);
        colour = vColour.rgb * face;
        cover = 1.0;
    } else if (kind == kFlame) {
        // Tongues that part from each other higher up; soft at the outline, thin before the body.
        float up = clamp(vStreak.x / 44.0, 0.0, 1.0);
        float turn = floor(vStreak.y * 48.0) / 48.0;
        float sway = 0.06 * sin(along * 0.21 - uTime * 0.17);
        float tongues = noise(vec2((turn + sway) * 9.0, along * 0.055 - uTime * 0.085), 9.0) * 0.62 +
                        noise(vec2((turn - sway) * 18.0, along * 0.13 - uTime * 0.16), 18.0) * 0.38;
        float body = smoothstep(0.02 + 0.62 * up, 0.30 + 0.62 * up, tongues);
        float rim = smoothstep(0.0, 0.30, deep) * (0.20 + 0.80 * pow(1.0 - deep, 1.1));
        float a = vColour.a * body * rim;
        colour = mix(vColour.rgb, vCore, smoothstep(0.10, 0.45, tongues - 0.62 * up) * 0.6) * a * 1.35;
        cover = a * 0.60;
    } else if (kind == kGlow) {
        float a = min(1.0, 1.7 * vColour.a * pow(deep, vStreak.w) * (0.78 + 0.44 * streak) * (1.0 - 0.75 * down * down * down));
        colour = mix(vColour.rgb, vCore, 0.35 * a * a) * a;
        cover = a * 0.62;
    } else {
        // vStreak.w: how hot it still is; what burns out shows its colour, darker at the rim.
        float lit = deep + (streak - 0.5) * 0.5 + vStreak.w - 1.0;
        float burnt = clamp(1.0 - vStreak.w, 0.0, 1.0);
        colour = mix(vColour.rgb * (1.0 - 0.55 * burnt * (1.0 - smoothstep(-0.45, 0.25, lit))), vCore, smoothstep(0.35, 0.85, lit));
        cover = 1.0;
    }
    fragColor = vec4(colour * uPalScale + uPalBias * cover, cover);
}
