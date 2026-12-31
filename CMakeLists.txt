cmake_minimum_required(VERSION 3.20)

# Select the active Xcode/Command Line Tools macOS SDK explicitly: xcrun's
# implicit default can point at an older SDK after an Xcode update.
if(CMAKE_HOST_APPLE AND NOT CMAKE_OSX_SYSROOT AND NOT DEFINED ENV{SDKROOT})
    set(CMAKE_OSX_SYSROOT macosx CACHE STRING "macOS SDK" FORCE)
endif()
project(legacy_of_goku_voxel VERSION 0.1.1 LANGUAGES C CXX)
if(APPLE)
    enable_language(OBJCXX)
endif()

# ---------------------------------------------------------------------------
# Global settings
# ---------------------------------------------------------------------------
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})

option(LOG2V_BUILD_PROBE "Build the headless mGBA scene probe" ON)
option(LOG2V_BUILD_APP "Build the player application" ON)
option(LOG2V_BUILD_TESTS "Build the unit tests" ON)
option(LOG2V_WERROR "Treat compiler warnings as errors on log2v targets" OFF)

if(MSVC)
    set(LOG2V_WARN_FLAGS /W4)
    if(LOG2V_WERROR)
        list(APPEND LOG2V_WARN_FLAGS /WX)
    endif()
else()
    set(LOG2V_WARN_FLAGS
        -Wall -Wextra
        -Wunused -Wunused-const-variable -Wunused-local-typedef
        -Wunreachable-code -Wshadow -Wnull-dereference
        -Wimplicit-fallthrough -Wredundant-decls -Wuninitialized)
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
        list(APPEND LOG2V_WARN_FLAGS
            -Wunused-member-function -Wunused-private-field
            -Wunreachable-code-return -Wsometimes-uninitialized
            -Wconditional-uninitialized)
    endif()
    if(LOG2V_WERROR)
        list(APPEND LOG2V_WARN_FLAGS -Werror)
    endif()
endif()

# ---------------------------------------------------------------------------
# mGBA core (vendored, pinned submodule). Only libmgba is built: no Qt, no
# SDL frontend, no FFmpeg recording, no Lua scripting. We drive the core
# through its public mCore API from src/host/mgba.
# ---------------------------------------------------------------------------
set(LIBMGBA_ONLY ON CACHE BOOL "" FORCE)
set(BUILD_STATIC ON CACHE BOOL "" FORCE)
set(BUILD_SHARED OFF CACHE BOOL "" FORCE)
set(DISABLE_FRONTENDS ON CACHE BOOL "" FORCE)
foreach(feature
        USE_FFMPEG USE_LIBZIP USE_MINIZIP USE_PNG USE_ZLIB USE_SQLITE3 USE_ELF
        USE_EPOXY USE_FREETYPE USE_JSON_C USE_DISCORD_RPC USE_EDITLINE
        ENABLE_GDB_STUB ENABLE_DEBUGGERS ENABLE_SCRIPTING ENABLE_PYTHON
        BUILD_GL BUILD_GLES2 BUILD_GLES3 BUILD_QT BUILD_SDL BUILD_TEST
        BUILD_SUITE BUILD_PERF BUILD_LIBRETRO BUILD_PYTHON)
    set(${feature} OFF CACHE BOOL "" FORCE)
endforeach()

# mGBA asks xcrun for the SDK version without passing --sdk.
if(APPLE AND CMAKE_OSX_SYSROOT)
    set(LOG2V_SAVED_SDKROOT "$ENV{SDKROOT}")
    set(ENV{SDKROOT} "${CMAKE_OSX_SYSROOT}")
endif()
add_subdirectory(third_party/mgba ${CMAKE_BINARY_DIR}/mgba EXCLUDE_FROM_ALL)
if(APPLE AND CMAKE_OSX_SYSROOT)
    set(ENV{SDKROOT} "${LOG2V_SAVED_SDKROOT}")
    unset(LOG2V_SAVED_SDKROOT)
endif()

# Silence upstream warnings from the pristine mGBA submodule without editing it.
if(TARGET mgba)
    if(MSVC)
        target_compile_options(mgba PRIVATE /w)
    else()
        target_compile_options(mgba PRIVATE -w)
    endif()
endif()

# Public headers declare conditional members based on these; they must match
# how libmgba itself was compiled or struct mCore layout disagrees.
set(MGBA_DEFINITIONS ENABLE_VFS ENABLE_DIRECTORIES ENABLE_VFS_FD)
set(MGBA_INCLUDE_DIRS
    ${CMAKE_CURRENT_SOURCE_DIR}/third_party/mgba/include
    ${CMAKE_CURRENT_SOURCE_DIR}/third_party/mgba/src)

# ---------------------------------------------------------------------------
# Shaders are embedded at configure time so the build has no runtime file
# dependency and no working-directory assumptions.
# ---------------------------------------------------------------------------
set(LOG2V_SHADERS mesh.vert mesh.frag meshOpaque.frag screen.vert screen.frag
    terrain.vert terrain.frag shadow.vert shadow.frag
    sky.vert sky.frag vista.vert vista.frag atmosphere.vert atmosphere.frag rain.vert rain.frag
    dialogue.vert dialogue.frag menu.vert menu.frag energy.vert energy.frag)
set(LOG2V_GENERATED_DIR ${CMAKE_BINARY_DIR}/generated)
# Editing a shader re-runs the embedding, so `cmake --build` always compiles
# the current sources into the binary.
foreach(shader IN LISTS LOG2V_SHADERS)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        ${CMAKE_CURRENT_SOURCE_DIR}/shaders/${shader})
endforeach()
file(MAKE_DIRECTORY ${LOG2V_GENERATED_DIR})
execute_process(
    COMMAND ${CMAKE_COMMAND}
        -DOUT=${LOG2V_GENERATED_DIR}/shaders_embedded.h
        "-DSHADERS=${LOG2V_SHADERS}"
        -DROOT=${CMAKE_CURRENT_SOURCE_DIR}
        -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/EmbedShaders.cmake
    RESULT_VARIABLE LOG2V_SHADER_RESULT)
if(NOT LOG2V_SHADER_RESULT EQUAL 0)
    message(FATAL_ERROR "could not embed shaders")
endif()

# ---------------------------------------------------------------------------
# Probe: headless mGBA harness that records PPU state + screenshots.
# ---------------------------------------------------------------------------
if(LOG2V_BUILD_PROBE)
    add_executable(log2v-probe tools/probe/probe.cpp)
    target_include_directories(log2v-probe PRIVATE ${MGBA_INCLUDE_DIRS})
    target_compile_definitions(log2v-probe PRIVATE ${MGBA_DEFINITIONS})
    target_link_libraries(log2v-probe PRIVATE mgba)
    target_compile_options(log2v-probe PRIVATE ${LOG2V_WARN_FLAGS})
    if(APPLE)
        # mGBA's config code uses CoreFoundation to locate a portable ini.
        target_link_libraries(log2v-probe PRIVATE "-framework CoreFoundation")
    endif()
endif()

# ---------------------------------------------------------------------------
# Unit tests: the parts that need neither a ROM nor a window.
# ---------------------------------------------------------------------------
if(LOG2V_BUILD_TESTS)
    enable_testing()
    add_executable(log2v-tests tests/terrain_plan_test.cpp tests/terrain_ground_test.cpp tests/terrain_rock_test.cpp
                   src/gba/SeamFit.cpp src/voxel/PlanHoles.cpp src/voxel/PlanLand.cpp src/voxel/PlanRim.cpp
                   src/voxel/PlanWalls.cpp src/voxel/TerrainPlan.cpp src/voxel/PlanSurfaces.cpp
                   src/voxel/PlanSolve.cpp src/voxel/PlanRock.cpp src/voxel/PlanCliffs.cpp
                   src/voxel/PlanCache.cpp src/core/BuildCache.cpp)
    target_include_directories(log2v-tests PRIVATE src)
    target_compile_options(log2v-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME terrain-plan COMMAND log2v-tests)
    add_executable(log2v-rock-tests tests/rock_texture_test.cpp src/voxel/RockTexture.cpp)
    target_include_directories(log2v-rock-tests PRIVATE src)
    target_compile_options(log2v-rock-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME rock-texture COMMAND log2v-rock-tests)
    add_executable(log2v-aim-tests tests/aim_test.cpp src/input/AimControl.cpp src/input/CameraRelative.cpp src/input/ThrownAim.cpp)
    target_include_directories(log2v-aim-tests PRIVATE src)
    target_compile_options(log2v-aim-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME aim COMMAND log2v-aim-tests)
    add_executable(log2v-actors-tests tests/actors_test.cpp src/gba/Decode.cpp src/gba/FieldMemory.cpp)
    target_include_directories(log2v-actors-tests PRIVATE src)
    target_compile_options(log2v-actors-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME actors COMMAND log2v-actors-tests)
    add_executable(log2v-dialogue-tests tests/dialogue_box_test.cpp src/render/DialogueBox.cpp)
    target_include_directories(log2v-dialogue-tests PRIVATE src)
    target_compile_options(log2v-dialogue-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME dialogue-box COMMAND log2v-dialogue-tests)
    add_executable(log2v-beam-tests tests/beam_test.cpp src/input/BeamAim.cpp src/gba/FieldMemory.cpp)
    target_include_directories(log2v-beam-tests PRIVATE src)
    target_compile_options(log2v-beam-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME beams COMMAND log2v-beam-tests)
    add_executable(log2v-vista-tests tests/vista_test.cpp src/render/DistantVista.cpp
        src/render/DistantVistaMesh.cpp src/render/DistantVistaCity.cpp src/render/ParallaxRelief.cpp
        src/render/SpaceBackdrop.cpp src/scene/UnreachedWalk.cpp
        src/scene/WorldMap.cpp src/scene/WorldUpdate.cpp src/gba/FieldAreas.cpp
        src/gba/FieldChunks.cpp src/gba/FieldPalette.cpp src/gba/SeamFit.cpp)
    target_include_directories(log2v-vista-tests PRIVATE src)
    target_compile_options(log2v-vista-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME vista COMMAND log2v-vista-tests)

    add_executable(log2v-title-tests tests/title_fight_test.cpp src/render/TitleFight.cpp)
    target_include_directories(log2v-title-tests PRIVATE src)
    target_compile_options(log2v-title-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME title-fight COMMAND log2v-title-tests "${CMAKE_CURRENT_SOURCE_DIR}/assets/models/characters")
    add_executable(log2v-energy-tests tests/energy_test.cpp src/render/EnergyShow.cpp)
    target_include_directories(log2v-energy-tests PRIVATE src)
    target_compile_options(log2v-energy-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME energy COMMAND log2v-energy-tests)
    add_executable(log2v-edge-follow-tests tests/edge_follow_test.cpp)
    target_include_directories(log2v-edge-follow-tests PRIVATE src)
    target_compile_options(log2v-edge-follow-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME edge-follow COMMAND log2v-edge-follow-tests)
    add_executable(log2v-seam-tests tests/seam_crossing_test.cpp src/app/SeamCrossing.cpp)
    target_include_directories(log2v-seam-tests PRIVATE src)
    target_compile_options(log2v-seam-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME seam-crossing COMMAND log2v-seam-tests)
    add_executable(log2v-sound-tests tests/sound_stream_test.cpp src/app/SoundStream.cpp)
    target_include_directories(log2v-sound-tests PRIVATE src)
    target_compile_options(log2v-sound-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME sound-stream COMMAND log2v-sound-tests)
    add_executable(log2v-walk-tests tests/unreached_walk_test.cpp src/scene/UnreachedWalk.cpp)
    target_include_directories(log2v-walk-tests PRIVATE src)
    target_compile_options(log2v-walk-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME unreached-walk COMMAND log2v-walk-tests)
    add_executable(log2v-cave-tests tests/cave_rock_test.cpp src/voxel/CaveRock.cpp)
    target_include_directories(log2v-cave-tests PRIVATE src)
    target_compile_options(log2v-cave-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME cave-rock COMMAND log2v-cave-tests)
    add_executable(log2v-sha1-tests tests/sha1_test.cpp src/core/Sha1.cpp)
    target_include_directories(log2v-sha1-tests PRIVATE src)
    target_compile_options(log2v-sha1-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME sha1 COMMAND log2v-sha1-tests)
    add_executable(log2v-rom-check-tests tests/rom_check_test.cpp src/app/RomCheck.cpp src/core/Sha1.cpp)
    target_include_directories(log2v-rom-check-tests PRIVATE src)
    target_compile_options(log2v-rom-check-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME rom-check COMMAND log2v-rom-check-tests)
    add_executable(log2v-places-tests tests/places_test.cpp src/app/Places.cpp)
    target_include_directories(log2v-places-tests PRIVATE src)
    target_compile_options(log2v-places-tests PRIVATE ${LOG2V_WARN_FLAGS})
    add_test(NAME places COMMAND log2v-places-tests)
endif()

# ---------------------------------------------------------------------------
# Player application.
# ---------------------------------------------------------------------------
if(LOG2V_BUILD_APP)
    add_executable(log2v
        src/main.cpp
        src/app/App.cpp
        src/app/AppBundle.cpp
        src/app/AppCamera.cpp
        src/app/AppCapture.cpp
        src/app/AppCrossing.cpp
        src/app/AppInput.cpp
        src/app/AppIntro.cpp
        src/app/AppLoop.cpp
        src/app/AssetArt.cpp
        src/app/AreaCatalog.cpp
        src/app/AreaWarp.cpp
        src/app/CommandLine.cpp
        src/app/FileDialog.cpp
        src/app/Places.cpp
        src/app/RomCheck.cpp
        src/app/RomSetup.cpp
        src/app/RomWindow.cpp
        src/app/SeamCrossing.cpp
        src/app/SoundStream.cpp
        src/app/WalkSteer.cpp
        src/console/Console.cpp
        src/console/ConsoleCommands.cpp
        src/replay/Determinism.cpp
        src/replay/ReplayFormat.cpp
        src/replay/ReplayPlayer.cpp
        src/replay/ReplayRecorder.cpp
        src/replay/Trailer.cpp
        src/host/mgba/MgbaHost.cpp
        src/gba/Decode.cpp
        src/gba/FieldAreas.cpp
        src/gba/SeamFit.cpp
        src/gba/FieldChunks.cpp
        src/gba/FieldMemory.cpp
        src/gba/FieldPalette.cpp
        src/gba/GameMenu.cpp
        src/gba/GroundTiles.cpp
        src/gba/TileMaterial.cpp
        src/scene/UnreachedWalk.cpp
        src/scene/WorldMap.cpp
        src/scene/WorldUpdate.cpp
        src/input/AimControl.cpp
        src/input/BeamAim.cpp
        src/input/ThrownAim.cpp
        src/input/CameraRelative.cpp
        src/input/GbaKeys.cpp
        src/input/Keybinds.cpp
        src/voxel/HeightModel.cpp
        src/voxel/HeightRegions.cpp
        src/voxel/HeightVotes.cpp
        src/voxel/HeightLift.cpp
        src/voxel/HeightObjects.cpp
        src/voxel/HeightPlan.cpp
        src/voxel/HeightEdges.cpp
        src/voxel/HeightTrees.cpp
        src/voxel/Terrain.cpp
        src/voxel/TerrainAudit.cpp
        src/voxel/FloatingRock.cpp
        src/voxel/CaveRock.cpp
        src/voxel/RockPaints.cpp
        src/voxel/TerrainCave.cpp
        src/voxel/TerrainColumns.cpp
        src/voxel/TerrainCutaway.cpp
        src/voxel/TerrainGrid.cpp
        src/voxel/SidePassage.cpp
        src/voxel/GroundBeyond.cpp
        src/voxel/PlanHoles.cpp
        src/voxel/PlanLand.cpp
        src/voxel/PlanCache.cpp
        src/core/BuildCache.cpp
        src/core/Sha1.cpp
        src/voxel/PlanRim.cpp
        src/voxel/PlanWalls.cpp
        src/voxel/RockTexture.cpp
        src/voxel/TerrainPlan.cpp
        src/voxel/PlanSurfaces.cpp
        src/voxel/PlanSolve.cpp
        src/voxel/PlanRock.cpp
        src/voxel/PlanCliffs.cpp
        src/voxel/TerrainRaise.cpp
        src/voxel/TerrainSlopes.cpp
        src/voxel/TerrainRound.cpp
        src/voxel/CliffMesh.cpp
        src/voxel/DomeMesh.cpp
        src/voxel/TreeModel.cpp
        src/render/GlLoader.cpp
        src/render/Shader.cpp
        src/render/MenuCanvas.cpp
        src/render/Mesh.cpp
        src/render/MoveShow.cpp
        src/render/TitleFight.cpp
        src/render/Atlas.cpp
        src/render/AutoCamera.cpp
        src/render/DayCycle.cpp
        src/render/DialogueBox.cpp
        src/render/Renderer.cpp
        src/render/RendererTerrain.cpp
        src/render/PropMatch.cpp
        src/render/GroundPatch.cpp
        src/render/BakedShadows.cpp
        src/render/ForestMatch.cpp
        src/render/TerrainBuild.cpp
        src/render/RendererNeighborBuild.cpp
        src/render/RendererCatalog.cpp
        src/render/CommonRock.cpp
        src/render/PlanAtlas.cpp
        src/render/PropScreens.cpp
        src/render/EnergyPass.cpp
        src/render/EnergyShow.cpp
        src/render/RendererBelow.cpp
        src/render/RendererEnergy.cpp
        src/render/RendererNeighbors.cpp
        src/render/RendererCast.cpp
        src/render/RendererCliffs.cpp
        src/render/RendererForesight.cpp
        src/render/RendererMenu.cpp
        src/render/ModelOrbit.cpp
        src/render/RendererModels.cpp
        src/render/RendererActors.cpp
        src/render/RendererArea.cpp
        src/render/RendererFrame.cpp
        src/render/RendererPasses.cpp
        src/render/RendererPicture.cpp
        src/render/RendererWeather.cpp
        src/render/RendererDebug.cpp
        src/render/DistantVista.cpp
        src/render/DistantVistaMesh.cpp
        src/render/DistantVistaCity.cpp
        src/render/ParallaxRelief.cpp
        src/render/SpaceBackdrop.cpp
        src/core/Png.cpp
        src/assets/Vox.cpp
        src/assets/AssetPack.cpp
        src/assets/PackParser.cpp)

    target_include_directories(log2v PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/src
        ${LOG2V_GENERATED_DIR}
        ${MGBA_INCLUDE_DIRS})
    target_compile_definitions(log2v PRIVATE ${MGBA_DEFINITIONS})
    target_link_libraries(log2v PRIVATE mgba)

    find_package(SDL2 REQUIRED)
    # For packages: one program file, without a library of ours beside it.
    option(LOG2V_STATIC "Link SDL2 and the C++ runtime into the program" OFF)
    if(LOG2V_STATIC)
        target_link_libraries(log2v PRIVATE SDL2::SDL2-static)
        if(MINGW)
            target_link_options(log2v PRIVATE -static)
        endif()
    else()
        target_link_libraries(log2v PRIVATE SDL2::SDL2)
    endif()
    # PNG captures. On macOS zlib is part of
    # the SDK: FindZLIB caches that SDK's usr/include, and once xcode-select
    # points at another SDK (Command Line Tools <-> Xcode) the stale -isystem
    # puts C headers ahead of libc++'s and nothing compiles.
    if(APPLE)
        target_sources(log2v PRIVATE src/app/FileDialogMac.mm)
        set_source_files_properties(src/app/FileDialogMac.mm PROPERTIES COMPILE_OPTIONS "-fobjc-arc")
        target_link_libraries(log2v PRIVATE z
            "-framework AppKit" "-framework CoreFoundation" "-framework OpenGL")
    elseif(WIN32)
        # Use mGBA's pristine vendored zlib statically so Windows packages need no extra zlib DLL.
        set(ZLIB_BUILD_TESTING OFF CACHE BOOL "" FORCE)
        set(ZLIB_BUILD_SHARED OFF CACHE BOOL "" FORCE)
        set(ZLIB_BUILD_STATIC ON CACHE BOOL "" FORCE)
        set(ZLIB_INSTALL OFF CACHE BOOL "" FORCE)
        add_subdirectory(third_party/mgba/src/third-party/zlib ${CMAKE_BINARY_DIR}/zlib EXCLUDE_FROM_ALL)
        if(TARGET zlibstatic)
            target_compile_options(zlibstatic PRIVATE -w)
            target_compile_definitions(zlibstatic PUBLIC Z_PREFIX)  # libmgba has a crc32 of its own
        endif()
        target_link_libraries(log2v PRIVATE zlibstatic opengl32 comdlg32)
        if(TARGET SDL2::SDL2main)
            target_link_libraries(log2v PRIVATE SDL2::SDL2main)
        endif()
        if(LOG2V_WIN_ICON_RC AND EXISTS "${LOG2V_WIN_ICON_RC}")
            target_sources(log2v PRIVATE "${LOG2V_WIN_ICON_RC}")
        endif()
        set_target_properties(log2v PROPERTIES WIN32_EXECUTABLE ON)
        # As on macOS: Windows' own 1 MB is too small for the frames of the terrain solver.
        if(MSVC)
            target_link_options(log2v PRIVATE /STACK:8388608)
        else()
            target_link_options(log2v PRIVATE "LINKER:--stack,8388608")
        endif()
    else()
        find_package(ZLIB REQUIRED)
        target_link_libraries(log2v PRIVATE ZLIB::ZLIB GL)
    endif()

    target_compile_options(log2v PRIVATE ${LOG2V_WARN_FLAGS})
endif()
