# Windows release: handoff

How to make the Windows build of a GLim release on the Windows laptop, and add it to the GitHub release that the Mac side already published. Written for beta 5. A person or Claude Code on the laptop can follow it: commands are for PowerShell, run from the repository folder.

**State on 2026-12-12:** `v0.9.0-beta.5` is published as a pre-release with the Mac zip and, as a stopgap, the **beta 3** Windows zip (`GLim-0.9.0-beta.3-windows.zip`). The release notes say that a new Windows build will follow. Windows users have had none of betas 4 and 5 yet.

## What changed for Windows since beta 3

Check these by hand, because no Windows build has had them yet:

- **Update checks** (beta 4): the **Check for Updates** link in the Log row, and a check on startup. The packaged exe bundles `certifi` for HTTPS.
- **Report a Bug / Request a Feature** links (beta 4): they open the GitHub forms with version, system and GPU filled in. Report a Bug also opens the folder that holds `GLim.log`.
- **Error log** (beta 4): `GLim.log` in `%APPDATA%\GLim`, next to `prefs.json`: the Log panel's lines, tracebacks and crash reports.
- **The output window stays on top** (beta 4): the detached output window uses GLFW's FLOATING hint on Windows. **This has never been tested on Windows.** Detach the output and click GLim's window: the output should stay in front. Fullscreen, then Esc, should bring it back to floating, still in front.
- **Fix for `o -= o;`** (beta 5, `glim/convert.py`): Shadertoy shaders that start with it had garbage pixels.
- **Not on Windows:** two-finger swipes, and the Tk 9 scrolling fixes, are macOS only. Windows uses Python 3.13 with Tk 8.6 (3.10 until Pillow 13, which fixes its security alerts and needs 3.11).
- **MIDI** (View › MIDI Learn, Ctrl+Alt+L; Settings › Input): GLim reads MIDI through WinMM. **Never tried on Windows.** With a controller plugged in, check it's listed, learn a knob onto a slider and a pad onto a button, and unplug and replug it.
- **Live audio** (Settings › Input › Audio; View › Modulation, Ctrl+Alt+7; Audio menu): choose a microphone or VB-Cable, check the level bar moves, a shader with an audio input reacts, a Level row moves a parameter, and the beat line shows a tempo with music that has a beat. Windows asks nothing for the microphone the first time, unless it's turned off in Settings › Privacy. Sound from apps is macOS only: on Windows, use VB-Cable.
- **Ableton Link** (Audio › Ableton Link, or the Modulation window): with Ableton Live (or another Link app) on the same network, turn Link on in both; Windows Firewall asks whether GLim may use the network (allow private networks). The Modulation window should show "1 Link app" and Live's tempo, and the beat should follow Live's.
- **Packaging:** `requirements.txt` now pins most packages (PyInstaller 6.22.3, certifi, …). `GLim.spec` changed only in its Mac block.

## 1. Prerequisites (the laptop should already have them)

- **64-bit Python 3.13** (`py -3.13 --version`): GLim's Windows build uses 3.13, the newest SpoutGL 0.1.1 has wheels for. Install it from python.org if `py` doesn't list it.
- **Git**, and **GitHub CLI** (`gh auth status`) to upload to the release.
- **CMake** and **Build Tools for Visual Studio** with "Desktop development with C++": the self-test builds a plugin.
- A GPU with OpenGL 4.1.

## 2. Get the release's code

```powershell
git checkout main
git pull
git fetch --tags
git log -1 --format="%h %s" v0.9.0-beta.5       # f0c3406 GLim 0.9.0-beta.5
Select-String '__version__' glim\__init__.py    # 0.9.0-beta.5
# main may be ahead of the tag only in docs: this should list no code
git diff --stat v0.9.0-beta.5 -- glim src templates GLim.spec compile.py requirements.txt tools assets
```

If that diff lists code, build from the tag instead (`git checkout v0.9.0-beta.5`, and `git checkout main` afterwards), so the exe matches the Mac app.

## 3. A fresh venv

The requirements changed a lot since beta 3, so start over rather than upgrading the old venv:

```powershell
if (Test-Path venv) { Remove-Item -Recurse -Force venv }
py -3.13 -m venv venv
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\pip install -r requirements.txt
venv\Scripts\pip check
venv\Scripts\pip freeze > $env:TEMP\glim-win-freeze.txt
```

**Pin the Windows versions.** `requirements.txt` says the Windows build "leaves a few unpinned until it's next made", and this is that build. From the freeze, pin with `; sys_platform == "win32"`:
- `SpoutGL`;
- anything Windows pulls in that isn't listed, such as cffi and pycparser for sounddevice, and darkdetect.

Update the header's comment so it no longer says Windows is unpinned. Then rebuild the venv from the edited file to check that it installs. These pins are a repo change: commit them in step 10.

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
- `GLim 0.9.0-beta.5`;
- `ok=True validated=True`;
- `built ...` (a `.dll`);
- `sender Spout: ok`;
- `osc: ok`;
- `midi: ok (... inputs)`;
- `audio: ok (PortAudio ..., ... inputs)`;
- `link: ok`;
- `updates: ok (... releases, newest 0.9.0-beta.5)`.

There should be no `Traceback`. `updates: HTTP Error 403: rate limit exceeded` also shows that HTTPS works, but it shouldn't happen on a home connection.

Then double-click `dist\GLim.exe`. Check the title bar says 0.9.0-beta.5, play a shader, and detach the output window.

**Update check from an older version:** `$env:GLIM_UPDATE_TEST_VERSION = "0.9.0-beta.4"; venv\Scripts\python src\main_gui.py` should offer beta 5 and show its "What's new" section. Clear the variable afterwards with `Remove-Item Env:GLIM_UPDATE_TEST_VERSION`.

## 8. Zip

The layout is the same as the Mac zip and the beta 3 Windows zip: one `GLim-<version>` folder at the top.

```powershell
$v = "0.9.0-beta.5"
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
gh release upload v0.9.0-beta.5 $zip
gh release delete-asset v0.9.0-beta.5 GLim-0.9.0-beta.3-windows.zip --yes
gh release view v0.9.0-beta.5 --json assets --jq ".assets[].name"
```

Download the zip back and check that its hash matches `Get-FileHash` from step 8.

Then edit the release notes: `gh release view v0.9.0-beta.5 --json body --jq .body > notes.md`, edit, then `gh release edit v0.9.0-beta.5 --notes-file notes.md`, and delete notes.md.
- The Windows row of the Downloads table becomes ``GLim-0.9.0-beta.5-windows.zip`: 64-bit Windows 10 or 11``, without the "Still beta 3" sentence.
- The beta 4 changes also reach Windows users for the first time. Say so in a line under "What's new", for example: "On Windows, this is the first build since beta 3: it also brings beta 4's update checks, Report a Bug / Request a Feature, the error log and the output window that stays on top."

Keep the release a **pre-release**.

## 10. Commit

Commit the Windows pins in `requirements.txt`, plus any fixes the testing needed. Use small commits that end with the `Co-Authored-By` line, and push to main. Keep each file's line endings: `git diff --stat` should show only the lines you changed. If something here was wrong or missing, fix this file in the same push.

## Website

https://glim.sqrl.biz (repository `bzsqrl/glimsqrlbiz`) links to the Releases page and names the zip only as `GLim-<version>-windows.zip`, so it needs no change for this build.
