#version 150

in float vFade;

void main() {
    // A tree dissolving at the frontier of the known world stops casting
    // when most of it is gone.
    if (vFade < 0.5) discard;
}
