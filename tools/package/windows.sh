#!/usr/bin/env bash
# Cross-builds the Windows package (64-bit) on macOS or Linux: dist/LegacyOfGokuIIVoxel-<version>-windows-x64.zip
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

BUILD="$ROOT/build-windows"
PACKAGE="$BUILD/stage/LegacyOfGokuIIVoxel-$VERSION-windows-x64"

MINGW=20261215
if [[ "$(uname)" == Darwin ]]; then
    MINGW_HOST=macos-universal MINGW_SUM=b4351e7d29b9b0a706802a29e9006b0c617e06608d8d781d521d463c783bf46c
else
    MINGW_HOST=ubuntu-22.04-x86_64 MINGW_SUM=7f4e94c4c3a22644d55d161c15c3c0cb4aae2373a83af87e460bb8c0af7058be
fi
MINGW_NAME="llvm-mingw-$MINGW-ucrt-$MINGW_HOST"
MINGW_ROOT="$(fetch "https://github.com/mstorsjo/llvm-mingw/releases/download/$MINGW/$MINGW_NAME.tar.xz" "$MINGW_SUM")/$MINGW_NAME"
SDL_ROOT="$(fetch "$SDL_URL/SDL2-devel-$SDL-mingw.tar.gz" 83a5d74012311edc3c0d40ea6faecbe57ad692aa033fa5dc273cc937e3938ff2)/SDL2-$SDL"

python3 "$ROOT/tools/package/make_icon.py" --ico "$BUILD/icon.ico"
echo "1 ICON \"$BUILD/icon.ico\"" > "$BUILD/icon.rc"
build "$BUILD/app" -DCMAKE_TOOLCHAIN_FILE="$ROOT/cmake/mingw-w64.cmake" -DLLVM_MINGW_ROOT="$MINGW_ROOT" \
    -DSDL2_MINGW_ROOT="$SDL_ROOT/x86_64-w64-mingw32" -DLOG2V_WIN_ICON_RC="$BUILD/icon.rc"

if "$MINGW_ROOT/bin/llvm-objdump" -p "$BUILD/app/log2v.exe" | grep -iE 'DLL Name: (lib|SDL)'; then
    echo "package: the program needs a DLL that Windows does not have" >&2
    exit 1
fi
rm -rf "$BUILD/stage"
mkdir -p "$PACKAGE"
cp "$BUILD/app/log2v.exe" "$PACKAGE/Legacy of Goku II Voxel.exe"
add_files "$PACKAGE/assets" "$PACKAGE" "$SDL_ROOT/LICENSE.txt"
pack "$PACKAGE"
