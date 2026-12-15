# Windows release: handoff

How to make the Windows build of a GLim release on the Windows laptop, and add it to the GitHub release that the Mac side already published. Written for beta 6. A person or Claude Code on the laptop can follow it: commands are for PowerShell, run from the repository folder.

**State on 2026-12-15:** `v0.9.0-beta.6` is published as a pre-release with the Mac zip and, as a stopgap, the **beta 5** Windows zip (`GLim-0.9.0-beta.5-windows.zip`). The release notes say that a Windows build of beta 6 will follow. Windows users are offered beta 6 by the update check already, and find beta 5 there.

## What changed for Windows since beta 5

Almost everything in beta 6 is new to Windows, and **none of it has been run on Windows yet**: the Mac side built and tested it, and CI's Windows job only runs the shader tests. Go through it by hand (step 5), on the source first, then the exe. The manual (`USER_MANUAL.md`) has the details of each.

- **Python 3.13** (was 3.10 for beta 5), for Pillow 13. Tk is still 8.6. A fresh venv is needed (step 3).
- **Perform** is the first view and shows at launch: a large picture, the playlist on the left, the **Perform Bar** under the picture. Check the bar's items from the left: the eye (Blackout, **Ctrl+B**: fades to black), ⏸ and ⟲, fps, the shader's name, the place (5 / 18: click the halves), ▶ Auto Advance, then Spout, ⧉ and ⛶. Studio and Queue: **Ctrl+1 / 2 / 3**.
- **Keys as Whorld's:** **Shift+Space** pauses, **Ctrl+Space** steps (Windows only; macOS uses ⌥Space), **Shift+Delete** restarts (or **Delete** over the picture), **↓ / ↑** play the next / previous shader, **→ / ←** cue, **Return** plays the cue, **?** shows the Info Overlay. A key must act once, not twice.
- **Menus as Whorld's**, in a bar under the title bar: File, Edit, Shader, Audio, View, Window, Help, with **Ctrl** for ⌘ and **Alt** for ⌥. Check that **Ctrl+O** and **Ctrl+D** in the code box open a shader and detach, not Tk's own text keys, and that **Ctrl+V** pastes once.
- **Settings** (**Ctrl+,**, File › Settings…, or Settings at the Log heading): tabs General, Appearance, Input.
- **OSC on ports 8010 and 8011** (were 8000 and 8001), set in Settings › Input. Windows Firewall asks again: allow private networks. Check TouchOSC with the layouts in `touchosc\`.
- **Themes** (Settings › Appearance): Night, Day, Graphite, Graphite Light, Midnight Blue, Ember, Neon, High Contrast and System. A new theme must show **at once** in every open window, with nothing left in the old colours (open Settings, Modulation and MIDI Learn too). The title bar should turn light or dark with the theme (DwmSetWindowAttribute). **System** follows Windows' light or dark mode (Settings › Personalization › Colors) within a second or two. Choosing a theme resets the accent and Background to its own. The shared theme file is in `%APPDATA%\sqrl` (there's no Whorld on Windows to share it with).
- **File › Restart GLim**, just above Exit: GLim quits and opens again with the same Queue. It uses PowerShell (`Wait-Process`, then `Start-Process`) and has **never been tried on Windows**. Try it from source and from the exe, from a folder whose path has a space in it.
- **Playlists** (File › Playlist: Ctrl+Shift+N, Ctrl+Shift+O, Ctrl+Alt+S, Ctrl+Alt+Shift+S): save the Queue, open it again, **Open Recent**, the **(edited)** mark. Saved in Documents › GLim › Playlists. Check that a playlist saved on a Mac (paths with `/`) opens on Windows, if one is to hand.
- **Documents › GLim**: Shaders (the 18 shaders, copied at the first launch) and Exports. GLim starts by playing the Shaders folder. Try the first launch with a new Windows user, or move `%APPDATA%\GLim` and `Documents\GLim` aside and back afterwards.
- **Crossfade** between playlist shaders (Settings › General, 1 second at first), on the picture and in the output window.
- **Info Overlay** (**?** or View › Show Info Overlay): readable in the picture's corner, in the output window and fullscreen; never in what Spout sends (check in Resolume or OBS).
- **Mouse rules:** double-click the picture to detach it, and double-click the output window to dock it; right-click a slider or its value to put it back.
- **Hover tips** (View › Show Tips on Hover, **Ctrl+Alt+I**), and one-line parameter rows with the new slider (Studio's **Edit** shows the two-line rows).
- **Shader changes don't stall the picture:** play through the queue with ↓ and watch for a stop at each change.
- **MIDI** (View › MIDI Learn, **Ctrl+Alt+L**; Settings › Input): GLim reads MIDI through WinMM. With a controller plugged in, check it's listed, learn a knob onto a slider and a pad onto a button, and unplug and replug it. A MIDI input can be open in only one app on Windows.
- **Live audio** (Settings › Input › Audio; View › Modulation, **Ctrl+Alt+7**; the Audio menu): choose a microphone or VB-Cable, check the level bar moves, a shader with an audio input reacts, a Level row moves a parameter, and the beat line shows a tempo with music that has a beat. Windows asks nothing for the microphone the first time, unless it's turned off in Settings › Privacy. Sound from apps is macOS only: on Windows, use VB-Cable.
- **Ableton Link** (Audio › Ableton Link, or the Modulation window): with Ableton Live (or another Link app) on the same network, turn Link on in both. The Modulation window should show "1 Link app" and Live's tempo, and the beat should follow Live's.
- **No more NDI**, and GLim is GPLv3+: `LICENSE.txt` in the zip is the GPL, and `THIRD_PARTY_NOTICES.txt` lists Link and has no NDI.
- **Not on Windows:** two-finger swipes, the Tk 9 scrolling fixes and sound from apps are macOS only. The Dock icon fix in beta 6 was macOS only: just check the taskbar and Alt+Tab icons still look right.

## 1. Prerequisites (the laptop should already have them)

- **64-bit Python 3.13** (`py -3.13 --version`): GLim's Windows build uses 3.13, the newest SpoutGL 0.1.1 has wheels for. Install it from python.org, or `winget install --id Python.Python.3.13 -e --scope user`, if `py` doesn't list it (the installer still asks for an admin prompt, which may open behind other windows).
- **Git**, and **GitHub CLI** (`gh auth status`) to upload to the release.
- **CMake** and **Build Tools for Visual Studio** with "Desktop development with C++": the self-test builds a plugin.
- A GPU with OpenGL 4.1.
- For checking: a MIDI controller, VB-Cable or a microphone, Ableton Live or another Link app, Resolume or OBS, and TouchOSC on a phone or tablet, as far as they're to hand.

## 2. Get the release's code

```powershell
git checkout main
git pull
git fetch --tags
git log -1 --format="%h %s" v0.9.0-beta.6       # 5166a92 GLim 0.9.0-beta.6
Select-String '__version__' glim\__init__.py    # 0.9.0-beta.6
# main may be ahead of the tag only in docs: this should list no code
git diff --stat v0.9.0-beta.6 -- glim src templates GLim.spec compile.py requirements.txt tools assets
```

If that diff lists code, build from the tag instead (`git checkout v0.9.0-beta.6`, and `git checkout main` afterwards), so the exe matches the Mac app.

## 3. A fresh venv

The Python version changed (3.10 to 3.13) and several packages were added (sounddevice, numpy, LinkPython-extern), so start over rather than upgrading the old venv:

```powershell
if (Test-Path venv) { Remove-Item -Recurse -Force venv }
py -3.13 -m venv venv
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\pip install -r requirements.txt
venv\Scripts\pip check
venv\Scripts\pip freeze > $env:TEMP\glim-win-freeze.txt
```

**Check the Windows pins.** Compare the freeze with `requirements.txt`: anything Windows pulls in that isn't listed gets pinned with `; sys_platform == "win32"`. Then rebuild the venv from the edited file to check that it installs, and update the header's comment to say beta 6 was built on Windows too. These are repo changes: commit them in step 10.

## 4. Tests (on this laptop's GPU)

The expected counts are the same as in CI (`.github/workflows/ci.yml`). A suite exits 1 and prints FAILED if they differ.

```powershell
venv\Scripts\python tests\run_corpus.py --isf --expect OK=38,STATIC=2 --expect-isf OK=27,n/a=13
venv\Scripts\python tests\run_corpus.py --isf --dir tests\fixtures --expect OK=6,STATIC=6 --expect-isf OK=9,n/a=3
venv\Scripts\python tests\run_corpus.py --isf --dir original-shaders --expect OK=18 --expect-isf n/a=18
```

## 5. Try it from source

Run `venv\Scripts\python src\main_gui.py` and go through the list in "What changed for Windows" above. Also:
- play a few original shaders;
- send over Spout, and check that Resolume or OBS sees **GLim**;
- build one plugin and load it in Resolume.

Note what doesn't work. Fix small things here (and commit them in step 10); for anything larger, ask before going on with the release.

## 6. Build

```powershell
venv\Scripts\python compile.py
```

This makes `dist\GLim.exe`, a one-file windowed exe that isn't code-signed. Next to it go `LICENSE.txt`, `THIRD_PARTY_NOTICES.txt`, `USER_MANUAL.html`, `original-shaders\` and `touchosc\`.

## 7. Self-test the exe

The self-test always exits 0, so check its log. The exe is windowed, so wait for it, or PowerShell returns at once. Wait for the GLim process itself, not with `Start-Process -Wait`: that waits for every process GLim started too. The plugin build leaves the Visual C++ tools' `vctip.exe` running for a long time, and `-Wait` hangs until it exits:

```powershell
$check = Join-Path $env:TEMP "glim-selftest"
Remove-Item -Recurse -Force $check -ErrorAction SilentlyContinue
$shader = (Get-ChildItem original-shaders\*.fs | Select-Object -First 1).FullName
(Start-Process -PassThru dist\GLim.exe -ArgumentList "--selftest", "`"$shader`"", "`"$check`"").WaitForExit()
Get-Content "$check\selftest.log"
```

The log should have:
- `GLim 0.9.0-beta.6`;
- `ok=True validated=True`;
- `built ...` (a `.dll`);
- `sender Spout: ok`;
- `osc: ok`;
- `midi: ok (... inputs)`;
- `audio: ok (PortAudio ..., ... inputs)`;
- `link: ok`;
- `updates: ok (... releases, newest 0.9.0-beta.6)`.

There should be no `Traceback`. `updates: HTTP Error 403: rate limit exceeded` also shows that HTTPS works, but it shouldn't happen on a home connection.

Then double-click `dist\GLim.exe`. Check the title bar says 0.9.0-beta.6, play a shader, detach the output window, switch theme, and use **File › Restart GLim** once from the exe.

**Update check from an older version:** `$env:GLIM_UPDATE_TEST_VERSION = "0.9.0-beta.5"; venv\Scripts\python src\main_gui.py` should offer beta 6 and show its "What's new" section. Clear the variable afterwards with `Remove-Item Env:GLIM_UPDATE_TEST_VERSION`.

## 8. Zip

The layout is the same as the Mac zip and the earlier Windows zips: one `GLim-<version>` folder at the top.

```powershell
$v = "0.9.0-beta.6"
$stage = "_release\GLim-$v"
Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $stage | Out-Null
foreach ($f in "GLim.exe", "LICENSE.txt", "THIRD_PARTY_NOTICES.txt", "USER_MANUAL.html", "original-shaders", "touchosc") {
    Copy-Item -Recurse "dist\$f" $stage
}
$zip = "_release\GLim-$v-windows.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path $stage -DestinationPath $zip
Get-FileHash $zip
```

Unzip it somewhere else and run that copy's `GLim.exe` once. `_release` is gitignored.

## 9. Add it to the GitHub release

Ask before each of these steps: they change the public release.

```powershell
gh release upload v0.9.0-beta.6 $zip
gh release delete-asset v0.9.0-beta.6 GLim-0.9.0-beta.5-windows.zip --yes
gh release view v0.9.0-beta.6 --json assets --jq ".assets[].name"
```

Download the zip back and check that its hash matches `Get-FileHash` from step 8.

Then edit the release notes: `gh release view v0.9.0-beta.6 --json body --jq .body > notes.md`, edit, then `gh release edit v0.9.0-beta.6 --notes-file notes.md`, and delete notes.md.
- Remove the line "**Windows:** the Windows build of beta 6 will follow. Until then the Windows zip here is beta 5's."
- The Windows row of the Downloads table becomes ``GLim-0.9.0-beta.6-windows.zip`: 64-bit Windows 10 or 11``, without "for now".
- If something in "What's new" doesn't work on Windows and isn't fixed, say so there.

Keep the release a **pre-release**.

## 10. Commit

Commit the Windows pins in `requirements.txt`, plus any fixes the testing needed. Use small commits that end with the `Co-Authored-By` line, and push to main. Keep each file's line endings: `git diff --stat` should show only the lines you changed. If something here was wrong or missing, fix this file in the same push. Note in `CLAUDE.md` what has now been checked on Windows (it says MIDI's WinMM half hasn't been).

## Website

https://glim.sqrl.biz (repository `bzsqrl/glimsqrlbiz`) links to the Releases page and names the zip only as `GLim-<version>-windows.zip`, so it needs no change for this build.
