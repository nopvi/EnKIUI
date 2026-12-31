"""StatusNotifierItem (system tray) host for Forest Mint.

Background applications (Discord, Spotify, nm-applet, blueman, …) expose a
``org.kde.StatusNotifierItem`` on the session bus and register with an
``org.kde.StatusNotifierWatcher``.  EnKIUI acts as both the watcher and the
host, resolves icons from the icon theme or ``IconPixmap`` data and lets the
rail show the tray icons.  DBusMenu context menus are exposed through
:class:`TrayMenu` and rendered by ``TrayMenuPanel``.
"""

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
WATCHER_IFACE = "org.kde.StatusNotifierWatcher"
ITEM_IFACE = "org.kde.StatusNotifierItem"
MENU_IFACE = "com.canonical.dbusmenu"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

WATCHER_XML = """<node>
  <interface name="org.kde.StatusNotifierWatcher">
    <method name="RegisterStatusNotifierItem">
      <arg name="service" type="s" direction="in"/>
    </method>
    <method name="RegisterStatusNotifierHost">
      <arg name="service" type="s" direction="in"/>
    </method>
    <property name="RegisteredStatusNotifierItems" type="as" access="read"/>
    <property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
    <property name="ProtocolVersion" type="i" access="read"/>
    <signal name="StatusNotifierItemRegistered">
      <arg name="service" type="s"/>
    </signal>
    <signal name="StatusNotifierItemUnregistered">
      <arg name="service" type="s"/>
    </signal>
    <signal name="StatusNotifierHostRegistered"/>
  </interface>
</node>
"""

_ITEM_PROPERTIES = (
    "Id", "Title", "Status", "Category", "IconName", "IconPixmap",
    "AttentionIconName", "AttentionIconPixmap", "OverlayIconName",
    "OverlayIconPixmap", "IconThemePath", "ToolTip", "Menu", "ItemIsMenu",
)

_EXTRA_ICON_PATHS = set()


_REDUNDANT_TITLES = {
    "network", "networking", "wi-fi", "wifi", "wireless",
    "bluetooth", "bluetooth manager",
}
_REDUNDANT_ID_TOKENS = (
    "nm-applet", "networkmanager", "network-manager",
    "blueman", "bluetooth", "bluez",
)
_REDUNDANT_ICON_PREFIXES = (
    "nm-", "blueman", "bluetooth",
    "network-wireless", "network-wired", "network-cellular", "network-vpn",
)


def is_rail_handled_tray_item(item):
    """True for Wi-Fi/Bluetooth tray applets already covered by rail buttons."""
    def low(value):
        return str(value or "").strip().lower()

    ident = low(getattr(item, "item_id_prop", ""))
    title = low(getattr(item, "title", ""))
    icon = low(getattr(item, "icon_name", ""))
    tooltip = " ".join((
        low(getattr(item, "tooltip_title", "")),
        low(getattr(item, "tooltip_desc", "")),
    )).strip()
    if any(tok in ident for tok in _REDUNDANT_ID_TOKENS):
        return True
    if title in _REDUNDANT_TITLES:
        return True
    if icon.startswith(_REDUNDANT_ICON_PREFIXES):
        return True
    if tooltip.startswith(("bluetooth", "wi-fi", "wifi")):
        return True
    return False


def split_item_spec(spec):
    """Split a watcher item spec like ``:1.42/StatusNotifierItem``."""
    spec = str(spec or "").strip()
    if not spec:
        return "", ""
    if spec.startswith("/"):
        return "", spec
    if "/" in spec:
        bus, path = spec.split("/", 1)
        return bus, "/" + path
    return spec, "/StatusNotifierItem"


def normalize_layout_node(node):
    """Normalize a DBusMenu layout struct into plain dicts for the UI."""
    if isinstance(node, GLib.Variant):
        node = node.unpack()
    if not isinstance(node, (tuple, list)) or len(node) < 3:
        return None
    try:
        item_id = int(node[0])
    except Exception:
        item_id = 0
    raw_props = node[1] if isinstance(node[1], dict) else {}
    props = {}
    for key, value in raw_props.items():
        if isinstance(value, GLib.Variant):
            try:
                value = value.unpack()
            except Exception:
                continue
        props[str(key)] = value
    children = []
    for child in node[2] or []:
        norm = normalize_layout_node(child)
        if norm is not None:
            children.append(norm)
    return {"id": item_id, "props": props, "children": children}


def _parse_pixmaps(variant):
    """Parse an SNI ``a(iiay)`` pixmap array into (w, h, bytes) tuples."""
    if not isinstance(variant, GLib.Variant):
        return []
    out = []
    try:
        n = variant.n_children()
    except Exception:
        return out
    for i in range(n):
        try:
            entry = variant.get_child_value(i)
            w = int(entry.get_child_value(0).get_int32())
            h = int(entry.get_child_value(1).get_int32())
            raw = entry.get_child_value(2).unpack()
            if isinstance(raw, (list, tuple)):
                raw = bytes(raw)
            elif isinstance(raw, str):
                raw = raw.encode("latin1")
            if w > 0 and h > 0 and raw:
                out.append((w, h, bytes(raw)))
        except Exception:
            continue
    return out


def _argb_to_rgba_pixbuf(w, h, data):
    if w <= 0 or h <= 0:
        return None
    try:
        raw = bytes(data)
    except Exception:
        return None
    if len(raw) < w * h * 4:
        return None
    raw = raw[: w * h * 4]
    out = bytearray(w * h * 4)
    out[0::4] = raw[1::4]
    out[1::4] = raw[2::4]
    out[2::4] = raw[3::4]
    out[3::4] = raw[0::4]
    try:
        return GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(bytes(out)),
            GdkPixbuf.Colorspace.RGB,
            True,
            8,
            w,
            h,
            w * 4,
        )
    except Exception:
        return None


def fit_pixbuf(pixbuf, size):
    if pixbuf is None:
        return None
    size = max(8, int(size))
    try:
        w, h = pixbuf.get_width(), pixbuf.get_height()
    except Exception:
        return None
    if w <= 0 or h <= 0:
        return None
    scale = min(size / float(w), size / float(h))
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    if (nw, nh) != (w, h):
        try:
            pixbuf = pixbuf.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR)
        except Exception:
            return None
    return pixbuf


def _best_pixmap(pixmaps, size):
    parsed = []
    for entry in pixmaps or []:
        try:
            w, h, data = entry
        except Exception:
            continue
        pb = _argb_to_rgba_pixbuf(int(w), int(h), data)
        if pb is not None:
            parsed.append((max(int(w), int(h)), pb))
    if not parsed:
        return None
    parsed.sort(key=lambda pair: pair[0])
    larger = [pair for pair in parsed if pair[0] >= size]
    chosen = larger[0] if larger else parsed[-1]
    return fit_pixbuf(chosen[1], size)


class TrayMenu:
    """Thin wrapper around an item's ``com.canonical.dbusmenu`` object."""

    def __init__(self, manager, item):
        self.manager = manager
        self.item = item

    def _call(self, method, params, timeout=1800):
        if self.item.closed or self.manager.connection is None:
            return None
        path = self.item.menu_path
        if not path or path == "/":
            return None
        try:
            return self.manager.connection.call_sync(
                self.item.bus_name,
                path,
                MENU_IFACE,
                method,
                params,
                None,
                Gio.DBusCallFlags.NONE,
                timeout,
                None,
            )
        except Exception:
            return None

    def about_to_show(self, item_id=0):
        self._call("AboutToShow", GLib.Variant("(i)", (int(item_id),)), 1200)

    def get_layout(self, parent_id=0):
        reply = self._call(
            "GetLayout",
            GLib.Variant("(iias)", (int(parent_id), -1, [])),
            2200,
        )
        if reply is None:
            return None
        try:
            value = reply.unpack()
        except Exception:
            return None
        if not isinstance(value, (tuple, list)) or len(value) < 2:
            return None
        return normalize_layout_node(value[1])

    def event(self, item_id, event_id="clicked", data=None, timestamp=0):
        if data is None:
            data = GLib.Variant("i", 0)
        reply = self._call(
            "Event",
            GLib.Variant("(isvu)", (int(item_id), str(event_id), data, int(timestamp))),
            1600,
        )
        return reply is not None


class TrayItem:
    """One registered StatusNotifierItem (a background app tray icon)."""

    def __init__(self, manager, bus_name, path, item_id):
        self.manager = manager
        self.bus_name = bus_name
        self.path = path
        self.id = item_id
        self.closed = False
        self.proxy = None
        self._cancellable = Gio.Cancellable()
        self._handler_ids = []
        self._pixbuf_cache = {}
        self.rev = 0
        self._icon_rev = 0

        self.item_id_prop = ""
        self.title = ""
        self.status = "Active"
        self.category = ""
        self.icon_name = ""
        self.icon_pixmap = []
        self.attention_icon_name = ""
        self.attention_icon_pixmap = []
        self.overlay_icon_name = ""
        self.overlay_icon_pixmap = []
        self.icon_theme_path = ""
        self.tooltip_title = ""
        self.tooltip_desc = ""
        self.menu_path = ""
        self.item_is_menu = False

        try:
            Gio.DBusProxy.new(
                manager.connection,
                Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                None,
                bus_name,
                path,
                ITEM_IFACE,
                self._cancellable,
                self._on_proxy_ready,
            )
        except Exception as exc:
            print(f"[forest-mint] tray item {item_id} proxy failed: {exc}")
            manager._on_item_failed(self)

    # ------------------------------------------------------------- properties
    def _set(self, attr, value, icon=False):
        try:
            old = getattr(self, attr)
        except Exception:
            old = None
        if old == value:
            return False
        setattr(self, attr, value)
        if icon:
            self._icon_rev += 1
            self._pixbuf_cache.clear()
        return True

    def _set_prop(self, name, variant):
        if not isinstance(variant, GLib.Variant):
            return False
        try:
            if name == "IconName":
                return self._set("icon_name", str(variant.get_string() or ""), icon=True)
            if name == "IconPixmap":
                return self._set("icon_pixmap", _parse_pixmaps(variant), icon=True)
            if name == "AttentionIconName":
                return self._set("attention_icon_name", str(variant.get_string() or ""), icon=True)
            if name == "AttentionIconPixmap":
                return self._set("attention_icon_pixmap", _parse_pixmaps(variant), icon=True)
            if name == "OverlayIconName":
                return self._set("overlay_icon_name", str(variant.get_string() or ""), icon=True)
            if name == "OverlayIconPixmap":
                return self._set("overlay_icon_pixmap", _parse_pixmaps(variant), icon=True)
            if name == "Id":
                return self._set("item_id_prop", str(variant.get_string() or ""))
            if name == "Title":
                return self._set("title", str(variant.get_string() or ""))
            if name == "Status":
                return self._set("status", str(variant.get_string() or "Active"), icon=True)
            if name == "Category":
                return self._set("category", str(variant.get_string() or ""))
            if name == "IconThemePath":
                return self._set("icon_theme_path", str(variant.get_string() or ""), icon=True)
            if name == "Menu":
                return self._set("menu_path", str(variant.get_string() or ""))
            if name == "ItemIsMenu":
                return self._set("item_is_menu", bool(variant.get_boolean()))
            if name == "ToolTip":
                title = str(variant.get_child_value(2).get_string() or "")
                desc = str(variant.get_child_value(3).get_string() or "")
                changed = self._set("tooltip_title", title)
                changed = self._set("tooltip_desc", desc) or changed
                return changed
        except Exception:
            return False
        return False

    def _refresh_from_proxy(self):
        if self.closed or self.proxy is None:
            return
        changed = False
        for name in _ITEM_PROPERTIES:
            try:
                variant = self.proxy.get_cached_property(name)
            except Exception:
                variant = None
            if variant is not None:
                changed = self._set_prop(name, variant) or changed
        if changed:
            self._touch()

    def _request_properties(self):
        if self.closed or self.manager.connection is None:
            return
        try:
            self.manager.connection.call(
                self.bus_name,
                self.path,
                PROPS_IFACE,
                "GetAll",
                GLib.Variant("(s)", (ITEM_IFACE,)),
                None,
                Gio.DBusCallFlags.NONE,
                1200,
                self._cancellable,
                self._on_get_all,
            )
        except Exception:
            pass

    def _on_get_all(self, connection, res):
        if self.closed:
            return
        try:
            variant = connection.call_finish(res)
            arr = variant.get_child_value(0)
        except Exception:
            return
        changed = False
        for i in range(arr.n_children()):
            try:
                entry = arr.get_child_value(i)
                name = entry.get_child_value(0).get_string()
                value = entry.get_child_value(1).get_variant()
            except Exception:
                continue
            if self._set_prop(name, value):
                changed = True
        if changed:
            self._touch()

    def _on_proxy_ready(self, _source, res):
        if self.closed:
            return
        try:
            proxy = Gio.DBusProxy.new_finish(res)
        except Exception as exc:
            print(f"[forest-mint] tray item {self.id} unavailable: {exc}")
            self.manager._on_item_failed(self)
            return
        self.proxy = proxy
        try:
            self._handler_ids = [
                proxy.connect("g-properties-changed", self._on_properties_changed),
                proxy.connect("g-signal", self._on_proxy_signal),
                proxy.connect("notify::g-name-owner", self._on_name_owner),
            ]
        except Exception:
            self._handler_ids = []
        if proxy.get_name_owner() is None:
            self.manager._on_item_owner_gone(self)
            return
        self._refresh_from_proxy()
        # Even when nothing changed yet, the rail should draw the icon/title.
        self.manager._notify()

    def _on_properties_changed(self, _proxy, _changed, _invalidated):
        if self.closed:
            return
        changed = False
        for name in _ITEM_PROPERTIES:
            try:
                variant = self.proxy.get_cached_property(name)
            except Exception:
                variant = None
            if variant is not None and self._set_prop(name, variant):
                changed = True
        if changed:
            self._touch()

    def _on_proxy_signal(self, _proxy, _sender, signal_name, _params):
        if self.closed:
            return
        if signal_name in (
            "NewIcon", "NewAttentionIcon", "NewOverlayIcon", "NewTitle",
            "NewToolTip", "NewStatus",
        ):
            self._request_properties()

    def _on_name_owner(self, _proxy, _pspec):
        if self.closed or self.proxy is None:
            return
        if self.proxy.get_name_owner() is None:
            self.manager._on_item_owner_gone(self)

    def _touch(self):
        self.rev += 1
        self.manager._notify()

    # ------------------------------------------------------------------ state
    def has_menu(self):
        return bool(self.menu_path and self.menu_path != "/")

    def get_menu(self):
        return TrayMenu(self.manager, self) if self.has_menu() else None

    def tooltip_text(self):
        if self.tooltip_title and self.tooltip_desc and self.tooltip_desc != self.tooltip_title:
            return f"{self.tooltip_title}\n{self.tooltip_desc}"
        return self.tooltip_title or self.tooltip_desc or self.title or self.item_id_prop or "Tray"

    def _remember_icon_theme_path(self):
        path = self.icon_theme_path
        if not path or path in _EXTRA_ICON_PATHS:
            return
        if os.path.isdir(path):
            try:
                theme = Gtk.IconTheme.get_default()
                if theme is not None:
                    theme.append_search_path(path)
                _EXTRA_ICON_PATHS.add(path)
            except Exception:
                pass

    def _load_icon_file(self, path, size):
        if not path or not os.path.isfile(path):
            return None
        try:
            return fit_pixbuf(GdkPixbuf.Pixbuf.new_from_file(path), size)
        except Exception:
            return None

    def _name_pixbuf(self, name, size):
        name = str(name or "").strip()
        if not name:
            return None
        if name.startswith("/") or name.startswith("~"):
            pb = self._load_icon_file(os.path.expanduser(name), size)
            if pb is not None:
                return pb
        self._remember_icon_theme_path()
        try:
            theme = Gtk.IconTheme.get_default()
            if theme is not None and theme.has_icon(name):
                info = theme.lookup_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
                if info is not None:
                    pb = info.load_icon()
                    if pb is not None:
                        return fit_pixbuf(pb, size)
        except Exception:
            pass
        # AppIndicator/SNI apps often point IconThemePath at a directory with
        # plain PNG/SVG files instead of a full hicolor theme tree.
        if self.icon_theme_path:
            base = os.path.expanduser(self.icon_theme_path)
            candidates = [os.path.join(base, name)]
            if not os.path.splitext(name)[1]:
                for ext in (".png", ".svg", ".xpm"):
                    candidates.append(os.path.join(base, name + ext))
            for path in candidates:
                pb = self._load_icon_file(path, size)
                if pb is not None:
                    return pb
        return None

    def pixbuf(self, size=20):
        size = max(8, int(size))
        key = (self._icon_rev, size)
        if key in self._pixbuf_cache:
            return self._pixbuf_cache[key]
        attention = self.status == "NeedsAttention"
        name = self.attention_icon_name if attention and self.attention_icon_name else self.icon_name
        pixmaps = self.attention_icon_pixmap if attention and self.attention_icon_pixmap else self.icon_pixmap
        pb = self._name_pixbuf(name, size)
        if pb is None and pixmaps:
            pb = _best_pixmap(pixmaps, size)
        self._pixbuf_cache[key] = pb
        return pb

    def icon_label(self):
        return self.title or self.item_id_prop or "Tray"

    # ---------------------------------------------------------------- actions
    def _proxy_call(self, method, params, timeout=1200):
        if self.closed or self.proxy is None:
            return False
        try:
            self.proxy.call_sync(
                method,
                params,
                Gio.DBusCallFlags.NONE,
                timeout,
                None,
            )
            return True
        except Exception:
            return False

    def activate(self):
        return self._proxy_call("Activate", GLib.Variant("(ii)", (0, 0)))

    def secondary_activate(self):
        return self._proxy_call("SecondaryActivate", GLib.Variant("(ii)", (0, 0)))

    def context_menu(self):
        return self._proxy_call("ContextMenu", GLib.Variant("(ii)", (0, 0)))

    def close(self):
        self.closed = True
        try:
            self._cancellable.cancel()
        except Exception:
            pass
        if self.proxy is not None:
            for hid in self._handler_ids:
                try:
                    self.proxy.disconnect(hid)
                except Exception:
                    pass
            self._handler_ids = []
            self.proxy = None
        self._pixbuf_cache.clear()


class TrayManager:
    """Owns the session-bus SNI watcher and tracks registered tray items."""

    def __init__(self, on_change=None):
        self.on_change = on_change
        self.connection = None
        self._items = {}
        self._stopped = False
        self._owning = False
        self._owner_id = None
        self._registration_id = None
        self._watcher_proxy = None
        self._watcher_handler_ids = []
        self._node_info = Gio.DBusNodeInfo.new_for_xml(WATCHER_XML)
        self._iface_info = self._node_info.lookup_interface(WATCHER_IFACE)

    # ---------------------------------------------------------------- startup
    def start(self):
        if self.connection is not None or self._stopped:
            return
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._registration_id = self.connection.register_object(
            WATCHER_PATH,
            self._iface_info,
            self._on_watcher_method,
            self._on_watcher_get_property,
            None,
        )
        self._owner_id = Gio.bus_own_name_on_connection(
            self.connection,
            WATCHER_NAME,
            Gio.BusNameOwnerFlags.NONE,
            self._on_name_acquired,
            self._on_name_lost,
        )

    def _on_name_acquired(self, _connection, _name):
        if self._stopped:
            return
        self._owning = True
        try:
            self.connection.emit_signal(
                None,
                WATCHER_PATH,
                WATCHER_IFACE,
                "StatusNotifierHostRegistered",
                None,
            )
        except Exception:
            pass

    def _on_name_lost(self, _connection, _name):
        self._owning = False
        if self._stopped:
            return
        self._attach_existing_watcher()

    def _attach_existing_watcher(self):
        if self._watcher_proxy is not None or self._stopped or self.connection is None:
            return
        try:
            proxy = Gio.DBusProxy.new_sync(
                self.connection,
                Gio.DBusProxyFlags.NONE,
                None,
                WATCHER_NAME,
                WATCHER_PATH,
                WATCHER_IFACE,
                None,
            )
        except Exception as exc:
            print(f"[forest-mint] tray watcher unavailable: {exc}")
            return
        self._watcher_proxy = proxy
        try:
            self._watcher_handler_ids = [
                proxy.connect("g-signal", self._on_existing_watcher_signal),
                proxy.connect("g-properties-changed", self._on_existing_watcher_props),
            ]
        except Exception:
            self._watcher_handler_ids = []
        try:
            proxy.call_sync(
                "RegisterStatusNotifierHost",
                GLib.Variant("(s)", (self.connection.get_unique_name() or "",)),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
        except Exception:
            pass
        self._sync_existing_items(proxy.get_cached_property("RegisteredStatusNotifierItems"))

    # ------------------------------------------------------------- watcher API
    def _on_watcher_method(self, _conn, sender, _path, _iface, method, params, invocation):
        try:
            if method == "RegisterStatusNotifierItem":
                values = params.unpack()
                service = str(values[0]) if values else ""
                bus, path = self._resolve_service(service, sender)
                if not bus:
                    invocation.return_dbus_error(
                        "org.freedesktop.DBus.Error.InvalidArgs",
                        "Missing StatusNotifierItem service name",
                    )
                    return
                item_id = f"{bus}{path}"
                self._register_item(bus, path, item_id, notify_watcher=True)
            elif method == "RegisterStatusNotifierHost":
                pass
            else:
                invocation.return_dbus_error(
                    "org.freedesktop.DBus.Error.UnknownMethod",
                    f"Unknown method {method}",
                )
                return
            invocation.return_value(None)
        except Exception as exc:
            try:
                invocation.return_dbus_error("org.freedesktop.DBus.Error.Failed", str(exc))
            except Exception:
                pass

    def _on_watcher_get_property(self, _conn, _sender, _path, _iface, prop):
        if prop == "RegisteredStatusNotifierItems":
            return GLib.Variant("as", list(self._items.keys()))
        if prop == "IsStatusNotifierHostRegistered":
            return GLib.Variant("b", True)
        if prop == "ProtocolVersion":
            return GLib.Variant("i", 0)
        return None

    def _resolve_service(self, service, sender):
        service = str(service or "").strip()
        if not service:
            return str(sender or ""), "/StatusNotifierItem"
        if service.startswith("/"):
            return str(sender or ""), service
        if "/" in service:
            bus, rest = service.split("/", 1)
            return bus, "/" + rest
        return service, "/StatusNotifierItem"

    # -------------------------------------------------------------- item list
    def _register_item(self, bus_name, path, item_id, notify_watcher):
        if self._stopped or not bus_name:
            return
        if not path.startswith("/"):
            path = "/" + path
        item_id = f"{bus_name}{path}"
        old = self._items.get(item_id)
        if old is not None:
            if not old.closed and old.bus_name == bus_name and old.path == path:
                return
            self._remove_item(item_id, notify_watcher=False)
        item = TrayItem(self, bus_name, path, item_id)
        self._items[item_id] = item
        if notify_watcher and self._owning:
            self._emit_item_registered(item_id)
        self._notify()

    def _remove_item(self, item_id, notify_watcher=True):
        item = self._items.pop(item_id, None)
        if item is None:
            return
        item.close()
        if notify_watcher and self._owning and not self._stopped:
            self._emit_item_unregistered(item_id)
            self._emit_props_changed()
        self._notify()

    def _on_item_failed(self, item):
        if item is None:
            return
        if self._items.get(item.id) is item:
            self._remove_item(item.id, notify_watcher=True)

    def _on_item_owner_gone(self, item):
        if item is None:
            return
        if self._items.get(item.id) is item:
            self._remove_item(item.id, notify_watcher=True)

    def items_snapshot(self):
        return [item for item in self._items.values() if not item.closed]

    def _notify(self):
        if self._stopped or self.on_change is None:
            return
        try:
            self.on_change(self.items_snapshot())
        except Exception as exc:
            print(f"[forest-mint] tray update callback failed: {exc}")

    def _emit_item_registered(self, item_id):
        try:
            self.connection.emit_signal(
                None,
                WATCHER_PATH,
                WATCHER_IFACE,
                "StatusNotifierItemRegistered",
                GLib.Variant("(s)", (item_id,)),
            )
        except Exception:
            pass
        self._emit_props_changed()

    def _emit_item_unregistered(self, item_id):
        try:
            self.connection.emit_signal(
                None,
                WATCHER_PATH,
                WATCHER_IFACE,
                "StatusNotifierItemUnregistered",
                GLib.Variant("(s)", (item_id,)),
            )
        except Exception:
            pass

    def _emit_props_changed(self):
        try:
            self.connection.emit_signal(
                None,
                WATCHER_PATH,
                PROPS_IFACE,
                "PropertiesChanged",
                GLib.Variant(
                    "(sa{sv}as)",
                    (
                        WATCHER_IFACE,
                        {"RegisteredStatusNotifierItems": GLib.Variant("as", list(self._items.keys()))},
                        [],
                    ),
                ),
            )
        except Exception:
            pass

    # ------------------------------------------------ existing watcher fallback
    def _sync_existing_items(self, prop_variant):
        if isinstance(prop_variant, GLib.Variant):
            try:
                specs = list(prop_variant.unpack() or [])
            except Exception:
                return
        else:
            specs = []
        wanted = set()
        for spec in specs:
            bus, path = split_item_spec(str(spec))
            if not bus:
                continue
            item_id = f"{bus}{path}"
            wanted.add(item_id)
            if item_id not in self._items:
                self._register_item(bus, path, item_id, notify_watcher=False)
        for item_id in list(self._items):
            if item_id not in wanted:
                self._remove_item(item_id, notify_watcher=False)

    def _on_existing_watcher_signal(self, _proxy, _sender, signal_name, params):
        if self._stopped:
            return
        try:
            values = params.unpack()
            spec = str(values[0]) if values else ""
        except Exception:
            return
        if signal_name == "StatusNotifierItemRegistered":
            bus, path = split_item_spec(spec)
            if bus:
                self._register_item(bus, path, f"{bus}{path}", notify_watcher=False)
        elif signal_name == "StatusNotifierItemUnregistered":
            item_id = self._find_item_for_spec(spec)
            if item_id:
                self._remove_item(item_id, notify_watcher=False)

    def _find_item_for_spec(self, spec):
        if spec in self._items:
            return spec
        bus, path = split_item_spec(spec)
        wanted = f"{bus}{path}"
        if wanted in self._items:
            return wanted
        for item_id, item in self._items.items():
            if item.bus_name == spec or (item.bus_name == bus and item.path == path):
                return item_id
        return None

    def _on_existing_watcher_props(self, _proxy, changed, _invalidated):
        if self._stopped:
            return
        try:
            variant = changed.lookup_value(
                "RegisteredStatusNotifierItems",
                GLib.VariantType.new("as"),
            )
        except Exception:
            variant = None
        if variant is not None:
            self._sync_existing_items(variant)

    # ------------------------------------------------------------------- stop
    def stop(self):
        if self._stopped:
            return
        self._stopped = True
        for item_id in list(self._items):
            self._remove_item(item_id, notify_watcher=False)
        if self._watcher_proxy is not None:
            for hid in self._watcher_handler_ids:
                try:
                    self._watcher_proxy.disconnect(hid)
                except Exception:
                    pass
            self._watcher_handler_ids = []
            self._watcher_proxy = None
        if self.connection is not None and self._registration_id is not None:
            try:
                self.connection.unregister_object(self._registration_id)
            except Exception:
                pass
            self._registration_id = None
        if self._owner_id is not None:
            try:
                Gio.bus_unown_name(self._owner_id)
            except Exception:
                pass
            self._owner_id = None
        if self.connection is not None:
            try:
                self.connection.close_sync(None)
            except Exception:
                pass
            self.connection = None
