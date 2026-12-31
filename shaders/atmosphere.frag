#version 150

// Full-screen atmospheric blend (BLDCNT EVA/EVB) with glBlendFunc(GL_ONE, GL_SRC_ALPHA):
// darkens via alpha = EVB * vignette and adds rgb = colour * EVA in one pass.
// Sandstorm dust renders in two height banks (upper twice as large/fast), fading with distance.
in vec2 vUV;

uniform vec3 uBaseColor;
uniform float uEva;
uniform float uEvb;
uniform float uVignette;
uniform float uDust;       // 0: none; else how bright the day makes it
uniform sampler2D uPattern;
uniform vec2 uShift;       // world px of the render origin, less what the dust has moved
uniform vec3 uEye;         // over the ground he stands on
uniform vec3 uForward;
uniform vec3 uRight;       // to the edge of the view
uniform vec3 uUp;

out vec4 fragColor;

vec3 bank(vec3 ray, float height, float size, float pace) {
    float t = (height - uEye.y) / (abs(ray.y) < 1e-4 ? 1e-4 : ray.y);
    if (t <= 0.0) return uBaseColor;
    vec2 at = (uEye.xz + ray.xz * t) / size + uShift * pace / 256.0;
    // Softer than the picture's own dots, which stand for the tones between.
    vec3 dust = textureLod(uPattern, at, 2.5).rgb * uDust;
    return mix(uBaseColor, dust, exp(-t / 520.0));
}

void main() {
    vec2 p = (vUV - 0.5) * vec2(1.35, 1.15);
    float vig = 1.0 - uVignette * smoothstep(0.32, 1.08, length(p));
    float keep = clamp(uEvb * vig, 0.0, 1.0);
    vec3 color = uBaseColor;
    if (uDust > 0.0) {
        vec2 s = vUV * 2.0 - 1.0;
        vec3 ray = normalize(uForward + uRight * s.x + uUp * s.y);
        color = 0.5 * (bank(ray, 14.0, 256.0, 1.0) + bank(ray, 70.0, 512.0, 1.0));
        color += (color - uBaseColor) * 1.3;
    }
    vec3 add = max(color, 0.0) * uEva * mix(0.82, 1.0, vig);
    fragColor = vec4(add, keep);
}
