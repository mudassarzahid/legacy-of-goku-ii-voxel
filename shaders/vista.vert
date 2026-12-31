#version 150

in vec3 aPos;
in vec2 aUV;
in float aShade;
uniform mat4 uViewProj;
uniform vec3 uOrigin, uEye, uLightDir, uSunColor, uSkyColor, uGroundColor;
uniform vec3 uHorizon, uZenith, uPalScale, uPalBias;
uniform float uWindowGlow;
uniform vec2 uCenter;
out vec3 vLight, vHaze, vWorld;
out vec2 vRelief;
flat out int vKind;

void main() {
    vec3 p = aPos - uOrigin;
    gl_Position = uViewProj * vec4(p, 1.0);
    vWorld = aPos - vec3(uCenter.x, 0, uCenter.y);
    vKind = max(0, -int(aUV.x));
    vRelief = vec2(aUV.y, aShade);
    vec3 lit = uSkyColor + uSunColor;
    if (vKind == 0) {
        // Buildings keep their packed RGB, face lighting and window glow.
        int rgb = int(aUV.x);
        vec3 paint = vec3(rgb >> 16, (rgb >> 8) & 255, rgb & 255) / 255.0;
        vec3 normal = vec3(0, 1, 0);
        if (aUV.y != 0.0) {
            float s = sign(aUV.y);
            normal = abs(aUV.y) == 1.0 ? vec3(s,0,0) : vec3(0,0,s);
        }
        float light = smoothstep(-0.45, 1.0, dot(normal, uLightDir));
        vec3 ambient = mix(uGroundColor, uSkyColor, 0.5 + 0.5 * normal.y);
        lit = paint * abs(aShade) * (ambient + uSunColor * (0.10 + light * 0.90));
        if (aShade < 0.0) lit = mix(lit, vec3(1.0, 0.81, 0.42), uWindowGlow * abs(aShade));
    }
    vec3 ray = p - uEye;
    float d = length(ray);
    float up = clamp(ray.y / max(0.28 * d, 1.0), 0.0, 1.0);
    vec3 fog = mix(uHorizon, uZenith, pow(up, 0.78));
    // The canyon's walls stay warm for longer: the game paints them without any.
    float haze = vKind == 1 ? 0.92 * smoothstep(460.0, 2300.0, d) : smoothstep(310.0, 2110.0, d);
    vHaze = fog * haze * uPalScale + uPalBias;
    vLight = lit * (1.0 - haze) * uPalScale;
}
