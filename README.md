# EnKIUI — Forest Mint for Arch Linux + Hyprland

**Showcase website:** [https://nopvi.github.io/EnKIUI/](https://nopvi.github.io/EnKIUI/)

A standalone Wayland port of the [Forest Mint desktop theme](https://github.com/chetanupare/ubuntu-forest-mint-theme)
(GNOME Shell) to **Arch Linux + Hyprland** (tested on Hyprland 0.57 with a Lua config).

It keeps the Forest Mint look and feature set — a full-monitor Cairo HUD rendered on a
gtk-layer-shell background surface, a frosted edge rail / taskbar (bottom, top, left or right), the **Bulbasaur** green
Pokémon desktop companion, theme presets, an AI assistant, Docker / Smart Home panels,
quick controls, toasts, a focus timer, screen recording with audio choices and a preferences
window — while replacing every GNOME API with Hyprland / Wayland-native integrations:

![EnKIUI desktop HUD on Arch Linux + Hyprland](docs/screenshots/desktop-hud.png)

| GNOME original | Arch + Hyprland port |
| --- | --- |
| GNOME Shell extension / overview / top bar | `gtk-layer-shell` surfaces + Cairo HUD (`forest-mint-hud`, `forest-mint-rail`, `forest-mint-panel`) |
| GNOME Shell UI, panel, St widgets | GTK 3 popovers, rail and preferences window with generated CSS |
| Mutter workspace / window APIs | `hyprctl` JSON + dispatchers (legacy and Hyprland 0.57 Lua `hl.dsp.*`) |
| GNOME MPRIS / playerctl | `playerctl` + GDBus MPRIS |
| PulseAudio/PipeWire GNOME volume/brightness | `wpctl` / `pactl` and `brightnessctl` |
| GNOME network / Bluetooth menus | `nmcli`, `bluetoothctl`, popovers in the rail |
| GNOME notifications | `swaync` (`swaync-client`) and a D-Bus eavesdrop fallback |
| GNOME Shell tray / AppIndicator icons | built-in `org.kde.StatusNotifierWatcher` + SNI host in the rail, with DBusMenu popovers |
| GNOME weather / calendar | Open-Meteo (urllib), local ICS calendar, GitHub contributions, RSS |
| GNOME settings app | `forest-mint-prefs` (4-tab GTK 3 preferences window) |
| GNOME window drag / titlebar | centered floating window rule + `hyprbars` titlebars (drag with left mouse, close/maximize buttons, double-click maximize) |
| Windows 11 Snap Layouts | `SUPER + Z` picker, `SUPER + arrows` Aero Snap, `SUPER + ALT + arrows` halves, drag titlebar to edges/corners, drag snapped window out to restore, `forest-mint snap` CLI |

The port is completely independent of any other shell/bar you may be running: it does not
modify or restart your existing bars, notifications daemons, wallpaper daemon or Hyprland
config beyond adding one marker-guarded `require("forest-mint")` line. It can coexist with
waybar / swaync / other layers.

## Showcase & screenshots

The static showcase website in [`docs/index.html`](docs/index.html) is published with GitHub
Pages at **<https://nopvi.github.io/EnKIUI/>**. It includes the feature tour, screenshot
lightbox gallery, commit-by-commit build log and install guide.

| Desktop HUD | Control hub |
| --- | --- |
| [![EnKIUI desktop HUD](docs/screenshots/desktop-hud.png)](docs/screenshots/desktop-hud.png) | [![EnKIUI control hub](docs/screenshots/control-hub.png)](docs/screenshots/control-hub.png) |
| **Preferences window** | **kitty + Starship theme sync** |
| [![Forest Mint preferences](docs/screenshots/preferences.png)](docs/screenshots/preferences.png) | [![kitty and Starship synced with Forest Mint](docs/screenshots/terminal-sync.png)](docs/screenshots/terminal-sync.png) |

| Bulbasaur companion | Japanese lyrics + romaji | GitHub contributions | Rail workspaces 1–6 |
| --- | --- | --- | --- |
| [![Bulbasaur green Pokémon pet](docs/screenshots/pet-bulbasaur.png)](docs/screenshots/pet-bulbasaur.png) | [![Japanese synced lyrics with romaji line](docs/screenshots/hud-lyrics.png)](docs/screenshots/hud-lyrics.png) | [![GitHub contributions widget](docs/screenshots/hud-github.png)](docs/screenshots/hud-github.png) | [![Rail workspace buttons and running apps](docs/screenshots/rail-workspaces.png)](docs/screenshots/rail-workspaces.png) |

| Screen Record audio choices | Recording in progress |
| --- | --- |
| [![Screen Record panel with Mute, System sound and System + mic choices](docs/screenshots/screen-record.png)](docs/screenshots/screen-record.png) | [![Active screen recording with live timer, Pause and Stop Recording](docs/screenshots/screen-record-active.png)](docs/screenshots/screen-record-active.png) |

Every feature commit in the history ships its own screenshot under `docs/screenshots/`.

## Requirements

Required packages (Arch):

```bash
sudo pacman -S --needed python python-gobject gtk3 gtk-layer-shell python-cairo python-pillow
```

Optional tools (features degrade gracefully when missing):

| Tool | Used for |
| --- | --- |
| `hyprland` / `hyprctl` | compositor state, workspaces, dispatchers, lock/power |
| `playerctl` | now playing widget and media controls |
| `wireplumber` (`wpctl`) or `pactl` | volume / mute popover and mic toggle |
| `networkmanager` (`nmcli`) | Wi-Fi popover |
| `bluez-utils` (`bluetoothctl`) | Bluetooth popover (power, scan, pair/connect) and speaker status |
| `brightnessctl` | brightness popover |
| `swaync` (`swaync-client`) | notification list / do-not-disturb / clear |
| `libcanberra` | focus-timer chime |
| `ffmpeg` | voice-note / TTS recording (AI assistant) |
| `gpu-screen-recorder` (`gsr-cli`) | screen recording via the control hub (**Mute**, **System sound**, **System + mic**) |
| `wofi`, `rofi` or `fuzzel` | app drawer button at the bottom of the rail |
| `inter-font` | HUD typography (falls back to the default sans font) |
| `curl`, `docker`, `grim`/`slurp` | optional integrations / screenshots |
| `python-pykakasi` | kanji/kana → Hepburn romaji line under Japanese synced lyrics |
| `ttf-vlgothic` (or `noto-fonts-cjk`) | Japanese lyric glyphs in the Cairo/Pango HUD |
| `kitty` | terminal palette synced automatically from the active Forest Mint theme |
| `starship` | shell prompt palette synced automatically with the active theme |
| `hyprbars` plugin | titlebars for mouse-draggable windows (optional; build with `hypr/build-hyprbars.sh` for Hyprland 0.57.2) |

Check your environment anytime:

```bash
forest-mint-data doctor
```

## Install

```bash
cd forest-mint-hyprland
./install.sh
```

The installer works entirely under your home directory and never calls `sudo`:

| Path | Contents |
| --- | --- |
| `~/.local/share/forest-mint-hyprland/` | application (`forest_mint` Python package, assets, data, config defaults) |
| `~/.local/bin/forest-mint`, `forest-mint-prefs`, `forest-mint-data`, `forest-mint-moss`, `forest-mint-uninstall` | command wrappers |
| `~/.config/forest-mint/` | `config.json`, `todos.json`, `notes.json`, `agenda.ics`, `memory.json` — seeded only if missing |
| `~/.config/hypr/forest-mint.lua` | Hyprland fragment: autostart, centered floating windows, titlebar loader, window/layer rules, `SUPER + ALT` keybinds |
| `~/.config/hypr/hyprland.lua` | gets `require("forest-mint")` appended between `forest-mint: begin/end` markers (backup kept) |
| `~/.config/kitty/forest-mint-theme.conf` | kitty palette generated from the active theme; a marker-guarded `include` is added to `kitty.conf` if it exists |
| `~/.config/starship.toml` | `[palettes.noctalia]` colours updated in place if Starship is configured |

The installer does **not** reload your running Hyprland session. After installing:

```bash
# Start right now (no reload needed):
~/.local/bin/forest-mint --daemon &

# Or, when you are ready for Hyprland to pick up the fragment (autostart, rules, keybinds):
hyprctl reload
```

On the next login the fragment starts the daemon automatically. On systems still using a
legacy `hyprland.conf`, the installer writes `~/.config/hypr/forest-mint.conf` and appends a
marker-guarded `source = ~/.config/hypr/forest-mint.conf` instead.

Installer flags: `--no-hypr` (skip Hyprland integration), `--skip-checks` (skip dependency
probe), `--help`.

### Floating windows & mouse-draggable titlebars

The Hyprland fragment adds a `forest-mint-float-all-windows` rule (every app opens as a
centered floating window) and, when the optional **hyprbars** plugin is installed, a
Forest Mint titlebar on every window. Click and drag the titlebar with the plain left mouse
button to move a window, double-click it to toggle maximize, and use the right-hand buttons
to close (`✕`) or maximize (`□`).

Build and install the plugin for Hyprland 0.57.2 (needs `git`, `make`, `g++`,
`pkg-config`, `hyprland` headers):

```bash
./hypr/build-hyprbars.sh
# load it once in the current session (or just log out and back in):
hyprctl plugin load ~/.local/lib/hyprland/hyprbars.so
```

The fragment loads `~/.local/lib/hyprland/hyprbars.so` automatically on login if the file
exists. Delete the `forest-mint-float-all-windows` rule and the `hyprbars` block in
`~/.config/hypr/forest-mint.lua` if you prefer tiling windows without titlebars; the
installer never overwrites your edits until re-run.

### Uninstall

```bash
forest-mint-uninstall            # removes app, wrappers, Hyprland fragment/include; keeps config
forest-mint-uninstall --purge    # also removes ~/.config/forest-mint and ~/.cache/forest-mint
forest-mint-uninstall --no-hypr  # leave ~/.config/hypr untouched
```

The uninstaller stops the daemon, removes only files installed by `install.sh`, strips the
`forest-mint: begin/end` include blocks (Hyprland and kitty) and removes the generated
`forest-mint-theme.conf`, keeping the `*.bak.forest-mint` backups. Run `hyprctl reload`
(or log out) to drop the keybinds from the running session.

## Using Forest Mint

### HUD layout

- **Center**: large clock + date, with a compact weather pill underneath (icon, city,
  temperature, condition; click to refresh).
- **Left column**: Weather (click to cycle extra cities / refresh; when `city` is empty the
  HUD auto-detects your approximate location from your public IP and caches it for 6 hours),
  To-Do checklist (`+`, pin, clear),
  Now Playing + seek bar + playback controls, Synced Lyrics (LRCLIB lookup with `/api/search`
  fallback; Japanese kanji/kana lines show a Hepburn romaji line underneath when
  `python-pykakasi` is installed, and need a Japanese font such as `ttf-vlgothic` for the
  glyphs; a casual Indonesian translation line is added automatically via MyMemory with a
  Google Translate fallback and cached per track), Focus timer.
- **Right column**: Agenda, System meters (CPU/RAM/Disk/Network/Battery/Temp), Quick Notes,
  GitHub contributions grid, Tech News / RSS feed.
- **Bottom-left (above Now Playing)**: Notifications (swaync; hidden when empty) and
  Docker / Smart Home summaries when those integrations report data.
- **Bottom-center**: AI assistant card (FreeLLM) with a click-to-open popover.
- **Pet (Bulbasaur)**: draggable green Pokémon companion with a leaf bulb, red eyes, pointed
  ears and fangs, plus moods, roaming, tricks, thought bubbles and fireflies. Left click
  pets/wakes, double-click feeds a berry, right-click opens the pet menu, drag to move it
  around (it docks by default). Other species remain available in preferences.
- **Side rail / taskbar**: show desktop, numbered workspace buttons **1–6**, running-window
  app icons and background-app tray icons, label, date/time, quick controls (mic, volume,
  Wi-Fi, Bluetooth, battery), preferences, hub, power and app drawer. Dock it to the
  **bottom, top, left or right** edge in System Settings (Forest Mint Preferences → General
  → Panel / taskbar position); bottom/top switch to a horizontal taskbar. Clicking a
  number switches workspace; clicking an app icon focuses that window. The tray icons come
  from `org.kde.StatusNotifierItem` apps (Discord, Spotify, nm-applet, Blueman, Chrome
  indicators, …): left click activates the app, right click opens its DBusMenu as a popover.
  Network/Bluetooth applets (nm-applet, Blueman) are hidden from the tray because the rail
  already has dedicated Wi-Fi and Bluetooth buttons.

Every HUD widget that accepts clicks is click-through elsewhere: the layer surface uses an
input shape limited to interactive regions and Moss, so window clicks pass straight to the
desktop.

### Rail / taskbar (bottom, top, left or right)

Show desktop (toggles an empty special workspace), numbered workspace buttons **1–6**,
running window icons, background-app tray icons (StatusNotifierItem / AppIndicator), label,
compact date/time, AI mic, volume (click popover, scroll to adjust), Wi-Fi popover,
Bluetooth popover (power toggle, scan and device picker), battery, preferences, control hub
(the three-dot button), power menu and app drawer. Switch the edge under **System Settings →
General → Panel / taskbar position** (bottom, top, left or right) or with
`rail_position: "bottom" | "top" | "left" | "right"`. On the bottom/top edges the same
controls lay out as a horizontal taskbar; the panel reserves a 54 px exclusive zone so
tiled windows never sit under it.

### Window snapping (Windows 11 style)

Because Forest Mint opens every window as a centered floating window, it ships a Windows
11-style **Snap Layouts** picker: press `SUPER + Z` (or click **Snap Layouts** in the
control hub) to choose among two columns, three columns, four quadrants, left/right focus
layouts and a two-thirds split. Hover a zone in the miniature layout and click it to snap
the focused window there. Pressing the same shortcut/zone again restores the window's
previous size and position; clicking a different zone keeps the original size for restore.

The same Windows 11 behaviour is available from the keyboard. `SUPER + Left/Right` snaps
the focused window to that half, and pressing the opposite side arrow restores the pre-snap
window. `SUPER + Up` maximizes, or from a half-snapped window moves it into the top-left /
top-right quarter and then to maximized; `SUPER + Down` steps down through halves, quarters
and finally restores the original size. Maximized windows fill the whole work area
edge-to-edge with no outer gap (the rail's reserved 54 px is respected), with the title bar
inside the work area. `SUPER + ALT + Left/Right/Up/Down` snaps directly to the left, right,
top or bottom half. Directional focus remains available on `SUPER + CTRL + arrows`.

**Drag to snap / drag out to restore:** drag a window by its title bar to a screen edge or
corner and release — left/right edges snap to that half, the top edge maximizes, and corners
snap to the corresponding quarter. Dragging a snapped or maximized window away from its
edge restores its previous size near the pointer; dropping it on another edge keeps the
original restore size. The title bar maximize button and double-click also use the
full-bleed maximize/restore action. A small daemon watcher detects title-bar drops (it polls
the focused window geometry over Hyprland's local command socket) and resolves them with
`forest-mint snap`'s zone rules; the fragment also enables Hyprland's native magnetic
snapping (`general.snap`) so floating windows align to monitors and each other while
dragging or resizing.

### Keybinds (installed fragment)

| Binding | Action |
| --- | --- |
| `SUPER + Z` | open the Snap Layouts picker |
| `SUPER + Left / Right` | snap left/right half; opposite arrow restores |
| `SUPER + Up / Down` | maximize, quarters/halves, or restore (Windows 11 flow) |
| `SUPER + ALT + Left / Right` | snap the focused window to the left/right half |
| `SUPER + ALT + Up / Down` | snap the focused window to the top/bottom half |
| `SUPER + CTRL + Left / Right / Up / Down` | move focus in that direction |
| `SUPER + ALT + A` | toggle AI assistant panel |
| `SUPER + ALT + F` | toggle focus timer |
| `SUPER + ALT + H` | hide/show HUD widgets |
| `SUPER + ALT + R` | open control hub panel |
| `SUPER + ALT + P` | open preferences window |
| `SUPER + ALT + M` | pet the desktop companion |
| `SUPER + ALT + comma` | open volume panel |

Edit or delete the keybind block in `~/.config/hypr/forest-mint.lua` if you prefer your own.

### CLI and IPC

The daemon listens on a Unix socket (`$XDG_RUNTIME_DIR/forest-mint.sock`) and accepts tiny
newline-terminated commands:

```bash
forest-mint --daemon             # run the HUD + rail daemon
forest-mint status               # JSON status
forest-mint panel hub            # hub | snap | recorder | volume | brightness | wifi | power
                                 # theme | widgets | docker | smarthome | moss | ai
forest-mint snap                 # open the Snap Layouts picker (SUPER + Z)
forest-mint snap left            # snap focused window: left, right, top, bottom, top-left,
                                 # top-right, bottom-left, bottom-right, left-third,
                                 # center-third, right-third, max, restore
forest-mint snap arrow left      # Windows 11 arrow-key action: left, right, up, down
forest-mint snap quarters:top-left  # any layout zone: <layout>:<zone>
forest-mint record               # open the Screen Record panel (Mute / System / System + mic)
forest-mint record mute          # start recording: mute | system | both (System + mic)
forest-mint record pause         # pause/resume/toggle-stop: pause, resume, toggle, stop, status
forest-mint input todo           # add-item dialog: todo | note | agenda
forest-mint toggle-ai            # AI assistant popover
forest-mint toggle-focus         # start/pause focus timer
forest-mint focus reset          # reset timer; `focus mode` switches focus/break
forest-mint toggle-widgets       # hide/show the HUD
forest-mint toggle-moss          # hide/show Moss
forest-mint toggle-rail          # hide/show the rail
forest-mint moss <action>        # status, walk, run, hop, dance, flip, berry, peekaboo, nap,
                                 # return, roam, lock, disable, enable, pet, wake
forest-mint toast "Build done"   # HUD toast
forest-mint reload               # re-read config.json and rebuild theme/HUD
forest-mint prefs                # open the preferences window
forest-mint wallpaper            # set the bundled default Forest Mint wallpaper
forest-mint wallpaper path.png   # set any image via awww/swww (crop to fill)
forest-mint stop                 # stop the daemon
forest-mint --ipc <command>      # raw IPC command
```

`forest-mint-moss <action>` is a shortcut for `forest-mint moss <action>`.

### Wallpaper

The bundled default wallpaper lives at `assets/forest-wallpaper.png` (installed to
`~/.local/share/forest-mint-hyprland/assets/forest-wallpaper.png`). `forest-mint wallpaper`
applies it through `awww` (or `swww`) with a smooth transition, cropping it to fill each
monitor; `forest-mint wallpaper /path/to/image.png` applies another image. The daemon also
applies the bundled default once at startup **only when no wallpaper is active**, so an
existing or user-chosen wallpaper is never overwritten. The **Auto Wallpaper** theme reads
the currently displayed wallpaper (via `awww`/`swww` or `hyprpaper`) for its palette.

### Screen recording

Click the three-dot **control hub** button on the rail and choose **Screen Record** (or run
`forest-mint record`). The recorder panel offers three audio modes before starting:

| Choice | Audio | Recorder argument |
| --- | --- | --- |
| **Mute** | no audio | *(none)* |
| **System sound** | desktop audio only | `-a default_output` |
| **System + mic** | desktop audio mixed with the default microphone | `-a "default_output\|default_input"` |

Recording uses `gpu-screen-recorder` (`gsr-cli` for IPC) and saves MP4 files to
`~/Videos/Recordings` by default. While recording, the panel shows a live timer and
Pause/Resume and Stop Recording controls, and the rail's three-dot button turns red; closing the
panel keeps the recording running. Stopping sends a desktop notification and HUD toast with the
saved file path.

Configuration keys in `config.json`:

- `recorder_audio` — default audio mode (`mute`, `system` or `both`; default `system`).
- `record_dir` — output folder (empty = `~/Videos/Recordings`; `FOREST_MINT_RECORD_DIR` also works).
- `record_fps` — frame rate 15–120 (default `60`).
- `record_quality` — `low`, `medium`, `high`, `very_high` (default) or `ultra`.

CLI/IPC: `forest-mint record [panel]`, `forest-mint record <mute|system|both>` (also accepts
`system sound`, `system+mic`, `system sound + mic`), and `forest-mint record stop|pause|resume|toggle|status`.

### Terminal theme sync

The daemon keeps `kitty` and the Starship prompt in sync with the active Forest Mint theme
(presets, custom colour overrides and Auto Wallpaper). On startup and whenever the theme
changes it writes `~/.config/kitty/forest-mint-theme.conf` (background/foreground, cursor,
selection, tabs and ANSI palette derived from the resolved theme tokens) and sends `SIGUSR1`
to running kitty instances so the palette updates live. If `~/.config/starship.toml` contains
a `[palettes.noctalia]` block, its colour values are updated in place while the prompt layout
is preserved. `forest-mint reload` re-applies the sync on demand. If there is no kitty config
directory or Starship config, nothing is created.

### Preferences window

```bash
forest-mint prefs          # or forest-mint-prefs --tab 2 (0=General, 1=Widgets, 2=Moss, 3=AI & Integrations)
```

Four tabs:

1. **General** — 24-hour clock, weather city + extra cities to cycle, temperature unit, HUD
   monitor, panel/taskbar position (bottom/top/left/right) / rail label, glass opacity, focus timer settings, theme presets
   (Forest Mint, Midnight Cyan, Amber Moss, Sakura Dusk, Monochrome Slate, Auto Wallpaper) and
   custom colour overrides (hex colours + surface RGB) with reset.
2. **Widgets** — layout presets (Full HUD, Minimal, Focus Mode) and a switch per widget.
3. **Moss / pet** — enable, name, species (Bulbasaur green Pokémon/Moss/Pebble/Bramble/Lumi/Pip),
   skin (Bulbasaur Green, Terracotta, Forest Moss, Ocean Slime, Sakura Puff, Midnight Ink), size, roam, sleep timeout, thought
   bubbles, fireflies, greeting, lock-screen visibility, play buttons.
4. **AI & Integrations** — FreeLLM URL/key/model/voice, Home Assistant URL/token, Matter hub,
   Bluetooth speaker MAC/name, router IP, GitHub username, RSS URL/label, todos/notes/ICS
   paths, wallpaper chooser, refresh intervals.

**Save & Apply** writes `~/.config/forest-mint/config.json`, restyles the window and sends
`reload` to a running daemon — changes apply live. Monitor or panel/taskbar-position changes
rebuild the HUD/rail surfaces.

### Configuration & data files

- `~/.config/forest-mint/config.json` — user overrides merged on top of the package's
  `config.json` defaults. A `config.json` without every key is fine.
- `todos.json`, `notes.json`, `agenda.ics`, `memory.json` — editable data files; paths can be
  overridden in `config.json`. The calendar widget reads any standard ICS file
  (`calendar_ics`), and events can also be added with `forest-mint input agenda` or
  `forest-mint-data agenda --action add --arg "14:30 Design review"`.
- `~/.cache/forest-mint/` — API caches (weather, GitHub, RSS, wallpaper colours, notifications,
  focus history, Moss memory).

Backend CLI (same data the HUD uses):

```bash
forest-mint-data config --action get --arg theme
forest-mint-data config --action set --arg 'city=Berlin'
forest-mint-data todos --action add --arg "Buy oat milk"
forest-mint-data notes --action list
forest-mint-data agenda --action list
forest-mint-data system
forest-mint-data control --action status
forest-mint-data docker --action list
forest-mint-data smarthome --action status
forest-mint-data wallpaper-colors
forest-mint-data doctor
forest-mint-data all
```

`config set` writes your user config; monitor and panel-position edits rebuild the HUD within
about a second (and `forest-mint reload` forces it immediately).

Environment overrides (handy for testing): `FOREST_MINT_CONFIG_DIR`, `FOREST_MINT_CACHE_DIR`,
`FOREST_MINT_CONFIG_FILE`, `FOREST_MINT_HOME`.

## How it works

- **`forest-mint-hud`** — a `Gtk.Window` on `GtkLayerShell.Layer.BOTTOM`, namespace
  `forest-mint-hud`, size = monitor, anchored bottom + opposite-to-rail edge so existing
  exclusive zones (waybar, the rail) never clip or offset it. Widgets are painted with Cairo
  into a cached scene surface; Moss is drawn on top with partial repaint; the input region is
  restricted to clickable rects, the seek bar and Moss.
- **`forest-mint-rail`** — a `gtk-layer-shell` TOP-layer surface with exclusive zone 54 px
  (scaled), namespace `forest-mint-rail`.
- **`forest-mint-panel`** — reusable popover surface (TOP layer, keyboard `ON_DEMAND` for
  input/AI panels; ESC closes; rail/cursor/centre anchoring; blur + no-anim layer rules in the
  Hyprland fragment).
- **`forest-mint-prefs`** — ordinary floating GTK 3 window (app id `forest-mint-prefs`,
  Hyprland float/center/size window rule).
- **Backend** — pure Python modules: `config`, `hyprland`, `system`, `media`, `smarthome`,
  `ai`, `themes`, `terminal`, `recorder`, `moss_render`; UI in `hud`, `rail`, `panels`, `prefs`,
  `gtk_util`, `app`.
- **IPC** — `forest_mint/ipc.py`; daemon controller in `app.py` dispatches commands and replies
  over a newline-terminated Unix socket.

Directory layout:

```
forest-mint-hyprland/
├── bin/                  command wrappers (forest-mint, -prefs, -data, -moss)
├── forest_mint/          Python package (app, hud, rail, panels, prefs, backend, …)
├── assets/               scrim overlay, wallpaper, weather SVGs
├── data/                 demo todos.json / agenda.ics seeded on install
├── docs/                 English showcase website (index.html, styles.css, site.js)
│   └── screenshots/      live captures attached to each feature commit
├── hypr/forest-mint.lua  Hyprland fragment (Lua config, 0.57+)
├── hypr/build-hyprbars.sh  builds the pinned hyprbars titlebar plugin
├── tests/                unit + integration tests
├── config.json           default configuration
├── install.sh            user-level installer
├── uninstall.sh          removal (keep config by default, --purge to wipe)
└── README.md
```

## Testing

```bash
python3 -m unittest discover -s tests -v
```

Tests cover configuration/CLI data commands, theme/CSS generation (every preset is loaded
through `Gtk.CssProvider` to catch GTK3 CSS errors), monitor selection, Lua/legacy Hyprland
dispatch translation, Japanese lyric/romaji conversion, kitty + Starship terminal palette
sync, screen-recorder mode/argument building and state transitions with a fake
`gpu-screen-recorder`/`gsr-cli`, Moss rendering to a Cairo surface, IPC round-trips and an
isolated-HOME installer/uninstaller run.

## Troubleshooting

- **"daemon is not running"** — start `forest-mint --daemon &`; on a fresh login the Hyprland
  fragment starts it automatically once `require("forest-mint")` is in `hyprland.lua`.
- **Config changes not visible** — `forest-mint reload`; monitor/rail changes rebuild the
  windows automatically. Check the daemon log in the terminal where it was started.
- **HUD not where expected on multi-monitor** — set `preferred_monitor` in preferences to
  `primary` (currently focused monitor) or a connector name such as `DP-1` / `eDP-1`.
- **Fonts look different** — install `inter-font` for the intended typography.
- **Keybinds conflict with existing ones** — remove or edit the bind block in
  `~/.config/hypr/forest-mint.lua`, then `hyprctl reload`.
- **Running alongside waybar** — the HUD is a background layer surface below normal windows;
  waybar/swaync keep working. The rail reserves its own edge strip, so tiled windows do not
  overlap it. If the top of the HUD collides with your bar visually, the monitor's top
  exclusive zone (waybar) stays where it is and the HUD covers the full monitor underneath it.
- **A layer surface needs blur** — ensure `decoration:blur` is enabled and the fragment's
  `forest-mint-panel` layer rules are loaded; panels stay legible either way.
- **No titlebars / windows do not float** — check that `forest-mint.lua` is required from
  `hyprland.lua` and reload (`hyprctl reload`). Titlebars also need the plugin:
  `ls ~/.local/lib/hyprland/hyprbars.so` and `hyprctl plugin list`; build it with
  `~/.local/share/forest-mint-hyprland/hypr/build-hyprbars.sh` if missing. Never call
  `hl.plugin.load()` while the config is parsed — the fragment loads it on
  `hyprland.start` via `hyprctl plugin load` to avoid a reload loop.

## Credits & License

- Original design and feature set: [chetanupare/ubuntu-forest-mint-theme](https://github.com/chetanupare/ubuntu-forest-mint-theme).
- This Arch Linux + Hyprland port keeps the Forest Mint aesthetic and assets under the same
  MIT license (see `LICENSE`).
