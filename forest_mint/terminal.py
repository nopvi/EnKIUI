"""Keep the terminal (kitty palette + Starship prompt) in sync with Forest Mint.

The Forest Mint daemon calls :func:`sync_terminal_theme` whenever the active
theme tokens change (startup, preferences, config edit or auto-wallpaper mode).
It writes ``~/.config/kitty/forest-mint-theme.conf`` from the resolved theme
tokens and sends ``SIGUSR1`` to running kitty processes so the change applies
live.  The Starship prompt palette block (when present) is updated in place so
the shell prompt matches the same theme colours.

Only existing terminal configuration is touched: if there is no kitty config
directory or no Starship config, nothing is created.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

from .themes import hex_to_rgb


KITTY_THEME_NAME = "forest-mint-theme.conf"

_STARSHIP_PALETTE_HEADER = "[palettes.noctalia]"
_STARSHIP_ANSI_KEYS = (
    "gold", "void_deep", "void", "void_surface", "void_border", "teal",
    "teal_dim", "mint", "fg", "fg_dim", "fg_muted", "red", "red_bg",
    "gold_bg", "teal_bg", "mint_bg",
)


def _config_home():
    raw = os.environ.get("XDG_CONFIG_HOME")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".config"


def kitty_config_dir():
    return _config_home() / "kitty"


def kitty_theme_path():
    return kitty_config_dir() / KITTY_THEME_NAME


def starship_config_path():
    raw = os.environ.get("STARSHIP_CONFIG")
    if raw:
        return Path(raw).expanduser()
    return _config_home() / "starship.toml"


def _norm_hex(value, fallback="#9cf6c8"):
    s = str(value or "").strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", s):
        return s.lower()
    if re.match(r"^#[0-9a-fA-F]{3}$", s):
        return "#" + "".join(c * 2 for c in s[1:]).lower()
    return fallback.lower()


def _surface_hex(tokens):
    raw = str(tokens.get("surface_rgb") or "").strip()
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) == 3:
        try:
            rgb = [max(0, min(255, int(float(p)))) for p in parts]
            return "#{:02x}{:02x}{:02x}".format(*rgb)
        except (TypeError, ValueError):
            pass
    return "#091a16"


def _mix(color_a, color_b, amount):
    """Blend two hex colours; ``amount`` is the share of ``color_b``."""
    ar, ag, ab = hex_to_rgb(_norm_hex(color_a))
    br, bg, bb = hex_to_rgb(_norm_hex(color_b))
    t = max(0.0, min(1.0, float(amount)))
    r = int(round(ar + (br - ar) * t))
    g = int(round(ag + (bg - ag) * t))
    b = int(round(ab + (bb - ab) * t))
    return "#{:02x}{:02x}{:02x}".format(r, g, b)


def _palette(tokens):
    surface = _surface_hex(tokens)
    accent = _norm_hex(tokens.get("accent"), "#9cf6c8")
    accent_soft = _norm_hex(tokens.get("accent_soft"), "#bbf7d0")
    accent_fg = _norm_hex(tokens.get("accent_fg"), "#061412")
    muted = _norm_hex(tokens.get("muted"), "#9cc4b0")
    text = _norm_hex(tokens.get("text"), "#e6f4ea")
    return {
        "surface": surface,
        "surface_hi": _mix(surface, text, 0.07),
        "surface_border": _mix(surface, muted, 0.35),
        "accent": accent,
        "accent_soft": accent_soft,
        "accent_fg": accent_fg,
        "muted": muted,
        "text": text,
        "black": _mix(surface, "#000000", 0.35),
        "grey": _mix(surface, muted, 0.55),
    }


def build_kitty_theme(tokens):
    """Return kitty colour config text derived from resolved theme tokens."""
    p = _palette(tokens)
    return f"""# Forest Mint terminal palette — generated from the active Forest Mint theme.
# Do not edit by hand: change the theme in Forest Mint preferences (or run
# `forest-mint reload`) and this file is regenerated automatically.

background {p['surface']}
foreground {p['text']}
selection_background {p['accent']}
selection_foreground {p['accent_fg']}
cursor {p['accent']}
cursor_text_color {p['accent_fg']}
url_color {p['accent_soft']}
active_border_color {p['accent']}
inactive_border_color {p['surface_border']}
bell_border_color {p['accent_soft']}

active_tab_foreground {p['accent_fg']}
active_tab_background {p['accent']}
inactive_tab_foreground {p['muted']}
inactive_tab_background {p['surface_hi']}
tab_bar_background {p['surface']}

# ANSI palette tuned for the Forest Mint dark surface
color0  {p['black']}
color8  {p['grey']}
color1  #f87171
color9  #fca5a5
color2  #6ee7b7
color10 #a7f3d0
color3  #fcd34d
color11 #fde68a
color4  #7dd3fc
color12 #bae6fd
color5  #d8b4fe
color13 #e9d5ff
color6  #67e8f9
color14 #a5f3fc
color7  {p['text']}
color15 #ffffff

# 256-colour extensions matched to the active theme
color16 {p['accent']}
color17 {p['accent_soft']}
color18 {p['text']}
color19 {_mix(p['accent'], p['surface'], 0.25)}
color20 {_mix(p['accent_soft'], p['surface'], 0.30)}
color21 {p['muted']}
"""


def build_starship_palette(tokens):
    """Map the Starship palette names (kept from the existing config) to tokens."""
    p = _palette(tokens)
    return {
        "gold": p["accent"],
        "void_deep": p["accent_fg"],
        "void": p["surface"],
        "void_surface": p["surface_hi"],
        "void_border": p["surface_border"],
        "teal": p["accent_soft"],
        "teal_dim": _mix(p["accent_soft"], p["surface"], 0.25),
        "mint": p["text"],
        "fg": p["text"],
        "fg_dim": _mix(p["text"], p["surface"], 0.30),
        "fg_muted": p["muted"],
        "red": "#f87171",
        "red_bg": _mix(p["surface"], "#f87171", 0.16),
        "gold_bg": _mix(p["surface"], p["accent"], 0.18),
        "teal_bg": _mix(p["surface"], p["accent_soft"], 0.16),
        "mint_bg": _mix(p["surface"], p["accent"], 0.12),
    }


def _write_if_changed(path, content):
    path = Path(path)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            return False
    except Exception:
        pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp.forest-mint")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:
        return False


def _sync_starship_palette(path, tokens):
    """Update colours inside ``[palettes.noctalia]`` preserving the rest of the file."""
    path = Path(path)
    try:
        original = path.read_text(encoding="utf-8")
    except Exception:
        return False
    pattern = re.compile(r"(?ms)^\[palettes\.noctalia\][^\n]*\n.*?(?=^\[|\Z)")
    match = pattern.search(original)
    if not match:
        return False
    block = match.group(0)
    colors = build_starship_palette(tokens)
    updated = block
    for key in _STARSHIP_ANSI_KEYS:
        color = colors.get(key)
        if not color:
            continue
        line_re = re.compile(
            r"(?m)^(\s*" + re.escape(key) + r"\s*=\s*)\"[^\"]*\"(\s*(?:#.*)?)$"
        )
        if line_re.search(updated):
            updated = line_re.sub(lambda m, c=color: m.group(1) + f'"{c}"' + m.group(2), updated, count=1)
    if updated == original:
        return False
    new_text = original[:match.start()] + updated + original[match.end():]
    return _write_if_changed(path, new_text)


def _reload_kitty():
    """Ask running kitty instances (same user) to reload their config."""
    pkill = shutil.which("pkill")
    if not pkill:
        return False
    try:
        res = subprocess.run(
            [pkill, "-USR1", "-x", "kitty"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5,
        )
        return res.returncode == 0
    except Exception:
        return False


def sync_terminal_theme(tokens, reload_kitty=True):
    """Sync kitty and Starship colours with ``tokens``.

    Returns ``{"kitty_changed": bool, "starship_changed": bool}``.  Missing
    terminal configuration is left untouched (no directories/files created
    except ``forest-mint-theme.conf`` inside an existing kitty config dir).
    """
    kitty_changed = False
    kdir = kitty_config_dir()
    if kdir.is_dir():
        kitty_changed = _write_if_changed(kdir / KITTY_THEME_NAME, build_kitty_theme(tokens))
        if kitty_changed and reload_kitty:
            _reload_kitty()

    starship_changed = False
    spath = starship_config_path()
    if spath.is_file():
        starship_changed = _sync_starship_palette(spath, tokens)

    return {"kitty_changed": kitty_changed, "starship_changed": starship_changed}
