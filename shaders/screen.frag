#version 150

in vec2 vUV;
in float vShade;
uniform sampler2D uTex;
uniform int uMode;
uniform vec3 uScale;  // how far the palette has faded, for a model
uniform vec3 uBias;
out vec4 fragColor;

void main() {
    vec4 c = texture(uTex, vUV);
    if (uMode == 2) c.rgb = c.rgb * vShade * uScale + uBias;
    fragColor = c;
}
