#version 150

// Shadow casters (the trees) into the sun's depth map. Positions are world
// px; uOffset moves them into render space.
in vec3 aPos;
in float aFade;

uniform mat4 uViewProj;
uniform vec3 uOffset;
uniform vec3 uMany[128];  // see mesh.vert
// Sine and cosine of a turn round the model's own upright axis.
uniform vec2 uTurn;
// A tree model's frontier fade (its vertices are built opaque and uploaded
// once; the fade moves with the explored map). 1 for the terrain.
uniform float uFade;

out float vFade;

vec3 turned(vec3 p) { return vec3(p.x * uTurn.y + p.z * uTurn.x, p.y, p.z * uTurn.y - p.x * uTurn.x); }

void main() {
    vFade = aFade * uFade;
    gl_Position = uViewProj * vec4(turned(aPos) + uOffset + uMany[gl_InstanceID], 1.0);
}
