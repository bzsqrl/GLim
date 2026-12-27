# GLim User Manual

**GLim** plays GLSL shaders live and turns them into plugins for your VJ software. It reads fragment shaders written in the ISF, Shadertoy and GLSL Sandbox formats, and plain GLSL.

GLim comes with 18 shaders you can use however you like. Shaders written by other people keep their authors' licenses, including in the plugins and ISF files you make from them: see *Shaders from other people* before you use one.

**Play shaders live**

- **Ready to play:** GLim opens in **Perform**, a large picture with the playlist beside it and the Perform Bar under it, playing the first shader of its shader folder (Documents › GLim › Shaders, or a folder you choose), with the rest of the folder lined up in the **Queue**.
- **Playlists:** drop a folder of shaders on the **Queue** tab, then play through them with **↓** / **↑** (cue the next with **→** and play it with **Return**, as in Whorld), or click **▶** in the Perform Bar (**Auto Advance**) to play them as a slideshow that changes every few seconds and loops.
- **Fullscreen and output window:** show the shader fullscreen, or in its own window on a second monitor or a projector, while GLim stays free to use.
- **Spout / Syphon:** send it to Resolume, MadMapper, OBS, TouchDesigner and other apps on the same computer, at 1920×1080 and about 60 fps, GPU to GPU (Spout on Windows, Syphon on macOS).
- **TouchOSC remote control:** run playback, the playlist, the slideshow, the outputs and the shader's parameters from a phone or tablet. Layouts for both are included.
- **MIDI Learn:** map the knobs and pads of a MIDI controller to the shader's parameters, the Perform Bar and the queue, as in Whorld.
- **Live audio:** shaders that listen (Shadertoy's audio channel, ISF's audio and FFT inputs) hear a microphone, any audio input or (macOS 14.2 and later) the sound an app plays, and **audio modulation** moves any shader's parameters with the music, or changes shader on a beat, as in Whorld. **Ableton Link** keeps that beat in time with Ableton Live and other Link apps.
- **Live parameters:** every parameter gets a slider, switch or menu that changes the shader as it plays; your settings are saved with the shader.

All of these keep running as you switch shaders, so a queue of shaders can drive a whole show.

**Convert shaders**

- **FFGL 2 plugins** for Resolume 7.21.3+ and other FFGL hosts (`.dll` on Windows, universal `.bundle` on macOS)
- **ISF 2 files** (`.fs`) for MadMapper, VDMX, Millumin and other ISF hosts

---

## What's in the package

| File | What it is |
| :-- | :-- |
| `GLim.exe` (Windows) or `GLim.app` (macOS) | The app. There's no installer: it runs from wherever you put it. |
| `touchosc` | TouchOSC layouts for remote control (see *Remote control* below) |
| `original-shaders` | 18 ISF shaders made for GLim, to try it with. GLim also copies them into Documents › GLim › Shaders the first time it starts. They're public domain (CC0): use them however you like. Fourteen are psychedelic patterns that evolve over time, each with sliders to play with; three of them use feedback buffers and build up over a few seconds (`feedbackSwirl`, `reactionBloom`, `inkMarble`). The other four are building blocks to layer into your own looks (see *Building blocks* below). |
| `USER_MANUAL.html` | This manual |
| `LICENSE.txt` | GLim's license (GNU GPL, version 3 or later) |
| `THIRD_PARTY_NOTICES.txt` | The licenses of the software by others inside GLim |

## System requirements

**Windows**
- 64-bit Windows 10 or 11.
- A graphics card with **OpenGL 4.1** or later and its manufacturer's driver (practically any NVIDIA, AMD or Intel graphics from 2012 on). GLim renders every shader on your graphics card, so it doesn't work in a virtual machine or over Remote Desktop.
- *Only for building FFGL plugins:* Microsoft's free Build Tools for Visual Studio (see *Installing on Windows*). Everything else works without them.

**macOS**
- A Mac with **Apple Silicon** or an **Intel** processor.
- **macOS 13 Ventura** or later.
- *Only for building FFGL plugins:* Apple's free Xcode Command Line Tools and CMake (see *Installing on macOS*).

**For the plugins you make:** Resolume 7.21.3 or later, or another FFGL 2 host. Mac plugins are universal: they also run on Intel Macs (macOS 10.15+).

## Installing on Windows

1. Right-click the zip, choose **Extract All…**, and extract it to a folder you can write to, such as Documents or the Desktop.
   - Don't start GLim.exe from inside the zip: Windows would run it from a temporary folder, and the plugins it builds would be lost.
   - Don't put it in `Program Files`: GLim saves each shader's settings next to the shader, including the shaders that come with it.
2. Double-click **GLim.exe**. It isn't code-signed yet, so Windows may say *Windows protected your PC*: click **More info**, then **Run anyway**. Windows asks only once. Some antivirus apps also scan it the first time, which can take a while.
3. GLim takes a few seconds to start (it unpacks itself each time).
4. Windows Firewall asks whether GLim may use the network. Allow it on **private networks**: remote control needs it. Everything else works without it.

**To build FFGL plugins** (optional: the preview, Export ISF, Spout and remote control work without it):

1. Download the free **Build Tools for Visual Studio** from [visualstudio.microsoft.com/visual-cpp-build-tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) and run it. If you already have Visual Studio 2022 or later, open the Visual Studio Installer and modify your installation instead.
2. Tick the **Desktop development with C++** workload and click **Install**. Its default parts are all GLim needs (they include CMake). The download is several GB.
3. If GLim was running, restart it.

Without them, **Build FFGL** says what's missing and where to get it.

## Installing on macOS

1. Double-click the zip to unpack it, and drag **GLim.app** to your **Applications** folder (or wherever you like).
2. Double-click GLim.app. GLim is signed and notarized by Apple, so the first time macOS only asks whether you want to open an app downloaded from the Internet: click **Open**.
3. When GLim first uses the network (remote control), macOS asks whether it may find devices on your local network: click **Allow**.
4. When you first build a plugin, macOS may ask once for access to your Documents folder (GLim looks there for Resolume's *Extra Effects* folder): click **Allow**.

**To build FFGL plugins** (optional: the preview, Export ISF, Syphon and remote control work without it):

1. Install the **Xcode Command Line Tools**: open Terminal, type `xcode-select --install`, press Return, and click **Install**. The full Xcode app isn't needed (if you have it, this step is already done).
2. Install **CMake**: download the macOS `.dmg` from [cmake.org/download](https://cmake.org/download/) and drag **CMake.app** to Applications. If you use Homebrew, `brew install cmake` works too.
3. If GLim was running, restart it.

Without CMake, **Build FFGL** says what's missing.

## First launch

GLim has three views, chosen at the top: **Perform** (for playing: it opens in this one), **Studio** (shader code, Build and Export) and **Queue** (gathering shaders, and building or exporting many). Studio and Queue show the **Log** at the bottom, which reports everything GLim does; Perform hides it, for a larger picture, and shows warnings and errors in the Perform Bar for a few seconds instead. Its first lines include GLim's version, the graphics card GLim uses (`GPU: …`) and the address for remote control (`OSC remote control: …`). If it says *GPU validation unavailable* instead, see *Troubleshooting*.

The first time it starts, GLim makes a **GLim** folder in your Documents folder, with two folders in it:
- **Shaders**, into which it copies the 18 shaders that come with GLim (once only: delete or change them as you like);
- **Exports**, where **Export ISF** first offers to save, and **Build FFGL** too when there's no Resolume *Extra Effects* folder.

**Every time it starts**, GLim brings back the **Queue** you had: the playlist you had open (*Playlists*, below), or the Queue as you left it, saved or not. The first time, or after a **New Playlist** left empty, it puts every shader in its shader folder (and the folders inside it) into the Queue instead. Either way it plays the first one in the **Studio** tab's preview. The output window, fullscreen and the senders stay off until you turn them on, so nothing reaches a projector or another app yet. The shader folder is **Documents › GLim › Shaders** until you choose another: adding a folder to the Queue (**📁**, or dropping one folder on it) makes that folder the one loaded next time, and **Settings → General → Shaders** shows it, with **Choose…** and **Default** (back to Documents › GLim › Shaders). If the folder has gone (an unplugged drive, say), GLim loads Documents › GLim › Shaders instead and says so in the Log.

A first tour, with the shaders that come with GLim:

1. GLim opens in **Perform**, playing the first shader, with the playlist on the left and a slider, switch or menu for each of its parameters on the right. Click a shader in the playlist to cue it, double-click to play it.
2. Move a slider to change the shader as it plays.
3. With the pointer over the preview, press **↓** and **↑** to play the next and previous shader in the queue (see *Playlist keys* below), or click **▶** (**Auto Advance**) to play it as a slideshow.
4. Click **⧉** in the Perform Bar to open an output window. Drag it to a second monitor and double-click it, or press **⌘F** (Windows: **Ctrl+F**), to make it fullscreen; **Esc** brings it back.
5. Switch to **Studio** and click **Build FFGL** to make a plugin of the shader that's showing (this needs the build tools above). GLim asks where to put the plugin (`.dll` on Windows, `.bundle` on macOS): choose **Documents\Resolume Arena\Extra Effects** (macOS: `~/Documents/Resolume Arena/Extra Effects`), which Resolume scans by default (more folders can be added in Resolume's *Preferences → Video*). The first time, the dialog opens there if that folder exists. The first build takes about a minute, because it sets up a build workspace and compiles the FFGL SDK; after that, a plugin takes a couple of seconds.
6. Restart Resolume. A shader that makes its own picture appears under **Sources**, one that changes a clip under **Effects**.
7. **Export ISF** saves the shader as an `.fs` file for MadMapper, VDMX, Millumin and other ISF hosts.

GLim saves each shader's settings (slider values, ranges, names) in a `<shader>.glim.json` file next to the shader, so keep your shaders in a folder you can write to.

## Updating and uninstalling

**Update checks:** once a day, a few seconds after it starts, GLim asks GitHub whether a newer version has been released. If there is one, it shows what's new, with a **Download…** button that opens the release page; **Skip This Version** stops it asking about that one. If you're running a beta, you're offered betas too; otherwise only full releases. Nothing appears while the output is fullscreen: it waits until you leave fullscreen. **Check for Updates** (in the GLim menu on macOS, the Help menu on Windows) checks now, and the **Check for updates automatically** box, in its window and in **Settings → General**, turns the daily check off or on.

**To update**, replace GLim.exe (or GLim.app) with the new one. Your shaders' settings stay, since they're next to the shaders. If the TouchOSC layouts changed, copy them to your phone or tablet again: TouchOSC keeps its own copy.

**To uninstall**, delete GLim.exe (or GLim.app). GLim installs nothing else, but it leaves:
- its build workspace: `%LOCALAPPDATA%\GLim` (macOS: `~/Library/Caches/GLim`);
- its preferences (the folders you last chose to save into, the shader folder, the update-check settings and those in Settings) and its log, `GLim.log`: `%APPDATA%\GLim` (macOS: `~/Library/Application Support/GLim`);
- the theme you chose and your own themes, shared with Whorld: `%APPDATA%\sqrl` (macOS: `~/Library/Application Support/sqrl`; leave it if you use Whorld);
- the `.glim.json` settings files next to your shaders;
- the **GLim** folder in Documents (Shaders and Exports), with what you've put in it.

The Build Tools, Command Line Tools and CMake are uninstalled separately, if you installed them for GLim.

## Shaders from other people

Shaders you find online belong to the people who wrote them. GLim converts the code but doesn't change who owns it: a shader's license also covers the plugins and ISF files you make from it, and performing with them.

Before you use someone else's shader in a show, or share what you build from it:

- **Find its license.** It's usually in a comment at the top of the code, or on the page you got the shader from.
  - Code on Shadertoy is under **CC BY-NC-SA 3.0** unless its author says otherwise.
  - ISF and GLSL Sandbox shaders vary.
  - Code with no license at all isn't free to reuse: ask its author.
- **Respect non-commercial terms.** Many shaders may not be used commercially, and commercial use can include paid gigs and commissioned visuals. If you're not sure, ask the author.
- **Respect share-alike terms.** If you share something made from a share-alike shader, share it under the same license.
- **Keep the credit.** Leave the author's name and link in the code. GLim keeps the code's comments, so a credit at the top stays with your plugin and ISF file. An ISF shader's `CREDIT` (and the author and link from a Shadertoy JSON export) also becomes the plugin's About text and the exported ISF file's `CREDIT`. For other shaders, the exported ISF file says *Converted with GLim*: put the author's name there before you share it.

What you make with GLim is yours, apart from what belongs to the shader's author. The shaders that come with GLim are public domain (CC0), so the plugins and ISF files you make from them are free to use and share.

Plugins that GLim builds also contain code from the FFGL SDK (and on Windows, GLEW). Their licenses, in `THIRD_PARTY_NOTICES.txt`, ask that their notices go with any plugins you share.

---

## Using GLim

Whenever GLim writes files (**Build FFGL**, **Export ISF**, or saving shader code), it asks where. Each dialog opens in the folder you chose last time for that kind of file (plugins, ISF files or shader code), also after you restart GLim, and the Queue and Studio tabs share these folders. The first time, plugins start in Resolume's *Extra Effects* folder if there is one, shader code next to the shader, and the rest in Documents › GLim › Exports.

### Queue tab

The queue is the list of shaders to build, export or play.

1. Drop shader files or folders onto the **Queue** (or use **+** to add files and **📁** to add a folder). A folder added with **📁**, or dropped on its own, becomes the shader folder GLim loads when it starts (see *First launch*).
2. Click **Build FFGL** to make FFGL plugins, or **Export ISF** to make `.fs` files. Each asks for a folder.
3. If you built plugins into a folder Resolume scans (see *First launch*), restart Resolume. Otherwise, copy them to one first.

In the queue, select rows with a click (Shift/Ctrl-click for several), or press **Ctrl+A** (⌘A on macOS) to select them all. Ctrl+A works anywhere on the Queue tab; in text fields it keeps its usual meaning.
- **With rows selected**, **Reset**, **Analyze**, **Build FFGL** and **Export ISF** act on just those rows, and show how many in brackets, e.g. **Build FFGL (3)**. Selected rows are rebuilt even if they're already done. Click empty space in the list or press **Esc** to deselect; the buttons then work on the whole queue again (Build skips rows that are already done).
- **Reset** sets built and failed rows back to Pending, so **Build FFGL** converts them again (for example after changing settings) without reloading the files. **Clear Completed** removes the built rows; **Clear All** empties the queue.
- **Delete** removes the selected rows. Right-click for the same actions plus **Open in Studio**; double-clicking a row also opens it in the editor. On macOS, Control-click also opens the menu.
- **Switching to the Studio tab** (its button, or **Shift+Tab**) loads a shader from the queue and sets what the playlist keys and the slideshow step through: with **one row selected**, that row, stepping through the whole queue; with **several selected**, the first of them, stepping through only those; with **none selected**, the first row, stepping through the whole queue. An empty queue loads nothing. If you come back without changing the queue or its selection, Studio stays on the shader it was showing, so you can glance at the queue mid-playlist. Double-click or **Open in Studio** always loads the row.
- **Shift+Tab** switches between the Queue and the view you came from (Perform or Studio), from anywhere in the window. **⌃⌘1**, **⌃⌘2** and **⌃⌘3** (Windows: **Ctrl+1**, **2**, **3**) choose Perform, Studio and Queue, as Whorld's layouts, and so does the Window menu.
- Drag the column header edges to resize columns. The **Size** column shows each shader file's size. Click the **Filename**, **Type**, **Size** or **GPU** heading to sort the queue by it (click again to reverse; Size and GPU start with the largest). The sorted order becomes the queue's order, for builds and for ← / → and the slideshow.
- **Analyze** (beside **Clear All**: it measures, while **Build FFGL** and **Export ISF**, on the right, make files) fills the **GPU @1080p** column with each shader's GPU load (see *GPU load* below), for the selected rows or the whole queue. Press it again to stop (it reads **Stop Analysis** meanwhile; **Build FFGL** likewise reads **Cancel Build**). Sorting by GPU puts the heaviest first; ⚠ marks shaders that can't hold 60 fps at 1080p on this computer. The log names the heaviest one.

### Playlists

A playlist is the Queue saved as a file (**File → Playlist**, as in Whorld; Windows: Ctrl+Shift+N, Ctrl+Shift+O, Ctrl+Alt+S, Ctrl+Alt+Shift+S): its shaders in order, and the Auto Advance time, so a set for a show can be kept and opened again. The sliders' values aren't in it: **Save Settings** keeps those with each shader, so they come along anyway.

- **Save Playlist As…** asks for a name (the first time in **Documents › GLim › Playlists**); **Save Playlist** saves to the same file again. **Open Playlist…** replaces the Queue with a playlist's shaders (dropping a playlist file on the Queue does too), and **Open Recent** lists the last ten. **New Playlist** empties the Queue.
- The playlist's name shows beside the Queue's buttons and above Perform's list, with **(edited)** once the Queue differs from the file (shaders added, removed or reordered, or another Auto Advance time). New and Open ask first whether to save an edited playlist.
- Quitting doesn't ask: GLim keeps the Queue as it is, edited or not, and has it back at the next launch.
- A playlist notes where each shader is relative to itself, so a folder holding a playlist and its shaders can move, or go to another computer, together. If a shader isn't where it was, GLim looks beside the playlist, then in **Documents › GLim › Shaders**, and lists any it can't find.

### Perform

Perform is for playing, as Whorld's Perform layout: the picture as large as fits (up to 768×432), the Perform Bar under it, the playlist on the left and the parameters on the right, one line each (see *Parameters* below; Studio's **Edit** has their ranges, names and switches). Parameters kept as constants aren't listed.
- **Playlist:** the shaders the playlist keys step through, in the Queue's order: **▶** marks the one playing and **▷** the cued one. Click a shader to cue it (**Return** then plays it), double-click to play it now. Clicking it leaves the keys working: they don't go to the list.
- Perform and Studio show the same shader, with the same output, sending and settings: switching between them changes only the layout. The small preview runs at about 24 fps while the output window is open (10 in Studio).
- The parameters keep the values you move them to until you load another shader; **Save settings** (in Studio) keeps them.

### The Perform Bar

The row of live controls under the picture (in Studio, along the bottom, where the picture is too small for it; in a small window, in Perform too). From the left:
- **The eye:** Blackout (**⌘B**), red while the picture is faded out.
- **⏸** play / pause and **⟲** restart (**⇧Delete**, or **Delete** over the picture).
- **Frames a second** of the output (the output window, fullscreen or sending), amber when frames came late in the last second; *– fps* while nothing is output.
- **The shader playing**, dimmed (in red, after *Blackout ·*, while blacked out); for five seconds after you change a control (a slider, OSC or TouchOSC), that control and its value instead; and warnings and errors, in amber or red.
- **The place in the playlist** (e.g. *5 / 18*): click the left number for the previous shader, the right one for the next. **▷ 7**, shown when a shader is cued, is a button: click it to play the cued shader (as **Go**, **Return**).
- **▶ Auto Advance**, the slideshow (**■** while on, as in Whorld), and its time in seconds: the line under it fills toward the next shader. Right-click it for a usual length (5 seconds to 2 minutes).
- At the right end, the outputs: **Syphon** (Windows: **Spout**), **⧉** the output window and **⛶** fullscreen.

Rest the pointer on any of them for a moment to see what it does and its menu item and key, as in Whorld (**View › Show Tips on Hover** turns the tips off and on).

**The Info Overlay** (**`**, the key left of 1, or **View › Show Info Overlay**), as in Whorld, writes what's going on over the picture's bottom-left corner, large enough to read from across a room: the control you changed last and its value (the shader's name until you change one), the place in the queue with the shader and, with Auto Advance on, the time to the next one, the cue, the frame rate (amber while frames come late), its size and the GPU load if measured, and what's on (Blackout, Pause, Syphon or Spout, audio). Use it to learn the keys or to check a show before it starts. It shows on GLim's picture and in the output window, never in Syphon or Spout. It's off when GLim starts, and going full screen turns it off so the audience doesn't see it by accident; press **`** there to show it anyway. In a text box, **`** types itself.

### Menus

GLim's menus follow Whorld's, with the same names and keys (Windows: **Ctrl** for **⌘**, **Alt** for **⌥**; on Windows the menus are in a bar under the title bar). A key works anywhere in GLim's window, also while you type in the code box, unless it's marked otherwise below.
- **GLim** (macOS): Check for Updates… and Settings… (**⌘,**).
- **File:** **Open Shader…** (**⌘O**, the **+** in Studio), **Save Settings** (**⌘S**, the parameters' values beside the shader), **Save Code As…** (**⇧⌘S**), **Add Shaders to Queue…** and **Add Folder to Queue…**, **Playlist** (**New Playlist** ⇧⌘N, **Open Playlist…** ⇧⌘O, **Open Recent**, **Save Playlist** ⌥⌘S, **Save Playlist As…** ⌥⇧⌘S; see *Playlists*), **Build FFGL Plugin** and **Export ISF…** (the shader in Studio), and **Show Shaders Folder** / **Show Exports Folder**. On Windows also **Settings…** (**Ctrl+,**) and **Exit**.
- **Edit:** Undo, Redo, Cut, Copy, Paste, Delete and Select All, for the text field or code box you're typing in.
- **Shader** (Whorld's Image menu): **Pause** (**⇧Space**), **Step** (**⌥Space**; Windows **Ctrl+Space**), **Restart** (**⇧Delete**, not while you type; or **Delete** with the pointer over the picture or in the output window, as Whorld's Clear), **Next Shader** / **Previous Shader** (**⌘↓** / **⌘↑**), **Random Shader** (**⌘/**), **Auto Advance** (**⇧⌘P**, the slideshow), **Blackout** (**⌘B**), the **Cue** menu (Go, Cue Next / Previous, ten at a time, First, Last and Random, with their keys in the names), and **Analyze** (**⌘Return**). A check mark shows what's on.
- **View:** **Enter Full Screen** (**⌘F**, or double-click the picture), **Enter Full Screen on Other Display** (**⇧⌘F**; while full screen, on to the next display; only with more than one), **Detach** (**⌘D**: the output window; again to dock it), **Show Perform Bar** (**⌥⌘B**; remembered for next time), **Show Tips on Hover** (**⌥⌘I**; Windows **Ctrl+Alt+I**; remembered), **Show Info Overlay** (**`**, see above), **MIDI Learn** (**⌥⌘L**; Windows **Ctrl+Alt+L**; see *MIDI* below), **Modulation** (**⌥⌘7**; Windows **Ctrl+Alt+7**; see *Live audio* below), and the outputs: **Syphon Output** (Windows: **Spout Output**). Syphon has no key: Whorld's ⇧⌘Y is also macOS's Make New Sticky Note, which GLim can't keep from running.
- **Audio** (as Whorld's): **Audio Modulation** (**⌘'**: every modulation row on or off), **Reset to 1.1 When Turned On**, **Reset to 1.1** (**⌘\\**), **Beat Back** / **Beat Forward** (**⌘[** / **⌘]**), **Bar Back** / **Bar Forward** (**⇧⌘[** / **⇧⌘]**), **Half Beat Back** / **Half Beat Forward** (**⌥⌘[** / **⌥⌘]**), **Beat From** (**NoTap**, **Ableton Link** or **Music**), **NoTap Sound**, and **Audio Settings…**. See *Live audio* below.
- **Window:** Perform, Studio and Queue (**⌃⌘1** / **2** / **3**).
- **Help:** GLim Help (the manual online; Windows **F1**), Report a Bug…, Request a Feature…; on Windows also Check for Updates… (on macOS it's in the GLim menu).

### Appearance

**Settings → Appearance** chooses GLim's colours. The theme is shared with Whorld for Mac: choosing one in either app chooses it for both. A new theme shows at once, in every window, also when it's chosen in Whorld; the picture and the outputs keep running. With **System**, GLim follows your computer as it switches between light and dark.
- **Theme:** **Night** (GLim's own, the first time it opens), **Day** (the same, light), **Graphite** and **Graphite Light** (neutral greys and blue, as macOS and Whorld), **Midnight Blue** (deep navy and cyan), **Ember** (warm charcoal and orange), **Neon** (near-black violet and hot pink), **High Contrast** (black, white text and bright borders, for dark rooms), or **System**, which follows your computer's light or dark mode and its accent colour. The window's title bar, the menus and the file dialogs follow the theme's light or dark.
- **Accent:** the colour of the main buttons, the sliders' tracks and what's switched on. Pick one of the dots or **+** for any colour; **Theme's** goes back to the theme's own.
- **Background:** from **Neutral** greys to **Tinted** ones, in the accent's colour; **Theme's** keeps the theme's own greys.
- Choosing another theme sets the accent and background back to its own, so it shows as designed; set them again on top if you like.
- **Save As…** keeps what you see (the theme with your accent and background) as a theme of your own, under a name; **Delete** removes one of your own. **Export…** writes the theme to a file to share; **Import…** adds one (a `.json` theme file, as Export makes); **Show Themes Folder** shows where your themes are kept.
- The picture itself is never coloured by the theme.

On macOS the window's green button zooms the window, as Whorld's does: full screen is GLim's own (**⌘F**), which plays the shader alone on the display.

### Studio tab

Open a shader with **+** (or paste one) and click **Analyze**, under the preview beside **Live** (or press Ctrl+Enter; ⌘+Enter on macOS): it processes the code, loads it into the preview and measures its GPU load. After editing the code, Analyze processes it again; with the code unchanged it only measures. **Build FFGL (.dll)** (`.bundle` on macOS) then makes the plugin and **Export ISF (.fs)** the ISF file, as on the Queue tab; **Output name**, beside them, is the name they give the files. The disk button next to **+** saves the code as a `.txt` or `.fs` file, and the gear beside it opens **Settings**. You get:
- **Live preview.** Rendered on your GPU the same way the plugin renders it.
  - **Fullscreen:** click **⛶**, double-click the picture or press **Ctrl+F** (⌘F on macOS) to fill the monitor GLim is on; press **Esc** or **Ctrl+F** / ⌘F again to return. Fullscreen ignores double-clicks, as Whorld's does, so a stray one during a show changes nothing.
  - **Output window (multi-monitor):** click **⧉** (left of ⛶, in the Perform Bar) to show the live render in its own window, opened on another monitor if you have one. Move and resize it like any window; it stays on top of GLim's window (and other apps') so clicking GLim doesn't hide it, GLim stays usable, and slider changes show up live. Double-click it, or press **Ctrl+F** / ⌘F (in it, or in GLim), to make it fullscreen on the monitor it's on; **Esc** goes back to the window. The **⧉** button is a toggle (highlighted while the window is open): press it again, or use the window's close button, to close it. While the output is fullscreen the button does nothing; press Esc first.
  - **Sending to other apps (at the right of the Perform Bar: Syphon's logo on macOS, a dot with waves on Windows):** each button is off when GLim starts; click it to turn it on (highlighted) or off. They work together, and on their own: they keep sending when you switch shaders (← / →, the slideshow) or go to the Queue tab, with or without the output window. While one is on, the output window shows the same frames, scaled to fit. Turned on before a shader is loaded, sending starts with the first one.
    - **Spout** (Windows) or **Syphon** (macOS) sends the shader loaded in the Studio tab to other apps on the same computer (Resolume, MadMapper, OBS, TouchDesigner, …) as a source named **GLim**, at 1920×1080, about 60 fps, GPU to GPU.
    - **Remote control:** the controls here and the shader's parameters can also be worked from TouchOSC on a phone, tablet or computer (see *Remote control* below).
  - Both render at the window's resolution (up to 1920 wide, scaled up beyond that). The output draws on its own thread, so it keeps playing smoothly while GLim is busy (e.g. rebuilding the parameter list after a shader switch). While it's open, the small preview keeps running at a lower frame rate (about 10 fps; 24 in Perform) and follows shader switches; on Windows, GLim's own window pauses while you drag the output window.
  - **Queue playlist:** the playlist place in the Perform Bar (click its left number for the previous shader, its right one for the next) and the playlist keys below load the previous / next shader in the **Queue** (or in the selected rows, if several were selected when you switched to Studio). Each starts from the beginning with its saved settings, shaders that don't compile are skipped, and the list wraps around. The place shows the position in the queue (e.g. "3 / 12"; "–" when the loaded shader isn't in it) and the cue, if there is one ("▷ 7", a button that plays it, as Go). On the Queue tab, **▶** marks the shader playing and **▷** the cued one.
  - **Playlist keys**, the same as Whorld's. The plain keys work with the pointer over the preview, and always in the output window and fullscreen:
    - **↓** / **↑** play the next / previous shader in the queue.
    - **→** / **←** move the *cue*: they mark the shader to play next without changing what's showing (with **Shift**, ten at a time). The first press starts from the shader playing.
    - **Return** (*Go*) plays the cued shader, or with none cued the next one; the cue then moves on to the shader after it. Whenever the cued shader plays, however it got there, the cue moves on.
    - **Tab** plays a random shader (never the one showing).
  - The same with a modifier works anywhere in GLim's window, except while you type in the code box or a text field or the queue list has the focus (Windows: Ctrl for ⌘, Alt for ⌥): **⌘↓** / **⌘↑** play the next / previous; **⌥↓** / **⌥↑** move the cue (with **Shift**, ten); **⇧⌥⌘↓** / **⇧⌥⌘↑** cue the last / first; **Return** is Go; **⌘/** plays a random shader and **⌥/** cues one. Single steps go round the ends of the queue; steps of ten stop at them. Each key acts once a press: holding it doesn't repeat.
  - **Slideshow:** **▶** (**Auto Advance**, in the Perform Bar) steps to the next queue shader every few seconds; type the time in the box beside it (seconds, minimum 1, Enter to apply; default 10), or right-click ▶ for a usual length. After the last shader it loops back to the first. The button is highlighted and shows **■** while on, and the line under it fills toward the next shader. With a crossfade set (**Settings → General → Crossfade**: Off, 0.5, 1, 2 or 4 seconds; 1 second at first), each change mixes from the shader playing into the next, both moving, in the picture and in the outputs; the same goes for every playlist change (Next and Previous, Go, Random, a click in the Playlist, OSC), while opening a file or Analyze changes at once. Pausing the preview (⏸) holds the countdown; playing a shader yourself restarts it. It keeps running in fullscreen and with the output window open, so it works as an unattended playlist on a second monitor. Press **■** again to stop.
  - Fullscreen and the output window always show the shader loaded in the Studio tab, so loading another shader (from the queue, **+**, or a drop) switches them too, and recompiling after a settings change updates them live. If the loaded shader doesn't compile, they keep showing the last one that did.
  - Play/pause with ⏸; restart time and feedback buffers with ⟲ (both in the Perform Bar). As in Whorld, **⇧Space** pauses and plays anywhere (in a text field it types a space), and plain **Space** does with the pointer over the preview, in the output window or fullscreen. While paused, **⌥Space** (Windows: **Ctrl+Space**) steps one frame, and repeats while you hold it.
  - **Blackout:** the eye at the left of the Perform Bar, or **⌘B** (Windows: **Ctrl+B**) anywhere, fades to black over a second, and again brings the picture back. The eye turns red while it's faded out. It's black everywhere the audience sees the shader: the output window, fullscreen and Spout / Syphon. The preview in GLim's window keeps showing it, so you can pick and set up the next look in the dark; the red eye and *Blackout* in red in the Perform Bar remind you it's blacked out. The shader keeps running underneath, so it comes back where it would have been. GLim always starts with the picture showing.
  - For effects, preview over the test pattern, or choose **Load image…** to use your own picture.
- **Channels.** For Shadertoy shaders, pick what each `iChannel` reads: the clip (`input`), `noise`, `audio`, `none`, or an image file. The **filter** and **wrap** menus next to it set how the channel is sampled (see *Sampler settings* below).
- **Parameters.** One line each, as Whorld's: the name, the slider and the value in a box (three decimals, so the digits stay put as it moves). A slider's track fills up to the knob, from 0 when its range runs either side of 0. Drag the knob, or click the track to jump there and drag on. Parameters kept as constants aren't listed. Click **Edit** (above the list, in Studio) for two lines each, with what's needed to change them; click it again to go back. With **Edit** on you can:
  - **Untick** it to keep it as a constant: it's compiled in at its current value.
  - **Rename** it. That's the name Resolume and MadMapper show.
  - Set the **min/max** range.

  Always:
  - Set the **starting value** with the slider, switch, dropdown or color picker.
  - Type a value: click the box to the right of a slider, type, and press Enter (Esc cancels). If the value is outside the min/max range, the range widens to fit.
  - Put a slider back: right-click it or its value (on macOS a two-finger tap or Control-click) to return it to its value when the shader was loaded or last saved (**Save settings**), as in Whorld. **Reset**, above the list in Studio, returns every parameter to the shader's own defaults.
  - Nudge a slider with the keyboard: click it (its knob turns amber), then press **←** / **→** to step it by 1/100 of its range (1 for whole numbers). Click anywhere else to release it. With the pointer over the preview, ← / → move the cue even while a slider is focused.
  - **Two-finger swipes (macOS trackpad):** rest the pointer on a slider and swipe sideways to move it, or swipe up or down on its number (also while you're typing in it) or on its minimum or maximum box (with **Edit** on) to change that. Hold **⌘** while swiping for the finest steps, **⌥** for fine, **⇧** for coarse. A swipe across a slider goes to the control only if it starts over it; one that starts elsewhere, or goes the other way, scrolls the list as usual, and the value doesn't keep moving after your fingers lift.
- **GPU load.** Under the preview, a bar and readout, with **Analyze** and **Live** beside them, show how hard the shader works your graphics card, e.g. **29% of 60 fps** and *4.81 ms/frame · ~208 fps max · 1920×1080*.
  - It's the GPU time one frame takes, timed by the graphics card itself (so vsync, the screen and GLim's own work don't count), measured at 1920×1080 over about a second.
  - **Live** (highlighted while on) measures continuously: a new reading about every half second, so it follows slider moves and shader switches as you make them. It measures at 1920×1080 in the background (the preview itself stays small) and pauses while the preview isn't showing, e.g. on the Queue tab. It keeps the graphics card busy, so it's **off** by default: switching shaders (e.g. in a slideshow) then costs as little as possible, nothing is measured unless you press **Analyze**, and results already known (from **Analyze**, **Live**, or the queue's **Analyze**) still show. Turn it on for diagnostics or when comparing shaders. While Live is on, **Analyze** only processes changed code (Live does the measuring).
  - **% of 60 fps** is that time as a share of a 60 fps frame (16.7 ms): under 50% (green) leaves plenty of room; 50–100% (amber) is heavy; over 100% (red) means it can't run at 60 fps at 1080p on this computer, even on its own. In Resolume, layers and effects add up: two shaders at 40% each use about 80%.
  - **ms/frame** is the raw time; **fps max** is the highest frame rate the GPU could draw it at (1000 ÷ ms). The cost scales roughly with the number of pixels: 4K (3840×2160) costs about 4× as much as 1080p.
  - It's measured with the current slider values; some sliders (iterations, loops, detail) change the cost a lot. Press **Analyze** to re-measure after moving them (or use **Live**).
  - Why not just time the preview as it plays? With so little to do, the graphics card lowers its clock speed, and a light shader then times up to 2× slower than it really needs. Measurements run frames back to back so the card works at full speed, as it does under a real show's load.
  - While the output window (or fullscreen) is open, measuring times the output itself, at its actual resolution, instead of running a separate 1080p measurement alongside it: continuously with **Live** on ("live in the output"), or for one second when you press **Analyze** ("measured in the output"). These are the output's real frame times, so a light shader can read higher here than measured at 1080p: at 60 fps with little to do, the card lowers its clocks.
  - CPU load isn't shown: shaders run entirely on the GPU, and the plugin's CPU work per frame is tiny.
  - Results depend on the graphics card (and, on laptops, whether it's plugged in). Measurements from the queue and from this tab are shared for the session.
- **Save settings.** Writes `<shader>.glim.json` next to the shader. **Build FFGL** saves it automatically. Queue builds, ISF exports and the command line all use it, so set up a shader once and batch-build it later.

---

## Supported inputs

| Format | Detected by | Becomes |
| :-- | :-- | :-- |
| **ISF** (`.fs`) | `/*{ JSON }*/` header | Source, Effect (1 image input), or Mixer (Transition category with 2 images) |
| **Shadertoy** | `mainImage()` | Source; or Effect if it reads `iChannel0` |
| **GLSL Sandbox / plain GLSL** | `main()` | Source (or Effect if it declares a `sampler2D` uniform) |

Supported features:
- **ISF:** all input types. Multi-pass and persistent buffers (`PASSES`, `PERSISTENT`, `FLOAT`, `WIDTH`/`HEIGHT` expressions) are supported, as are all `IMG_*` macros, `DATE`, `FRAMEINDEX` and `TIMEDELTA`.
  - `IMPORTED` images are embedded in the plugin.
  - `audio`/`audioFFT` inputs receive the host's audio spectrum.
  - Companion `.vs` vertex shaders (same file name, next to the `.fs`) are supported.
- **Shadertoy:** `iTime`, `iResolution`, `iMouse`, `iDate`, `iFrame`, `iTimeDelta`, `iChannel0-3` and `iChannelResolution`.
- **GLSL Sandbox:** `time`, `resolution`, `mouse` and `surfacePosition`. Unknown `uniform`s become sliders.
- **Tempo (any dialect):** `iBPM`, `iBeat` and `iBarPhase`. See *Tempo* below.
- **Older GLSL:** `texture2D`, `gl_FragColor` and similar legacy names are translated automatically.
- **Uninitialised variables** are set to zero, as browsers do. Shadertoy code often relies on this.

### Shadertoy channels
By default every `iChannel` reads the clip, which makes the plugin an effect. Choose a different source with a comment line anywhere in the shader:

```glsl
// glim: iChannel1 = textures/rock.jpg   (image file, relative to the shader; embedded in the plugin)
// glim: iChannel2 = noise                (generated RGBA noise texture)
// glim: iChannel3 = audio                (live audio spectrum from the host)
// glim: iChannel0 = input                (the clip; the default)
```

If an image file is missing, a noise texture is used and GLim warns you.

#### Sampler settings
Like Shadertoy's per-channel settings, add `filter`, `wrap` and `vflip` after the source:

```glsl
// glim: iChannel1 = textures/pixels.png filter=nearest wrap=clamp
// glim: iChannel2 = textures/rock.jpg vflip=false
```

| Setting | Values | Default |
| :-- | :-- | :-- |
| `filter` | `nearest` (sharp pixels), `linear`, `mipmap` (smooth when shrunk) | images: `mipmap`; buffers and the clip: `linear` |
| `wrap` | `clamp`, `repeat` (tiles) | images: `repeat`; buffers and the clip: `clamp` |
| `vflip` | `true`, `false` (image upside down, as on Shadertoy) | `true` |

Shadertoy JSON exports carry these settings already. In multi-buffer shaders each pass can read the same buffer with different settings. The clip can't be mipmapped, so `mipmap` acts like `linear` there.

In ISF exports, `nearest` and `repeat` are emulated in the shader, because ISF hosts always sample images smoothly and clamped. Two small differences remain: `mipmap` acts like `linear`, and with `linear` + `repeat`, the half texel at each tile edge clamps instead of blending with the opposite edge (only visible on very low-resolution images).

### Multi-buffer Shadertoy shaders (Buffer A–D)
Either:
- **Shadertoy JSON:** drop the `.json` export of the shader. Passes, channel wiring and texture slots come from the file. Texture images are used if a file with the same name sits next to the JSON; otherwise noise is used.
- **Sectioned text:** paste each tab into one `.txt` under header lines, with channel directives inside each section:

```glsl
// ==== Common ====
...
// ==== Buffer A ====
// glim: iChannel0 = Buffer A     (feedback: reads its own previous frame)
void mainImage(...) { ... }
// ==== Image ====
// glim: iChannel0 = Buffer A
void mainImage(...) { ... }
```

Buffers become float feedback buffers in the FFGL plugin and `PASSES` in ISF exports. Errors are reported as `[Buffer A] line N`.

### Not yet supported
- Shadertoy cubemap and sound-output passes.
- Keyboard input (reads black).
- Real waveform data. FFGL hosts only provide the spectrum, so waveform inputs get the spectrum instead.

---

## Parameters

### ISF inputs
These become native FFGL parameters:

| ISF input | FFGL parameter |
| :-- | :-- |
| `float` | Slider with the real MIN/MAX range |
| `long` | Dropdown with the ISF labels |
| `bool` | Toggle |
| `event` | Trigger button |
| `color` | Color picker |
| `point2D` | X and Y sliders |

### Shadertoy / GLSL constants
Top-level `const float/bool/vec3` values and `#define NAME 1.5` lines become sliders, toggles or color pickers. To leave one out, untick it in the Studio tab (with **Edit** on): it's compiled in as a constant at its current value. (The command line's `--no-params` still turns this off for a whole run.)
- Math constants (PI, TAU, epsilons…) are skipped.
- Constants that must stay constant (array sizes, `case` labels) are skipped.
- If turning a constant into a slider would break compilation, GLim puts it back as a constant and tells you.

### Built-in controls
- **Speed** is added to every animated shader and scales time smoothly; changing it never makes the animation jump. If the shader already has its own "speed" control, GLim's is called **Time Scale** instead.
- **Sliders that multiply time** (`iTime * speed`, `TIME * rate`, `vec3(rx, ry, rz) * iTime`, also inside `#define`s) don't jump the animation either: the plugin keeps a running total of time × slider, so moving the slider changes how fast things move from that moment on. This also covers the shader's own speed controls. It applies to FFGL plugins and the preview; ISF hosts can't keep a running total, so in ISF exports these sliders (and Speed) still jump. Time that reaches the slider through a variable first (`float t = iTime; … t * speed`) isn't detected.
- **Mouse X/Y** and **Mouse Click** are added when a shader uses the mouse.

### Tempo
Shaders in any dialect can use the host's tempo by reading these names (no declaration needed):

| Name | Value |
| :-- | :-- |
| `iBPM` | Tempo in beats per minute |
| `iBeat` | Beats elapsed, in step with the host's bars (`fract(iBeat)` pulses every beat) |
| `iBarPhase` | 0 to 1 through the current bar |

Resolume sends its tempo to FFGL plugins. Until a host sends any, the plugin runs at 120 BPM. GLim's own picture follows the beat GLim has, from NoTap, Ableton Link or the music (see *Live audio*), also with Audio Modulation off; without one it runs at 120 BPM too. ISF hosts have no tempo input, so ISF exports get a **BPM** slider (default 120) and count beats from `TIME`.

### Alpha
Shadertoy and GLSL Sandbox ignore output alpha, so GLim makes those plugins opaque. ISF shaders keep their alpha.

## Building blocks

Four of the shaders in `original-shaders` are simple pieces to combine into your own looks, for example a `shapeForge` star over spiralling rays from `radialBurst`, masked by `noiseField`. Build them as plugins and stack them as layers in Resolume.

Each draws one element and has a **Transparent** switch: on, the background is see-through (alpha), so the layer sits over the ones below without a blend mode.

| Shader | What it draws | Main controls |
| :-- | :-- | :-- |
| `shapeForge` | A polygon, star or circle, as outline, fill and glow, in concentric copies | Sides, Star, Roundness, Copies, Spacing, Spin, Twist, Pulse, Position |
| `gridMatrix` | A grid of dots, squares, crosses, rings or diamonds, sized by a travelling wave | Shape, Wave, Columns, Wave Amount / Freq / Speed, Cell Spin, Grid Spin |
| `radialBurst` | Rays from a point, straight or spiralling | Rays, Width, Spin, Twist, Breathe, Length Jitter, Inner Radius, Position |
| `noiseField` | Smooth, ridged, turbulent or cellular noise; with **Threshold** it becomes a mask | Type, Scale, Detail, Warp, Drift, Evolve, Contrast, Threshold |

Every moving part has its own rate slider (Spin, Scroll, Pulse Rate …), and in the plugins moving a rate slider changes the speed without the motion jumping. The jitter controls change in steps on purpose, for strobing.

## Remote control (OSC, TouchOSC)

GLim's Studio tab can be controlled from a phone, a tablet or another computer over the network, with OSC. It's on unless you turn it off: GLim listens on UDP port **8010** and sends what it's doing back on port **8011**. The log says so when GLim starts, with this computer's address: `OSC remote control: 192.168.1.20, port 8010 (feedback to port 8011)`.

**Settings → Input** (macOS: **GLim → Settings…**, ⌘,; Windows: **File → Settings…**, Ctrl+,; on both, the gear in Studio's tools row) has the **OSC remote control** switch and the two ports: **receive**, where GLim listens, and **send**, where it replies. Changes apply at once. The line under the switch says whether GLim is listening and which devices it's sending to, or why it isn't running. Up to 0.9.0-beta.5 GLim used ports 8000 and 8001; it moved so that GLim and Whorld (which uses 8000 and 8001) can run at the same time. If you set up TouchOSC for an earlier GLim, change its connection's ports to 8010 and 8011, or set GLim's back to 8000 and 8001 here. The first time, Windows Firewall asks whether GLim may use the network: allow it on private networks, or other devices can't reach it. macOS asks for Local Network access.

It controls what the Perform Bar does: Blackout, play / pause, restart, the previous / next shader, the cue and Go, the slideshow (**Auto Advance** and its time), the output window and fullscreen, Spout (Syphon on macOS), and the loaded shader's parameters. Not the queue, **Build FFGL**, **Export ISF** or **Analyze**.

You need [TouchOSC](https://hexler.net/touchosc) (by hexler, for Windows, macOS, iOS and Android). **TouchOSC layouts** are in the `touchosc` folder:

- `GLim_desktop.tosc`: one landscape page, for TouchOSC on a computer or a tablet.
- `GLim_phone.tosc`: for phones held upright (made for the Pixel 7a; fits other 20:9 phones). A **CONTROL** page, then the parameters, 8 to a page.

To use one:

1. In TouchOSC, open **Connections → OSC** and set up any connection (the layouts send and receive on all of them; other enabled connections get GLim's messages too, which other apps ignore): **UDP**, **Host** = the GLim computer's address (from the log; `127.0.0.1` when TouchOSC runs on the same computer), **Send Port** `8010`, **Receive Port** `8011` (or the ports in GLim's Settings → Input, if you changed them).
2. Open the layout in TouchOSC and start the control surface (▶). To get it onto a phone or tablet, copy the `.tosc` file there (by cloud drive, email or USB) and open it from TouchOSC. TouchOSC keeps its own copy of a layout on each device: after a new version of GLim's layouts, copy the file to the phone or tablet again.
3. The status line (under the shader name on the desktop layout, at the bottom on the phone) changes to **connected: GLim on COMPUTERNAME** within a couple of seconds. If it stays at *not connected*, check the address and ports, that both are on the same network, and the firewall.

On a Mac with tap to click turned on, TouchOSC on that Mac misses some taps on the trackpad (GLim never receives them; other macOS apps have the same problem). Press the trackpad down instead, or use a mouse.

The layout follows GLim: the switches light up as things are turned on (from the layout, in GLim or by the slideshow), and loading another shader fills in its parameter names, values and faders.

**Parameters** take up to 24 slots, in the order of the Studio tab's list (without those kept as constants). Each value has a slot: a colour takes one per channel (R, G, B and, if it has one, A) and a point one per axis (X, Y). Unused slots are hidden. A fader covers the parameter's range (as set in the Studio tab); for a menu it steps through the options; a switch is on past the middle, and a trigger fires at the right-hand end. Moving a fader changes the value as the Studio tab's slider does, so it's saved with the shader's settings too. A shader with more than 24 values (rare) shows the first 24; the layout says e.g. *28 parameters: the first 24 are here*.

**From other OSC apps** (Open Stage Control, Max, Lemur, …): send to UDP port 8010 (Settings → Input's receive port) at the GLim computer's address. Switches take `1` or `0` (no argument toggles); buttons act on a message with no argument or `1` (not on the `0` a button sends when it's released).

| Address | Argument | What it does |
| :-- | :-- | :-- |
| `/glim/play` | 1 / 0 | Play / pause |
| `/glim/blackout` | 1 / 0 | Blackout on / off (fades to black over a second, as the eye) |
| `/glim/restart` | | Restart the shader |
| `/glim/prev`, `/glim/next` | | Previous / next shader in the queue (as ↑ / ↓) |
| `/glim/cue/prev`, `/glim/cue/next` | | Move the cue to the previous / next shader (as ← / →) |
| `/glim/go` | | Go: play the cued shader (as Return) |
| `/glim/auto` | 1 / 0 | Slideshow on / off |
| `/glim/auto/seconds` | seconds | Slideshow time (minimum 1) |
| `/glim/auto/seconds/up`, `/down` | | Slideshow time one step longer / shorter (… 8, 10, 12, 15, 20 …) |
| `/glim/output` | 1 / 0 | Output window open / closed (closing works even when it's fullscreen) |
| `/glim/fullscreen` | 1 / 0 | Fullscreen, as ⛶ (the output window's, if it's open) |
| `/glim/spout` | 1 / 0 | Spout (Syphon on macOS) on / off |
| `/glim/param/1` … `/24` | 0 … 1 | Parameter slot (as above) |
| `/glim/ping` | | Answered with `/glim/pong` and the computer's name |
| `/glim/sync` | | Send the whole state again |

GLim sends its state to every address that has sent it a message in the last 30 seconds (send `/glim/ping` now and then to keep it coming; the TouchOSC layouts do, every second), on port 8011 (Settings → Input's send port) and on the port the message came from. The switches come back on their own addresses as `1` / `0`, each parameter slot as its `0 … 1` value, and these as text: `/glim/shader` (the shader's name), `/glim/queue` (e.g. `3 / 12 · cued 7 · lavaOrbs · next in 4s`), `/glim/cue` (e.g. `7 · lavaOrbs`, empty with no cue), `/glim/time`, `/glim/auto/label` (e.g. `10 s`), `/glim/spout/name` (`Spout` or `Syphon`), `/glim/params` (how many parameters), `/glim/param/<n>/name` and `/glim/param/<n>/value` (both empty for an unused slot). Only what changes is sent again.


---

## MIDI

A MIDI controller's knobs, faders and pads can work GLim, as in Whorld. Plug it in (or connect it over the network or Bluetooth through the system's MIDI settings): GLim finds it within a couple of seconds. No driver or extra software is needed beyond what the controller itself needs.

**To map a control:** choose **View → MIDI Learn** (**⌥⌘L**; Windows **Ctrl+Alt+L**). Everything MIDI can work is tinted. Click one, then move a knob or press a pad: they're mapped, and the control shows its input (*CC 21*, *Note 36*) in a small box. Click it again to learn another input in its place; press **Delete** to remove its mapping. **Esc** (or **⌥⌘L** again, or going full screen) ends learn mode. While it's on, clicks only pick and MIDI only learns: nothing changes. The Perform Bar says what's picked and what was mapped.

What can be mapped:

- **The shader's parameters, by position.** A knob learned on the third parameter moves the third parameter of whatever shader is playing, so one setup works across the whole queue. Parameters are numbered as in OSC: one number per value, so a colour takes four (R, G, B, A) and a point two (X, Y); click a colour's or a point's row again for its next value.
- **The Perform Bar:** Blackout (the eye), Pause, Restart, Auto Advance (▶), and Previous / Next Shader (the place numbers). In learn mode the **Shader** menu's items and their keys pick theirs too: Next, Previous and Random Shader, Go, Cue Next and Cue Previous.
- **Queue places:** click a row in the Playlist or the Queue tab, then press a pad: that pad plays the shader in that place.

A knob or fader moves a parameter over its range (a note sets it by velocity); a switch is on past half way. Pads on switches (Blackout, Pause, Auto Advance, a parameter's switch) are on while held; tick **Toggle** in Settings to make each press switch them instead. Buttons act on a press.

**Settings → Input → MIDI** lists the mappings (with **Toggle** and **✕** to remove one, and **Remove All**), chooses the input (**All inputs**, or one controller), and says what GLim last heard. The mappings are kept in GLim's settings, not with the shaders. On Windows, a MIDI input can be open in one app at a time: close it in other apps (or choose another input) if Settings says GLim can't open it.

## Live audio

GLim can listen to a microphone, an audio interface's input, or the sound another app plays. Choose the input in **Settings → Input → Audio**; it's **None** at first, and nothing listens until you choose one. The first time, macOS asks whether GLim may use the microphone: allow it (or later in **System Settings → Privacy & Security → Microphone**). GLim only analyses the sound as it arrives: nothing is recorded or sent anywhere.

**Sound from apps** (macOS 14.2 and later, as in Whorld): the same menu lists **Everything the Mac plays** and each app that uses sound (marked *quiet* while it isn't playing), so GLim can follow a music player, a browser or a DJ app with no loopback driver; the app still plays out loud as usual. An app's helpers count as the app (a browser plays from helper processes), and GLim follows the app if it quits and starts again; **↻** brings the list up to date. The first time, macOS asks whether GLim may record system audio: allow it (or later in **System Settings → Privacy & Security → Screen & System Audio Recording**, under *System Audio Recording Only*). Without that, GLim hears only silence, and Settings says so when the app is playing. On Windows, and on older macOS, use a loopback driver (VB-Cable on Windows, BlackHole on macOS) and choose it as the input.

- **Gain** raises or lowers the input; **Auto level** follows the loudness, so a quiet room still moves things (up to 30 dB more). The bar under them shows the level, amber on a hit. **↻** looks again for inputs plugged in since.
- **Shaders that listen** get the live sound in place of the test spectrum they show otherwise: Shadertoy's `audio` channel (spectrum and waveform, as on Shadertoy) and ISF's `audio` and `audioFFT` inputs. Plugins you build still take their sound from the host (Resolume).

**Audio modulation** (**View → Modulation**, **⌥⌘7**; as Whorld's Modulation panel) moves the playing shader's parameters with the sound. Each row takes a **source** and adds it to a **target**. The sources:

- **Level**, the bands **Bass** (20–150 Hz), **Low Mid** (150–600 Hz), **High Mid** (600 Hz–4 kHz) and **Treble** (4–16 kHz), and **Brightness** (how bright the sound is), each 0 to 100%;
- the pulses **Hit** (any onset), **Kick** (one in the bass) and **Hats** (one in the treble): full at each hit, then falling with the row's Release;
- **Beats**: a pulse every so many beats or bars (any length, 1/16 beat to 128 bars, fractions such as 1/3 too), at a **phase** (degrees: where the one falls in each);
- **Beat LFO**: a wave locked to the beat (**Sine**, **Triangle**, **Ramp Up**, **Ramp Down**, **Square**), once every so many beats or bars, at a phase.

The targets:

- **Parameter 1, 2, 3…** by position, numbered as for MIDI and OSC (a colour takes four), so one setup works for every shader in the queue. The menu names the playing shader's parameters. **Amount** is the share of the parameter's range added at full source (negative turns it down). The slider itself doesn't move: the sound is added on top of where you set it.
- **Next Shader**, **Random Shader** or **Restart**: on each hit or beat, or when a level crosses the **Threshold** going up (at most four times a second).

**Curve** shapes the source (Linear; Soft lifts quiet sound; Hard favours loud; Gate is all or nothing at the threshold), **Polarity** Up adds 0 to Amount, Centered swings either side. **Attack** and **Release** (ms) set how fast the row follows the sound up and down. **Offset** (ms, −300 to 300) moves a row later, to line it up with what you hear; a beat row can also go earlier (negative), a hit row only later. The bar beside each row shows what it's sending. **Export…** and **Import…** keep the rows as a file. **Depth** scales every row; the switch at the top (or **Audio → Audio Modulation**, **⌘'**) turns them all off and on. Rows are kept in GLim's settings, not with the shaders, and apply only while an input is chosen, or Ableton Link or NoTap is on.

**The beat.** GLim finds the beat in the music, as Whorld does: it learns the tempo from the hits (70–180 BPM) within a few seconds and keeps a steady beat through kicks it can't hear, in a busy mix or a breakdown. After the music stops, beats go on for 8 more, then stop until it finds the beat again; the Beat LFO carries on at the last tempo. Under the meters, the Modulation window shows a light on each beat, the tempo, the count (**bar · beat**, bars 1 to 32) and the phrase (a box a bar, 8 bars); the Info Overlay shows the tempo and count too.

Beats are counted from the first one GLim finds, which may not be the music's "one". To keep Beats and the Beat LFO in step with the music's phrases:

- **Reset to 1.1** (**⌘\\**, or the button): press it just before the one (a drop, the start of a phrase), and the next beat becomes bar 1, beat 1; pressed up to 100 ms late, the beat just gone becomes 1.1. With **Audio → Reset to 1.1 When Turned On**, turning Audio Modulation on does it too.
- **−** / **+** (**⌘[** / **⌘]**) move the count a beat back or on; with **⇧** a bar; with **⌥** half a beat, for a beat GLim found on the off-beats. Nothing fires on a move, and the Beat LFO eases to its new place over a beat.

**Beat from** (**Audio → Beat From**, or the Modulation window) chooses where the beat comes from. It drives Beats, the Beat LFO and the tempo of shaders that use it (see *Tempo*). NoTap and Ableton Link work without an audio input too; until they have a beat, the one GLim hears in the music stands in.

- **NoTap:** a NoTap hub on your network, a clock and audio analyser for live visuals. The best choice when you have one: the hub itself follows Ableton Link, MIDI clock or the music, whichever there is, so nothing needs changing in GLim. See *NoTap* below.
- **Ableton Link:** Ableton Live, DJ gear and other Link apps, straight from them.
- **Music:** the beat GLim hears in its audio input.

**NoTap** needs no address: GLim finds the hub by itself, and goes on with its backup hub, on the beat, if it has one. The Modulation window says which hub it is, its tempo and where the hub has it from.

- GLim takes the hub's tempo, beat, bar line and beats to a bar. When the beat is stopped at the hub, GLim's stands still.
- **Display delay:** set for GLim on the hub's web page, it makes GLim's beat that much early, for a slow screen or projector.
- Which bar is the first is GLim's own: **Reset to 1.1**, and **−** / **+** by bars. **Half Beat** does nothing.
- If every hub is gone, the beat goes on at the last tempo while GLim looks for them.
- With NoTap chosen, GLim isn't in the Link session itself: a hub that follows Link would otherwise take GLim for another app and keep its tempo.

**NoTap Sound** (**Audio → NoTap Sound**, or the switch in the Modulation window) takes the hub's analysis of the sound too, with any beat, so GLim moves with the same analysis as the rest of the show. The rows then have these sources as well:

- **NoTap Level** and **NoTap Band 1, 2, 3…** (as many as the hub is set to; 1 is the lowest), each 0 to 100%;
- **NoTap Hit 1, 2, 3…**: a pulse at each hit in that band;
- **NoTap Drop**: jumps up when the bass comes back after a break, further for a bigger drop, then fades in about 2 seconds. For big drops only, set **Curve** to Gate and **Threshold** to about 55%; with a target such as **Next Shader**, the Threshold is enough;
- **NoTap Build**: the tension while the bass is away. It tends to climb towards a drop, but can peak early, and goes to 0 when the bass is back;
- **NoTap Intensity**: how intense the music is now, against the last several minutes: low in a breakdown, high after a drop. **NoTap Song Intensity** is the same over about the last minute, for slow changes through a set.

NoTap hears a drop from the sound, so it can miss one or call one too many: a short pause in the music can count as a break. These four need a hub with a NoTap version that sends them; from an older one they stay at 0.

It works without an audio input. If the hub goes away, they all fall to 0 in about 2 seconds.

**Ableton Link** keeps time with Ableton Live and other Link apps on this computer or the network, while the session has any. The Modulation window says how many there are, and the session's tempo.

- Link lines up beats and bars with the other apps, but each counts bars its own way, so phrases start at **Reset to 1.1**. With **Start/Stop sync**, beats come only while the session plays (Ableton Live's transport, for one), counting from the bar where it started.
- While Link drives the beat, **−** / **+** move the count by bars (the session sets the beat within the bar), and **Half Beat** does nothing.
- If the other apps drop off the network, GLim keeps their tempo and beat for 30 seconds and looks for them again for 5 minutes ("Reconnecting…").
- The first time Link or NoTap is on, macOS asks whether GLim may find devices on your local network (Windows Firewall asks too): allow it, or Link can only reach apps on this computer, and NoTap no hub.

MIDI Learn can map these (the Audio menu's items, and the Modulation window's switch, Depth and buttons), and OSC has them as `/glim/mod/on`, `/glim/mod/depth` (0 to 1), `/glim/mod/downbeat`, `/glim/mod/beatback`, `/glim/mod/beatfwd`, `/glim/mod/barback`, `/glim/mod/barfwd`, `/glim/mod/halfback` and `/glim/mod/halffwd`.

## Troubleshooting

**Starting GLim**
- **Windows protected your PC**, or an antivirus app removes GLim.exe: GLim isn't code-signed yet. Click **More info → Run anyway**; in the antivirus app, restore the file and allow it.
- **macOS: "GLim can't be opened"** or **"is damaged and can't be opened"**: versions before 0.9.0-beta.4 weren't notarized. Download the current version from the Releases page. If an older copy is all you have, open **System Settings → Privacy & Security** and click **Open Anyway**, or run `xattr -dr com.apple.quarantine /Applications/GLim.app` in Terminal.
- **No preview, or the log says *GPU validation unavailable*:** GLim can't use your graphics card's OpenGL 4.1. Install the latest driver from NVIDIA, AMD or Intel (not just the one Windows Update installed). It doesn't work in a virtual machine or over Remote Desktop. On a laptop with two graphics chips, set GLim.exe to *High performance* in Windows *Settings → System → Display → Graphics*.

**Shaders and plugins**
- **"Shader does not compile"**: the log lists the errors with line numbers from *your* file.
- **Build FFGL says "No C++ compiler found" or "CMake not found":** install the build tools (see *Installing on Windows* or *Installing on macOS*) and restart GLim.
- **Build failed**: the log shows the compiler's error lines.
- **Plugin missing in Resolume**: check that the `.dll` (Windows) or `.bundle` (macOS) is in a folder Resolume scans, then restart Resolume. FFGL shows only the first 16 characters of a plugin name. GLim keeps those 16 characters unique within one batch.
- **Settings aren't kept:** GLim saves them next to the shader, so the shader's folder must be writable (not inside a zip, a read-only drive or `Program Files`).

**Network (remote control)**
- **TouchOSC stays *not connected*:**
  - Both devices must be on the same network. Guest and public Wi-Fi often keep devices apart.
  - Windows: allow GLim through the firewall on private networks (*Windows Security → Firewall & network protection → Allow an app through firewall*), and check that your network is set to *Private* (*Settings → Network & internet*), not *Public*.
  - macOS: turn GLim on in *System Settings → Privacy & Security → Local Network*.
- **The log says *OSC remote control unavailable: UDP port 8010 is in use*:** another app (or a second copy of GLim) is using port 8010. Choose another receive port in **Settings → Input** (the switch's status line shows when it's listening), and the same port as TouchOSC's send port; or close the other app and turn **OSC remote control** off and on again.

## Reporting problems

Report problems and suggest ideas on GitHub: **[github.com/bzsqrl/GLim/issues](https://github.com/bzsqrl/GLim/issues)** (a free GitHub account is needed). Please check first whether someone has already reported the same thing.

The easiest way is **Report a Bug…** or **Request a Feature…**, in the **Help** menu. They open GitHub's form in your browser with your GLim version, system and graphics already filled in; **Report a Bug** also shows `GLim.log` in Finder or File Explorer, so you can drag it into the form.

When something goes wrong, please include:

- **What you did, what happened, and what you expected.**
- **GLim's version:** it's in the log's first line (e.g. `GLim 0.9.0-beta.3`). The title bar names the shader playing, as Whorld's names the patch.
- **Your computer:** Windows or macOS version, and the `GPU: …` line from the log.
- **The log file, `GLim.log`:** it has everything the Log panel showed, plus the details of any error and, if GLim crashed, what it was doing. It's in `%APPDATA%\GLim` (macOS: `~/Library/Application Support/GLim`; in Finder, **Go → Go to Folder…** and paste that). Attach it, or `GLim.old.log` if the problem was a while ago. When something fails, the Log panel shows a line starting with *ERROR* that says where the file is.
- **The shader**, if it's about one: paste its code, or attach the shader file and its `.glim.json` (if it has one) in a zip.
- A screenshot, if it's about how something looks.

If GLim won't start at all, its self-test can show why. It converts and builds one shader and checks Spout or Syphon, remote control and audio, without opening the window, and writes `selftest.log`:

- **Windows:** in the folder with GLim.exe, type `powershell` in File Explorer's address bar and press Enter, then type `.\GLim.exe --selftest ` and a space, drag any shader file into the window (that types its path), type a space and `selftest`, and press Enter.
- **macOS:** in Terminal, type `/Applications/GLim.app/Contents/MacOS/GLim --selftest ` and a space, drag any shader file into the window, type a space and `~/Desktop/selftest`, and press Return.

Attach the `selftest.log` from the `selftest` folder (the plugin it builds there can be deleted).

---

## Running from source (developers)

### Prerequisites (Windows)

- **Python 3.11 to 3.13** with the packages in `requirements.txt`: `venv\Scripts\pip install -r requirements.txt`
- **CMake**: on your PATH, in its default folder (`C:\Program Files\CMake`), or the one that comes with Visual Studio
- **Visual Studio 2022+ or the Build Tools**, with the "Desktop development with C++" workload
- An OpenGL 4.1 GPU.

### Prerequisites (macOS)

- **Python 3.15** from python.org (the universal2 installer, with Tk 9). `sh setup_mac_venv.sh` makes `venv` with the packages in `requirements.txt`, each for both Apple Silicon and Intel.
- **CMake** ([cmake.org](https://cmake.org/download/), or `brew install cmake`)
- **Xcode Command Line Tools** (`xcode-select --install`). The full Xcode app isn't needed.

### Running and packaging

- **GUI:** `venv\Scripts\python src\main_gui.py` (macOS: `venv/bin/python src/main_gui.py`). It asks where to write plugins, ISF files and saved code, and remembers the folders in `prefs.json` (`glim/prefs.py`) in `%APPDATA%\GLim` (macOS: `~/Library/Application Support/GLim`). The command line below writes to the project's `output` folder unless you pass `--out`.
- **Packaged app:** `venv\Scripts\python compile.py` builds `dist\GLim.exe`; on macOS, `venv/bin/python compile.py` builds `dist/GLim.app` (universal, signed ad hoc; it needs the drag-and-drop library from `sh build_tkdnd_mac.sh`). For a release, `sh mac_release.sh` builds it signed with the keychain's Developer ID, checks that every binary is universal and signed, runs the self-test on both Apple Silicon and Intel code, notarizes and staples the app, and writes `_release/GLim-<version>-macos.zip`. It uses the `whorld-notary` notarytool profile (`GLIM_NOTARY_PROFILE` picks another). It also copies the rest of the package into `dist`: the `original-shaders` and `touchosc` folders, `LICENSE.txt`, `THIRD_PARTY_NOTICES.txt` (`tools/make_notices.py`: the licenses of what this platform's build bundles) and `USER_MANUAL.html` (`tools/build_manual.py`, from this file). The version is `__version__` in `glim/__init__.py`: it's shown in the title bar, the log and `selftest.log`, and stamped on GLim.exe (*Properties → Details*) and GLim.app. Headless check: `GLim.exe --selftest <shader> <dir>` (macOS: `GLim.app/Contents/MacOS/GLim --selftest <shader> <dir>`) writes `selftest.log` into `<dir>`.
- **TouchOSC layouts:** edit `tools/build_touchosc.py` and run `venv\Scripts\python tools\build_touchosc.py`, or edit them in TouchOSC's editor.

### Command line

```
venv\Scripts\python -m glim <files or folders> --to ffgl|isf|both|check [--out DIR] [--no-params] [--test]
```

- `--to check` validates shaders without building anything.
- `--test` loads each finished plugin in GLim's built-in test host and renders a few frames.

The command line runs from source only, not from GLim.exe or GLim.app.

---

## About GLim

GLim is made by [Busy Squirrel](https://sqrl.biz) and released under the GNU General Public License, version 3 or later (up to 0.9.0-beta.5 it was MIT-licensed), so that it can include Ableton Link (copyright Ableton AG, under the GPL, version 2 or later). What you make with it isn't GPL: the plugin template and the code GLim writes into your plugins and ISF files are MIT-licensed (`templates/ffgl/LICENSE.txt`), and a converted shader keeps its author's license.

**Made with AI.** GLim was built with AI coding tools, Claude Code (by Anthropic) and Google Antigravity. Most of its code, the 18 shaders that come with it and this manual were written by AI, directed by a person who decided what GLim should do and tested each version on Windows and macOS, in Resolume and MadMapper. If something doesn't work as this manual says, please report it (see *Reporting problems*).

## Privacy

GLim doesn't collect any data. Its only connection to the internet is the update check (see *Updating and uninstalling*): once a day, it downloads GitHub's public list of GLim releases, sending only GLim's version number. Turn it off with the **Check for updates automatically** box. Otherwise it uses your local network only for remote control (OSC on UDP port 8010, which **Settings → Input** can change or turn off). The audio input or app sound you choose is analysed as it arrives and never recorded or sent.
