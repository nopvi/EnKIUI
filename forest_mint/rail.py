"""Vertical frosted-glass rail on the left (or right) monitor edge.

GTK3 + gtk-layer-shell replacement for the GNOME Shell chrome rail in
``rail.js``: show-desktop, Hyprland workspaces, running window
switcher, rotated OS label, compact date/time, AI mic, volume (click + scroll
popover), Wi-Fi popover, Bluetooth toggle, battery, preferences, control hub,
power menu and app drawer.
"""

import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell, Pango, PangoCairo  # noqa: E402

from . import hyprland  # noqa: E402
from .config import normalize_rail_position  # noqa: E402
from .gtk_util import add_class, icon_image, make_button, remove_class, set_icon  # noqa: E402
from .recorder import format_elapsed  # noqa: E402
from .tray import is_rail_handled_tray_item  # noqa: E402

MONTHS_SHORT = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


class RailWindow(Gtk.Window):
    def __init__(self, app, monitor, rail_w):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.monitor = monitor or {"width": 1920, "height": 1080, "x": 0, "y": 0}
        self.rail_w = int(rail_w)
        self.pos = self._position()
        self.horizontal = self.pos in ("top", "bottom")
        self.usable_h = self._usable_height()
        self.usable_w = self._usable_width()
        self.compact = (self.usable_w < 1100) if self.horizontal else (self.usable_h < 800)
        self._vertical_label = ""
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        if self.horizontal:
            self.set_size_request(self.usable_w, self.rail_w)
        else:
            self.set_size_request(self.rail_w, self.usable_h)
        screen = self.get_screen()
        if screen:
            visual = screen.get_rgba_visual()
            if visual:
                self.set_visual(visual)
        self.get_style_context().add_class("fm-transparent")
        self._init_layer_shell()
        self._build()

    def _position(self):
        try:
            return normalize_rail_position(self.app.cfg.get("rail_position"))
        except Exception:
            return "left"

    def _init_layer_shell(self):
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "forest-mint-rail")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_exclusive_zone(self, self.rail_w)
        if self.horizontal:
            # Hyprland only honours an edge exclusive zone when the surface is
            # anchored along both edges of the perpendicular axis (LEFT+RIGHT
            # for a top/bottom panel), otherwise the strip reserves nothing.
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
            is_bottom = self.pos == "bottom"
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, is_bottom)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, not is_bottom)
            extra_h = max(0, int(self.monitor.get("width", 1920) or 1920) - self.usable_w)
            if extra_h:
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, extra_h)
        else:
            is_right = self._is_right()
            # Hyprland only honours a side exclusive zone when the surface is also
            # anchored to both TOP and BOTTOM (a TOP+LEFT corner anchor is treated
            # as ambiguous and reserves nothing).  With both vertical anchors the
            # compositor stretches the surface to the monitor height, so compensate
            # for any existing top/bottom exclusive zones (e.g. another bar) with a
            # bottom margin: surface = [reserved_top .. monitor_height - reserved_bottom].
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, not is_right)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, is_right)
            extra_v = max(0, int(self.monitor.get("height", 1080) or 1080) - self.usable_h)
            if extra_v:
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, extra_v)
        if self.monitor and self.monitor.get("_gdk_monitor") is not None:
            try:
                GtkLayerShell.set_monitor(self, self.monitor["_gdk_monitor"])
            except Exception:
                pass

    def _usable_height(self):
        """Height left between top/bottom exclusive zones (e.g. an existing bar)."""
        h = int(self.monitor.get("height", 1080) or 1080)
        reserved = self.monitor.get("reserved") or [0, 0, 0, 0]
        try:
            top = int(reserved[1] or 0)
            bottom = int(reserved[3] or 0)
        except Exception:
            top = bottom = 0
        return max(240, h - top - bottom)

    def _usable_width(self):
        """Width left between left/right exclusive zones (e.g. another bar)."""
        w = int(self.monitor.get("width", 1920) or 1920)
        reserved = self.monitor.get("reserved") or [0, 0, 0, 0]
        try:
            left = int(reserved[0] or 0)
            right = int(reserved[2] or 0)
        except Exception:
            left = right = 0
        return max(320, w - left - right)

    def _is_right(self):
        return self.pos == "right"

    # ------------------------------------------------------------------ build
    def _place(self, widget, expand=False):
        if self.horizontal:
            widget.set_valign(Gtk.Align.CENTER)
        else:
            widget.set_halign(Gtk.Align.CENTER)
        self.inner.pack_start(widget, expand, expand, 0)

    def _build(self):
        orient = Gtk.Orientation.HORIZONTAL if self.horizontal else Gtk.Orientation.VERTICAL
        root = Gtk.Box(orientation=orient)
        add_class(root, "fm-rail")
        if self._is_right():
            add_class(root, "fm-rail-right")
        if self.horizontal:
            add_class(root, "fm-rail-horizontal",
                      "fm-rail-top" if self.pos == "top" else "fm-rail-bottom")
            root.set_size_request(self.usable_w, self.rail_w)
        else:
            root.set_size_request(self.rail_w, self.usable_h)
        # A viewport-like scrolled window stops the content's natural height
        # from forcing the layer surface taller than the usable monitor area.
        # The overlay scrollbar stays hidden while content fits and only shows
        # when many tray/running-app icons need scrolling.
        sw = Gtk.ScrolledWindow()
        add_class(sw, "fm-rail-scroll")
        if self.horizontal:
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
            sw.set_size_request(self.usable_w, self.rail_w)
        else:
            sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sw.set_size_request(self.rail_w, self.usable_h)
        sw.set_shadow_type(Gtk.ShadowType.NONE)
        sw.set_overlay_scrolling(True)
        sw.set_propagate_natural_height(False)
        sw.set_propagate_natural_width(False)
        sw.add(root)
        self.add(sw)
        self.root = root

        spacing = 3 if self.compact else 5
        inner = Gtk.Box(orientation=orient, spacing=spacing)
        if self.horizontal:
            inner.set_halign(Gtk.Align.FILL)
            inner.set_hexpand(True)
        else:
            inner.set_valign(Gtk.Align.FILL)
            inner.set_vexpand(True)
        for side in ("top", "bottom", "start", "end"):
            getattr(inner, f"set_margin_{side}")(4)
        root.pack_start(inner, True, True, 0)
        self.inner = inner

        # Show desktop
        self.show_desktop_btn = make_button("show_desktop", 17, ("fm-rail-btn",),
                                            self.app.toggle_show_desktop, "Show desktop")
        self._place(self.show_desktop_btn)

        # Workspaces: fixed numbered buttons 1..6 (click to switch)
        box_orient = Gtk.Orientation.HORIZONTAL if self.horizontal else Gtk.Orientation.VERTICAL
        self.ws_box = Gtk.Box(orientation=box_orient, spacing=3)
        self._place(self.ws_box)
        self._ws_buttons = []
        self._ws_ids = []
        for i in range(1, 7):
            b = Gtk.Button(label=str(i))
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            add_class(b, "fm-ws-btn")
            b.set_tooltip_text(f"Switch to workspace {i}")
            b.connect("clicked", lambda _b, ws=i: self.app.goto_workspace(ws))
            b.set_halign(Gtk.Align.CENTER)
            self.ws_box.pack_start(b, False, False, 0)
            self._ws_buttons.append(b)
            b.show_all()

        # Running window switcher
        self.apps_box = Gtk.Box(orientation=box_orient, spacing=4)
        self._place(self.apps_box)
        self._app_buttons = []

        # System tray (StatusNotifierItem background applications)
        self.tray_sep = Gtk.Box()
        add_class(self.tray_sep, "fm-divider")
        if self.horizontal:
            self.tray_sep.set_size_request(1, max(20, self.rail_w - 24))
            self.tray_sep.set_margin_top(4)
            self.tray_sep.set_margin_bottom(4)
        else:
            self.tray_sep.set_margin_start(8)
            self.tray_sep.set_margin_end(8)
        self.tray_sep.set_no_show_all(True)
        self._place(self.tray_sep)
        self.tray_box = Gtk.Box(orientation=box_orient, spacing=4)
        self._place(self.tray_box)
        self._tray_sig = None

        # Spacer
        self._place(Gtk.Box(), expand=True)

        # Label: rotated vertically on side rails, inline on top/bottom panels
        if self.horizontal:
            self.horizontal_label = Gtk.Label(label=self._vertical_label or "ARCH LINUX • HYPRLAND")
            add_class(self.horizontal_label, "fm-rail-label")
            self._place(self.horizontal_label)
            self.vertical_area = None
        else:
            self.horizontal_label = None
            self.vertical_area = Gtk.DrawingArea()
            # Leave room for the inner margins + border so the rail surface stays
            # exactly rail_w wide (otherwise GTK widens it past its exclusive zone).
            label_h = 70 if self.compact else max(90, min(150, int(self.usable_h * 0.15)))
            self.vertical_area.set_size_request(max(20, self.rail_w - 10), label_h)
            self.vertical_area.connect("draw", self._draw_vertical)
            self._place(self.vertical_area)

        self._place(Gtk.Box(), expand=True)

        # Compact date + time
        self.date_lbl = Gtk.Label(label="--\n---")
        self.date_lbl.set_justify(Gtk.Justification.CENTER)
        self.date_lbl.set_halign(Gtk.Align.CENTER)
        add_class(self.date_lbl, "fm-rail-date")
        self._place(self.date_lbl)
        self.time_lbl = Gtk.Label(label="--\n--")
        self.time_lbl.set_justify(Gtk.Justification.CENTER)
        self.time_lbl.set_halign(Gtk.Align.CENTER)
        add_class(self.time_lbl, "fm-rail-time")
        self._place(self.time_lbl)

        # AI assistant mic
        self.ai_btn = make_button("ai", 17, ("fm-rail-ai",), self.app.open_ai, "Ask FreeLLM")
        self._place(self.ai_btn)

        # Volume button + scroll wheel
        self.vol_btn = Gtk.Button()
        add_class(self.vol_btn, "fm-rail-btn")
        self.vol_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.vol_btn.set_can_focus(False)
        self.vol_btn.set_halign(Gtk.Align.CENTER)
        self.vol_icon = icon_image("volume_high", 17)
        self.vol_btn.add(self.vol_icon)
        self.vol_btn.set_tooltip_text("Volume")
        self.vol_btn.connect("clicked", lambda _b: self.app.open_panel("volume"))
        self.vol_btn.add_events(Gdk.EventMask.SCROLL_MASK)
        self.vol_btn.connect("scroll-event", self._on_vol_scroll)
        self._place(self.vol_btn)

        # Wi-Fi button
        self.wifi_btn = Gtk.Button()
        add_class(self.wifi_btn, "fm-rail-btn")
        self.wifi_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.wifi_btn.set_can_focus(False)
        self.wifi_btn.set_halign(Gtk.Align.CENTER)
        self.wifi_icon = icon_image("wifi", 17)
        self.wifi_btn.add(self.wifi_icon)
        self.wifi_btn.set_tooltip_text("Wi-Fi")
        self.wifi_btn.connect("clicked", lambda _b: self.app.open_panel("wifi"))
        self._place(self.wifi_btn)

        # Bluetooth popover (power toggle + device picker)
        self.bt_btn = Gtk.Button()
        add_class(self.bt_btn, "fm-rail-btn")
        self.bt_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.bt_btn.set_can_focus(False)
        self.bt_btn.set_halign(Gtk.Align.CENTER)
        self.bt_icon = icon_image("bt", 17)
        self.bt_btn.add(self.bt_icon)
        self.bt_btn.set_tooltip_text("Bluetooth")
        self.bt_btn.connect("clicked", lambda _b: self.app.open_panel("bluetooth"))
        self._place(self.bt_btn)

        # Battery indicator
        self.bat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.bat_box.set_halign(Gtk.Align.CENTER)
        self.bat_icon = icon_image("battery", 16)
        self.bat_icon.set_halign(Gtk.Align.CENTER)
        self.bat_lbl = Gtk.Label(label="--%")
        self.bat_lbl.set_halign(Gtk.Align.CENTER)
        add_class(self.bat_lbl, "fm-rail-bat-lbl")
        self.bat_box.pack_start(self.bat_icon, False, False, 0)
        self.bat_box.pack_start(self.bat_lbl, False, False, 0)
        self.bat_btn = Gtk.Button()
        add_class(self.bat_btn, "fm-rail-btn")
        self.bat_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.bat_btn.set_can_focus(False)
        self.bat_btn.set_halign(Gtk.Align.CENTER)
        self.bat_btn.add(self.bat_box)
        self.bat_btn.set_tooltip_text("Power settings")
        self.bat_btn.connect("clicked", lambda _b: self.app.open_system_settings("power"))
        self.bat_btn.set_no_show_all(True)
        self._place(self.bat_btn)

        # Preferences (theme/rail/widgets)
        self.prefs_btn = make_button("theme", 17, ("fm-rail-btn",),
                                     self.app.open_preferences, "Forest Mint preferences")
        self._place(self.prefs_btn)

        # Control hub
        self.hub_btn = make_button("hub", 17, ("fm-rail-btn",),
                                   lambda: self.app.open_panel("hub"), "Control hub")
        self._place(self.hub_btn)

        # Power menu
        self.power_btn = make_button("power", 17, ("fm-rail-btn", "fm-rail-power"),
                                     lambda: self.app.open_panel("power"), "Power")
        self._place(self.power_btn)

        # App drawer
        self.apps_btn = make_button("apps", 17, ("fm-rail-apps",),
                                    self.app.launch_launcher, "App drawer")
        self._place(self.apps_btn)

        self.update_clock(time.localtime())
        self.update_cfg(self.app.cfg)

    # ------------------------------------------------------------------ update
    def _draw_vertical(self, area, cr):
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        text = self._vertical_label or str(self.app.cfg.get("rail_label") or "ARCH LINUX • HYPRLAND")
        t = self.app.tokens
        cr.save()
        cr.translate(w / 2.0, h / 2.0)
        cr.rotate(-1.5707963267948966)
        layout = PangoCairo.create_layout(cr)
        desc = Pango.FontDescription()
        desc.set_family("Inter")
        desc.set_absolute_size(Pango.SCALE * (9.5 if self.compact else 10.0))
        desc.set_weight(Pango.Weight.BOLD)
        layout.set_font_description(desc)
        layout.set_text(text, -1)
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_letter_spacing_new(int(1.6 * Pango.SCALE)))
        layout.set_attributes(attrs)
        pw, ph = layout.get_pixel_size()
        cr.set_source_rgba(0.55, 0.85, 0.72, 0.80)
        try:
            from .themes import hex_to_rgb
            r, g, b = hex_to_rgb(t["accent"], (156, 246, 200))
            cr.set_source_rgba(r / 255.0, g / 255.0, b / 255.0, 0.80)
        except Exception:
            pass
        cr.move_to(-pw / 2.0, -ph / 2.0)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

    def _on_vol_scroll(self, _widget, event):
        d = event.direction
        if d == Gdk.ScrollDirection.UP:
            self.app.control_action("vol-up")
            return True
        if d == Gdk.ScrollDirection.DOWN:
            self.app.control_action("vol-down")
            return True
        if d == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = event.get_scroll_deltas()
            if dy < 0:
                self.app.control_action("vol-up")
                return True
            if dy > 0:
                self.app.control_action("vol-down")
                return True
        return False

    def update_clock(self, now):
        day = now.tm_mday
        month = MONTHS_SHORT[now.tm_mon - 1]
        hh = f"{now.tm_hour:02d}"
        if not (self.app.cfg.get("clock_24h", True) is not False):
            h12 = now.tm_hour % 12 or 12
            hh = f"{h12}"
        mm = f"{now.tm_min:02d}"
        if self.horizontal:
            self.date_lbl.set_text(f"{day:02d} {month}")
            self.time_lbl.set_text(f"{hh}:{mm}")
        else:
            self.date_lbl.set_text(f"{day:02d}\n{month}")
            self.time_lbl.set_text(f"{hh}\n{mm}")

    def update_cfg(self, cfg):
        self._vertical_label = str(cfg.get("rail_label") or "ARCH LINUX • HYPRLAND")
        if getattr(self, "horizontal_label", None) is not None:
            try:
                self.horizontal_label.set_text(self._vertical_label)
            except Exception:
                pass
        try:
            if self.vertical_area is not None:
                self.vertical_area.queue_draw()
        except Exception:
            pass
        widgets = cfg.get("widgets") if isinstance(cfg.get("widgets"), dict) else {}
        ai_on = widgets.get("ai", True) is not False
        self.ai_btn.set_visible(ai_on)

    def update_controls(self, ctrl):
        if not isinstance(ctrl, dict):
            return
        muted = bool(ctrl.get("muted"))
        vol = int(ctrl.get("volume") or 0)
        if muted or vol <= 0:
            set_icon(self.vol_icon, "volume_muted", 17)
        elif vol < 35:
            set_icon(self.vol_icon, "volume_low", 17)
        elif vol < 70:
            set_icon(self.vol_icon, "volume_medium", 17)
        else:
            set_icon(self.vol_icon, "volume_high", 17)
        self.vol_btn.set_tooltip_text(f"Volume: {vol}%{' (muted)' if muted else ''}")
        wifi = bool(ctrl.get("wifi"))
        set_icon(self.wifi_icon, "wifi" if wifi else "wifi_off", 17)
        self.wifi_btn.set_tooltip_text("Wi-Fi: on" if wifi else "Wi-Fi: off")
        bt = bool(ctrl.get("bt"))
        set_icon(self.bt_icon, "bt" if bt else "bt_off", 17)
        if bt:
            from .gtk_util import remove_class
            remove_class(self.bt_btn, "fm-rail-btn-off")
        else:
            add_class(self.bt_btn, "fm-rail-btn-off")
        self.bt_btn.set_tooltip_text("Bluetooth: on" if bt else "Bluetooth: off")

    def update_recorder(self, status):
        if not isinstance(status, dict):
            return
        state = str(status.get("state") or "idle")
        active = bool(status.get("active")) or state not in ("idle",)
        if active:
            add_class(self.hub_btn, "fm-rail-hub-recording")
            elapsed = format_elapsed(status.get("elapsed"))
            label = str(status.get("audio_label") or "")
            if state == "recording":
                tip = f"Screen recording {elapsed} • {label}" if label else f"Screen recording {elapsed}"
            elif state == "paused":
                tip = f"Screen recording paused {elapsed}"
            elif state == "stopping":
                tip = "Saving screen recording…"
            else:
                tip = "Screen recorder starting…"
        else:
            remove_class(self.hub_btn, "fm-rail-hub-recording")
            tip = "Control hub"
        self.hub_btn.set_tooltip_text(tip)

    def update_system(self, sysdata):
        if not isinstance(sysdata, dict):
            return
        pct = sysdata.get("battery")
        if pct is None:
            self.bat_btn.hide()
            return
        self.bat_btn.show()
        # The button carries no_show_all (so rail.show_all() keeps it hidden
        # when no battery exists); show its icon/label box explicitly.
        self.bat_box.show_all()
        pct = max(0, min(100, int(pct)))
        self.bat_lbl.set_text(f"{pct}%")
        level = min(100, max(0, int(round(pct / 10.0)) * 10))
        charging = "Charging" in str(sysdata.get("battery_status") or "")
        self.bat_btn.set_tooltip_text(f"Battery {pct}%{' • charging' if charging else ''}")
        try:
            set_icon(self.bat_icon, [f"battery-level-{level}-symbolic",
                                     "battery-good-symbolic", "battery-full-symbolic",
                                     "battery-symbolic"], 16)
        except Exception:
            pass

    def update_hyprland(self, state):
        if not isinstance(state, dict):
            return
        workspaces = state.get("workspaces") or []
        active_ws = int(state.get("active_workspace") or 1)
        counts = {}
        for w in workspaces:
            try:
                counts[int(w.get("id") or 0)] = int(w.get("windows") or 0)
            except Exception:
                pass
        ws_key = (active_ws, tuple(sorted(counts.items())))
        if getattr(self, "_ws_key", None) != ws_key:
            self._ws_key = ws_key
            for i, b in enumerate(self._ws_buttons, start=1):
                remove_class(b, "fm-ws-btn", "fm-ws-btn-active")
                add_class(b, "fm-ws-btn-active" if i == active_ws else "fm-ws-btn")
                n = counts.get(i, 0)
                suffix = f" · {n} window" + ("" if n == 1 else "s") if n else ""
                b.set_tooltip_text(f"Switch to workspace {i}{suffix}")

        clients = [c for c in (state.get("clients") or [])
                   if c.get("mapped", True) and not c.get("hidden")]
        clients.sort(key=lambda c: c.get("focusHistoryID", 999))
        limit = 3 if self.compact else 6
        clients = clients[:limit]
        sig = tuple((c.get("address"), c.get("active"), hyprland.window_icon_name(c)) for c in clients)
        if getattr(self, "_apps_sig", None) == sig:
            return
        self._apps_sig = sig
        for child in list(self.apps_box.get_children()):
            child.destroy()
        for c in clients:
            icon_name = hyprland.window_icon_name(c)
            btn = make_button([icon_name, "application-x-executable-symbolic", "application-x-executable"],
                              19, ("fm-rail-app-btn", "fm-rail-app-btn-active" if c.get("active") else None),
                              (lambda addr=c.get("address"): self.app.focus_client(addr)), c.get("title") or c.get("class") or "")
            btn.set_halign(Gtk.Align.CENTER)
            if self.horizontal:
                btn.set_valign(Gtk.Align.CENTER)
            self.apps_box.pack_start(btn, False, False, 0)
            btn.show_all()  # show the icon too (added after rail.show_all())

    def _on_tray_button_press(self, _widget, event, item):
        try:
            if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3:
                self.app.tray_context(item)
                return True
        except Exception:
            pass
        return False

    def update_tray(self, items):
        items = [it for it in (items or [])
                 if not getattr(it, "closed", False)
                 and str(getattr(it, "status", "Active") or "").lower() != "passive"
                 and not is_rail_handled_tray_item(it)]
        sig = tuple(
            (
                id(it),
                getattr(it, "rev", 0),
                getattr(it, "icon_name", ""),
                getattr(it, "status", ""),
                getattr(it, "title", ""),
                getattr(it, "item_is_menu", False),
                len(getattr(it, "icon_pixmap", []) or []),
            )
            for it in items
        )
        if getattr(self, "_tray_sig", None) == sig:
            return
        self._tray_sig = sig
        for child in list(self.tray_box.get_children()):
            child.destroy()
        for item in items:
            btn = Gtk.Button()
            add_class(btn, "fm-rail-btn", "fm-rail-tray-btn")
            attention = str(getattr(item, "status", "") or "") == "NeedsAttention"
            if attention:
                add_class(btn, "fm-rail-tray-btn-attention")
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.set_halign(Gtk.Align.CENTER)
            if self.horizontal:
                btn.set_valign(Gtk.Align.CENTER)
            pixbuf = None
            try:
                pixbuf = item.pixbuf(18)
            except Exception:
                pixbuf = None
            if pixbuf is not None:
                img = Gtk.Image.new_from_pixbuf(pixbuf)
            else:
                icon_name = str(getattr(item, "icon_name", "") or "")
                img = icon_image([icon_name, "application-x-executable-symbolic",
                                  "application-x-executable"], 17)
            btn.add(img)
            tip = ""
            try:
                tip = item.tooltip_text()
            except Exception:
                tip = str(getattr(item, "title", "") or getattr(item, "item_id_prop", "") or "Tray")
            btn.set_tooltip_text(tip)
            btn.connect("clicked", lambda _b, it=item: self.app.tray_activate(it))
            btn.connect("button-press-event", self._on_tray_button_press, item)
            self.tray_box.pack_start(btn, False, False, 0)
            btn.show_all()
        if items:
            self.tray_sep.show()
            self.tray_box.show()
        else:
            self.tray_sep.hide()
            self.tray_box.hide()

    def refresh_theme(self):
        try:
            if self.vertical_area is not None:
                self.vertical_area.queue_draw()
        except Exception:
            pass
