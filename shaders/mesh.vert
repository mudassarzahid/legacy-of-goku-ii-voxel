#version 150

// Actors, contact shadows and the 2D overlay. Positions are in render space
// (world pixels minus the terrain window's origin).
in vec3 aPos;
in vec2 aUV;
in float aShade;

uniform mat4 uViewProj;
uniform vec3 uOffset;
// Where the copies of a model drawn together stand; the first is 0 for one alone.
uniform vec3 uMany[128];
// Sine and cosine of a turn round the model's own upright axis.
uniform vec2 uTurn;
uniform vec3 uEye;
// World px the depth test treats the geometry as closer to the eye than it
// is; the picture does not move. On the GBA a sprite is drawn over the rock
// its collision box merely touches, so actors win against terrain within
// this distance and are still hidden by anything clearly in front of them.
uniform float uDepthBias;
// Stitched-neighbour clip bounds (FieldAreas NeighborLink::clip_lo/hi): x range
// and art-row range (z - uClipLean * y). Disabled when uClip.x >= uClip.y.
uniform vec4 uClip;
uniform float uClipLean;

// His own body before his eyes (Renderer::draw_own_body): leaned with the look, and of the model
// only what reaches out before the chest and is below the neck. xy: its front, z: px before its
// middle, w: px over its feet; off while w is 0.
uniform mat3 uLean = mat3(1.0);
uniform vec4 uReach;

out vec2 vUV;
out float vShade;
out vec3 vWorld;

vec3 turned(vec3 p) { return vec3(p.x * uTurn.y + p.z * uTurn.x, p.y, p.z * uTurn.y - p.x * uTurn.x); }

void main() {
    vec3 worldPos = uLean * turned(aPos) + uOffset + uMany[gl_InstanceID];
    vWorld = worldPos;
    vUV = aUV;
    vShade = aShade;
    vec4 clip = uViewProj * vec4(worldPos, 1.0);
    if (uDepthBias > 0.0) {
        vec4 nearer = uViewProj * vec4(worldPos + normalize(uEye - worldPos) * uDepthBias, 1.0);
        clip.z = nearer.z / nearer.w * clip.w;
    }
    gl_Position = clip;
    if (uClip.x < uClip.y) {
        float row = worldPos.z - uClipLean * worldPos.y;
        gl_ClipDistance[0] = worldPos.x - uClip.x;
        gl_ClipDistance[1] = uClip.y - worldPos.x;
        gl_ClipDistance[2] = row - uClip.z;
        gl_ClipDistance[3] = uClip.w - row;
    } else if (uReach.w > 0.0) {
        gl_ClipDistance[0] = dot(aPos.xz, uReach.xy) - uReach.z;
        gl_ClipDistance[1] = uReach.w - aPos.y;
        gl_ClipDistance[2] = 1.0;
        gl_ClipDistance[3] = 1.0;
    } else {
        gl_ClipDistance[0] = 1.0;
        gl_ClipDistance[1] = 1.0;
        gl_ClipDistance[2] = 1.0;
        gl_ClipDistance[3] = 1.0;
    }
}
