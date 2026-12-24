# sqrl names

The words the sqrl apps (GLim, Whorld for Mac) use for the same things, so a
performer who knows one knows the other. Use these names on screen, in menus,
tips and manuals. When a feature is added to one app that the other has, take
the other's name and key. CC0: copy freely.

## Shared words

| Name | Means | Key (macOS; Windows Ctrl for ⌘, Alt for ⌥) |
|---|---|---|
| Perform | The layout for playing live: the picture first | ⌃⌘1 |
| Edit (Whorld) / Studio (GLim) | The layout for making: every control. GLim's keeps its name, as it also builds plugins | ⌃⌘2 |
| Perform Bar | The row of live controls under the picture | View › Show Perform Bar, ⌥⌘B |
| Blackout | Fade the picture to black and back, also in the outputs; the eye | ⌘B |
| Pause / Step | Stop the picture's time / move it on one frame | Pause: Space (Whorld), ⇧Space (GLim) |
| Auto Advance | Play the playlist's next item every so many seconds; ▶, ■ while on | Whorld ⌥⌘L, GLim ⇧⌘P |
| Next / Previous | The playlist's next or previous item, at once | ⌘↓ / ⌘↑ |
| Playlist | File › Playlist: New Playlist, Open Playlist…, Open Recent, Save Playlist, Save Playlist As… (GLim's Queue, saved) | ⇧⌘N, ⇧⌘O, ⌥⌘S, ⌥⇧⌘S |
| Cue / Go | Choose the next item without playing it (▷), then play it | ⌥↓ ⌥↑ / Return |
| Detach | The picture in a window of its own, for a projector; again to put it back | ⌘D |
| Enter Full Screen | The picture full screen | ⌘F; ⇧⌘F on another display; Esc returns; double-click the picture (Detach until December 2026) |
| Syphon Output (macOS) / Spout Output (Windows) | The picture for other apps on the computer | View menu |
| Show Tips on Hover | Tips naming what a control does, and its menu item and key | ⌥⌘I |
| MIDI Learn | Map a knob or pad: click a control, then move it; the inputs show in accent boxes; Esc ends | View › MIDI Learn, ⌥⌘L |
| Modulation | The modulation rows: Source, Target, Amount, Curve, Attack, Release; the Audio and Tempo switches above, each with its depth | View › Modulation, ⌥⌘7 |
| Audio Modulation | The rows on Sound and Hits (Level, the bands, Brightness, Hit, Kick, Hats) on or off; Audio Depth scales them | Audio › Audio Modulation, ⇧⌘;; the Perform Bar's note |
| Tempo Modulation | The rows on Beat, Bars and the Beat LFO, and oscillators locked to the beat, on or off; Tempo Depth scales them. The Tempo runs either way | Audio › Tempo Modulation, ⌘;; the Perform Bar's metronome |
| Sound from apps | The input menu's part for an app's sound (macOS 14.2+): Everything the Mac plays, then each app ("(quiet)" when not playing, "(not using sound)" when gone) | Settings › Input › Audio |
| Ableton Link | Keeps time with Link apps: their beat drives Beats and the Beat LFO while the session has others; Start/Stop sync | Audio › Ableton Link, and the Modulation window |
| Reset to 1.1 | The next beat becomes bar 1, beat 1 (pressed up to 100 ms late: the beat just gone) | Audio › Reset to 1.1, ⌘\ |
| Tempo | One beat for the whole app, always running, which everything timed in beats follows; tapped, typed, or set by the music or Link | The Modulation window's Tempo row; the Perform Bar's Tempo |
| Tap Tempo | Sets the Tempo from two taps or more while the app keeps the beat; the beat lands on the last. Never changes the beat source | Audio › Tap Tempo, ⇧⌘\; a click on the Perform Bar's Tempo |
| Beat source: Ableton Link / Beat Sync / Manual | Where the beat comes from, one of three ("Link", "Sync", "Manual" where short). With no beat from it the app keeps the last tempo; it never turns to another by itself, and doesn't switch Tempo or Audio Modulation. Beat Sync was Follow the Music until 2026-12-20 | Audio › Beat Source; Follow or Manual (Manual, or back to the last used), ⌘', ' over the picture; Swap Link and Sync, ⇧⌘', ⇧' over the picture; the icon before the Perform Bar's Tempo (chain, ear, hand) |
| Beat Offset | Everything on the beat early (negative) or late, −300 to +300 ms, for the screen's delay; a setting | The Modulation window's Step row, Offset |
| Live Offset | Beat Offset moved in performance, added to it, up to half a beat either way; not saved | The beat keys; shown on the Modulation window's Beat line |
| The beat keys | , . / over the picture (with ⇧). Whorld keeps the beat: Pitch Bend down and up (held), Tempo Down and Up (⇧), Tap Tempo. The music or Link sets it: Live Offset later and earlier (held), 10 ms steps (⇧), Tap to Align. Both , and . at once: Live Offset 0. \: Reset to 1.1 | Key Map actions |
| Tap to Align | Tapped where the beat should be (two taps or more average): Live Offset moves the beat there | / over the picture while the music or Link sets the beat |
| Beat Back / Beat Forward | The count a beat back or on; Bar (⇧) and Half Beat (⌥) the same | ⌘[ / ⌘], ⇧⌘[ / ⇧⌘], ⌥⌘[ / ⌥⌘] |
| Beats, Beat LFO | Modulation sources locked to the beat: a pulse, a wave (Sine, Triangle, Ramp Up, Ramp Down, Square) | |
| Show Info Overlay | What the Perform Bar says, large over the picture's corner; never in the outputs to other apps; off on entering full screen | ` (the key left of 1; ~ until 2026-12-19, ? until 2026-12-17) |
| Parameters | The controls of the patch or shader playing | |
| Save Settings | Keep the parameters' values with the shader (GLim) | ⌘S |
| Settings | The app's settings window: General, Appearance, Input, in that order | ⌘, |
| Appearance | The theme shared by the apps (`SQRL_THEMES.md`) | |

## Style

- **Headings** are written as titles in regular case, semibold, in the text
  colour: "Parameters", not PARAMETERS.
- **Menu items and buttons** in title case ("Save Settings", "Show Tips on
  Hover"); an item that opens a window or asks for a file ends with "…".
- **Tips** say what a control does in a sentence, then its menu item and key in
  brackets: "Blackout: fade the picture to black over a second (Shader ›
  Blackout, ⌘B)." A tip follows the control's state ("…is on: click to stop").
- **Paths** to menu items use ›: View › Show Perform Bar.
- **The title bar** names what's playing: Whorld shows the patch, as a macOS
  document; GLim adds its own name ("circleWeave — GLim"), which Windows needs.
- **Icons** mean the same in both: the eye (Blackout), ⏸ ▶ (pause, in GLim),
  ▶ ■ (Auto Advance), ⧉ (Detach), ⛶ (full screen).
- **Colours** come from the theme's roles, never fixed (`SQRL_THEMES.md`).
