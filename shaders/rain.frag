#version 150

// What falls or blows through the air, depth-tested against the world: slanted drops,
// grains of sand, flakes of snow (RendererWeather.cpp).
in vec2 vUV;
in float vShade;
in vec3 vWorld;

uniform vec3 uCamera;
uniform vec3 uStreakColor;
uniform vec3 uGlint;
uniform float uFlake;
uniform float uFogNear;
uniform float uFogFar;

out vec4 fragColor;

// The game's flakes: a star of six arms, drawn in 9 x 9 dots.
float flake() {
    vec2 p = abs(floor(vUV * 9.0) - 4.0);
    float cross_ = min(p.x, p.y) < 0.5 ? 1.0 : 0.0;
    float diagonal = abs(p.x - p.y) < 0.5 && p.x < 3.5 ? 1.0 : 0.0;
    float tips = (p.x > 2.5 && p.x < 3.5 && p.y < 1.5) || (p.y > 2.5 && p.y < 3.5 && p.x < 1.5) ? 1.0 : 0.0;
    return max(cross_, max(diagonal, tips));
}

void main() {
    float d = length(vWorld - uCamera);
    float dist_fade = clamp((uFogFar * 1.05 - d) / max(uFogFar - uFogNear * 0.5, 1.0), 0.0, 1.0);
    float near_fade = smoothstep(20.0, 56.0, d);
    float across = 1.0 - abs(vUV.x * 2.0 - 1.0);
    across = across * across;
    float shape = uFlake > 0.5 ? flake()
                               : across * smoothstep(0.0, 0.20, vUV.y) * smoothstep(1.0, 0.55, vUV.y);
    float alpha = shape * vShade * dist_fade * near_fade;
    if (alpha < 0.02) discard;
    // A flake's arms end in blue: white alone would be lost over snow.
    float glint = uFlake > 0.5 ? smoothstep(0.35, 0.95, length(vUV * 2.0 - 1.0)) : 0.35 + 0.45 * across * vUV.y;
    fragColor = vec4(mix(uStreakColor, uGlint, glint), alpha);
}
