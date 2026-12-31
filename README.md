# Dragon Ball Z: The Legacy of Goku II — 3D Fan Remaster

Explore the world of *The Legacy of Goku II* in **3D**, with voxel models for characters, buildings, and terrain. Rotate the camera, zoom into first person, or press `V` to switch back to 2D. The original Game Boy Advance game runs underneath, preserving the story, battles, music, and saves.

<table>
  <tr>
    <th colspan="3" width="50%">2D</th>
    <th colspan="3" width="50%">3D</th>
  </tr>
  <tr>
    <td colspan="3"><img src="docs/images/kame-house-gba.png" alt="Kame House and the surrounding beach on the original 2D map"></td>
    <td colspan="3"><img src="docs/images/kame-house-voxel.jpg" alt="Gohan outside Kame House on the same island in 3D"></td>
  </tr>
  <tr>
    <td colspan="2" width="33%"><img src="docs/images/lookout.jpg" alt="Kami’s Lookout floating above the clouds at sunset"></td>
    <td colspan="2" width="34%"><img src="docs/images/namek.jpg" alt="Gohan exploring a village on Namek"></td>
    <td colspan="2" width="33%"><img src="docs/images/cell-battle.jpg" alt="Super Saiyan Gohan firing a Kamehameha at Cell"></td>
  </tr>
</table>

<p align="center"><a href="https://www.youtube.com/watch?v=RKa4KkuImpg">Watch the trailer on YouTube</a></p>

## Play

You’ll need your own US or European copy of the game as a `.gba` file.

1. Open the [latest release][releases] and download the ZIP for your system under **Assets**.
   - **macOS 13.3 or later** (Apple Silicon) — choose the file ending in `macos-arm64.zip`.
   - **Windows 10 or later** (64-bit) — choose the file ending in `windows-x64.zip`.
2. Extract the ZIP and open **Legacy of Goku II Voxel**.
3. Drop your `.gba` file onto the window or click to choose it.

[releases]: https://github.com/mudassarzahid/legacy-of-goku-ii-voxel/releases/latest

| Supported ROM | SHA-1 |
| --- | --- |
| USA (ALFE) | `18e0715dec419f3501c301511530d2edcd590f8b` |
| Europe (ALFP) | `db36ff52fcd63f753f9d66439aa3d2216701c326` |

### Controls

| | Keyboard |
| --- | --- |
| Move | Arrows or `W` `A` `S` `D` |
| A / B | `Y`, `Space` or `J` / `X` or `K` |
| Start / Select | `Enter` / `Backspace` |
| L / R | `Q` / `E` |
| Turn, tilt, zoom the camera | `[` `]`, `;` `'`, `-` `+` or the mouse wheel |
| First person | zoom all the way in; `Esc` lets it go |
| Walk at any angle | hold `Left Shift` with the arrows, or a controller's left stick |
| Free camera / automatic camera | `F` / `C` |
| 2D or 3D | `V` |
| Pause, fast-forward | `P`, `Tab` |
| Save state, load state | `F5`, `F8` |
| Fullscreen, screenshot | `F11`, `F12` |
| Command bar | `T` (`/time`, `/set-time`, `/render-distance`, `/key-bindings`, `/help`) |

## Build from source

You need CMake 3.20, Ninja, a C++20 compiler, SDL2, and Python 3 with Pillow and NumPy. On macOS:

```bash
brew install cmake ninja sdl2 python pillow numpy
git clone https://github.com/mudassarzahid/legacy-of-goku-ii-voxel.git
cd legacy-of-goku-ii-voxel
make build                                # fetches mGBA, then builds
cp "/path/to/your dump.gba" roms/
./build/log2v
```

## Documentation

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup and contribution guidelines.

| Document | About |
| --- | --- |
| [Architecture](docs/architecture.md) | How a frame of the game becomes a 3D scene |
| [Rules](docs/rules.md) | Every rule of the voxel view |
| [Asset packs](assets/README.md) | Models and the lines that place them |
| [Character models](docs/character-models.md) | How the characters are made |
| [Game format](docs/game-format.md) | What the game keeps where, and how it is found |
| [Debugging](docs/debugging.md) | Captures, flags and switches |
| [Performance](docs/performance.md) | Frame budget and how to measure it |
| [Decisions](docs/decisions.md), [Roadmap](docs/roadmap.md) | Why it is built this way, and what is open |

## Credits and licences

- This repository: [MIT](LICENSE)
- [mGBA](https://mgba.io) runs the game. It is included unmodified under the
  [Mozilla Public License 2.0](third_party/mgba/LICENSE)
- [DragonBallZLegacyofGokuIIRecomp](https://github.com/mstan/DragonBallZLegacyOfGokuIIRecomp) documented the format of the game's compressed field maps, which this project reads from the cartridge
- [SDL](https://libsdl.org) (zlib licence) opens the window and plays the sound

This is an unofficial fan project, not affiliated with or endorsed by Nintendo, Atari, Webfoot Technologies, Shueisha, Toei Animation or any other holder of rights in Dragon Ball, whose names and characters remain theirs.
