#!/usr/bin/env bash
# Builds the macOS package (Apple Silicon, macOS 13.3 or later): dist/LegacyOfGokuIIVoxel-<version>-macos-arm64.zip
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

BUILD="$ROOT/build-macos"
PACKAGE="$BUILD/stage/LegacyOfGokuIIVoxel-$VERSION-macos-arm64"
APP="$PACKAGE/Legacy of Goku II Voxel.app"
export MACOSX_DEPLOYMENT_TARGET=13.3

SDL_SOURCE="$(fetch "$SDL_URL/SDL2-$SDL.tar.gz" 5f5993c530f084535c65a6879e9b26ad441169b3e25d789d83287040a9ca5165)/SDL2-$SDL"
if [[ ! -f "$BUILD/sdl/lib/libSDL2.a" ]]; then
    cmake -S "$SDL_SOURCE" -B "$BUILD/sdl-build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSDL_SHARED=OFF -DSDL_TEST=OFF \
        -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_INSTALL_PREFIX="$BUILD/sdl" > /dev/null
    cmake --build "$BUILD/sdl-build" --target install --parallel "$JOBS" > /dev/null
fi
build "$BUILD/app" -DCMAKE_OSX_ARCHITECTURES=arm64 -DSDL2_DIR="$BUILD/sdl/lib/cmake/SDL2"

if otool -L "$BUILD/app/log2v" | tail -n +2 | grep -vE '^\s*(/System/Library|/usr/lib)/'; then
    echo "package: the program needs a library that macOS does not have" >&2
    exit 1
fi
rm -rf "$BUILD/stage"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BUILD/app/log2v" "$APP/Contents/MacOS/log2v"
python3 "$ROOT/tools/package/make_icon.py" --iconset "$BUILD/AppIcon.iconset"
iconutil -c icns "$BUILD/AppIcon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"
sed "s/@VERSION@/$VERSION/g" "$ROOT/tools/package/Info.plist" > "$APP/Contents/Info.plist"
add_files "$APP/Contents/Resources/assets" "$PACKAGE" "$SDL_SOURCE/LICENSE.txt"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
pack "$PACKAGE"
