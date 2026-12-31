# CMake toolchain file for cross-compiling Windows x86-64 binaries with llvm-mingw.
#
# Set LLVM_MINGW_ROOT (or have x86_64-w64-mingw32-clang on PATH) and optionally
# SDL2_MINGW_ROOT pointing at the SDL2 MinGW x86_64-w64-mingw32 prefix.
set(CMAKE_SYSTEM_NAME Windows)
set(CMAKE_SYSTEM_PROCESSOR x86_64)

set(_triplet "x86_64-w64-mingw32")

if(NOT LLVM_MINGW_ROOT AND DEFINED ENV{LLVM_MINGW_ROOT})
    set(LLVM_MINGW_ROOT "$ENV{LLVM_MINGW_ROOT}")
endif()

if(LLVM_MINGW_ROOT)
    set(_bin "${LLVM_MINGW_ROOT}/bin")
    set(CMAKE_C_COMPILER "${_bin}/${_triplet}-clang")
    set(CMAKE_CXX_COMPILER "${_bin}/${_triplet}-clang++")
    set(CMAKE_RC_COMPILER "${_bin}/${_triplet}-windres")
    set(CMAKE_AR "${_bin}/${_triplet}-ar" CACHE FILEPATH "archiver")
    set(CMAKE_RANLIB "${_bin}/${_triplet}-ranlib" CACHE FILEPATH "ranlib")
    list(APPEND CMAKE_FIND_ROOT_PATH "${LLVM_MINGW_ROOT}/${_triplet}")
else()
    set(CMAKE_C_COMPILER "${_triplet}-clang")
    set(CMAKE_CXX_COMPILER "${_triplet}-clang++")
    set(CMAKE_RC_COMPILER "${_triplet}-windres")
endif()

if(NOT SDL2_MINGW_ROOT AND DEFINED ENV{SDL2_MINGW_ROOT})
    set(SDL2_MINGW_ROOT "$ENV{SDL2_MINGW_ROOT}")
endif()
if(SDL2_MINGW_ROOT)
    list(APPEND CMAKE_FIND_ROOT_PATH "${SDL2_MINGW_ROOT}")
    list(APPEND CMAKE_PREFIX_PATH "${SDL2_MINGW_ROOT}")
endif()

set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
