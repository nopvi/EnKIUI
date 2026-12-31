"""Python port of the Forest Mint theme, Moss skin and layout presets.

Mirrors ``extension/themes.js`` from the original GNOME edition so the port
keeps the same five color schemes, auto-wallpaper mode, custom overrides,
companion skins, companion species (including the green Pokémon Bulbasaur)
and three widget layout presets.
"""

import re

THEME_PRESETS = {
    "forest-mint": {
        "label": "Forest Mint",
        "accent": "#9cf6c8",
        "accent_soft": "#bbf7d0",
        "accent_fg": "#061412",
        "muted": "#9cc4b0",
        "text": "#e6f4ea",
        "surface_rgb": "9, 26, 22",
    },
    "midnight-cyan": {
        "label": "Midnight Cyan",
        "accent": "#67e8f9",
        "accent_soft": "#a5f3fc",
        "accent_fg": "#06131a",
        "muted": "#8ecae6",
        "text": "#e0f2fe",
        "surface_rgb": "8, 20, 34",
    },
    "amber-moss": {
        "label": "Amber Moss",
        "accent": "#fcd34d",
        "accent_soft": "#fde68a",
        "accent_fg": "#1c1406",
        "muted": "#d6b88d",
        "text": "#fef3c7",
        "surface_rgb": "28, 21, 10",
    },
    "sakura-dusk": {
        "label": "Sakura Dusk",
        "accent": "#f9a8d4",
        "accent_soft": "#fbcfe8",
        "accent_fg": "#1f0a16",
        "muted": "#d8a3bf",
        "text": "#fdf2f8",
        "surface_rgb": "28, 12, 22",
    },
    "monochrome-slate": {
        "label": "Monochrome Slate",
        "accent": "#e2e8f0",
        "accent_soft": "#f8fafc",
        "accent_fg": "#0f172a",
        "muted": "#94a3b8",
        "text": "#f1f5f9",
        "surface_rgb": "15, 23, 42",
    },
    "auto": {
        "label": "Auto (Wallpaper)",
        "accent": "#9cf6c8",
        "accent_soft": "#bbf7d0",
        "accent_fg": "#061412",
        "muted": "#9cc4b0",
        "text": "#e6f4ea",
        "surface_rgb": "9, 26, 22",
    },
}

MOSS_SKINS = {
    "bulbasaur-green": {
        "label": "Bulbasaur Green",
        "body": "#58c66b", "highlight": "#8ee89b", "belly": "#7fdc8a",
        "shadow": "#2f8f4e", "leaf": "#a7f3ce", "leaf_hi": "#d1fae5",
        "stem": "#2d6a4f", "bulb": "#3fa85b", "bulb_dark": "#236b3b",
        "bulb_hi": "#9be37a", "spot": "#2f8f58",
    },
    "terracotta": {
        "label": "Terracotta",
        "body": "#d97756", "highlight": "#ec9677", "belly": "#e68a6a",
        "shadow": "#b5593b", "leaf": "#7ad18a", "leaf_hi": "#b5f0c0",
        "stem": "#4d9b5c",
    },
    "forest-moss": {
        "label": "Forest Moss",
        "body": "#58a878", "highlight": "#7cc89a", "belly": "#6bbd8b",
        "shadow": "#3c7d55", "leaf": "#a7f3ce", "leaf_hi": "#d1fae5",
        "stem": "#2d6a4f",
    },
    "ocean-slime": {
        "label": "Ocean Slime",
        "body": "#4ea8de", "highlight": "#72c2f0", "belly": "#5fb4e6",
        "shadow": "#2c7da0", "leaf": "#80ffdb", "leaf_hi": "#b8ffec",
        "stem": "#2a9d8f",
    },
    "sakura-puff": {
        "label": "Sakura Puff",
        "body": "#e88ca5", "highlight": "#f4b0c3", "belly": "#ef9eb4",
        "shadow": "#b85c77", "leaf": "#a7f3ce", "leaf_hi": "#d1fae5",
        "stem": "#4d9b5c",
    },
    "midnight-ink": {
        "label": "Midnight Ink",
        "body": "#4b5563", "highlight": "#6b7280", "belly": "#5a6575",
        "shadow": "#374151", "leaf": "#9cf6c8", "leaf_hi": "#d1fae5",
        "stem": "#34d399",
    },
}

COMPANION_SPECIES = {
    "bulbasaur": {"label": "Bulbasaur (Green Pokémon)", "default_name": "Bulbasaur", "default_skin": "bulbasaur-green"},
    "moss": {"label": "Moss (Sproutling)", "default_name": "Moss", "default_skin": "terracotta"},
    "pebble": {"label": "Pebble (Forest Frog)", "default_name": "Pebble", "default_skin": "forest-moss"},
    "bramble": {"label": "Bramble (Pine Buddy)", "default_name": "Bramble", "default_skin": "terracotta"},
    "lumi": {"label": "Lumi (Forest Wisp)", "default_name": "Lumi", "default_skin": "ocean-slime"},
    "pip": {"label": "Pip (Fox Spirit)", "default_name": "Pip", "default_skin": "sakura-puff"},
}

LAYOUT_PRESETS = {
    "full": {
        "label": "Full HUD",
        "widgets": ["clock", "weather", "todos", "music", "lyrics", "focus", "notifications",
                    "agenda", "system", "notes", "github", "rss", "docker", "smarthome", "ai", "moss"],
    },
    "minimal": {
        "label": "Minimal",
        "widgets": ["clock", "weather", "music", "moss"],
    },
    "focus-only": {
        "label": "Focus Mode",
        "widgets": ["clock", "focus", "todos", "notes", "music"],
    },
}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_SURFACE_RE = re.compile(r"^\d+\s*,\s*\d+\s*,\s*\d+$")


def hex_to_rgb(hex_color, fallback=(156, 246, 200)):
    if not isinstance(hex_color, str):
        return fallback
    h = hex_color.strip().lstrip("#")
    if not re.match(r"^[0-9a-fA-F]{6}$", h):
        return fallback
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def hex_to_rgb_tuple(hex_color, fallback="156, 246, 200"):
    r, g, b = hex_to_rgb(hex_color, (156, 246, 200))
    if not isinstance(hex_color, str) or not _HEX_RE.match(hex_color.strip()):
        return fallback
    return f"{r}, {g}, {b}"


def resolve_moss_config(cfg=None):
    cfg = cfg or {}
    mc = cfg.get("moss") if isinstance(cfg.get("moss"), dict) else {}
    species = mc.get("species") if mc.get("species") in COMPANION_SPECIES else "bulbasaur"
    default_skin = COMPANION_SPECIES[species].get("default_skin", "bulbasaur-green")
    skin_key = mc.get("skin") if mc.get("skin") in MOSS_SKINS else default_skin
    try:
        scale_raw = float(mc.get("scale", 1.0))
    except (TypeError, ValueError):
        scale_raw = 1.0
    scale = min(1.5, max(0.7, scale_raw))
    try:
        sleep_raw = float(mc.get("sleep_timeout_sec", 25))
    except (TypeError, ValueError):
        sleep_raw = 25
    sleep_timeout = max(10.0, sleep_raw)
    name = mc.get("name")
    default_name = COMPANION_SPECIES[species].get("default_name", "Bulbasaur")
    name = name.strip() if isinstance(name, str) and name.strip() else default_name
    greeting = mc.get("greeting_text")
    return {
        "name": name,
        "species": species,
        "skin": MOSS_SKINS[skin_key],
        "skin_key": skin_key,
        "scale": scale,
        "roam_enabled": mc.get("roam_enabled") is not False,
        "sleep_timeout_sec": sleep_timeout,
        "show_thought_bubbles": mc.get("show_thought_bubbles") is not False,
        "show_fireflies": mc.get("show_fireflies") is not False,
        "show_on_lock_screen": mc.get("show_on_lock_screen") is True,
        "greeting_on_unlock": mc.get("greeting_on_unlock") is not False,
        "greeting_text": greeting.strip() if isinstance(greeting, str) else "",
    }


def resolve_theme_tokens(cfg=None, auto_colors=None):
    cfg = cfg or {}
    base_preset = THEME_PRESETS.get(cfg.get("theme"), THEME_PRESETS["forest-mint"])
    auto = auto_colors if (cfg.get("theme") == "auto" and isinstance(auto_colors, dict)) else None
    preset = dict(base_preset)
    if auto:
        for k in ("accent", "accent_soft", "accent_fg", "muted", "text", "surface_rgb"):
            if auto.get(k):
                preset[k] = auto[k]
    custom = cfg.get("theme_colors") if isinstance(cfg.get("theme_colors"), dict) else {}

    def pick(key):
        val = custom.get(key)
        return val.strip() if isinstance(val, str) and _HEX_RE.match(val.strip()) else None

    accent = pick("accent") or preset["accent"]
    accent_soft = pick("accent_soft") or (accent if custom.get("accent") else preset["accent_soft"])
    accent_fg = pick("accent_fg") or preset["accent_fg"]
    muted = pick("muted") or preset["muted"]
    text = pick("text") or preset["text"]
    s_rgb = custom.get("surface_rgb")
    surface_rgb = s_rgb.strip() if isinstance(s_rgb, str) and _SURFACE_RE.match(s_rgb.strip()) else preset["surface_rgb"]
    try:
        op = float(cfg.get("surface_opacity", 0.65))
    except (TypeError, ValueError):
        op = 0.65
    surface_alpha = min(0.95, max(0.45, op))
    popover_alpha = min(0.96, surface_alpha + 0.27)
    return {
        "accent": accent,
        "accent_rgb": hex_to_rgb_tuple(accent),
        "accent_soft": accent_soft,
        "accent_fg": accent_fg,
        "muted": muted,
        "text": text,
        "surface_rgb": surface_rgb,
        "surface_alpha": round(surface_alpha, 2),
        "popover_alpha": round(popover_alpha, 2),
    }


def _rgba(color, alpha):
    s = str(color).strip()
    if s.startswith("#"):
        s = hex_to_rgb_tuple(s)
    parts = [x.strip() for x in s.split(",")]
    if len(parts) != 3:
        parts = ["230", "244", "234"]
    r, g, b = parts
    return f"rgba({r}, {g}, {b}, {alpha})"


def build_gtk_css(tokens, ui_scale=1.0):
    """GTK3 CSS for the rail, popovers and dialogs using resolved tokens.

    ``ui_scale`` scales control sizes and panel typography for the monitor
    (clamped so menus stay usable on small/nested displays).
    """
    t = tokens
    acc = t["accent_rgb"]
    surf = t["surface_rgb"]
    sa, pa = t["surface_alpha"], t["popover_alpha"]

    def px(v):
        return f"{max(1, int(round(v * ui_scale)))}px"

    def fs(v):
        return f"{max(10, int(round(v * ui_scale)))}px"

    return f"""
window.fm-transparent, window.fm-transparent:backdrop {{
    background-color: transparent;
    background-image: none;
}}
.fm-popover {{
    background-color: {_rgba(surf, pa)};
    border: 1px solid {_rgba(acc, 0.30)};
    border-radius: {px(14)};
    padding: {px(12)};
    color: {t['text']};
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.50);
}}
.fm-popover button {{
    background-image: none;
    box-shadow: none;
    text-shadow: none;
    -gtk-icon-shadow: none;
    outline-style: none;
}}
.fm-popover scrolledwindow, .fm-popover viewport {{
    background-color: transparent;
    border: none;
}}
.fm-sec-header, .fm-panel-header {{
    color: {t['muted']};
    font-size: {fs(10)};
    font-weight: 700;
}}
.fm-sub {{ color: {t['muted']}; font-size: {fs(11)}; }}
.fm-accent {{ color: {t['accent']}; }}
.fm-title {{ color: {t['text']}; font-size: {fs(13)}; font-weight: 700; }}
.fm-item {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: {px(8)};
    padding: {px(8)} {px(10)};
    color: {t['text']};
    font-size: {fs(12.5)};
    font-weight: 600;
    box-shadow: none;
    text-shadow: none;
    background-image: none;
    min-height: 0;
}}
.fm-item:hover {{
    background-color: {_rgba(acc, 0.16)};
    border-color: {_rgba(acc, 0.22)};
    color: {t['accent']};
}}
.fm-item:active {{ background-color: {_rgba(acc, 0.28)}; }}
.fm-item-danger:hover {{
    background-color: rgba(248, 113, 113, 0.20);
    border-color: rgba(248, 113, 113, 0.35);
    color: #fecaca;
}}
.fm-rec-option {{ padding: {px(8)} {px(10)}; }}
.fm-rec-title {{ font-size: {fs(12.5)}; font-weight: 600; }}
.fm-rec-detail {{ color: {t['muted']}; font-size: {fs(10.5)}; font-weight: 400; }}
.fm-rec-option:hover .fm-rec-detail {{ color: {_rgba(t['text'], 0.86)}; }}
.fm-rec-badge {{
    color: #fecaca;
    background-color: rgba(248, 113, 113, 0.18);
    border: 1px solid rgba(248, 113, 113, 0.38);
    border-radius: 99px;
    padding: {px(2)} {px(7)};
    font-size: {fs(9.5)};
    font-weight: 700;
}}
.fm-rec-elapsed {{
    color: {t['text']};
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: {fs(20)};
    font-weight: 700;
}}
.fm-icon-btn {{
    background-color: transparent;
    background-image: none;
    border: 1px solid transparent;
    border-radius: {px(8)};
    padding: {px(5)};
    color: {t['muted']};
    box-shadow: none;
    text-shadow: none;
    min-width: 0;
    min-height: 0;
}}
.fm-icon-btn:hover {{
    background-color: {_rgba(acc, 0.16)};
    border-color: {_rgba(acc, 0.30)};
    color: {t['accent']};
}}
.fm-entry, .fm-ai-entry {{
    background-color: rgba(8, 16, 13, 0.72);
    background-image: none;
    border: 1px solid {_rgba(acc, 0.28)};
    border-radius: {px(8)};
    color: {t['text']};
    caret-color: {t['accent']};
    padding: {px(7)} {px(10)};
    font-size: {fs(12.5)};
    box-shadow: none;
    min-height: 0;
}}
.fm-entry:focus, .fm-ai-entry:focus {{ border-color: {t['accent']}; }}
.fm-chip {{
    background-color: {_rgba(acc, 0.12)};
    border: 1px solid {_rgba(acc, 0.22)};
    border-radius: {px(8)};
    padding: {px(6)} {px(10)};
    color: {t['text']};
    font-size: {fs(12)};
}}
.fm-chip-on {{
    background-color: {_rgba(acc, 0.24)};
    border: 1px solid {_rgba(acc, 0.45)};
    color: {t['accent']};
}}
.fm-track, .fm-meter-track {{ background-color: rgba(255,255,255,0.16); border-radius: 99px; min-height: {px(4)}; }}
.fm-fill, .fm-meter-fill {{ background-color: {t['accent']}; border-radius: 99px; min-height: {px(4)}; }}
.fm-dot-on, .fm-status-dot-on {{ background-color: {t['accent']}; border-radius: 99px; min-width: {px(9)}; min-height: {px(9)}; }}
.fm-dot-off, .fm-status-dot-off {{ background-color: rgba(255,255,255,0.20); border-radius: 99px; min-width: {px(9)}; min-height: {px(9)}; }}
.fm-danger-dot {{ background-color: #f87171; border-radius: 99px; min-width: {px(9)}; min-height: {px(9)}; }}
.fm-scroll {{ background-color: transparent; border: none; }}
.fm-scroll scrollbar {{ background-color: transparent; border: none; min-width: {px(6)}; }}
.fm-scroll scrollbar slider {{ background-color: {_rgba(acc, 0.30)}; border-radius: 99px; min-width: {px(4)}; }}
.fm-msg-user {{
    color: {t['text']};
    background-color: {_rgba(acc, 0.14)};
    border: 1px solid {_rgba(acc, 0.18)};
    border-radius: {px(10)};
    padding: {px(8)} {px(10)};
}}
.fm-msg-bot {{
    color: {t['text']};
    background-color: {_rgba(surf, 0.72)};
    border: 1px solid {_rgba(acc, 0.18)};
    border-radius: {px(10)};
    padding: {px(8)} {px(10)};
}}
.fm-ai-status {{ color: {t['muted']}; font-size: {fs(11.5)}; }}
.fm-ai-mic-active, .fm-ai-mic-active:hover {{
    background-color: rgba(248, 113, 113, 0.26);
    border: 1px solid rgba(248, 113, 113, 0.55);
    color: #fecaca;
}}
.fm-danger {{ color: #fecaca; }}
.fm-card {{
    background-color: rgba(255, 255, 255, 0.045);
    border: 1px solid {_rgba(acc, 0.14)};
    border-radius: {px(10)};
    padding: {px(7)} {px(9)};
}}
.fm-divider {{ background-color: {_rgba(acc, 0.16)}; min-height: 1px; }}
.fm-preset-dot {{ border-radius: 99px; min-width: {px(12)}; min-height: {px(12)}; }}
.fm-hint {{ color: {t['muted']}; font-size: {fs(11)}; }}

/* Left vertical rail */
.fm-rail {{
    background-color: {_rgba(surf, 0.62)};
    border-right: 1px solid {_rgba(acc, 0.22)};
    color: {t['text']};
}}
.fm-rail-right {{
    border-right: none;
    border-left: 1px solid {_rgba(acc, 0.22)};
}}
.fm-rail-horizontal {{
    border-right: none;
    border-left: none;
}}
.fm-rail-top {{
    border-bottom: 1px solid {_rgba(acc, 0.22)};
}}
.fm-rail-bottom {{
    border-top: 1px solid {_rgba(acc, 0.22)};
}}
.fm-rail-label {{
    color: {_rgba(acc, 0.80)};
    font-size: {fs(10)};
    font-weight: 700;
    padding: 0 {px(6)};
}}
.fm-rail-scroll, .fm-rail-scroll viewport {{
    background-color: transparent;
    border: none;
}}
.fm-rail button {{
    background-image: none;
    box-shadow: none;
    text-shadow: none;
    -gtk-icon-shadow: none;
    outline-style: none;
    min-width: 0;
    min-height: 0;
}}
.fm-rail-apps {{
    min-width: {px(36)};
    min-height: {px(36)};
    border-radius: {px(10)};
    background-color: {_rgba(acc, 0.14)};
    border: 1px solid {_rgba(acc, 0.35)};
    color: {t['accent']};
    padding: 0;
}}
.fm-rail-apps:hover {{
    background-color: {_rgba(acc, 0.28)};
    border-color: {_rgba(acc, 0.55)};
    color: #ffffff;
}}
.fm-rail-btn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: {px(8)};
    padding: {px(5)};
    color: {t['muted']};
}}
.fm-rail-btn:hover {{
    background-color: {_rgba(acc, 0.16)};
    border-color: {_rgba(acc, 0.26)};
    color: {t['accent']};
}}
.fm-rail-btn-active {{
    background-color: {_rgba(acc, 0.20)};
    border-color: {_rgba(acc, 0.38)};
    color: {t['accent']};
}}
.fm-rail-hub-recording {{
    background-color: rgba(248, 113, 113, 0.18);
    border-color: rgba(248, 113, 113, 0.42);
    color: #fecaca;
}}
.fm-rail-hub-recording:hover {{
    background-color: rgba(248, 113, 113, 0.28);
    border-color: rgba(248, 113, 113, 0.55);
    color: #ffffff;
}}
.fm-rail-ai {{
    background-color: {_rgba(acc, 0.18)};
    border: 1px solid {_rgba(acc, 0.40)};
    color: {t['accent']};
}}
.fm-rail-ai:hover {{
    background-color: {_rgba(acc, 0.34)};
    border-color: {_rgba(acc, 0.58)};
    color: {t['accent_soft']};
}}
.fm-rail-btn-off {{ color: #f87171; }}
.fm-rail-btn-off:hover {{ color: #fecaca; }}
.fm-rail-power:hover {{
    background-color: rgba(248, 113, 113, 0.20);
    border-color: rgba(248, 113, 113, 0.35);
    color: #fecaca;
}}
.fm-rail .fm-ws-btn {{
    min-width: {px(26)};
    min-height: {px(22)};
    border-radius: {px(7)};
    background-color: {_rgba(acc, 0.08)};
    border: 1px solid {_rgba(acc, 0.22)};
    padding: 0;
    color: {_rgba(t['text'], 0.72)};
    font-size: {fs(11)};
    font-weight: 700;
}}
.fm-rail .fm-ws-btn:hover {{
    background-color: {_rgba(acc, 0.24)};
    border-color: {_rgba(acc, 0.48)};
    color: {t['accent_soft']};
}}
.fm-rail .fm-ws-btn-active {{
    min-width: {px(26)};
    min-height: {px(22)};
    border-radius: {px(7)};
    background-color: {t['accent']};
    border: 1px solid {t['accent']};
    padding: 0;
    color: {t['accent_fg']};
    font-size: {fs(11)};
    font-weight: 700;
}}
.fm-rail .fm-ws-btn-active:hover {{
    background-color: {t['accent_soft']};
    border-color: {t['accent_soft']};
    color: {t['accent_fg']};
}}
.fm-rail-app-btn {{
    min-width: {px(32)};
    min-height: {px(32)};
    border-radius: {px(8)};
    background-color: transparent;
    border: 1px solid transparent;
    padding: 0;
    color: {t['muted']};
}}
.fm-rail-app-btn:hover {{ background-color: {_rgba(acc, 0.14)}; border-color: {_rgba(acc, 0.24)}; }}
.fm-rail-app-btn-active {{
    background-color: {_rgba(acc, 0.20)};
    border-color: {_rgba(acc, 0.42)};
}}
.fm-rail-tray-btn {{
    min-width: {px(30)};
    min-height: {px(30)};
    border-radius: {px(8)};
    padding: 0;
}}
.fm-rail-tray-btn-attention {{
    background-color: {_rgba(acc, 0.20)};
    border-color: {_rgba(acc, 0.45)};
}}
.fm-rail-vertical {{
    color: {_rgba(acc, 0.80)};
    font-size: {fs(10)};
    font-weight: 700;
}}
.fm-rail-date {{
    color: {_rgba(t['text'], 0.82)};
    font-size: {fs(13)};
    font-weight: 700;
}}
.fm-rail-time {{
    color: {t['accent']};
    font-size: {fs(13)};
    font-weight: 700;
}}
.fm-rail-bat-lbl {{
    color: {t['muted']};
    font-size: {max(9, int(round(8.5 * ui_scale)))}px;
    font-weight: 600;
}}

/* Preferences / input dialogs */
.fm-prefs-window {{
    background-color: {_rgba(surf, 0.98)};
    color: {t['text']};
}}
.fm-prefs-root {{
    background-color: {_rgba(surf, 0.985)};
    color: {t['text']};
}}
.fm-prefs-window label {{ color: {t['text']}; }}
.fm-prefs-window .fm-muted {{ color: {t['muted']}; }}
.fm-prefs-title {{ font-size: 18px; font-weight: 800; color: {t['accent']}; }}
.fm-prefs-sub {{ font-size: 11.5px; color: {t['muted']}; }}
.fm-prefs-window .fm-section-title {{ font-weight: 700; font-size: 14px; color: {t['accent']}; margin-top: 10px; }}
.fm-prefs-window notebook header {{
    background-color: transparent;
    border-color: {_rgba(acc, 0.18)};
    box-shadow: none;
}}
.fm-prefs-window notebook tab {{
    color: {t['muted']};
    padding: 8px 14px;
    background-color: transparent;
    border: none;
}}
.fm-prefs-window notebook tab:checked {{
    color: {t['accent']};
    box-shadow: inset 0 -2px 0 {t['accent']};
}}
.fm-prefs-window notebook stack {{ background-color: transparent; }}
.fm-prefs-window entry, .fm-prefs-window spinbutton {{
    background-color: rgba(8, 16, 13, 0.72);
    background-image: none;
    border: 1px solid {_rgba(acc, 0.24)};
    border-radius: 8px;
    color: {t['text']};
    caret-color: {t['accent']};
    padding: 5px 8px;
    box-shadow: none;
}}
.fm-prefs-window entry:focus, .fm-prefs-window spinbutton:focus {{ border-color: {t['accent']}; }}
.fm-prefs-window button {{
    background-color: {_rgba(acc, 0.10)};
    background-image: none;
    border: 1px solid {_rgba(acc, 0.22)};
    border-radius: 8px;
    color: {t['text']};
    box-shadow: none;
    text-shadow: none;
    padding: 5px 10px;
}}
.fm-prefs-window button:hover {{
    background-color: {_rgba(acc, 0.20)};
    border-color: {_rgba(acc, 0.40)};
    color: {t['accent']};
}}
.fm-prefs-window switch {{
    background-color: rgba(255, 255, 255, 0.10);
    background-image: none;
    border: 1px solid {_rgba(acc, 0.30)};
    border-radius: 99px;
    box-shadow: none;
    min-width: {px(40)};
    min-height: {px(22)};
}}
.fm-prefs-window switch:checked {{
    background-color: {t['accent']};
    border-color: {t['accent']};
}}
.fm-prefs-window switch slider {{
    background-color: #f4fff9;
    background-image: none;
    border: none;
    border-radius: 99px;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
    min-width: {px(16)};
    min-height: {px(16)};
}}
.fm-prefs-window checkbutton check {{
    background-color: rgba(255, 255, 255, 0.06);
    background-image: none;
    border: 1px solid {_rgba(acc, 0.30)};
    border-radius: 5px;
    box-shadow: none;
}}
.fm-prefs-window checkbutton check:checked {{
    background-color: {t['accent']};
    border-color: {t['accent']};
    color: {t['accent_fg']};
}}
.fm-prefs-window combobox button {{ padding: 4px 8px; }}
.fm-prefs-window scale trough {{
    background-color: rgba(255, 255, 255, 0.14);
    border: none;
    border-radius: 99px;
    min-height: 4px;
}}
.fm-prefs-window scale highlight {{ background-color: {t['accent']}; border-radius: 99px; }}
.fm-prefs-window scale slider {{
    background-color: {t['accent']};
    background-image: none;
    border: 2px solid {_rgba(surf, 0.85)};
    border-radius: 99px;
    min-width: 12px;
    min-height: 12px;
    box-shadow: none;
}}
.fm-prefs-window scrolledwindow, .fm-prefs-window viewport {{ background-color: transparent; border: none; }}
.fm-prefs-window separator {{ background-color: {_rgba(acc, 0.14)}; }}
.fm-prefs-window .fm-prefs-row {{
    background-color: rgba(255, 255, 255, 0.035);
    border: 1px solid {_rgba(acc, 0.10)};
    border-radius: 10px;
    padding: 8px 10px;
}}
"""
