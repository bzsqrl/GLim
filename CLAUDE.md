# GLim

Desktop app (Windows + macOS) that plays GLSL shaders live (ISF, Shadertoy, GLSL Sandbox) and turns them into FFGL 2 plugins for Resolume and ISF files for MadMapper. Python + CustomTkinter + tkinterdnd2 GUI, OpenGL through PyOpenGL and GLFW, Syphon (macOS) / Spout (Windows) / NDI output, OSC remote control; packaged with PyInstaller. Repository: `bzsqrl/GLim`, branch `main`. MIT license.

## Layout
- `src/main_gui.py` — the window (`GLimApp`): Queue and Studio tabs, the Log, update checks, the macOS menu bar, the `--selftest` entry. Entry point.
- `src/editor_panel.py` — the Studio tab's editor: preview, parameters, fullscreen / output window, senders.
- `src/settings_window.py` — Settings (GLim > Settings… ⌘, on macOS; Settings at the Log heading): tabs named and ordered as Whorld's Settings (General, Input), so the suite keeps things in the same places. Only add tabs that have something in them.
- `src/ctk_fixes.py` — patches to CustomTkinter 6.0.0 internals (button clicks; scrolling with Tk 9 on macOS). Check them when raising CustomTkinter.
- `src/error_log.py` — `GLim.log` in the settings folder: the Log panel's lines, error tracebacks, crash reports.
- `glim/` — the library: conversion (`pipeline.py`, `convert.py`, `ir.py`), emitters (`emit_ffgl.py`, `emit_isf.py`), GPU validation and preview (`validate.py`), plugin builder (`build_ffgl.py`), prefs (`prefs.py`), update checks (`updates.py`), command line (`__main__.py`). `glim/__init__.py` holds `__version__`.
- `templates/ffgl/` (the plugin runtime), `boilerplates/ffgl/` (Resolume's FFGL SDK, vendored: don't edit), `original-shaders/` (shaders that ship with GLim, CC0), `touchosc/`, `tools/` (notices, manual HTML, TouchOSC layouts, stills), `tests/`.
- `README.md` (developers) and `USER_MANUAL.md` (users; `tools/build_manual.py` makes the HTML) are different documents.
- The website, https://glim.sqrl.biz, lives in its own private repository, `bzsqrl/glimsqrlbiz` (Cloudflare Worker; its own CLAUDE.md has the rules). It restates features, requirements and install steps, and keeps a copy of the manual (`python tools/build_manual.py ../glimsqrlbiz/public`). When those change here, say the website needs updating too.

## Build and test
- Run from source: `venv/bin/python src/main_gui.py` (Windows: `venv\Scripts\python src\main_gui.py`). The macOS venv is made by `sh setup_mac_venv.sh` from the python.org Python 3.15 (universal2, Tk 9.0): it installs the Apple silicon wheels and adds the Intel half to each compiled file from the Intel wheels (`lipo`; `delocate-merge` can't, because cyndilib's NDI library is already universal in both). Test both halves: `arch -x86_64 venv/bin/python ...` runs the Intel code under Rosetta. Windows uses Python 3.10.
- `requirements.txt` pins what the last release was built and tested with. Raise versions on purpose and test before releasing.
- Tests: `venv/bin/python tests/run_corpus.py --isf` (corpus: OK=38 STATIC=2), `--dir tests/fixtures --isf` (OK=6 STATIC=6), `--dir original-shaders --isf` (OK=18). They render on this computer's GPU.
- `--expect` / `--expect-isf` make a suite exit 1 unless its counts are exactly those. CI (`.github/workflows/ci.yml`) runs all three that way on every push and pull request to main: on Windows with Mesa's software OpenGL, on macOS with Apple's software renderer (`GLIM_SOFTWARE_GL=1`: GitHub's Macs have no GPU and GLFW won't make a context there, so `glim/validate.py` makes a windowless CGL one), plus the packaged app and `tools/selftest.sh` on macOS. Change the counts here and in the workflow together. The software renderer varies by about 0.002 (of 255) between runs, so STATIC allows 0.01 there only.
- Self-test of a build: `sh tools/selftest.sh dist/GLim.app` runs `GLim --selftest` (conversion, plugin build, Syphon/Spout, NDI, OSC, and the update check's HTTPS fetch) and checks its log, since the self-test always exits 0.
- Packaged app: `venv/bin/python compile.py` (ad hoc signed on macOS) or `venv\Scripts\python compile.py` (Windows, `dist\GLim.exe`).

## Releases
- Version: `__version__` in `glim/__init__.py`, e.g. `0.9.0-beta.4`. Tags are `v<version>`. The update checker compares `__version__` with the tags of GitHub releases: a beta user is offered betas, everyone else only full releases. Mark betas as pre-releases.
- **Mac:** `sh mac_release.sh` builds with the keychain's Developer ID Application certificate and the hardened runtime, checks every binary's signature and minimum macOS, runs the self-test, notarizes (keychain profile `whorld-notary`), staples, and writes `_release/GLim-<version>-macos.zip`. Bundle ID `biz.sqrl.glim`: don't change it, because macOS ties permissions (Local Network) to it. UPX must stay off on macOS. The app is universal (`target_arch='universal2'`), minimum macOS 13 (cyndilib's wheels). It bundles our own universal tkdnd (`build_tkdnd_mac.sh` → `libs/tkdnd`, gitignored) in place of tkinterdnd2's, which has none for Intel and needs macOS 14 on Apple silicon; `GLim.spec` swaps it in after Analysis. `mac_release.sh` checks every binary has both CPU types and runs the self-test as arm64 and as x86_64.
- `compile.py`'s `seal_mac_app` relinks Syphon.framework's top level (the wheel can't hold symlinks) and signs it and the app; PyInstaller's own warning "You will need to sign the bundle manually" is expected and harmless.
- **Windows:** built on a separate Windows laptop, after the Mac release: follow `WINDOWS_RELEASE.md` (venv, tests, `compile.py`, self-test, zip, upload to the release). The exe isn't code-signed. The zip is `GLim-<version>-windows.zip`.
- The packaged app bundles `certifi`: Python's own SSL finds no certificates on users' Macs (python.org's needs its Install Certificates step, Homebrew's looks in `/opt/homebrew`), so without it every HTTPS request fails.

## Key facts
- Tk widgets must only be touched from the main thread. Background work hands results back with `after()` (polled from the main thread in `check_for_updates`).
- Garbage collection is disabled and run from the Tk loop (`_collect_garbage`): automatic collection on the render thread deadlocked. Keep it that way.
- With Tk 9 on macOS, the mouse wheel sends ±120 per notch and the trackpad sends `<TouchpadScroll>`; `ctk_fixes` handles both for every CTkScrollableFrame. Synthetic events can test it, but try real wheel and trackpad input by hand after changing it.
- Two-finger swipes on sliders and value readouts (macOS, `src/swipe.py`, as in Whorld): Tk 9 drops a swipe's phases, momentum and natural-scrolling flag, so an AppKit monitor records them for each scroll event and the Tk `<TouchpadScroll>` handler matches them by deltas. Travel is scaled by Whorld's sensitivity (`SENSE`, 1/16: a full range takes about 320 points of scrolling). Sliders, the value readout and its edit box, and the min/max boxes take swipes. A control owns a swipe only if it began over it, along its axis; `return "break"` stops the list from scrolling. Test with synthetic CGEvent swipes (a small Swift tool posting `scrollWheelEvent2` events with phases), then by hand on a real trackpad.
- The detached output window floats (`OutputView._float`: NSFloatingWindowLevel on macOS, GLFW FLOATING elsewhere), so clicking GLim doesn't hide it; fullscreen raises it above the menu bar (`_cover`) and Esc returns it to floating.
- On macOS GLim sets its own menu bar (`_add_app_menu`): GLim menu with Check for Updates…, Edit, Window, Help (GLim Help opens the online manual through `::tk::mac::ShowHelp`). The Edit menu's shortcuts must not double up with the text widgets' own: check that one ⌘V pastes once.
- Report a Bug / Request a Feature (`GLimApp.report`) open the forms in `.github/ISSUE_TEMPLATE` with `version`, `system` and `gpu` filled in through URL parameters named by the fields' ids: keep the ids and the code in step. Report a Bug also reveals `GLim.log`.
- OSC remote control (`src/osc_remote.py`) listens on UDP 8010 and replies to 8011 by default, so it never clashes with Whorld's 8000/8001 when both run (until beta.5 GLim used 8000/8001). The switch and ports live in `prefs.json` under `"osc"` (`{"enabled", "port", "feedback_port"}`), set in Settings > Input; `OscRemote.restart()` applies them. The TouchOSC layouts' notes name the default ports: rebuild them (`tools/build_touchosc.py`) if the defaults change.
- The update check (`glim/updates.py`) sends only GLim's version in the User-Agent. Its settings live in `prefs.json` under `"updates"`. `GLIM_UPDATE_TEST_VERSION=<version>` pretends to be another version.
- Some files have Windows line endings (CRLF), e.g. `src/main_gui.py`, `src/ctk_fixes.py`, `tools/make_notices.py`; the rest have LF. Keep each file's endings when editing (a script that rewrites a file must preserve them): check with `git diff --stat` that only the lines you changed show up.
- FFGL plugins GLim builds get bundle IDs `com.busysquirrel.glim.plugin.*`: leave them, so rebuilt plugins keep their identity.

## Testing without touching the user's own GLim
The user's settings are in `~/Library/Application Support/GLim` (`prefs.json`, `GLim.log`). For tests that would write there, run from a small script that points `glim.prefs._path` (and `error_log.path`) at a scratch folder before importing `main_gui`, then drives the window with `after()` calls. Remove scratch files afterwards.

## How the user likes to work
- Claude builds and checks a change; the user tests; commit only when asked, then push. Commit specific files, small commits, ending with the `Co-Authored-By` line.
- Explain what the user will notice, in plain words. Ask, with a recommendation, when there are real choices, and before adding a dependency.
- No personal information in the repository: no names beyond the copyright line, no home paths, e-mail addresses or signing team identifiers.
- A task isn't done until it's checked: tests, the self-test, and for UI changes running the app and looking at it (describe what was checked).
