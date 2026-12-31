#version 150

// Voxel terrain. Positions are in render space (world pixels minus the
// terrain window's origin), so floats stay small; the trees' models are in
// world px and uOffset takes them there.
in vec3 aPos;
in vec2 aUV;
in float aShade;
in float aLayer;
in float aFade;

uniform mat4 uViewProj;
uniform vec3 uOffset;
// A tree model's frontier fade (its vertices are built opaque and uploaded
// once; the fade moves with the explored map). 1 for the terrain.
uniform float uFade;
// Stitched-neighbour clip bounds (FieldAreas NeighborLink::clip_lo/hi): x range
// and art-row range (z - uClipLean * y). Disabled when uClip.x >= uClip.y.
uniform vec4 uClip;
uniform float uClipLean;

out vec2 vUV;
out float vShade;
flat out float vLayer;
out float vFade;
out vec3 vWorld;

void main() {
    vWorld = aPos + uOffset;
    vUV = aUV;
    vShade = aShade;
    vLayer = aLayer;
    vFade = aFade * uFade;
    gl_Position = uViewProj * vec4(vWorld, 1.0);
    if (uClip.x < uClip.y) {
        float row = vWorld.z - uClipLean * vWorld.y;
        gl_ClipDistance[0] = vWorld.x - uClip.x;
        gl_ClipDistance[1] = uClip.y - vWorld.x;
        gl_ClipDistance[2] = row - uClip.z;
        gl_ClipDistance[3] = uClip.w - row;
    } else {
        gl_ClipDistance[0] = 1.0;
        gl_ClipDistance[1] = 1.0;
        gl_ClipDistance[2] = 1.0;
        gl_ClipDistance[3] = 1.0;
    }
}
