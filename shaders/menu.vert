#version 150

// The pause menu's canvas: quads in GBA px, y down (src/render/MenuCanvas.h), plus 3D title arena
// geometry (kArena / kShadow / kFloorGlow) projected with uArenaProj.
in vec2 aPos;
in vec2 aLocal;   // where in the shape, in the units its kind counts in
in vec2 aSize;
in vec4 aParam;
in vec4 aInk;
in vec4 aEdge;
in float aKind;

uniform vec4 uView;        // GBA px -> clip space: scale, offset
uniform mat4 uArenaProj;   // 3D title arena world px -> clip space

out vec2 vLocal;
out vec2 vFloor;
flat out vec2 vSize;
flat out vec4 vParam;
flat out vec4 vInk;
flat out vec4 vEdge;
flat out int vKind;

const int kArena = 14, kShadow = 15, kFloorGlow = 17;

void main() {
    vLocal = aLocal;
    vFloor = aPos;
    vSize = aSize;
    vParam = aParam;
    vInk = aInk;
    vEdge = aEdge;
    vKind = int(aKind + 0.5);
    if (vKind == kArena || vKind == kShadow || vKind == kFloorGlow) {
        gl_Position = uArenaProj * vec4(aParam.xyz, 1.0);
    } else {
        gl_Position = vec4(aPos * uView.xy + uView.zw, 0.0, 1.0);
    }
}
