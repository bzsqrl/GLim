# GLim

GLim turns GLSL shaders (ISF, Shadertoy, GLSL Sandbox) into **FFGL 2 plugins** for Resolume 7.21.3+ and **ISF files** for MadMapper and other ISF hosts. It previews them live, gives every parameter a slider, and can send its output over Spout or Syphon, under OSC or MIDI remote control, and follows live audio and Ableton Link.

**Download:** the Windows and macOS (Apple Silicon and Intel) builds are on the [Releases](https://github.com/bzsqrl/GLim/releases) page. Each zip includes the user manual, 18 shaders to start with and the TouchOSC layouts. [USER_MANUAL.md](USER_MANUAL.md) covers installing and using GLim.

**Made with AI.** GLim was built with AI coding tools, Claude Code (by Anthropic) and Google Antigravity. Most of its code, the shaders that come with it and its documentation were written by AI, directed by a person who decided what GLim should do and tested each version on Windows and macOS, in Resolume and MadMapper.

The rest of this page is about running GLim from source.

## Running from source

### Windows

Needs Python 3.13 (the version GLim is built and tested with; SpoutGL has no wheels for newer ones yet). To build plugins you also need CMake and Visual Studio's C++ tools (the free Build Tools are enough).

```
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python src\main_gui.py
```

GLEW is downloaded on the first plugin build.

To make a Windows release, follow [WINDOWS_RELEASE.md](WINDOWS_RELEASE.md).

### macOS

Needs macOS 13 or later, Python 3.15 from [python.org](https://www.python.org/downloads/macos/) (the universal2 installer, which comes with Tk 9) and [CMake](https://cmake.org/download/).

```
xcode-select --install          # Apple's compilers
sh setup_mac_venv.sh            # venv: every package for Apple Silicon and Intel
venv/bin/python src/main_gui.py
```

The app is universal: `setup_mac_venv.sh` merges the packages that come in one build per chip, and `build_tkdnd_mac.sh` builds the drag-and-drop library for both (`mac_release.sh` runs it when needed).

### Command line

`python -m glim <files or folders> --to ffgl|isf|both|check [--out folder]` converts without the GUI. `python -m glim --help` lists the options.

### Tests

```
venv/bin/python tests/run_corpus.py --isf                          # tests/corpus: 40 shaders
venv/bin/python tests/run_corpus.py --dir tests/fixtures --isf     # feature fixtures
venv/bin/python tests/run_corpus.py --dir original-shaders --isf   # the shaders that ship with GLim
```

Each shader is converted, compiled and rendered on this computer's GPU (use `venv\Scripts\python` on Windows). The expected results are OK=38 and STATIC=2 for the corpus (`glim_wipeTransition` and `glim_twoPassBloom` don't change over time), OK=6 and STATIC=6 for the fixtures, and OK=18 for `original-shaders`. [tests/corpus/README.md](tests/corpus/README.md) lists where each test shader comes from.

### Packaging

`requirements.txt` includes PyInstaller; `python compile.py` builds `dist/GLim.exe` or `dist/GLim.app` and copies the rest of the package next to it. `GLim.exe --selftest <shader> <folder>` (on macOS, `GLim.app/Contents/MacOS/GLim --selftest …`) runs a headless check and writes `selftest.log`.

**Mac release:** `sh mac_release.sh` builds GLim.app signed with the keychain's Developer ID Application certificate and the hardened runtime, checks every binary's signature, runs the self-test, notarizes and staples the app (notarytool profile `whorld-notary`, or `GLIM_NOTARY_PROFILE`), and writes `_release/GLim-<version>-macos.zip`. The bundle ID is `biz.sqrl.glim`: don't change it, because macOS ties permissions such as Local Network access to it.

## Layout

| Path | What |
| :-- | :-- |
| `glim/` | Core library: conversion, GLSL and ISF emitters, GPU validation and preview, plugin builder, update check (`updates.py`), command line |
| `src/` | The GUI (`main_gui.py`, `editor_panel.py`, `settings_window.py`) and OSC remote control (`osc_remote.py`, UDP 8010/8011 by default) |
| `templates/ffgl/` | The C++ FFGL plugin runtime, driven by a generated `ShaderData.h` |
| `boilerplates/ffgl/` | The Resolume FFGL SDK, vendored (BSD license, see its `LICENSE.md`) |
| `original-shaders/` | The shaders that ship with GLim (CC0) |
| `touchosc/` | TouchOSC layouts for remote control, made by `tools/build_touchosc.py` |
| `tools/` | Generators for the TouchOSC layouts, `THIRD_PARTY_NOTICES.txt` (license texts in `tools/licenses/`) and `USER_MANUAL.html` |
| `assets/icon/` | The app icon; regenerate it with `python assets/icon/make_icon.py` |
| `assets/social-preview.png` | GitHub's social preview and the website's link preview (`img/og.jpg` in the website repository), made by `tools/make_social_preview.py` |
| `tests/` | The test runner, test shaders (`corpus/`) and feature fixtures |

The website, [glim.sqrl.biz](https://glim.sqrl.biz), lives in its own private repository, `bzsqrl/glimsqrlbiz` (served by a Cloudflare Worker); it was `docs/` here until 2026-12-07. With that repository checked out beside this one, `python tools/build_manual.py ../glimsqrlbiz/public` refreshes its copy of the manual and `python tools/render_stills.py` its shader stills.

Drag and drop in the GUI uses `tkdnd`, which comes with the `tkinterdnd2` package. Without it, use the **+** and **📁** buttons.

## License

GLim is released under the [GNU General Public License, version 3 or later](LICENSE.txt) (GPLv3+), so that it can include Ableton Link. Up to version 0.9.0-beta.5 it was MIT-licensed, and those releases stay so.

- **What you make with GLim isn't GPL.** The FFGL plugin template (`templates/ffgl/`) and the code GLim writes into the plugins and ISF files you make are under the [MIT license](templates/ffgl/LICENSE.txt). A converted shader keeps its author's license.
- The shaders in `original-shaders/` and the test shaders written for GLim are public domain (CC0).
- The licenses of the software by others inside the app are in `THIRD_PARTY_NOTICES.txt`, which `compile.py` writes into `dist/`.
- GLim no longer sends NDI: the NDI runtime's license can't be combined with the GPL.

Questions, problems and suggestions: please [open an issue](https://github.com/bzsqrl/GLim/issues).
