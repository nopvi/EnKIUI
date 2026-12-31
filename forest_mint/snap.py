"""Windows 11-style snap layouts for Forest Mint's floating Hyprland windows.

Every window opened by Forest Mint floats by default, so "splitting" a window
here means arranging the focused floating window into a fixed screen zone:
halves, thirds, quadrants, or one of the Windows 11-style focus layouts.  The
zones are chosen either visually from the snap-layout picker (``SUPER + Z``,
also ``forest-mint snap``), directly from a Windows-style keybind (``SUPER +
arrows`` / ``SUPER + ALT + arrows``), by dragging the title bar to a screen
edge or corner (Aero Snap), or from the CLI/daemon (``forest-mint snap left``,
``snap arrow left``, ``snap max``, ``snap restore``, ...).

All compositor interaction goes through :mod:`forest_mint.hyprland`; geometry
helpers are pure Python so they can be unit-tested headlessly.
"""

import json
import os
import socket
import threading
import time

from . import hyprland

# Gaps match the Forest Mint Hyprland fragment/general.lua defaults so snapped
# windows line up with the tiled grid (gaps_out = 14, gaps_in = 6).
DEFAULT_OUTER_GAP = 14
DEFAULT_INNER_GAP = 6

# How close to a monitor edge the pointer must be when a drag is released for
# Aero Snap to kick in (corners snap to quarters, top centre maximizes).
EDGE_THRESHOLD = 16


def _zone(zone_id, label, fx, fy, fw, fh, full_bleed=False):
    return {
        "id": zone_id,
        "label": label,
        "fx": float(fx),
        "fy": float(fy),
        "fw": float(fw),
        "fh": float(fh),
        "full_bleed": bool(full_bleed),
    }


# Windows 11-style snap layout templates shown in the picker (2 rows x 3 cols).
SNAP_LAYOUTS = [
    {
        "id": "halves",
        "label": "Two columns",
        "zones": [
            _zone("left", "Left half", 0, 0, 0.5, 1),
            _zone("right", "Right half", 0.5, 0, 0.5, 1),
        ],
    },
    {
        "id": "thirds",
        "label": "Three columns",
        "zones": [
            _zone("left", "Left third", 0, 0, 1 / 3, 1),
            _zone("center", "Center third", 1 / 3, 0, 1 / 3, 1),
            _zone("right", "Right third", 2 / 3, 0, 1 / 3, 1),
        ],
    },
    {
        "id": "quarters",
        "label": "Four quadrants",
        "zones": [
            _zone("top-left", "Top left", 0, 0, 0.5, 0.5),
            _zone("top-right", "Top right", 0.5, 0, 0.5, 0.5),
            _zone("bottom-left", "Bottom left", 0, 0.5, 0.5, 0.5),
            _zone("bottom-right", "Bottom right", 0.5, 0.5, 0.5, 0.5),
        ],
    },
    {
        "id": "focus-right",
        "label": "Left half + right split",
        "zones": [
            _zone("left", "Left half", 0, 0, 0.5, 1),
            _zone("top-right", "Top right", 0.5, 0, 0.5, 0.5),
            _zone("bottom-right", "Bottom right", 0.5, 0.5, 0.5, 0.5),
        ],
    },
    {
        "id": "focus-left",
        "label": "Left split + right half",
        "zones": [
            _zone("top-left", "Top left", 0, 0, 0.5, 0.5),
            _zone("bottom-left", "Bottom left", 0, 0.5, 0.5, 0.5),
            _zone("right", "Right half", 0.5, 0, 0.5, 1),
        ],
    },
    {
        "id": "wide",
        "label": "Wide left + narrow right",
        "zones": [
            _zone("left", "Left two-thirds", 0, 0, 2 / 3, 1),
            _zone("right", "Right third", 2 / 3, 0, 1 / 3, 1),
        ],
    },
]


# Direct zones for keybinds/CLI (same geometry as the picker templates).
# "max" fills the whole work area edge-to-edge with no outer gap, like
# maximizing a window on Windows 11.
DIRECT_ZONES = {
    "left": _zone("left", "Left half", 0, 0, 0.5, 1),
    "right": _zone("right", "Right half", 0.5, 0, 0.5, 1),
    "top": _zone("top", "Top half", 0, 0, 1, 0.5),
    "bottom": _zone("bottom", "Bottom half", 0, 0.5, 1, 0.5),
    "top-left": _zone("top-left", "Top left", 0, 0, 0.5, 0.5),
    "top-right": _zone("top-right", "Top right", 0.5, 0, 0.5, 0.5),
    "bottom-left": _zone("bottom-left", "Bottom left", 0, 0.5, 0.5, 0.5),
    "bottom-right": _zone("bottom-right", "Bottom right", 0.5, 0.5, 0.5, 0.5),
    "left-third": _zone("left-third", "Left third", 0, 0, 1 / 3, 1),
    "center-third": _zone("center-third", "Center third", 1 / 3, 0, 1 / 3, 1),
    "right-third": _zone("right-third", "Right third", 2 / 3, 0, 1 / 3, 1),
    "max": _zone("max", "Maximized", 0, 0, 1, 1, full_bleed=True),
}

MAX_ALIASES = ("max", "maximize", "maximized", "full")
RESTORE_ALIASES = ("restore", "restore-down", "unsnap", "reset")
ARROW_DIRECTIONS = ("left", "right", "up", "down")
# Canonical Windows-style zones used to interpret the current window state.
CANONICAL_ZONES = (
    "max", "left", "right", "top", "bottom",
    "top-left", "top-right", "bottom-left", "bottom-right",
)


def _build_zone_index():
    index = {}
    for layout in SNAP_LAYOUTS:
        for z in layout["zones"]:
            key = f"{layout['id']}:{z['id']}"
            index[key] = dict(z, key=key, layout=layout["id"])
    for key, z in DIRECT_ZONES.items():
        index[key] = dict(z, key=key, layout="")
    return index


ZONES = _build_zone_index()


def resolve_zone(name):
    """Return a zone definition for a CLI/picker name, or None."""
    key = str(name or "").strip().lower()
    if key in MAX_ALIASES:
        key = "max"
    if key in ("middle", "centre-third", "center"):
        key = "center-third"
    return ZONES.get(key)


def is_restore(name):
    return str(name or "").strip().lower() in RESTORE_ALIASES


def zone_box(monitor, zone, outer_gap=DEFAULT_OUTER_GAP, inner_gap=DEFAULT_INNER_GAP,
             top_inset=0):
    """Compute the pixel geometry of ``zone`` inside ``monitor``.

    ``monitor`` is a dict as returned by :func:`hyprland.get_monitors` with
    ``x``/``y``/``width``/``height``/``scale`` and optional ``reserved``
    exclusive zones.  The returned box uses Hyprland layout coordinates
    (scaled monitors are divided by ``scale``) and leaves ``outer_gap`` around
    the work area plus half of ``inner_gap`` on each shared zone edge.
    Full-bleed zones (``max``) ignore gaps and fill the entire work area.

    ``top_inset`` is the height of an external title bar (hyprbars) that sits
    above Hyprland's window content box.  The zone describes the visible outer
    frame, so the content box is shifted down and shortened by that much to
    keep the title bar on-screen (and to keep ``max`` flush with the screen
    edges including its title bar).
    """
    scale = float(monitor.get("scale") or 1.0)
    if scale <= 0:
        scale = 1.0
    mx = int(round(float(monitor.get("x") or 0)))
    my = int(round(float(monitor.get("y") or 0)))
    mw = max(1, int(round(float(monitor.get("width") or 1920) / scale)))
    mh = max(1, int(round(float(monitor.get("height") or 1080) / scale)))
    reserved = list(monitor.get("reserved") or []) + [0, 0, 0, 0]
    rl, rt, rr, rb = [max(0, int(v or 0)) for v in reserved[:4]]

    bleed = bool(zone.get("full_bleed"))
    gap_out = 0 if bleed else max(0, int(outer_gap))
    gap_in = 0 if bleed else max(0, int(inner_gap))

    x0 = mx + rl + gap_out
    y0 = my + rt + gap_out
    avail_w = max(1, mw - rl - rr - 2 * gap_out)
    avail_h = max(1, mh - rt - rb - 2 * gap_out)

    fx = float(zone.get("fx", 0.0))
    fy = float(zone.get("fy", 0.0))
    fw = float(zone.get("fw", 1.0))
    fh = float(zone.get("fh", 1.0))

    x = x0 + int(round(fx * avail_w))
    y = y0 + int(round(fy * avail_h))
    w = max(1, int(round(fw * avail_w)))
    h = max(1, int(round(fh * avail_h)))

    near = gap_in // 2
    far = gap_in - near
    eps = 1e-6
    if fx > eps:
        x += near
        w -= near
    if fx + fw < 1.0 - eps:
        w -= far
    if fy > eps:
        y += near
        h -= near
    if fy + fh < 1.0 - eps:
        h -= far

    w = max(1, int(w))
    h = max(1, int(h))
    inset = max(0, int(top_inset or 0))
    if inset:
        inset = min(inset, max(0, h - 1))
        y += inset
        h -= inset
    return {"x": int(x), "y": int(y), "w": w, "h": h}


# ---------------------------------------------------------------- Hyprland IPC
def command_socket_path():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
    runtime = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if not sig or not runtime:
        return ""
    return os.path.join(runtime, "hypr", sig, ".socket.sock")


def ipc_json(command, timeout=0.4):
    """Fast JSON query through Hyprland's command socket (hyprctl fallback)."""
    cmd = str(command or "").strip().lstrip("/")
    path = command_socket_path()
    if path and os.path.exists(path):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout)
                sock.connect(path)
                sock.sendall(("j/" + cmd).encode("utf-8"))
                chunks = []
                while True:
                    try:
                        chunk = sock.recv(65536)
                    except socket.timeout:
                        break
                    if not chunk:
                        break
                    chunks.append(chunk)
            text = b"".join(chunks).decode("utf-8", "replace").strip()
            if text:
                return json.loads(text)
        except Exception:
            pass
    return hyprland.hyprctl_json(cmd, timeout=1.0)


def active_window():
    """Return the focused Hyprland client JSON dict, or None."""
    data = hyprland.hyprctl_json("activewindow")
    if not isinstance(data, dict):
        return None
    if str(data.get("address") or "") in ("", "0x0"):
        return None
    return data


def _clients():
    data = hyprland.hyprctl_json("clients")
    return data if isinstance(data, list) else []


def find_client(address):
    addr = str(address or "").strip().lower()
    if not addr:
        return None
    for client in _clients():
        if str(client.get("address") or "").strip().lower() == addr:
            return client
    return None


def _geom(win):
    at = win.get("at") or [0, 0]
    size = win.get("size") or [0, 0]
    try:
        x, y = int(at[0]), int(at[1])
        w, h = int(size[0]), int(size[1])
    except Exception:
        x = y = 0
        w = h = 1
    return {"x": x, "y": y, "w": w, "h": h}


def _same_box(a, b, tol=3):
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    return all(abs(int(a.get(k, 0)) - int(b.get(k, 0))) <= tol for k in ("x", "y", "w", "h"))


def _select_monitor(monitors, win):
    if not monitors:
        return None
    mon_id = win.get("monitor")
    if isinstance(mon_id, dict):
        mon_id = mon_id.get("id")
    try:
        mon_id = int(mon_id)
    except (TypeError, ValueError):
        mon_id = None
    if mon_id is not None:
        for mon in monitors:
            if int(mon.get("id", -1)) == mon_id:
                return mon
    focused = next((m for m in monitors if m.get("focused")), None)
    return focused or monitors[0]


def _logical_size(monitor):
    scale = float(monitor.get("scale") or 1.0)
    if scale <= 0:
        scale = 1.0
    mw = max(1, int(round(float(monitor.get("width") or 1920) / scale)))
    mh = max(1, int(round(float(monitor.get("height") or 1080) / scale)))
    return mw, mh


def monitor_at_cursor(cursor, monitors):
    if not monitors or not isinstance(cursor, dict):
        return None
    try:
        cx, cy = int(cursor.get("x")), int(cursor.get("y"))
    except (TypeError, ValueError):
        return None
    for mon in monitors:
        mx = int(mon.get("x") or 0)
        my = int(mon.get("y") or 0)
        mw, mh = _logical_size(mon)
        if mx <= cx <= mx + mw and my <= cy <= my + mh:
            return mon
    return None


def zone_at_cursor(cursor, monitors, threshold=EDGE_THRESHOLD):
    """Map a pointer position to a Windows 11 Aero Snap zone.

    Corners snap to quarters, the top edge (away from corners) maximizes and
    the left/right edges snap to halves.  Returns ``(zone_name, monitor)``;
    ``zone_name`` is None when the pointer is not near a snapping edge.
    """
    mon = monitor_at_cursor(cursor, monitors)
    if mon is None:
        return None, None
    try:
        cx, cy = int(cursor.get("x")), int(cursor.get("y"))
    except (TypeError, ValueError):
        return None, mon
    mx = int(mon.get("x") or 0)
    my = int(mon.get("y") or 0)
    mw, mh = _logical_size(mon)
    rx, ry = cx - mx, cy - my
    t = max(1, int(threshold))
    left = rx <= t
    right = rx >= mw - t
    top = ry <= t
    bottom = ry >= mh - t
    if top and left:
        return "top-left", mon
    if top and right:
        return "top-right", mon
    if bottom and left:
        return "bottom-left", mon
    if bottom and right:
        return "bottom-right", mon
    if top:
        return "max", mon
    if left:
        return "left", mon
    if right:
        return "right", mon
    return None, mon


def _normalize_arrow(direction):
    name = str(direction or "").strip().lower()
    for prefix in ("arrow:", "arrow ", "win:", "win "):
        if name.startswith(prefix):
            name = name[len(prefix):].strip()
            break
    if name.startswith("arrow-"):
        name = name[6:]
    return name if name in ARROW_DIRECTIONS else None


def _canonical_state(monitor, geom, outer_gap, inner_gap, top_inset=0):
    for key in CANONICAL_ZONES:
        box = zone_box(monitor, DIRECT_ZONES[key], outer_gap, inner_gap, top_inset)
        if _same_box(geom, box):
            return key
    return None


def _arrow_transition(state, direction, custom):
    """Windows 11-style arrow-key state machine.

    Returns a snap zone, ``"restore"``, or None for a no-op.  Mirrors the
    documented Windows 11 behaviour: from a half-snapped window Up/Down move
    to the top/bottom quarter, from a quarter Up/Down move between quarter,
    half and maximized, and pressing the opposite side arrow restores the
    pre-snap window.
    """
    if state is None:
        if custom and direction == "down":
            return "restore"
        return {"left": "left", "right": "right", "up": "max", "down": None}[direction]
    table = {
        "max": {"left": "left", "right": "right", "up": None, "down": "restore"},
        "left": {"left": None, "right": "restore", "up": "top-left", "down": "bottom-left"},
        "right": {"right": None, "left": "restore", "up": "top-right", "down": "bottom-right"},
        "top": {"left": "top-left", "right": "top-right", "up": "max", "down": "restore"},
        "bottom": {"left": "bottom-left", "right": "bottom-right", "up": "max", "down": "restore"},
        "top-left": {"left": None, "right": "top-right", "up": "max", "down": "left"},
        "top-right": {"right": None, "left": "top-left", "up": "max", "down": "right"},
        "bottom-left": {"left": None, "right": "bottom-right", "up": "left", "down": "restore"},
        "bottom-right": {"right": None, "left": "bottom-left", "up": "right", "down": "restore"},
    }
    return table.get(state, {}).get(direction)


class SnapController:
    """Arranges floating windows in Windows 11-style zones with undo/toggle."""

    def __init__(self, outer_gap=DEFAULT_OUTER_GAP, inner_gap=DEFAULT_INNER_GAP,
                 edge_threshold=EDGE_THRESHOLD, top_inset=None, inset_ttl=5.0):
        self.outer_gap = int(outer_gap)
        self.inner_gap = int(inner_gap)
        self.edge_threshold = int(edge_threshold)
        self._top_inset = None if top_inset is None else max(0, int(top_inset))
        self._inset_ttl = max(0.0, float(inset_ttl))
        self._inset_checked = -1.0e9
        self._inset_value = 0
        # address -> {"prev": geometry before the first snap, "box": snapped geometry}
        self.history = {}
        # Programmatic geometry changes (ours) are ignored by the drag watcher.
        self._guard_until = {}
        self._prog = {}

    def top_inset(self):
        """Return the titlebar height sitting above Hyprland's content box.

        With hyprbars loaded, the visible title bar lives outside the window
        geometry reported by Hyprland.  Snapped windows are aligned by their
        outer frame, so geometry boxes are offset down by the bar height.
        """
        if self._top_inset is not None:
            return self._top_inset
        now = time.monotonic()
        if now - self._inset_checked < self._inset_ttl:
            return self._inset_value
        value = 0
        try:
            enabled = hyprland.hyprctl(
                "getoption", "plugin:hyprbars:enabled", timeout=0.5
            )
            first = enabled.splitlines()[0].strip().lower() if enabled else ""
            if first.startswith("bool:") and "true" in first:
                out = hyprland.hyprctl(
                    "getoption", "plugin:hyprbars:bar_height", timeout=0.5
                )
                line = out.splitlines()[0].strip() if out else ""
                if line.lower().startswith("int:"):
                    height = int(line.split(":", 1)[1].strip())
                    if 0 < height <= 96:
                        value = height
        except Exception:
            value = 0
        self._inset_checked = now
        self._inset_value = value
        return value

    # ------------------------------------------------------------- hyprland
    @staticmethod
    def _selector(addr):
        return f"address:{addr}"

    def _lua(self, expr):
        return bool(hyprland.lua_dispatch(expr))

    def _float_enable(self, addr):
        sel = self._selector(addr)
        if hyprland.dispatch_mode() == "lua":
            return self._lua(
                f'hl.dsp.window.float({{ action = "enable", window = "{sel}" }})'
            )
        return bool(hyprland.hyprctl("dispatch", "setfloating", sel))

    def _unfullscreen(self, addr, state):
        sel = self._selector(addr)
        if hyprland.dispatch_mode() == "lua":
            if int(state or 0) == 1:
                expr = (f'hl.dsp.window.fullscreen({{ action = "unset", '
                        f'mode = "maximized", window = "{sel}" }})')
            else:
                expr = (f'hl.dsp.window.fullscreen({{ action = "unset", '
                        f'mode = "fullscreen", window = "{sel}" }})')
            return self._lua(expr)
        return bool(hyprland.hyprctl("dispatch", "fullscreenstate", f"0 0,{sel}"))

    def _mark_programmatic(self, addr, geom):
        now = time.monotonic()
        self._guard_until[addr] = now + 0.3
        self._prog[addr] = {
            "box": {"x": int(geom["x"]), "y": int(geom["y"]),
                    "w": int(geom["w"]), "h": int(geom["h"])},
            "until": now + 1.2,
        }

    def is_internal(self, addr, now=None):
        if now is None:
            now = time.monotonic()
        return now < float(self._guard_until.get(addr, 0.0))

    def programmatic_box(self, addr, now=None):
        if now is None:
            now = time.monotonic()
        entry = self._prog.get(addr)
        if not entry:
            return None
        if now >= float(entry.get("until", 0.0)):
            self._prog.pop(addr, None)
            return None
        return dict(entry.get("box") or {})

    def clear_programmatic(self, addr):
        self._prog.pop(addr, None)
        self._guard_until.pop(addr, None)

    def _set_geometry(self, addr, geom):
        x, y = int(geom["x"]), int(geom["y"])
        w, h = int(geom["w"]), int(geom["h"])
        box = {"x": x, "y": y, "w": w, "h": h}
        self._mark_programmatic(addr, box)
        sel = self._selector(addr)
        if hyprland.dispatch_mode() == "lua":
            ok_resize = self._lua(
                f'hl.dsp.window.resize({{ x = {w}, y = {h}, relative = false, window = "{sel}" }})'
            )
            ok_move = self._lua(
                f'hl.dsp.window.move({{ x = {x}, y = {y}, relative = false, window = "{sel}" }})'
            )
            ok = bool(ok_resize and ok_move)
        else:
            out_r = hyprland.hyprctl("dispatch", "resizewindowpixel", f"exact {w} {h},{sel}")
            out_m = hyprland.hyprctl("dispatch", "movewindowpixel", f"exact {x} {y},{sel}")
            ok = bool(out_r and out_m)
        if not ok:
            self.clear_programmatic(addr)
        return ok

    # ------------------------------------------------------------------ api
    def snap(self, zone_name, target=None, toggle=True, prev=None, monitor=None):
        """Snap the focused (or ``target``) window to a zone.

        Returns ``(ok, message)`` where ``message`` is ``"ok"`` on success.
        With ``toggle=True`` (picker/CLI default) repeating the same zone
        restores the pre-snap geometry, matching the Windows 11 toggle
        behaviour.  ``prev``/``monitor`` let the drag handler supply the
        geometry before a drag and the monitor under the pointer.
        """
        name = str(zone_name or "").strip().lower()
        restore = is_restore(name)
        zone = None if restore else resolve_zone(name)
        if not restore and zone is None:
            return False, f"error: unknown snap zone '{zone_name}'"

        addr = str(target or "").strip()
        win = find_client(addr) if addr else active_window()
        if win is None:
            return False, "error: no focused window"
        addr = str(win.get("address") or "").strip()
        if not addr:
            return False, "error: no focused window"

        was_fullscreen = int(win.get("fullscreen") or 0)
        if was_fullscreen:
            self._unfullscreen(addr, was_fullscreen)
            fresh = find_client(addr)
            if fresh is not None:
                win = fresh

        if restore:
            entry = self.history.pop(addr, None)
            if entry is not None:
                if not win.get("floating"):
                    self._float_enable(addr)
                ok = self._set_geometry(addr, entry["prev"])
                if ok:
                    return True, "ok"
                return False, "error: could not restore window"
            if was_fullscreen:
                return True, "ok"
            return False, "error: window is not snapped"

        # Win+Up on a window that is already maximized/fullscreen restores it.
        if zone["id"] == "max" and was_fullscreen:
            return True, "ok"

        monitors = hyprland.get_monitors()
        mon = monitor if isinstance(monitor, dict) else _select_monitor(monitors, win)
        if mon is None:
            return False, "error: no monitor found"
        box = zone_box(mon, zone, self.outer_gap, self.inner_gap, self.top_inset())
        curr = _geom(win)
        entry = self.history.get(addr)

        # Toggle off when the same zone is requested again on a window that is
        # still sitting in that zone.
        if toggle and entry and _same_box(entry.get("box"), box) and _same_box(curr, entry.get("box")):
            prev_box = entry.get("prev") or curr
            self.history.pop(addr, None)
            ok = self._set_geometry(addr, prev_box)
            if ok:
                return True, "ok"
            self.history[addr] = entry
            return False, "error: could not restore window"

        # Keep the original pre-snap geometry while cycling through zones, but
        # re-capture it if the user has manually moved the window away.
        if prev is not None:
            prev_box = dict(prev)
            if not win.get("floating"):
                self._float_enable(addr)
                fresh = find_client(addr)
                if fresh is not None:
                    win = fresh
                    curr = _geom(win)
        elif entry and _same_box(curr, entry.get("box")):
            prev_box = entry.get("prev") or curr
        else:
            prev_box = dict(curr)
            if not win.get("floating"):
                self._float_enable(addr)
                fresh = find_client(addr)
                if fresh is not None:
                    win = fresh
                    curr = _geom(win)
                    prev_box = dict(curr)

        if not self._set_geometry(addr, box):
            return False, "error: could not snap window"
        self.history[addr] = {"prev": prev_box, "box": dict(box)}
        return True, "ok"

    def restore(self, target=None):
        return self.snap("restore", target=target)

    def arrow(self, direction, target=None):
        """Windows 11-style SUPER + arrow behaviour for the focused window."""
        direction = _normalize_arrow(direction)
        if direction is None:
            return False, "error: unknown snap arrow"

        addr = str(target or "").strip()
        win = find_client(addr) if addr else active_window()
        if win is None:
            return False, "error: no focused window"
        addr = str(win.get("address") or "").strip()
        if not addr:
            return False, "error: no focused window"

        was_fullscreen = int(win.get("fullscreen") or 0)
        if was_fullscreen:
            if direction == "up":
                return True, "ok"
            self._unfullscreen(addr, was_fullscreen)
            fresh = find_client(addr)
            if fresh is not None:
                win = fresh

        monitors = hyprland.get_monitors()
        mon = _select_monitor(monitors, win)
        if mon is None:
            return False, "error: no monitor found"
        curr = _geom(win)
        state = _canonical_state(mon, curr, self.outer_gap, self.inner_gap,
                                 self.top_inset())
        entry = self.history.get(addr)
        custom = bool(
            state is None and entry is not None and _same_box(curr, entry.get("box"))
        )
        action = _arrow_transition(state, direction, custom)
        if action is None:
            return True, "ok"
        if action == "restore":
            if entry is None:
                # Window was manually placed in a zone without snap history:
                # pressing the opposite arrow behaves like a fresh snap.
                if state == "left" and direction == "right":
                    return self.snap("right", target=addr, toggle=False)
                if state == "right" and direction == "left":
                    return self.snap("left", target=addr, toggle=False)
                return True, "ok"
            return self.restore(target=addr)
        return self.snap(action, target=addr, toggle=False)

    def finish_drag(self, addr, baseline, cursor):
        """Resolve a titlebar drag that just ended.

        ``baseline`` is the window geometry before the drag started.  Dropping
        near an edge/corner snaps to that Windows 11 zone; dropping a snapped
        or maximized window elsewhere restores its pre-snap size under the
        pointer.
        """
        addr = str(addr or "").strip()
        win = find_client(addr)
        if win is None:
            self.clear_programmatic(addr)
            return False, "error: window closed"
        if not isinstance(cursor, dict):
            return False, "error: no cursor position"

        monitors = hyprland.get_monitors()
        zone, mon = zone_at_cursor(cursor, monitors, self.edge_threshold)
        entry = self.history.get(addr)
        was_snapped = bool(entry is not None and _same_box(baseline, entry.get("box")))

        if zone is not None:
            prev_box = entry["prev"] if was_snapped else baseline
            return self.snap(zone, target=addr, toggle=False, prev=prev_box, monitor=mon)

        if not was_snapped:
            return True, "ok"

        prev = entry.get("prev") or _geom(win)
        curr = _geom(win)
        mon = monitor_at_cursor(cursor, monitors) or _select_monitor(monitors, win)
        if mon is None:
            return False, "error: no monitor found"
        work = zone_box(mon, DIRECT_ZONES["max"], self.outer_gap, self.inner_gap,
                        self.top_inset())
        try:
            cx, cy = int(cursor.get("x")), int(cursor.get("y"))
        except (TypeError, ValueError):
            return False, "error: no cursor position"
        w = max(1, int(prev.get("w") or curr["w"]))
        h = max(1, int(prev.get("h") or curr["h"]))
        off_x = cx - curr["x"]
        off_y = cy - curr["y"]
        off_x = max(20, min(off_x, max(20, w - 20)))
        off_y = max(0, min(off_y, min(40, max(0, h - 1))))
        nx = cx - off_x
        ny = cy - off_y
        nx = max(work["x"], min(nx, work["x"] + max(0, work["w"] - w)))
        ny = max(work["y"], min(ny, work["y"] + max(0, work["h"] - h)))
        if not win.get("floating"):
            self._float_enable(addr)
        box = {"x": int(nx), "y": int(ny), "w": w, "h": h}
        if not self._set_geometry(addr, box):
            return False, "error: could not restore window"
        self.history.pop(addr, None)
        return True, "ok"


class DragSnapWatcher(threading.Thread):
    """Watch the active floating window and snap it after titlebar drags.

    Hyprland's event socket has no drag/move-position event, so this thread
    polls the focused window geometry over the local command socket (well
    under 1 ms per poll) and detects when a floating window with unchanged
    size moved.  Once the window settles for ``settle`` seconds the drag is
    resolved through :meth:`SnapController.finish_drag`.
    """

    def __init__(self, controller, interval=0.06, settle=0.32, on_error=None):
        super().__init__(name="forest-mint-snap-drag", daemon=True)
        self.controller = controller
        self.interval = max(0.02, float(interval))
        self.settle = max(0.1, float(settle))
        self.on_error = on_error
        self._stop_event = threading.Event()
        self._baseline_addr = None
        self._baseline_geom = None
        self._drag = None

    def stop(self):
        self._stop_event.set()

    def _error(self, msg):
        cb = self.on_error
        if cb:
            try:
                cb(msg)
            except Exception:
                pass

    def _cursor(self):
        data = ipc_json("cursorpos")
        if not isinstance(data, dict):
            return None
        try:
            return {"x": int(data.get("x")), "y": int(data.get("y"))}
        except (TypeError, ValueError):
            return None

    def run(self):
        while not self._stop_event.is_set():
            try:
                win = ipc_json("activewindow")
                self._tick(win if isinstance(win, dict) else None)
            except Exception as exc:  # pragma: no cover - defensive
                self._error(str(exc))
            if self._stop_event.wait(self.interval):
                break

    def _tick(self, win, now=None):
        now = time.monotonic() if now is None else now
        if not isinstance(win, dict):
            self._drag = None
            self._baseline_addr = None
            self._baseline_geom = None
            return
        addr = str(win.get("address") or "").strip()
        if not addr or addr == "0x0":
            self._drag = None
            self._baseline_addr = None
            self._baseline_geom = None
            return
        geom = _geom(win)
        floating = bool(win.get("floating"))
        fs = int(win.get("fullscreen") or 0)

        prog = self.controller.programmatic_box(addr, now)
        if prog is not None:
            if self.controller.is_internal(addr, now):
                self._drag = None
                self._baseline_addr = addr
                self._baseline_geom = dict(prog)
                return
            if _same_box(geom, prog):
                self._drag = None
                self._baseline_addr = addr
                self._baseline_geom = dict(prog)
                return
            # The programmatic move finished and the user moved the window
            # away: treat it as a drag starting from the snapped box.
            self.controller.clear_programmatic(addr)
            self._baseline_addr = addr
            self._baseline_geom = dict(prog)
            if (floating and not fs
                    and abs(geom["w"] - prog["w"]) <= 2
                    and abs(geom["h"] - prog["h"]) <= 2):
                self._drag = {
                    "addr": addr,
                    "baseline": dict(prog),
                    "last_geom": geom,
                    "last_move": now,
                    "last_cursor": self._cursor(),
                }
            else:
                self._drag = None
                self._baseline_geom = geom
            return

        if not floating or fs or not win.get("mapped", True):
            self._drag = None
            self._baseline_addr = addr
            self._baseline_geom = geom
            return

        if self._drag is not None:
            if addr != self._drag["addr"]:
                self._drag = None
                self._baseline_addr = addr
                self._baseline_geom = geom
                return
            last = self._drag["last_geom"]
            if not _same_box(geom, last):
                if abs(geom["w"] - last["w"]) <= 2 and abs(geom["h"] - last["h"]) <= 2:
                    self._drag["last_geom"] = geom
                    self._drag["last_move"] = now
                    # Remember where the pointer was when the window last
                    # followed it; the user may move the mouse away from the
                    # screen edge during the short settle delay.
                    self._drag["last_cursor"] = self._cursor()
                else:
                    # A resize, not a move: cancel snap-on-drop.
                    self._drag = None
                    self._baseline_addr = addr
                    self._baseline_geom = geom
                    return
            if now - self._drag["last_move"] >= self.settle:
                drag = self._drag
                self._drag = None
                cursor = drag.get("last_cursor") or self._cursor()
                try:
                    ok, msg = self.controller.finish_drag(
                        drag["addr"], drag["baseline"], cursor
                    )
                    if not ok and msg and not str(msg).startswith("error: no"):
                        self._error(str(msg))
                except Exception as exc:  # pragma: no cover - defensive
                    self._error(str(exc))
                self._baseline_addr = drag["addr"]
                self._baseline_geom = drag["last_geom"]
            return

        if self._baseline_addr != addr or self._baseline_geom is None:
            self._baseline_addr = addr
            self._baseline_geom = geom
            return
        if not _same_box(geom, self._baseline_geom):
            base = self._baseline_geom
            if abs(geom["w"] - base["w"]) <= 2 and abs(geom["h"] - base["h"]) <= 2:
                self._drag = {
                    "addr": addr,
                    "baseline": dict(base),
                    "last_geom": geom,
                    "last_move": now,
                    "last_cursor": self._cursor(),
                }
            else:
                self._baseline_geom = geom
