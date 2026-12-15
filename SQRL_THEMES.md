# sqrl themes

One look for the sqrl apps (GLim, Whorld for Mac): a theme names a colour for each *role*, and every app reads the same files and the same choice. This document is the format; `glim/themes.py` is GLim's reading of it. This document and the built-in themes' colours below are dedicated to the public domain (CC0 1.0), so any app of the suite may use them, whatever its own license.

## Where things are

The suite's folder sits beside each app's own settings folder:

- macOS: `~/Library/Application Support/sqrl/`
- Windows: `%APPDATA%\sqrl\`

It holds:

- `appearance.json`: the choice, for every app: `{"theme": "Night", "accent": null, "tint": null}`
  - `theme`: a built-in theme's name, `"System"`, or the `name` of a file in `Themes/`. An unknown name means the default, Night. The names `"GLim Night"` and `"GLim Day"` (before 2026-12) mean Night and Day.
  - `accent`: `"#rrggbb"` replaces the theme's accent (its hover and pressed shades and the selection follow), or `null`.
  - `tint`: `0` to `1`, how much colour the greys carry, in the accent's hue (0 neutral); `null` keeps the theme's own greys.
- `Themes/*.json`: the user's own themes.

Choosing another theme (picking it, importing it, or deleting the one chosen) sets `accent` and `tint` back to `null`, so the theme shows its own colours; the user sets them again on top. Save As keeps the colours seen, accent and tint included, in the new theme's file, then sets them to `null` too.

An app writes `appearance.json` whole, through a temporary file and a rename, and reads it at launch. Changing it in one app changes the others at their next launch (or at once, if they watch the file).

## A theme file

```json
{
  "format": "sqrl-theme",
  "version": 1,
  "name": "Stage Pink",
  "mode": "dark",
  "colors": { "window": "#161618", "accent": "#e0559a", "...": "..." }
}
```

`mode` is `"dark"` or `"light"`: apps set their title bars, menus and system dialogs to match. Colours are `#rrggbb`. Roles an app doesn't know are ignored; a newer `version` is read as far as it can be.

## Roles

Required: `window`, `inset`, `panel`, `row`, `control`, `line`, `border`, `text`, `text_dim`, `text_muted`, `accent`, `good`, `warning`, `error`. The others are derived when left out (see `derive()` in `glim/themes.py`).

| Role | What it colours |
|---|---|
| `window` | the window's background |
| `inset` | lists and text fields, sunk into a panel |
| `panel` | panels: the parameters, the log |
| `row` | one row in a list (a parameter) |
| `control`, `control_hover` | a button that isn't the main action |
| `line` | outlines and dividers |
| `border`, `border_strong` | text fields' edges, a slider's track; stronger edges |
| `text` | text |
| `text_dim` | secondary text, section headings |
| `text_muted` | disabled |
| `text_tag` | small labels such as a parameter's type |
| `text_log` | log lines that are neither good nor bad news |
| `accent`, `accent_hover`, `accent_active` | main actions, switches that are on, a slider's filled track |
| `on_accent` | text and marks on the accent |
| `selection` | a selected row |
| `good`, `warning`, `error`, `error_hover` | done; busy or a warning; failed |
| `good_text`, `warning_text`, `error_text` | the same, as text on a panel |
| `focus` | the control the keyboard goes to (a slider's knob) |
| `modulation` | oscillators and modulation (Whorld) |

The picture is never themed: its background stays black.

## Built-in themes

| Name | Mode | Look |
|---|---|---|
| Night | dark | navy greys, indigo accent (GLim's look; the default) |
| Day | light | the same, light |
| Graphite | dark | neutral greys, blue accent (macOS's dark look, as Whorld's) |
| Graphite Light | light | the same, light |
| Midnight Blue | dark | deep navy, cyan accent |
| Ember | dark | warm charcoal, orange accent |
| Neon | dark | near-black violet, hot pink accent, cyan modulation |
| High Contrast | dark | black, white text, bright borders, yellow accent: for dark rooms and easy reading |
| System | either | Graphite or Graphite Light by the system's mode, with the system's accent colour |

Their colours are in `BUILT_IN` in `glim/themes.py`. Apps of the suite carry the same values. A built-in theme's name can't be used for a theme file.

## Rules for apps

- Read colours by role, never a colour of one's own, so every theme works, light ones included. Text on the accent uses `on_accent`.
- Check a new theme for legibility: `text` on `window`, `row`, `control` and `border_strong` (GLim's selected tab) at least 4.5:1, `text_dim` on `panel` at least 3.5:1 (WCAG contrast).
- Keep the same names in each app's Settings › Appearance: Theme, Save As…, Delete, Accent, Background (Neutral … Tinted), Theme's (back to the theme's own), Import…, Export…, Show Themes Folder.
