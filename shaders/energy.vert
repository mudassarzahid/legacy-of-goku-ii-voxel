#version 150

// The energy attacks (src/render/EnergyShow.h), in world px; uShift takes them to render space.
in vec3 aPos;
in vec3 aNormal;
in vec4 aStreak;  // along px, around turns, kind, power
in vec4 aColour;
in vec3 aCore;
in vec3 aAxis;

uniform mat4 uViewProj;
uniform vec3 uShift;

out vec3 vWorld;
out vec3 vNormal;
out vec4 vStreak;
out vec4 vColour;
out vec3 vCore;
out vec3 vAxis;

void main() {
    vWorld = aPos + uShift;
    vNormal = aNormal;
    vStreak = aStreak;
    vColour = aColour;
    vCore = aCore;
    vAxis = aAxis;
    gl_Position = uViewProj * vec4(vWorld, 1.0);
}
