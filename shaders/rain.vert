#version 150

in vec3 aPos;
in vec2 aUV;
in float aShade;

uniform mat4 uViewProj;

out vec2 vUV;
out float vShade;
out vec3 vWorld;

void main() {
    vUV = aUV;
    vShade = aShade;
    vWorld = aPos;
    gl_Position = uViewProj * vec4(aPos, 1.0);
}
