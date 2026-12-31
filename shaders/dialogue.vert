#version 150

// Modernized Legacy of Goku II dialogue box & portrait panel.
// aPos.xy is in GBA screen space (0..240, 0..160); aUV is panel-local GBA px
// (extending past [0, uSize] into the outer drop-shadow padding).
in vec3 aPos;
in vec2 aUV;
in float aShade;

uniform mat4 uViewProj;

out vec2 vLocal;

void main() {
    vLocal = aUV;
    gl_Position = uViewProj * vec4(aPos.xy, 0.0, 1.0);
}
