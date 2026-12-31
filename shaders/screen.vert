#version 150

in vec3 aPos;
in vec2 aUV;
in float aShade;
uniform mat4 uTransform;
uniform int uMode;
out vec2 vUV;
out float vShade;

void main() {
    vUV = aUV;
    vShade = aShade;
    gl_Position = uMode == 2 ? uTransform * vec4(aPos, 1.0) : vec4(aPos, 1.0);
}
