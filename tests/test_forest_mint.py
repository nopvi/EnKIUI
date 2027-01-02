"""Forest Mint (Arch + Hyprland port) test-suite.

Run from the repository root:

    python3 -m unittest discover -s tests -v

The tests are display-optional: everything runs headless.  GTK dependent tests
skip gracefully when PyGObject / Gtk 3 typelibs are unavailable.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Pango", "1.0")
    from gi.repository import Gtk, Pango
    HAVE_GTK = True
except Exception:  # pragma: no cover - depends on host packages
    HAVE_GTK = False


def _isolated_env(tmp: Path, extra_cfg=None):
    """Build env + user config so CLI commands never touch the real HOME."""
    cfg_dir = tmp / "config"
    cache_dir = tmp / "cache"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    user_cfg = {
        "todos_file": str(cfg_dir / "todos.json"),
        "notes_file": str(cfg_dir / "notes.json"),
        "calendar_ics": str(cfg_dir / "agenda.ics"),
        "memory_file": str(cfg_dir / "memory.json"),
    }
    if extra_cfg:
        user_cfg.update(extra_cfg)
    cfg_file = cfg_dir / "config.json"
    cfg_file.write_text(json.dumps(user_cfg), encoding="utf-8")
    env = dict(os.environ)
    env.update({
        "FOREST_MINT_CONFIG_DIR": str(cfg_dir),
        "FOREST_MINT_CACHE_DIR": str(cache_dir),
        "FOREST_MINT_CONFIG_FILE": str(cfg_file),
    })
    return env, cfg_dir, cfg_file


def _run_json(env, *args):
    res = subprocess.run(
        [str(ROOT / "bin" / "forest-mint-data"), *args],
        env=env, capture_output=True, text=True, timeout=30,
    )
    if res.returncode != 0:
        raise AssertionError(f"command failed ({res.returncode}): {args}\n{res.stderr}")
    return json.loads(res.stdout)


class ConfigAndDataCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fm-test-cli-"))
        self.env, self.cfg_dir, self.cfg_file = _isolated_env(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_todos_roundtrip(self):
        added = _run_json(self.env, "todos", "--action", "add", "--arg", "Buy oat milk")
        self.assertIn("Buy oat milk", json.dumps(added))
        listed = _run_json(self.env, "todos", "--action", "list")
        self.assertIn("Buy oat milk", json.dumps(listed))
        todos = json.loads((self.cfg_dir / "todos.json").read_text())
        self.assertEqual(len(todos), 1)
        todo_id = todos[0]["id"]
        done = _run_json(self.env, "todos", "--action", "toggle", "--arg", todo_id)
        self.assertTrue(json.loads((self.cfg_dir / "todos.json").read_text())[0]["done"])
        self.assertIsInstance(done, (dict, list))
        _run_json(self.env, "todos", "--action", "remove", "--arg", todo_id)
        self.assertEqual(json.loads((self.cfg_dir / "todos.json").read_text()), [])

    def test_notes_roundtrip(self):
        _run_json(self.env, "notes", "--action", "add", "--arg", "Remember the milk")
        listed = _run_json(self.env, "notes", "--action", "list")
        self.assertIn("Remember the milk", json.dumps(listed))
        notes = json.loads((self.cfg_dir / "notes.json").read_text())
        self.assertEqual(len(notes), 1)
        _run_json(self.env, "notes", "--action", "remove", "--arg", str(notes[0]["id"]))
        self.assertEqual(json.loads((self.cfg_dir / "notes.json").read_text()), [])

    def test_agenda_roundtrip(self):
        _run_json(self.env, "agenda", "--action", "add", "--arg", "14:30 Design review")
        ics = (self.cfg_dir / "agenda.ics").read_text()
        self.assertIn("Design review", ics)
        self.assertIn("BEGIN:VEVENT", ics)
        listed = _run_json(self.env, "agenda", "--action", "list")
        self.assertIn("Design review", json.dumps(listed))

    def test_config_set_get_unset_and_secret_masking(self):
        res = _run_json(self.env, "config", "--action", "set", "--arg", "city=Berlin")
        self.assertTrue(res["ok"])
        got = _run_json(self.env, "config", "--action", "get", "--arg", "city")
        self.assertEqual(got["value"], "Berlin")
        self.assertEqual(json.loads(self.cfg_file.read_text())["city"], "Berlin")

        _run_json(self.env, "config", "--action", "set", "--arg", "freellm_api_key=sk-supersecret")
        got_key = _run_json(self.env, "config", "--action", "get", "--arg", "freellm_api_key")
        self.assertTrue(got_key["value"].startswith("sk-s"))
        self.assertNotIn("supersecret", got_key["value"])

        removed = _run_json(self.env, "config", "--action", "unset", "--arg", "city")
        self.assertTrue(removed["ok"])
        self.assertNotIn("city", json.loads(self.cfg_file.read_text()))

    def test_system_control_wallpaper_doctor_json(self):
        sysinfo = _run_json(self.env, "system")
        self.assertIsInstance(sysinfo, dict)
        self.assertIn("cpu", sysinfo)
        ctrl = _run_json(self.env, "control", "--action", "status")
        self.assertIsInstance(ctrl, dict)
        wp = _run_json(self.env, "wallpaper-colors")
        self.assertIsInstance(wp, dict)
        doc = _run_json(self.env, "doctor")
        self.assertTrue(doc.get("ok"))
        self.assertIn("tools", doc)

    def test_data_cli_has_no_gtk_requirement(self):
        # data_cli must work headless (no DISPLAY / WAYLAND_DISPLAY needed).
        env = dict(self.env)
        env.pop("WAYLAND_DISPLAY", None)
        env.pop("DISPLAY", None)
        out = _run_json(env, "control", "--action", "status")
        self.assertIsInstance(out, dict)


class BluetoothTests(unittest.TestCase):
    @staticmethod
    def _res(stdout="", returncode=0):
        return subprocess.CompletedProcess(["bluetoothctl"], returncode, stdout, "")

    def test_parse_info(self):
        from forest_mint import system
        info = system._bt_parse_info(
            "Device aa:bb:cc:dd:ee:ff (public)\n"
            "\tName: Headphones\n\tAlias: HP\n\tIcon: audio-headphones\n"
            "\tPaired: yes\n\tTrusted: yes\n\tConnected: yes\n"
            "\tRSSI: 0xffffffea (-22)\n",
            "aa:bb:cc:dd:ee:ff",
            "fallback",
        )
        self.assertEqual(info["mac"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(info["name"], "Headphones")
        self.assertEqual(info["icon"], "audio-headphones")
        self.assertTrue(info["paired"])
        self.assertTrue(info["trusted"])
        self.assertTrue(info["connected"])
        self.assertFalse(info["blocked"])
        self.assertEqual(info["rssi"], -22)
        self.assertTrue(system._BT_MAC_RE.match("AA:BB:CC:DD:EE:FF"))
        self.assertFalse(system._BT_MAC_RE.match("not-a-mac"))

    def test_list_devices_sorts_filters_and_marks_state(self):
        from forest_mint import system
        show = self._res("Controller 00:11:22:33:44:55\n\tPowered: yes\n")
        devices = self._res(
            "Device AA:AA:AA:AA:AA:AA Zed Phone\n"
            "Device BB:BB:BB:BB:BB:BB Alpha Mouse\n"
            "Device CC:CC:CC:CC:CC:CC Blocked Box\n"
            "Device DD:DD:DD:DD:DD:DD Audio Speaker\n"
        )
        infos = {
            "AA:AA:AA:AA:AA:AA": "Name: Zed Phone\nPaired: no\nConnected: no\nIcon: phone\n",
            "BB:BB:BB:BB:BB:BB": "Name: Alpha Mouse\nPaired: yes\nConnected: yes\nIcon: input-mouse\n",
            "CC:CC:CC:CC:CC:CC": "Name: Blocked Box\nPaired: yes\nConnected: no\nBlocked: yes\n",
            "DD:DD:DD:DD:DD:DD": "Name: Audio Speaker\nPaired: yes\nConnected: no\nIcon: audio-speaker\n",
        }

        def fake_pc(cmd, timeout=1.5, **kw):
            if cmd == ["bluetoothctl", "show"]:
                return show
            if cmd == ["bluetoothctl", "devices"]:
                return devices
            if len(cmd) == 3 and cmd[:2] == ["bluetoothctl", "info"]:
                return self._res(infos[cmd[2]])
            return None

        with mock.patch.object(system, "_pc", side_effect=fake_pc):
            listed = system.handle_control("bt-list")
        self.assertTrue(listed["bt"])
        self.assertEqual([d["name"] for d in listed["devices"]], ["Alpha Mouse", "Audio Speaker", "Zed Phone"])
        self.assertTrue(listed["devices"][0]["connected"])
        self.assertTrue(listed["devices"][1]["paired"])
        self.assertFalse(listed["devices"][2]["paired"])

    def test_scan_and_power_off(self):
        from forest_mint import system
        calls = []

        def fake_pc(cmd, timeout=1.5, **kw):
            calls.append(list(cmd))
            if cmd == ["bluetoothctl", "show"]:
                return self._res("Powered: yes\n")
            if cmd == ["bluetoothctl", "devices"]:
                return self._res("Device AA:AA:AA:AA:AA:AA Speaker\n")
            if cmd == ["bluetoothctl", "info", "AA:AA:AA:AA:AA:AA"]:
                return self._res("Name: Speaker\nPaired: yes\nConnected: no\n")
            if cmd[:3] == ["bluetoothctl", "--timeout", "5"]:
                return self._res("Discovery started\n")
            return self._res("")

        with mock.patch.object(system, "_pc", side_effect=fake_pc):
            scanned = system.handle_control("bt-scan")
        self.assertTrue(scanned["scanned"])
        self.assertIn(["bluetoothctl", "--timeout", "5", "scan", "on"], calls)
        self.assertEqual(scanned["devices"][0]["name"], "Speaker")

        with mock.patch.object(system, "_pc", return_value=self._res("Powered: no\n")):
            off = system.handle_control("bt-scan")
        self.assertFalse(off["bt"])
        self.assertEqual(off["devices"], [])
        self.assertFalse(off["scanned"])

    def test_parse_info_bredr_fields(self):
        from forest_mint import system
        info = system._bt_parse_info(
            "Device 12:11:59:32:58:22 (public)\n"
            "\tName: K12\n\tPaired: yes\n\tConnected: no\n"
            "\tBREDR.Paired: yes\n\tBREDR.Bonded: yes\n\tBREDR.Connected: no\n",
            "12:11:59:32:58:22",
        )
        self.assertTrue(info["paired"])
        self.assertTrue(info["bonded"])
        self.assertFalse(info["connected"])
        only_bredr = system._bt_parse_info(
            "Name: Headset\nPaired: no\nConnected: no\n"
            "BREDR.Paired: yes\nBREDR.Connected: yes\n",
            "AA:BB:CC:DD:EE:FF",
        )
        self.assertTrue(only_bredr["paired"])
        self.assertTrue(only_bredr["connected"])

    def test_connect_failure_reports_key_missing(self):
        from forest_mint import system
        mac = "12:11:59:32:58:22"
        state = {"attempted": False}

        def fake_pc(cmd, timeout=1.5, **kw):
            if cmd == ["bluetoothctl", "show"]:
                return self._res("Powered: yes\n")
            if cmd == ["bluetoothctl", "info", mac]:
                conn = "yes" if state["attempted"] else "no"
                return self._res(
                    f"Name: K12\nPaired: yes\nConnected: {conn}\n"
                    f"BREDR.Paired: yes\nBREDR.Connected: {conn}\n"
                )
            if cmd == ["bluetoothctl", "trust", mac]:
                return self._res("Changing 12:11:59:32:58:22 trust succeeded\n")
            if cmd == ["bluetoothctl", "connect", mac]:
                state["attempted"] = True
                return self._res(
                    "Attempting to connect to 12:11:59:32:58:22\n"
                    "Failed to connect: org.bluez.Error.Failed br-connection-key-missing\n",
                    1,
                )
            if cmd == ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]:
                return self._res("Volume: 0.50\n")
            if cmd == ["nmcli", "radio", "wifi"]:
                return self._res("enabled\n")
            return None

        with mock.patch.object(system, "_pc", side_effect=fake_pc):
            result = system._bt_connect_result(mac)
            self.assertFalse(result["ok"])
            self.assertEqual(result["code"], "key-missing")
            self.assertIn("re-pairing", result["message"])
            state["attempted"] = False
            self.assertFalse(system._bt_connect(mac))
            state["attempted"] = False
            ctrl = system.handle_control("bt-connect", mac)
            self.assertEqual(ctrl["bt_result"]["code"], "key-missing")

    def test_connect_success_and_drop_detection(self):
        from forest_mint import system
        mac = "AA:BB:CC:DD:EE:FF"
        state = {"connected": False}

        def fake_pc(cmd, timeout=1.5, **kw):
            if cmd == ["bluetoothctl", "show"]:
                return self._res("Powered: yes\n")
            if cmd == ["bluetoothctl", "info", mac]:
                conn = "yes" if state["connected"] else "no"
                return self._res(f"Name: Headphones\nPaired: yes\nConnected: {conn}\n")
            if cmd == ["bluetoothctl", "trust", mac]:
                return self._res("trust succeeded\n")
            if cmd == ["bluetoothctl", "connect", mac]:
                state["connected"] = True
                return self._res("Connection successful\n")
            if cmd == ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]:
                return self._res("Volume: 1.00\n")
            if cmd == ["nmcli", "radio", "wifi"]:
                return self._res("enabled\n")
            return None

        with mock.patch.object(system, "_pc", side_effect=fake_pc), \
                mock.patch.object(system, "_BT_VERIFY_DELAY", 0):
            ctrl = system.handle_control("bt-connect", mac)
            self.assertTrue(ctrl["bt_result"]["ok"])
            self.assertEqual(ctrl["bt_result"]["code"], "connected")
            self.assertEqual(ctrl["bt_result"]["message"], "Headphones connected")

        # A connect that reports success but drops during verification fails as "dropped".
        state = {"attempted": False, "verifies": 0}

        def drop_pc(cmd, timeout=1.5, **kw):
            if cmd == ["bluetoothctl", "show"]:
                return self._res("Powered: yes\n")
            if cmd == ["bluetoothctl", "info", mac]:
                if not state["attempted"]:
                    conn = "no"
                else:
                    state["verifies"] += 1
                    conn = "yes" if state["verifies"] == 1 else "no"
                return self._res(f"Name: Headphones\nPaired: yes\nConnected: {conn}\n")
            if cmd == ["bluetoothctl", "trust", mac]:
                return self._res("trust succeeded\n")
            if cmd == ["bluetoothctl", "connect", mac]:
                state["attempted"] = True
                return self._res("Connection successful\n")
            return None

        with mock.patch.object(system, "_pc", side_effect=drop_pc), \
                mock.patch.object(system, "_BT_VERIFY_DELAY", 0):
            result = system._bt_connect_result(mac)
        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "dropped")

    def test_bluetooth_panel_and_rail_wiring(self):
        panels_src = (ROOT / "forest_mint" / "panels.py").read_text(encoding="utf-8")
        rail_src = (ROOT / "forest_mint" / "rail.py").read_text(encoding="utf-8")
        self.assertIn("class BluetoothPanel", panels_src)
        self.assertIn('"bluetooth": BluetoothPanel', panels_src)
        self.assertIn('self.bt_btn.connect("clicked", lambda _b: self.app.open_panel("bluetooth"))', rail_src)


class TrayTests(unittest.TestCase):
    def test_split_item_spec(self):
        if not HAVE_GTK:
            self.skipTest("Gtk unavailable")
        from forest_mint.tray import split_item_spec
        self.assertEqual(split_item_spec(":1.42/StatusNotifierItem"),
                         (":1.42", "/StatusNotifierItem"))
        self.assertEqual(split_item_spec("org.kde.StatusNotifierItem-9-1"),
                         ("org.kde.StatusNotifierItem-9-1", "/StatusNotifierItem"))
        self.assertEqual(split_item_spec("/Custom/Path"), ("", "/Custom/Path"))
        self.assertEqual(split_item_spec(""), ("", ""))

    def test_rail_handled_bt_wifi_items_are_filtered(self):
        if not HAVE_GTK:
            self.skipTest("Gtk unavailable")
        from forest_mint.tray import is_rail_handled_tray_item

        def item(**kw):
            base = {"item_id_prop": "", "title": "", "icon_name": "",
                    "tooltip_title": "", "tooltip_desc": ""}
            base.update(kw)
            return type("Dummy", (), base)()

        self.assertTrue(is_rail_handled_tray_item(
            item(item_id_prop="nm-applet", title="Network", icon_name="nm-signal-75")))
        self.assertTrue(is_rail_handled_tray_item(
            item(item_id_prop="blueman", title="blueman", icon_name="blueman-active",
                 tooltip_title="Bluetooth Active")))
        self.assertTrue(is_rail_handled_tray_item(item(title="Wi-Fi", icon_name="wifi")))
        self.assertTrue(is_rail_handled_tray_item(
            item(icon_name="network-wireless-signal-excellent-symbolic")))
        self.assertFalse(is_rail_handled_tray_item(
            item(item_id_prop="prism", title="prism", icon_name="prism-tray")))
        self.assertFalse(is_rail_handled_tray_item(
            item(item_id_prop="discord", title="Discord", icon_name="discord-tray")))
        rail_src = (ROOT / "forest_mint" / "rail.py").read_text(encoding="utf-8")
        self.assertIn("not is_rail_handled_tray_item(it)", rail_src)

    def test_normalize_layout_and_pixmaps(self):
        if not HAVE_GTK:
            self.skipTest("Gtk unavailable")
        from forest_mint import tray
        layout = tray.normalize_layout_node((0, {"children-display": "submenu"}, [
            (7, {"label": "Open", "enabled": True}, []),
            (8, {"type": "separator"}, []),
            (9, {"label": "Quit"}, []),
        ]))
        self.assertEqual(layout["id"], 0)
        self.assertEqual(layout["props"]["children-display"], "submenu")
        self.assertEqual([c["id"] for c in layout["children"]], [7, 8, 9])
        self.assertEqual(layout["children"][0]["props"]["label"], "Open")

        w, h = 2, 1
        # Two ARGB32 pixels (network byte order) -> RGBA bytes.
        raw = bytes([255, 10, 20, 30, 128, 40, 50, 60])
        pb = tray._argb_to_rgba_pixbuf(w, h, raw)
        self.assertIsNotNone(pb)
        self.assertEqual((pb.get_width(), pb.get_height()), (2, 1))
        px = bytes(pb.get_pixels())
        self.assertEqual(px[:4], bytes([10, 20, 30, 255]))
        self.assertEqual(px[4:8], bytes([40, 50, 60, 128]))

        fitted = tray.fit_pixbuf(pb, 1)
        self.assertEqual((fitted.get_width(), fitted.get_height()), (8, 4))

    def test_name_pixbuf_reads_icon_theme_path_file(self):
        if not HAVE_GTK:
            self.skipTest("Gtk unavailable")
        from gi.repository import GdkPixbuf
        from forest_mint import tray
        with tempfile.TemporaryDirectory() as td:
            pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 32, 32)
            pb.fill(0x336699ff)
            path = os.path.join(td, "my-tray-icon.png")
            pb.savev(path, "png", [], [])
            fake = object.__new__(tray.TrayItem)
            fake.icon_theme_path = td
            with mock.patch.object(tray.TrayItem, "_remember_icon_theme_path", lambda self: None):
                got = fake._name_pixbuf("my-tray-icon", 16)
            self.assertIsNotNone(got)
            self.assertLessEqual(max(got.get_width(), got.get_height()), 16)

    def test_existing_watcher_sync_and_wiring(self):
        if not HAVE_GTK:
            self.skipTest("Gtk unavailable")
        from gi.repository import GLib
        from forest_mint import tray
        changes = []

        class FakeItem:
            def __init__(self, manager, bus_name, path, item_id):
                self.manager = manager
                self.bus_name = bus_name
                self.path = path
                self.id = item_id
                self.closed = False
                self.rev = 0
                self.status = "Active"
                self.icon_name = ""
                self.title = ""
                self.item_is_menu = False
                self.icon_pixmap = []
                self.item_id_prop = item_id

            def close(self):
                self.closed = True

        manager = tray.TrayManager(on_change=lambda items: changes.append(items))
        with mock.patch.object(tray, "TrayItem", FakeItem):
            manager._sync_existing_items(GLib.Variant(
                "as", ["org.kde.StatusNotifierItem-1-1/StatusNotifierItem"]))
            self.assertEqual(len(manager.items_snapshot()), 1)
            self.assertEqual(manager.items_snapshot()[0].bus_name,
                             "org.kde.StatusNotifierItem-1-1")
            first = manager.items_snapshot()[0]
            manager._sync_existing_items(GLib.Variant("as", []))
            self.assertEqual(manager.items_snapshot(), [])
            self.assertTrue(first.closed)
        self.assertGreaterEqual(len(changes), 2)

        # Resolve bare and path-qualified RegisterStatusNotifierItem service args.
        self.assertEqual(manager._resolve_service(":1.5", ":1.5"),
                         (":1.5", "/StatusNotifierItem"))
        self.assertEqual(manager._resolve_service("/Menu", ":1.5"),
                         (":1.5", "/Menu"))
        self.assertEqual(manager._resolve_service(":1.7/Custom", ":1.7"),
                         (":1.7", "/Custom"))

        panels_src = (ROOT / "forest_mint" / "panels.py").read_text(encoding="utf-8")
        rail_src = (ROOT / "forest_mint" / "rail.py").read_text(encoding="utf-8")
        app_src = (ROOT / "forest_mint" / "app.py").read_text(encoding="utf-8")
        self.assertIn("class TrayMenuPanel", panels_src)
        self.assertIn("def update_tray", rail_src)
        self.assertIn("self.app.tray_activate(it)", rail_src)
        self.assertIn("def _start_tray", app_src)
        self.assertIn("def open_tray_menu", app_src)


class RailPositionTests(unittest.TestCase):
    def test_normalize_all_four_edges(self):
        from forest_mint.config import normalize_rail_position
        for pos in ("bottom", "top", "left", "right"):
            self.assertEqual(normalize_rail_position(pos), pos)
            self.assertEqual(normalize_rail_position(" " + pos.upper() + " "), pos)
        self.assertEqual(normalize_rail_position(None), "left")
        self.assertEqual(normalize_rail_position(""), "left")
        self.assertEqual(normalize_rail_position("diagonal"), "left")

    def test_prefs_and_horizontal_panel_wiring(self):
        prefs_src = (ROOT / "forest_mint" / "prefs.py").read_text(encoding="utf-8")
        rail_src = (ROOT / "forest_mint" / "rail.py").read_text(encoding="utf-8")
        hud_src = (ROOT / "forest_mint" / "hud.py").read_text(encoding="utf-8")
        panels_src = (ROOT / "forest_mint" / "panels.py").read_text(encoding="utf-8")
        self.assertIn("Panel / taskbar position", prefs_src)
        for pos, label in (("bottom", "Bottom (taskbar)"), ("top", "Top panel"),
                           ("left", "Left edge"), ("right", "Right edge")):
            self.assertIn(f'("{pos}", "{label}")', prefs_src)
        self.assertIn("normalize_rail_position(self.rail_pos_combo.get_active_id()", prefs_src)
        self.assertIn("self.horizontal = self.pos in (\"top\", \"bottom\")", rail_src)
        self.assertIn("set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)", rail_src)
        self.assertIn("fm-rail-horizontal", rail_src)
        self.assertIn("normalize_rail_position(cfg.get(\"rail_position\"))", (ROOT / "forest_mint" / "app.py").read_text(encoding="utf-8"))
        self.assertIn("normalize_rail_position(self._cfg().get(\"rail_position\"))", hud_src)
        self.assertIn('pos == "bottom"', panels_src)


class ThemeTests(unittest.TestCase):
    def test_all_presets_resolve(self):
        from forest_mint.themes import THEME_PRESETS, resolve_theme_tokens
        self.assertGreaterEqual(len(THEME_PRESETS), 6)
        for key in THEME_PRESETS:
            toks = resolve_theme_tokens({"theme": key})
            for field in ("accent", "accent_soft", "accent_fg", "muted", "text", "surface_rgb", "accent_rgb"):
                self.assertTrue(toks.get(field), f"{key}: missing {field}")
            self.assertRegex(toks["accent"], r"^#[0-9a-fA-F]{6}$")
            self.assertRegex(toks["surface_rgb"], r"^\d+\s*,\s*\d+\s*,\s*\d+$")

    def test_custom_overrides_and_auto_colors(self):
        from forest_mint.themes import resolve_theme_tokens
        toks = resolve_theme_tokens({
            "theme": "forest-mint",
            "theme_colors": {"accent": "#ff00aa", "surface_rgb": "1, 2, 3"},
            "surface_opacity": 0.5,
        })
        self.assertEqual(toks["accent"].lower(), "#ff00aa")
        self.assertEqual(toks["surface_rgb"], "1, 2, 3")
        auto = resolve_theme_tokens({"theme": "auto"}, auto_colors={"accent": "#123456", "surface_rgb": "4, 5, 6"})
        self.assertEqual(auto["accent"].lower(), "#123456")
        self.assertEqual(auto["surface_rgb"], "4, 5, 6")
        # Auto mode must ignore injected colors for non-auto themes.
        manual = resolve_theme_tokens({"theme": "midnight-cyan"}, auto_colors={"accent": "#123456"})
        self.assertNotEqual(manual["accent"].lower(), "#123456")

    def test_invalid_custom_colors_are_ignored(self):
        from forest_mint.themes import THEME_PRESETS, resolve_theme_tokens
        toks = resolve_theme_tokens({
            "theme": "forest-mint",
            "theme_colors": {"accent": "not-a-color", "surface_rgb": "nope"},
        })
        self.assertEqual(toks["accent"].lower(), THEME_PRESETS["forest-mint"]["accent"].lower())
        self.assertEqual(toks["surface_rgb"], THEME_PRESETS["forest-mint"]["surface_rgb"])

    @unittest.skipUnless(HAVE_GTK, "PyGObject / GTK3 typelibs not available")
    def test_generated_css_loads_in_gtk_provider(self):
        # Gtk.CssProvider rejects the whole stylesheet on any invalid GTK3
        # property (e.g. GTK4-only `width`, unsupported `letter-spacing`).
        from forest_mint.themes import THEME_PRESETS, resolve_theme_tokens, build_gtk_css
        for key in THEME_PRESETS:
            toks = resolve_theme_tokens({"theme": key})
            for ui_scale in (0.85, 1.0, 1.25):
                css = build_gtk_css(toks, ui_scale=ui_scale)
                provider = Gtk.CssProvider()
                errors = []
                provider.connect("parsing-error", lambda _p, _s, err: errors.append(err.message))
                try:
                    provider.load_from_data(css.encode("utf-8"))
                except Exception as exc:  # GLib.Error on parse failure
                    self.fail(f"CSS for {key} @ {ui_scale} failed to load: {exc}")
                self.assertEqual(errors, [], f"{key} @ {ui_scale}: {errors}")
                self.assertEqual(css.count("{"), css.count("}"), f"unbalanced braces for {key}")
                self.assertNotIn(".fm-rail-launcher", css)
                self.assertIn(".fm-rail-hub-recording", css)
                self.assertIn(".fm-rec-option", css)
                self.assertIn(".fm-rec-elapsed", css)

    def test_moss_config_resolution(self):
        from forest_mint.themes import resolve_moss_config
        default = resolve_moss_config({})
        self.assertEqual(default["name"], "Bulbasaur")
        self.assertEqual(default["species"], "bulbasaur")
        self.assertEqual(default["skin_key"], "bulbasaur-green")
        custom = resolve_moss_config({"moss": {
            "name": "  Sprout  ", "species": "pip", "skin": "ocean-slime",
            "scale": 9.0, "sleep_timeout_sec": 1, "show_thought_bubbles": False,
        }})
        self.assertEqual(custom["name"], "Sprout")
        self.assertEqual(custom["species"], "pip")
        self.assertEqual(custom["skin_key"], "ocean-slime")
        self.assertEqual(custom["scale"], 1.5)          # clamped
        self.assertGreaterEqual(custom["sleep_timeout_sec"], 10)
        self.assertFalse(custom["show_thought_bubbles"])
        fallback = resolve_moss_config({"moss": {"species": "dragon", "skin": "plaid", "scale": "x"}})
        self.assertEqual(fallback["species"], "bulbasaur")
        self.assertEqual(fallback["skin_key"], "bulbasaur-green")
        self.assertEqual(fallback["scale"], 1.0)
        legacy = resolve_moss_config({"moss": {"species": "moss", "skin": "plaid"}})
        self.assertEqual(legacy["species"], "moss")
        self.assertEqual(legacy["skin_key"], "terracotta")


class TerminalThemeTests(unittest.TestCase):
    def test_kitty_palette_follows_theme_tokens(self):
        from forest_mint import terminal
        from forest_mint.themes import THEME_PRESETS, resolve_theme_tokens
        built = {}
        for key in THEME_PRESETS:
            toks = resolve_theme_tokens({"theme": key})
            conf = terminal.build_kitty_theme(toks)
            built[key] = conf
            self.assertIn("background " + terminal._surface_hex(toks), conf)
            self.assertIn("foreground " + toks["text"].lower(), conf)
            self.assertIn("cursor " + toks["accent"].lower(), conf)
            self.assertIn("selection_background " + toks["accent"].lower(), conf)
            # All 16 ANSI colours are valid hex values.
            import re
            for n in range(16):
                m = re.search(rf"^color{n}\s+(#[0-9a-fA-F]{{6}})\s*$", conf, re.M)
                self.assertIsNotNone(m, f"{key}: color{n} missing")
            self.assertEqual(conf.count("{"), conf.count("}"))
        self.assertIn("background #091a16", built["forest-mint"])
        self.assertIn("cursor #9cf6c8", built["forest-mint"])
        self.assertIn("background #081422", built["midnight-cyan"])
        self.assertNotEqual(terminal.build_kitty_theme(resolve_theme_tokens({"theme": "forest-mint"})),
                            terminal.build_kitty_theme(resolve_theme_tokens({"theme": "amber-moss"})))

    def test_sync_terminal_theme_updates_kitty_and_starship_idempotently(self):
        from forest_mint import terminal
        from forest_mint.themes import resolve_theme_tokens
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-term-"))
        try:
            kitty = tmp / "kitty"
            kitty.mkdir()
            starship = tmp / "starship.toml"
            starship.write_text(
                'palette = "noctalia"\n\n[palettes.noctalia]\n'
                'gold = "#ffd54b"  # accent\n'
                'void_deep = "#05050f"\n'
                'void = "#0f1024"\n'
                'void_surface = "#111320"\n'
                'void_border = "#1e2030"\n'
                'teal = "#10f2c1"\n'
                'teal_dim = "#0dd1a8"\n'
                'mint = "#e2f4e7"\n'
                'fg = "#e8e8f0"\n'
                'fg_dim = "#9a9cb0"\n'
                'fg_muted = "#6b6d80"\n'
                'red = "#ff6b6b"\n'
                'red_bg = "#2a0d0d"\n'
                'gold_bg = "#2a2408"\n'
                'teal_bg = "#052a22"\n'
                'mint_bg = "#0a2a12"\n\n'
                '[character]\nsuccess_symbol = "[❯](bold fg:gold)"\n',
                encoding="utf-8",
            )
            env = {"XDG_CONFIG_HOME": str(tmp), "HOME": str(tmp)}
            with mock.patch.dict(os.environ, env, clear=False), \
                 mock.patch.object(terminal, "_reload_kitty") as reload_mock:
                for var in ("STARSHIP_CONFIG",):
                    os.environ.pop(var, None)
                mint = resolve_theme_tokens({"theme": "forest-mint"})
                res = terminal.sync_terminal_theme(mint)
                self.assertEqual(res, {"kitty_changed": True, "starship_changed": True})
                self.assertEqual(reload_mock.call_count, 1)
                kconf = (kitty / "forest-mint-theme.conf").read_text()
                self.assertIn("background #091a16", kconf)
                self.assertIn("cursor #9cf6c8", kconf)
                sconf = starship.read_text()
                self.assertIn('gold = "#9cf6c8"  # accent', sconf)
                self.assertIn('void = "#091a16"', sconf)
                self.assertIn("[character]", sconf)
                self.assertIn('success_symbol = "[❯](bold fg:gold)"', sconf)

                # Same tokens -> no rewrite and no kitty reload signal.
                res2 = terminal.sync_terminal_theme(mint)
                self.assertEqual(res2, {"kitty_changed": False, "starship_changed": False})
                self.assertEqual(reload_mock.call_count, 1)

                # Switching preset updates both files and reloads kitty once.
                amber = resolve_theme_tokens({"theme": "amber-moss"})
                res3 = terminal.sync_terminal_theme(amber)
                self.assertEqual(res3, {"kitty_changed": True, "starship_changed": True})
                self.assertEqual(reload_mock.call_count, 2)
                self.assertIn("background #1c150a", (kitty / "forest-mint-theme.conf").read_text())
                self.assertIn('gold = "#fcd34d"  # accent', starship.read_text())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_sync_terminal_theme_noop_without_terminal_configs(self):
        from forest_mint import terminal
        from forest_mint.themes import resolve_theme_tokens
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-term-none-"))
        try:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(tmp), "HOME": str(tmp)}, clear=False), \
                 mock.patch.object(terminal, "_reload_kitty") as reload_mock:
                os.environ.pop("STARSHIP_CONFIG", None)
                res = terminal.sync_terminal_theme(resolve_theme_tokens({"theme": "forest-mint"}))
                self.assertEqual(res, {"kitty_changed": False, "starship_changed": False})
                reload_mock.assert_not_called()
                self.assertFalse((tmp / "kitty").exists())
                self.assertFalse((tmp / "starship.toml").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class HyprlandTests(unittest.TestCase):
    def test_select_monitor(self):
        from forest_mint.hyprland import select_monitor
        mons = [
            {"id": 0, "name": "DP-1", "focused": False},
            {"id": 1, "name": "eDP-1", "focused": True},
            {"id": 2, "name": "HDMI-A-1", "focused": False},
        ]
        self.assertEqual(select_monitor({"preferred_monitor": "primary"}, mons)["name"], "eDP-1")
        self.assertEqual(select_monitor({"preferred_monitor": "DP-1"}, mons)["name"], "DP-1")
        self.assertEqual(select_monitor({"preferred_monitor": "dp-1"}, mons)["name"], "DP-1")
        self.assertEqual(select_monitor({"preferred_monitor": "hdmi"}, mons)["name"], "HDMI-A-1")
        self.assertEqual(select_monitor({"preferred_monitor": "1"}, mons)["name"], "eDP-1")
        self.assertEqual(select_monitor({"preferred_monitor": 2}, mons)["name"], "HDMI-A-1")
        self.assertEqual(select_monitor({"preferred_monitor": "NOPE"}, mons)["name"], "eDP-1")
        self.assertIsNone(select_monitor({}, []))
        self.assertEqual(select_monitor({"preferred_monitor": 99}, mons)["name"], "DP-1")

    def test_get_monitors_parsing(self):
        from forest_mint import hyprland
        fake = [
            {"id": 0, "name": "eDP-1", "width": 1920, "height": 1080, "x": 0, "y": 0,
             "scale": 1.0, "focused": True, "disabled": False, "reserved": [0, 58, 0, 0]},
            {"id": 1, "name": "DP-1", "width": 2560, "height": 1440, "x": 1920, "y": 0,
             "scale": 2.0, "focused": False, "disabled": True},
            {"id": 2, "name": "HDMI-A-1", "width": 1920, "height": 1080, "x": 1920, "y": 0,
             "scale": 1.0, "focused": False},
        ]
        with mock.patch.object(hyprland, "hyprctl_json", return_value=fake):
            mons = hyprland.get_monitors()
        self.assertEqual([m["name"] for m in mons], ["eDP-1", "HDMI-A-1"])
        self.assertTrue(mons[0]["focused"])
        self.assertEqual(mons[0]["reserved"], [0, 58, 0, 0])
        self.assertEqual(mons[1]["reserved"], [0, 0, 0, 0])
        self.assertEqual(mons[0]["active_workspace"], 0)
        self.assertEqual(mons[1]["x"], 1920)

    def test_lua_dispatch_translation(self):
        from forest_mint import hyprland
        captured = []
        with mock.patch.object(hyprland, "dispatch_mode", return_value="lua"), \
             mock.patch.object(hyprland, "lua_dispatch", side_effect=lambda expr, timeout=1.5: captured.append(expr) or True):
            self.assertTrue(hyprland.dispatch("workspace", "3"))
            self.assertTrue(hyprland.dispatch("focuswindow", "address:0xabc"))
            self.assertTrue(hyprland.dispatch("togglespecialworkspace", "forest-mint-desktop"))
            self.assertTrue(hyprland.dispatch("exec", "kitty"))
            self.assertFalse(hyprland.dispatch("hyprexpo:expo", "toggle"))
            self.assertTrue(hyprland.focus_window("0xabc"))
            self.assertTrue(hyprland.toggle_show_desktop("fm-desktop"))
            self.assertTrue(hyprland.goto_workspace(2))
        self.assertEqual(captured, [
            "hl.dsp.focus({ workspace = 3 })",
            'hl.dsp.focus({ window = "address:0xabc" })',
            'hl.dsp.workspace.toggle_special("forest-mint-desktop")',
            'hl.dsp.exec_cmd("kitty")',
            'hl.dsp.focus({ window = "address:0xabc" })',
            'hl.dsp.workspace.toggle_special("fm-desktop")',
            "hl.dsp.focus({ workspace = 2 })",
        ])

    def test_legacy_dispatch_path(self):
        from forest_mint import hyprland
        with mock.patch.object(hyprland, "dispatch_mode", return_value="legacy"), \
             mock.patch.object(hyprland, "hyprctl", return_value="ok") as hc:
            self.assertTrue(hyprland.dispatch("workspace", "3"))
            self.assertTrue(hyprland.focus_window("0xtest"))
            self.assertTrue(hyprland.toggle_show_desktop("fm-desktop"))
            self.assertTrue(hyprland.goto_workspace(4))
        self.assertEqual(hc.call_args_list[0], mock.call("dispatch", "workspace", "3", timeout=1.5))
        self.assertEqual(hc.call_args_list[1], mock.call("dispatch", "focuswindow", "address:0xtest", timeout=1.5))
        self.assertEqual(hc.call_args_list[2], mock.call("dispatch", "togglespecialworkspace", "fm-desktop", timeout=1.5))
        self.assertEqual(hc.call_args_list[3], mock.call("dispatch", "workspace", "4", timeout=1.5))

    def test_dispatch_mode_probe(self):
        from forest_mint import hyprland
        old = hyprland._DISPATCH_MODE
        try:
            hyprland._DISPATCH_MODE = None
            ok_res = subprocess.CompletedProcess(["hyprctl"], 0, stdout="ok\n", stderr="")
            with mock.patch.object(hyprland.subprocess, "run", return_value=ok_res):
                self.assertEqual(hyprland.dispatch_mode(), "lua")
            hyprland._DISPATCH_MODE = None
            bad_res = subprocess.CompletedProcess(["hyprctl"], 0, stdout="Invalid dispatcher\n", stderr="")
            with mock.patch.object(hyprland.subprocess, "run", return_value=bad_res):
                self.assertEqual(hyprland.dispatch_mode(), "legacy")
        finally:
            hyprland._DISPATCH_MODE = old


class LyricsTests(unittest.TestCase):
    def test_parse_synced_lyrics(self):
        from forest_mint.media import _parse_synced_lyrics
        lrc = (
            "[ar:Eve]\n"
            "[00:12.34] こんにちは\n"
            "[00:15.00][00:20.50] さようなら\n"
            "[00:25.10]<00:25.10>hello <00:26.00>world\n"
            "[00:30.00]\n"
        )
        parsed = _parse_synced_lyrics(lrc)
        self.assertEqual(parsed, [
            [12.34, "こんにちは"],
            [15.0, "さようなら"],
            [20.5, "さようなら"],
            [25.1, "hello world"],
        ])
        self.assertEqual(_parse_synced_lyrics(""), [])

    def test_to_romaji(self):
        from forest_mint import media
        if media._get_kakasi() is None:
            self.skipTest("python-pykakasi not installed")
        self.assertEqual(media.to_romaji("Hello world"), "")
        self.assertEqual(media.to_romaji("この魔法が解けるまで"), "kono mahou ga tokerumade")
        self.assertEqual(media.to_romaji("朝が降るまでは"), "asa ga furumadewa")
        self.assertIn("keshiki", media.to_romaji("この景色を眺めていたいから"))
        self.assertEqual(media.to_romaji(""), "")

    def test_lyric_index_honours_lead(self):
        from forest_mint.media import lyric_index
        synced = [[1.0, "a"], [5.0, "b"], [10.0, "c"]]
        self.assertEqual(lyric_index(synced, 0.0), -1)
        self.assertEqual(lyric_index(synced, 0.8), 0)
        self.assertEqual(lyric_index(synced, 4.8), 1)
        self.assertEqual(lyric_index(synced, 4.8, lead=0.0), 0)
        self.assertEqual(lyric_index(synced, 9.9), 2)
        self.assertEqual(lyric_index([], 5.0), -1)

    def test_translation_fetch_cache_and_google_fallback(self):
        from forest_mint import media
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-tr-"))
        old_fail = media._TRANSLATE_FAIL_UNTIL
        old_mm_fail = media._MYMEMORY_FAIL_UNTIL
        media._TRANSLATE_CACHE.clear()
        media._TRANSLATE_FAIL_UNTIL = 0.0
        media._MYMEMORY_FAIL_UNTIL = 0.0
        try:
            with mock.patch.object(media, "CACHE_DIR", tmp), \
                 mock.patch.object(media, "_mymemory_translate",
                                   return_value="Saya tidak bisa melihat anda") as mm, \
                 mock.patch.object(media, "_google_translate",
                                   return_value=("tidak dipakai", "en")) as gt:
                out = media.fetch_lyric_translation("track1", "I cannot see you")
                self.assertEqual(out, "Aku nggak bisa liat kamu")
                self.assertEqual(media.lookup_lyric_translation("track1", "I cannot see you"), out)
                self.assertEqual(media.fetch_lyric_translation("track1", "I cannot see you"), out)
                self.assertEqual(mm.call_count, 1)
                self.assertEqual(gt.call_count, 0)
            media._TRANSLATE_CACHE.clear()
            with mock.patch.object(media, "CACHE_DIR", tmp), \
                 mock.patch.object(media, "_mymemory_translate", return_value=None), \
                 mock.patch.object(media, "_google_translate",
                                   return_value=("Aku pergi ke kota", "en")) as gt2:
                out2 = media.fetch_lyric_translation("track2", "I go to town")
                self.assertEqual(out2, "Aku pergi ke kota")
                self.assertEqual(gt2.call_count, 1)
                cached = json.loads((tmp / "translations_track2.json").read_text())
                self.assertEqual(cached["lines"]["I go to town"], out2)
        finally:
            media._TRANSLATE_CACHE.clear()
            media._TRANSLATE_FAIL_UNTIL = old_fail
            media._MYMEMORY_FAIL_UNTIL = old_mm_fail
            shutil.rmtree(tmp, ignore_errors=True)

    def test_fetch_synced_lyrics_exact_and_search_fallback(self):
        from forest_mint import media
        exact = {"syncedLyrics": "[00:01.00]exact line"}
        with mock.patch.object(media, "_http_json", return_value=exact) as hj:
            self.assertEqual(media._fetch_synced_lyrics("Shirayuki", "Eve"), [[1.0, "exact line"]])
            self.assertEqual(hj.call_count, 1)
            self.assertIn("/api/get?", hj.call_args[0][0])

        # /api/get fails (None) for every variant -> /api/search fallback picks
        # the result with the closest duration that actually has syncedLyrics.
        search = [
            {"duration": 100.0, "syncedLyrics": "[00:01.00]wrong"},
            {"duration": 180.0, "syncedLyrics": "[00:02.00]right"},
            {"duration": 179.0, "syncedLyrics": ""},
        ]
        calls = []

        def fake_http(url, timeout=2.5):
            calls.append(url)
            if "/api/search?" in url:
                return search
            return None

        with mock.patch.object(media, "_http_json", side_effect=fake_http):
            got = media._fetch_synced_lyrics("Song (feat. Guest) [Remastered]", "Artist & Other", 179.5)
        self.assertEqual(got, [[2.0, "right"]])
        self.assertTrue(any("/api/get?" in u for u in calls))
        self.assertTrue(any("/api/search?" in u for u in calls))
        # Cleaned variant (title without decorations, primary artist) is queried.
        self.assertTrue(any("Artist" in u and "Guest" not in u and "Remastered" not in u for u in calls))

    def test_fetch_failure_is_empty(self):
        from forest_mint import media
        with mock.patch.object(media, "_http_json", return_value=None):
            self.assertEqual(media._fetch_synced_lyrics("Unknown", "Nobody"), [])


class SystemTests(unittest.TestCase):
    def test_weather_labels_and_location_parsers(self):
        from forest_mint import system
        self.assertEqual(len(system.DAYS_EN), 7)
        self.assertEqual(system.WMO_EN[51], "Light drizzle")
        loc = system._loc_from_ipwho({
            "success": True,
            "city": "South Tangerang",
            "region": "Banten",
            "country": "Indonesia",
            "latitude": -6.29,
            "longitude": 106.68,
            "timezone": {"id": "Asia/Jakarta"},
        })
        self.assertEqual(loc["city"], "South Tangerang")
        self.assertEqual(loc["timezone"], "Asia/Jakarta")
        self.assertEqual(loc["source"], "ipwho.is")
        self.assertIsNone(system._loc_from_ipwho({"success": False}))
        self.assertIsNone(system._loc_from_geojs({}))
        geo = system._loc_from_geojs({
            "city": "Jakarta", "region": "Jakarta", "country": "Indonesia",
            "latitude": "-6.2", "longitude": "106.8", "timezone": "Asia/Jakarta",
        })
        self.assertEqual(geo["source"], "geojs")
        self.assertEqual(geo["latitude"], -6.2)

    def test_get_weather_uses_detected_location(self):
        from forest_mint import system
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-weather-"))
        payload = {
            "current": {
                "temperature_2m": 30.0,
                "relative_humidity_2m": 80,
                "apparent_temperature": 33.0,
                "wind_speed_10m": 5.0,
                "weather_code": 51,
                "is_day": 1,
            },
            "daily": {
                "time": ["2027-01-02", "2027-01-03", "2027-01-04"],
                "temperature_2m_max": [31.0, 32.0, 33.0],
                "temperature_2m_min": [24.0, 25.0, 25.0],
                "weather_code": [51, 3, 2],
            },
        }

        class _Resp:
            def __init__(self, data):
                self._data = json.dumps(data).encode()

            def read(self):
                return self._data

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        calls = []

        def fake_urlopen(req, timeout=0):
            calls.append(req.full_url)
            return _Resp(payload)

        loc = {
            "city": "South Tangerang", "region": "Banten", "country": "Indonesia",
            "latitude": -6.2928, "longitude": 106.681,
            "timezone": "Asia/Jakarta", "source": "geojs",
        }
        cfg = {"city": "", "weather_unit": "celsius",
               "refresh_intervals": {"weather_sec": 900}}
        try:
            with mock.patch.object(system, "CACHE_DIR", tmp), \
                 mock.patch.object(system, "detect_location", return_value=loc), \
                 mock.patch.object(system.urllib.request, "urlopen", side_effect=fake_urlopen):
                out = system.get_weather(cfg, force=True)
            self.assertTrue(out["available"])
            self.assertEqual(out["city"], "South Tangerang")
            self.assertEqual(out["region"], "Banten")
            self.assertEqual(out["desc"], "Light drizzle")
            self.assertEqual(out["temp"], 30)
            self.assertEqual(out["forecast"][0]["day"], "TODAY")
            self.assertEqual(out["forecast"][1]["day"], "Sunday")
            self.assertEqual(len(calls), 1)
            self.assertIn("latitude=-6.2928", calls[0])
            self.assertIn("longitude=106.681", calls[0])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class MossTests(unittest.TestCase):
    def test_draw_all_species_and_skins(self):
        import cairo
        from forest_mint.moss_render import MossState
        from forest_mint.themes import COMPANION_SPECIES, MOSS_SKINS, resolve_moss_config
        for species in COMPANION_SPECIES:
            for skin in MOSS_SKINS:
                cfg = {"moss": {"species": species, "skin": skin, "scale": 1.0}}
                mc = resolve_moss_config(cfg)
                moss = MossState(area=(80, 80, 500, 320), cfg=cfg, seed=3)
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 420, 320)
                cr = cairo.Context(surf)
                now = time.monotonic()
                moss.update(0.016, now, cfg=cfg, playing=True, focus_running=False, pointer=None, allow_roam=True)
                moss.draw(cr, 100, 100, 1.0, now, mc, {"playing": True, "hovered": False})
                surf.flush()
                data = bytes(surf.get_data())
                self.assertTrue(any(data[i] for i in range(0, len(data), 97)),
                                f"nothing drawn for species={species} skin={skin}")

    def test_moods_and_interactions_do_not_crash(self):
        import cairo
        from forest_mint.moss_render import MossState
        from forest_mint.themes import resolve_moss_config
        cfg = {"moss": {"name": "Sprout", "species": "pebble", "skin": "forest-moss"}}
        mc = resolve_moss_config(cfg)
        moss = MossState(area=(60, 100, 800, 500), cfg=cfg, seed=7)
        now = time.monotonic()
        self.assertTrue(moss.contains(moss.x + 20, moss.y + 25, 1.0))
        moss.feel("dance", now)
        moss.feel("pet", now)
        moss.think("hello", now)
        moss.confetti(now)
        moss.feel("berry", now)
        moss.feel("sleep", now)
        moss.feel("wake", now)
        moss.feel("walk", now)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 400)
        cr = cairo.Context(surf)
        for step in range(20):
            now += 0.05
            moss.update(0.05, now, cfg=cfg, playing=False, focus_running=True, pointer=(moss.x, moss.y), allow_roam=True)
            moss.draw(cr, 40, 40, 1.0, now, mc, {"playing": False, "hovered": True})
        self.assertIn(moss.mood, {"calm", "walk", "run", "roam", "dance", "pet", "love", "cheer", "sleep",
                                  "wake", "yawn", "berry", "worried", "cry", "shy", "land", "thinking",
                                  "approach", "carry", "flip", "peekaboo", "nap"})
        self.assertIsNotNone(moss.mood)


class RailLauncherTests(unittest.TestCase):
    def test_top_launcher_removed(self):
        rail_src = (ROOT / "forest_mint" / "rail.py").read_text(encoding="utf-8")
        themes_src = (ROOT / "forest_mint" / "themes.py").read_text(encoding="utf-8")
        # The top circular launcher button was removed; the bottom app drawer stays.
        self.assertNotIn('make_button("launcher"', rail_src)
        self.assertNotIn(".fm-rail-launcher", themes_src)
        self.assertIn("App drawer", rail_src)


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fm-test-rec-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_modes_args_elapsed_and_config_defaults(self):
        from forest_mint.recorder import (
            RECORDER_MODES,
            RecorderController,
            format_elapsed,
            normalize_mode,
            normalize_quality,
        )
        self.assertEqual([m["label"] for m in RECORDER_MODES], ["Mute", "System sound", "System + mic"])
        self.assertEqual(normalize_mode("Mute"), "mute")
        self.assertEqual(normalize_mode("system sound"), "system")
        self.assertEqual(normalize_mode("System + mic"), "both")
        self.assertEqual(normalize_mode("system sound + mic"), "both")
        self.assertEqual(normalize_mode("nope"), "")
        self.assertEqual(normalize_quality("bogus"), "very_high")
        self.assertEqual(format_elapsed(0), "00:00")
        self.assertEqual(format_elapsed(65), "01:05")
        self.assertEqual(format_elapsed(3661), "1:01:01")

        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["recorder_audio"], "system")
        self.assertEqual(cfg["record_fps"], 60)
        self.assertEqual(cfg["record_quality"], "very_high")

        ctrl = RecorderController(
            record_dir=self.tmp / "rec",
            runtime_dir=self.tmp / "run",
            cache_dir=self.tmp / "cache",
            fps=999,
            quality="nope",
        )
        self.assertEqual(ctrl.fps, 120)
        self.assertEqual(ctrl.quality, "very_high")
        out = self.tmp / "out.mp4"
        ipc = self.tmp / "rec.sock"
        mute_args = ctrl.build_args("/usr/bin/gpu-screen-recorder", "mute", out, ipc)
        self.assertNotIn("-a", mute_args)
        self.assertIn("-w", mute_args)
        self.assertIn("screen", mute_args)
        system_args = ctrl.build_args("/usr/bin/gpu-screen-recorder", "system", out, ipc)
        self.assertEqual(system_args[system_args.index("-a") + 1], "default_output")
        both_args = ctrl.build_args("/usr/bin/gpu-screen-recorder", "both", out, ipc)
        self.assertEqual(both_args[both_args.index("-a") + 1], "default_output|default_input")

        ctrl.configure(audio_mode="both", fps=30, quality="high")
        self.assertEqual(ctrl.audio_mode, "both")
        self.assertEqual(ctrl.fps, 30)
        self.assertEqual(ctrl.quality, "high")
        self.assertEqual(ctrl.build_args("gsr", "mute", out, ipc)[4], "30")

    def _fake_tools(self):
        bin_dir = self.tmp / "fakebin"
        bin_dir.mkdir(exist_ok=True)
        gsr_log = self.tmp / "gsr.log"
        cli_log = self.tmp / "cli.log"
        gsr = bin_dir / "gpu-screen-recorder"
        gsr.write_text(
            "#!/usr/bin/env python3\n"
            "import os, signal, sys, time\n"
            "args = sys.argv[1:]\n"
            "log = os.environ.get('FAKE_GSR_LOG')\n"
            "if log:\n"
            "    open(log, 'a').write(' '.join(args) + '\\n')\n"
            "def val(flag):\n"
            "    return args[args.index(flag) + 1]\n"
            "out = val('-o')\n"
            "ipc = val('-ipc')\n"
            "open(out, 'wb').write(b'fake-video-data')\n"
            "open(ipc, 'w').write(str(os.getpid()))\n"
            "signal.signal(signal.SIGTERM, lambda *_a: sys.exit(0))\n"
            "signal.signal(signal.SIGINT, lambda *_a: sys.exit(0))\n"
            "while True:\n"
            "    time.sleep(0.05)\n",
            encoding="utf-8",
        )
        gsr.chmod(0o755)
        cli = bin_dir / "gsr-cli"
        cli.write_text(
            "#!/usr/bin/env python3\n"
            "import os, signal, sys\n"
            "args = sys.argv[1:]\n"
            "log = os.environ.get('FAKE_GSRCLI_LOG')\n"
            "if log:\n"
            "    open(log, 'a').write(' '.join(args) + '\\n')\n"
            "if '-ipc' not in args:\n"
            "    sys.exit(2)\n"
            "ipc = args[args.index('-ipc') + 1]\n"
            "cmd = args[2] if len(args) > 2 else ''\n"
            "if cmd == 'stop':\n"
            "    pid = int(open(ipc).read().strip())\n"
            "    os.kill(pid, signal.SIGTERM)\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        cli.chmod(0o755)
        env = dict(os.environ)
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
        env["FAKE_GSR_LOG"] = str(gsr_log)
        env["FAKE_GSRCLI_LOG"] = str(cli_log)
        return env, gsr_log, cli_log

    def test_start_pause_resume_stop_with_fake_recorder(self):
        from forest_mint.recorder import RecorderController
        env, gsr_log, cli_log = self._fake_tools()
        changes = []
        notifs = []

        def wait_for(pred, timeout=5.0):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if pred():
                    return True
                time.sleep(0.02)
            return False

        with mock.patch.dict(os.environ, env, clear=False):
            ctrl = RecorderController(
                on_change=lambda: changes.append(ctrl.status()),
                on_notify=lambda title, body: notifs.append((title, body)),
                record_dir=self.tmp / "rec",
                runtime_dir=self.tmp / "run",
                cache_dir=self.tmp / "cache",
                audio_mode="both",
            )
            self.assertTrue(ctrl.start())
            self.assertTrue(wait_for(lambda: ctrl.state == "recording" and any(
                t == "Recording started" for t, _b in notifs)))
            status = ctrl.status()
            self.assertTrue(status["active"])
            self.assertEqual(status["audio_mode"], "both")
            self.assertEqual(status["audio_label"], "System + mic")
            out = Path(status["output"])
            self.assertTrue(out.is_file())
            args_text = gsr_log.read_text(encoding="utf-8")
            self.assertIn("-a default_output|default_input", args_text)
            self.assertIn("-q very_high", args_text)

            self.assertTrue(ctrl.toggle_pause())
            self.assertTrue(wait_for(lambda: ctrl.state == "paused"))
            self.assertTrue(ctrl.toggle_pause())
            self.assertTrue(wait_for(lambda: ctrl.state == "recording"))
            self.assertEqual(cli_log.read_text(encoding="utf-8").count("set-paused"), 2)

            self.assertTrue(ctrl.stop())
            self.assertTrue(wait_for(lambda: ctrl.state == "idle" and not ctrl.busy and any(
                t == "Recording saved" for t, _b in notifs)))
            final = ctrl.status()
            self.assertFalse(final["active"])
            self.assertEqual(final["last_saved"], str(out))
            self.assertEqual(final["error"], "")
            self.assertTrue(any(t == "Recording saved" and str(out) in b for t, b in notifs))
            self.assertTrue(changes)

    def test_missing_tool_reports_error(self):
        from forest_mint.recorder import RecorderController
        notifs = []

        def wait_for(pred, timeout=5.0):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if pred():
                    return True
                time.sleep(0.02)
            return False

        with mock.patch.dict(os.environ, {"PATH": str(self.tmp / "empty")}, clear=False):
            ctrl = RecorderController(
                on_notify=lambda title, body: notifs.append((title, body)),
                record_dir=self.tmp / "rec",
                runtime_dir=self.tmp / "run",
                cache_dir=self.tmp / "cache",
                audio_mode="mute",
            )
            self.assertTrue(ctrl.start())
            self.assertTrue(wait_for(lambda: ctrl.state == "idle" and not ctrl.busy and ctrl.error))
            self.assertIn("not installed", ctrl.error)
            self.assertTrue(any(t == "Screen recorder" for t, _b in notifs))

    def test_ui_wiring_for_record_menu(self):
        panels_src = (ROOT / "forest_mint" / "panels.py").read_text(encoding="utf-8")
        self.assertIn('"record", record_label', panels_src)
        self.assertIn('self.app.open_panel("recorder")', panels_src)
        self.assertIn("class RecorderPanel", panels_src)
        self.assertIn('"recorder": RecorderPanel', panels_src)

    def test_record_cli_command_resolution(self):
        try:
            from forest_mint import app as app_mod
        except Exception as exc:  # pragma: no cover - depends on GTK typelibs
            self.skipTest(f"app import unavailable: {exc}")
        from types import SimpleNamespace

        def resolve(*argv):
            cmd, *rest = argv
            return app_mod._resolve_cli_command(SimpleNamespace(ipc=None, command=cmd, rest=rest))

        self.assertEqual(resolve("record"), "record:panel")
        self.assertEqual(resolve("record", "stop"), "record:stop")
        self.assertEqual(resolve("record", "pause"), "record:pause")
        self.assertEqual(resolve("record", "status"), "record:status")
        self.assertEqual(resolve("record", "system+mic"), "record:both")
        self.assertEqual(resolve("record", "system", "sound"), "record:system")
        self.assertEqual(resolve("record", "start", "mute"), "record:start:mute")
        self.assertEqual(resolve("record-pause"), "record:pause")
        self.assertEqual(resolve("panel", "recorder"), "open-panel:recorder")
        with self.assertRaises(SystemExit):
            resolve("record", "bogus-mode")


class SnapTests(unittest.TestCase):
    def test_zone_box_respects_gaps_and_monitor_offset(self):
        from forest_mint import snap
        mon = {"id": 0, "x": 0, "y": 0, "width": 1920, "height": 1080,
               "scale": 1.0, "reserved": [0, 0, 0, 0]}
        left = snap.zone_box(mon, snap.DIRECT_ZONES["left"], outer_gap=14, inner_gap=6)
        right = snap.zone_box(mon, snap.DIRECT_ZONES["right"], outer_gap=14, inner_gap=6)
        self.assertEqual(left["x"], 14)
        self.assertEqual(left["y"], 14)
        self.assertEqual(left["h"], 1080 - 28)
        self.assertEqual(left["x"] + left["w"] + 6, right["x"])
        self.assertEqual(1920 - (right["x"] + right["w"]), 14)
        self.assertEqual(left["w"], right["w"])
        tl = snap.zone_box(mon, snap.DIRECT_ZONES["top-left"], 14, 6)
        bl = snap.zone_box(mon, snap.DIRECT_ZONES["bottom-left"], 14, 6)
        self.assertEqual(tl["y"] + tl["h"] + 6, bl["y"])
        # Secondary monitor: position offset, HiDPI scale and reserved bar.
        mon2 = {"id": 1, "x": 1920, "y": 0, "width": 2560, "height": 1440,
                "scale": 2.0, "reserved": [40, 30, 0, 10]}
        # Maximize is full-bleed: it fills the work area (respecting reserved
        # exclusive zones) with no outer gap, like Windows 11.
        box = snap.zone_box(mon2, snap.DIRECT_ZONES["max"], outer_gap=10, inner_gap=0)
        self.assertEqual(box["x"], 1920 + 40)
        self.assertEqual(box["y"], 30)
        self.assertEqual(box["w"], 1280 - 40)
        self.assertEqual(box["h"], 720 - 30 - 10)
        mon3 = {"id": 0, "x": 0, "y": 0, "width": 1920, "height": 1080,
                "scale": 1.0, "reserved": [54, 0, 0, 0]}
        live_max = snap.zone_box(mon3, snap.DIRECT_ZONES["max"], 14, 6)
        self.assertEqual(live_max, {"x": 54, "y": 0, "w": 1866, "h": 1080})
        # A hyprbars title bar sits above Hyprland's content box: the visible
        # outer frame fills the zone while the content box starts below the bar.
        max_bar = snap.zone_box(mon3, snap.DIRECT_ZONES["max"], 14, 6, top_inset=32)
        self.assertEqual(max_bar, {"x": 54, "y": 32, "w": 1866, "h": 1048})
        left_bar = snap.zone_box(mon3, snap.DIRECT_ZONES["left"], 14, 6, top_inset=32)
        self.assertEqual(left_bar, {"x": 68, "y": 46, "w": 916, "h": 1020})

    def test_titlebar_inset_detection(self):
        from forest_mint import snap, hyprland
        outputs = {
            "plugin:hyprbars:enabled": "bool: true\nset: true",
            "plugin:hyprbars:bar_height": "int: 32\nset: true",
        }
        with mock.patch.object(hyprland, "hyprctl",
                               side_effect=lambda *a, **k: outputs.get(a[-1], "")):
            ctl = snap.SnapController()
            self.assertEqual(ctl.top_inset(), 32)
        with mock.patch.object(hyprland, "hyprctl", return_value=""):
            ctl = snap.SnapController()
            self.assertEqual(ctl.top_inset(), 0)
        with mock.patch.object(hyprland, "hyprctl", return_value="bool: false\nset: true"):
            ctl = snap.SnapController()
            self.assertEqual(ctl.top_inset(), 0)

    def test_zone_at_cursor_edges_corners_and_scaling(self):
        from forest_mint import snap
        mon = {"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 1920,
               "height": 1080, "scale": 1.0, "reserved": [54, 0, 0, 0]}
        self.assertEqual(snap.zone_at_cursor({"x": 1918, "y": 500}, [mon])[0], "right")
        self.assertEqual(snap.zone_at_cursor({"x": 3, "y": 500}, [mon])[0], "left")
        self.assertEqual(snap.zone_at_cursor({"x": 900, "y": 2}, [mon])[0], "max")
        self.assertEqual(snap.zone_at_cursor({"x": 2, "y": 2}, [mon])[0], "top-left")
        self.assertEqual(snap.zone_at_cursor({"x": 1918, "y": 2}, [mon])[0], "top-right")
        self.assertEqual(snap.zone_at_cursor({"x": 2, "y": 1078}, [mon])[0], "bottom-left")
        self.assertEqual(snap.zone_at_cursor({"x": 1918, "y": 1078}, [mon])[0], "bottom-right")
        self.assertIsNone(snap.zone_at_cursor({"x": 900, "y": 500}, [mon])[0])
        # Secondary HiDPI monitor to the right: cursor coords are logical and
        # offset by the monitor's x position.
        mon2 = {"id": 1, "name": "DP-1", "x": 1920, "y": 0, "width": 3840,
                "height": 2160, "scale": 2.0, "reserved": [0, 0, 0, 0]}
        self.assertEqual(snap.zone_at_cursor({"x": 3839, "y": 500}, [mon2])[0], "right")
        self.assertEqual(snap.zone_at_cursor({"x": 1922, "y": 500}, [mon2])[0], "left")
        self.assertIsNone(snap.zone_at_cursor({"x": 2800, "y": 1078}, [mon2])[0])
        self.assertEqual(snap.zone_at_cursor({"x": 3839, "y": 1078}, [mon2])[0], "bottom-right")

    def test_resolve_zones_and_layouts(self):
        from forest_mint import snap
        self.assertEqual(snap.resolve_zone("left")["fw"], 0.5)
        self.assertEqual(snap.resolve_zone("maximize")["id"], "max")
        z = snap.resolve_zone("quarters:bottom-right")
        self.assertEqual((z["fx"], z["fy"]), (0.5, 0.5))
        self.assertIsNone(snap.resolve_zone("halves:center"))
        self.assertTrue(snap.is_restore("restore"))
        ids = [layout["id"] for layout in snap.SNAP_LAYOUTS]
        self.assertEqual(len(ids), len(set(ids)))
        for layout in snap.SNAP_LAYOUTS:
            for zone in layout["zones"]:
                self.assertIn(f"{layout['id']}:{zone['id']}", snap.ZONES)
                self.assertGreaterEqual(zone["fx"], 0.0)
                self.assertLessEqual(zone["fx"] + zone["fw"], 1.0 + 1e-9)
                self.assertLessEqual(zone["fy"] + zone["fh"], 1.0 + 1e-9)

    def test_snap_toggle_cycle_and_restore(self):
        from forest_mint import snap, hyprland
        mon = {"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 1920,
               "height": 1080, "scale": 1.0, "focused": True, "reserved": [0, 0, 0, 0]}
        clients = [{
            "address": "0xabc", "monitor": 0, "floating": True, "fullscreen": 0,
            "at": [200, 150], "size": [1000, 700], "class": "kitty", "title": "kitty",
        }]
        calls = []

        def fake_json(*args, **kwargs):
            name = args[0] if args else ""
            if name == "activewindow":
                return dict(clients[0])
            if name == "clients":
                return [dict(c) for c in clients]
            return None

        def fake_lua(expr, timeout=1.5):
            calls.append(expr)
            if ".resize(" in expr:
                clients[0]["size"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            elif ".move(" in expr:
                clients[0]["at"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            return "ok"

        with mock.patch.object(hyprland, "hyprctl_json", side_effect=fake_json), \
             mock.patch.object(hyprland, "get_monitors", return_value=[mon]), \
             mock.patch.object(hyprland, "dispatch_mode", return_value="lua"), \
             mock.patch.object(hyprland, "lua_dispatch", side_effect=fake_lua):
            ctl = snap.SnapController(top_inset=0)
            ok, msg = ctl.snap("left")
            self.assertTrue(ok, msg)
            left = snap.zone_box(mon, snap.DIRECT_ZONES["left"])
            self.assertEqual(clients[0]["at"], [left["x"], left["y"]])
            self.assertEqual(clients[0]["size"], [left["w"], left["h"]])
            # Same zone again toggles back to the original geometry.
            ok, msg = ctl.snap("left")
            self.assertTrue(ok, msg)
            self.assertEqual(clients[0]["at"], [200, 150])
            self.assertEqual(clients[0]["size"], [1000, 700])
            # Cycling layouts keeps the original pre-snap geometry.
            self.assertTrue(ctl.snap("quarters:top-left")[0])
            ok, _ = ctl.snap("right")
            self.assertTrue(ok)
            right = snap.zone_box(mon, snap.DIRECT_ZONES["right"])
            self.assertEqual(clients[0]["at"], [right["x"], right["y"]])
            ok, _ = ctl.snap("restore")
            self.assertTrue(ok)
            self.assertEqual(clients[0]["at"], [200, 150])
            self.assertEqual(clients[0]["size"], [1000, 700])
            self.assertTrue(any("hl.dsp.window.resize" in c for c in calls))
            self.assertTrue(any("hl.dsp.window.move" in c for c in calls))

    def test_fullscreen_window_unsets_before_snap(self):
        from forest_mint import snap, hyprland
        mon = {"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 1920,
               "height": 1080, "scale": 1.0, "focused": True, "reserved": [0, 0, 0, 0]}
        clients = [{
            "address": "0xdef", "monitor": 0, "floating": True, "fullscreen": 1,
            "at": [55, 33], "size": [1864, 1046], "class": "chrome", "title": "Chrome",
        }]
        calls = []

        def fake_json(*args, **kwargs):
            name = args[0] if args else ""
            if name == "activewindow":
                return dict(clients[0])
            if name == "clients":
                return [dict(c) for c in clients]
            return None

        def fake_lua(expr, timeout=1.5):
            calls.append(expr)
            if "fullscreen" in expr and '"unset"' in expr:
                clients[0]["fullscreen"] = 0
                clients[0]["at"] = [200, 150]
                clients[0]["size"] = [1000, 700]
            elif ".resize(" in expr:
                clients[0]["size"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            elif ".move(" in expr:
                clients[0]["at"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            return "ok"

        with mock.patch.object(hyprland, "hyprctl_json", side_effect=fake_json), \
             mock.patch.object(hyprland, "get_monitors", return_value=[mon]), \
             mock.patch.object(hyprland, "dispatch_mode", return_value="lua"), \
             mock.patch.object(hyprland, "lua_dispatch", side_effect=fake_lua):
            ctl = snap.SnapController(top_inset=0)
            # SUPER+ALT+Up on an already maximized window just restores it.
            ok, msg = ctl.snap("max")
            self.assertTrue(ok, msg)
            self.assertTrue(calls and "fullscreen" in calls[0] and '"unset"' in calls[0])
            self.assertEqual(clients[0]["fullscreen"], 0)
            self.assertEqual(len(calls), 1)  # no resize/move for plain unmaximize
            # Snapping a fullscreen window unsets it first, then applies the zone.
            clients[0]["fullscreen"] = 1
            calls.clear()
            ok, msg = ctl.snap("right")
            self.assertTrue(ok, msg)
            self.assertIn('"unset"', calls[0])
            right = snap.zone_box(mon, snap.DIRECT_ZONES["right"])
            self.assertEqual(clients[0]["at"], [right["x"], right["y"]])
            self.assertEqual(clients[0]["size"], [right["w"], right["h"]])

    def test_arrow_windows_state_machine(self):
        from forest_mint import snap, hyprland
        mon = {"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 1920,
               "height": 1080, "scale": 1.0, "focused": True,
               "reserved": [54, 0, 0, 0]}
        clients = [{
            "address": "0xabc", "monitor": 0, "floating": True, "fullscreen": 0,
            "at": [600, 300], "size": [1000, 700], "class": "kitty", "title": "kitty",
        }]

        def fake_json(*args, **kwargs):
            name = args[0] if args else ""
            if name == "activewindow":
                return dict(clients[0])
            if name == "clients":
                return [dict(c) for c in clients]
            return None

        def fake_lua(expr, timeout=1.5):
            if ".resize(" in expr:
                clients[0]["size"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            elif ".move(" in expr:
                clients[0]["at"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            return "ok"

        def box(zone):
            return snap.zone_box(mon, snap.DIRECT_ZONES[zone])

        def geom():
            return {"x": clients[0]["at"][0], "y": clients[0]["at"][1],
                    "w": clients[0]["size"][0], "h": clients[0]["size"][1]}

        with mock.patch.object(hyprland, "hyprctl_json", side_effect=fake_json), \
             mock.patch.object(hyprland, "get_monitors", return_value=[mon]), \
             mock.patch.object(hyprland, "dispatch_mode", return_value="lua"), \
             mock.patch.object(hyprland, "lua_dispatch", side_effect=fake_lua):
            ctl = snap.SnapController(top_inset=0)
            # Win+Left -> left half; Win+Up -> top-left quarter; Win+Up -> maximized.
            self.assertTrue(ctl.arrow("left")[0])
            self.assertEqual(geom(), box("left"))
            self.assertTrue(ctl.arrow("up")[0])
            self.assertEqual(geom(), box("top-left"))
            self.assertTrue(ctl.arrow("up")[0])
            self.assertEqual(geom(), box("max"))
            self.assertEqual(box("max"), {"x": 54, "y": 0, "w": 1866, "h": 1080})
            # Win+Down from maximized restores the original pre-snap size/place.
            self.assertTrue(ctl.arrow("down")[0])
            self.assertEqual(geom(), {"x": 600, "y": 300, "w": 1000, "h": 700})
            # Win+Left then Win+Right: the opposite arrow restores first, the
            # next press snaps right (Windows 11 behaviour).
            self.assertTrue(ctl.arrow("left")[0])
            self.assertEqual(geom(), box("left"))
            self.assertTrue(ctl.arrow("right")[0])
            self.assertEqual(geom(), {"x": 600, "y": 300, "w": 1000, "h": 700})
            self.assertTrue(ctl.arrow("right")[0])
            self.assertEqual(geom(), box("right"))
            # Win+Left then Win+Down -> bottom-left quarter; Down again restores.
            self.assertTrue(ctl.arrow("left")[0])
            self.assertEqual(geom(), {"x": 600, "y": 300, "w": 1000, "h": 700})
            self.assertTrue(ctl.arrow("left")[0])
            self.assertTrue(ctl.arrow("down")[0])
            self.assertEqual(geom(), box("bottom-left"))
            self.assertTrue(ctl.arrow("up")[0])
            self.assertEqual(geom(), box("left"))
            # Full-width top/bottom halves (Win+Alt+Up/Down).
            self.assertTrue(ctl.arrow("down")[0])
            self.assertEqual(geom(), box("bottom-left"))
            self.assertTrue(ctl.arrow("down")[0])
            self.assertEqual(geom(), {"x": 600, "y": 300, "w": 1000, "h": 700})
            self.assertTrue(ctl.snap("top")[0])
            self.assertEqual(geom(), box("top"))
            self.assertTrue(ctl.arrow("down")[0])
            self.assertEqual(geom(), {"x": 600, "y": 300, "w": 1000, "h": 700})
            self.assertFalse(ctl.arrow("bogus")[0])

    def test_drag_snap_and_drag_restore_with_reposition(self):
        from forest_mint import snap, hyprland
        mon = {"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 1920,
               "height": 1080, "scale": 1.0, "focused": True,
               "reserved": [54, 0, 0, 0]}
        clients = [{
            "address": "0xabc", "monitor": 0, "floating": True, "fullscreen": 0,
            "at": [600, 300], "size": [1000, 700], "class": "kitty", "title": "kitty",
        }]

        def fake_json(*args, **kwargs):
            name = args[0] if args else ""
            if name == "clients":
                return [dict(c) for c in clients]
            return None

        def fake_lua(expr, timeout=1.5):
            if ".resize(" in expr:
                clients[0]["size"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            elif ".move(" in expr:
                clients[0]["at"] = [
                    int(expr.split(" x = ")[1].split(",")[0]),
                    int(expr.split(" y = ")[1].split(",")[0]),
                ]
            return "ok"

        baseline = {"x": 600, "y": 300, "w": 1000, "h": 700}
        with mock.patch.object(hyprland, "hyprctl_json", side_effect=fake_json), \
             mock.patch.object(hyprland, "get_monitors", return_value=[mon]), \
             mock.patch.object(hyprland, "dispatch_mode", return_value="lua"), \
             mock.patch.object(hyprland, "lua_dispatch", side_effect=fake_lua):
            ctl = snap.SnapController(top_inset=0)
            # User dragged the normal window to the right screen edge and let go.
            clients[0]["at"] = [1500, 200]
            ok, msg = ctl.finish_drag("0xabc", baseline, {"x": 1918, "y": 400})
            self.assertTrue(ok, msg)
            right = snap.zone_box(mon, snap.DIRECT_ZONES["right"])
            self.assertEqual({"x": clients[0]["at"][0], "y": clients[0]["at"][1],
                              "w": clients[0]["size"][0], "h": clients[0]["size"][1]}, right)
            self.assertEqual(ctl.history["0xabc"]["prev"], baseline)
            # Dragging the snapped window away from the edge restores the
            # original size near the pointer, clamped into the work area.
            clients[0]["at"] = [1100, 400]
            ok, msg = ctl.finish_drag("0xabc", right, {"x": 700, "y": 500})
            self.assertTrue(ok, msg)
            self.assertEqual(clients[0]["size"], [1000, 700])
            self.assertEqual(clients[0]["at"], [680, 380])
            self.assertNotIn("0xabc", ctl.history)
            # Dropping a normal window in the middle of the screen does nothing.
            before = (list(clients[0]["at"]), list(clients[0]["size"]))
            ok, msg = ctl.finish_drag("0xabc", baseline, {"x": 800, "y": 500})
            self.assertTrue(ok, msg)
            self.assertEqual((clients[0]["at"], clients[0]["size"]), before)
            # Dragging to a corner snaps to that quarter; dropping the snapped
            # window at another edge cycles zones while keeping the original prev.
            clients[0]["at"] = [800, 400]
            ok, msg = ctl.finish_drag("0xabc", baseline, {"x": 2, "y": 2})
            self.assertTrue(ok, msg)
            corner = snap.zone_box(mon, snap.DIRECT_ZONES["top-left"])
            self.assertEqual([clients[0]["at"][0], clients[0]["at"][1]], [corner["x"], corner["y"]])
            self.assertEqual(ctl.history["0xabc"]["prev"], baseline)
            clients[0]["at"] = [1900, 300]
            ok, msg = ctl.finish_drag("0xabc", corner, {"x": 900, "y": 1})
            self.assertTrue(ok, msg)
            self.assertEqual({"x": clients[0]["at"][0], "y": clients[0]["at"][1],
                              "w": clients[0]["size"][0], "h": clients[0]["size"][1]},
                             snap.zone_box(mon, snap.DIRECT_ZONES["max"]))
            self.assertEqual(ctl.history["0xabc"]["prev"], baseline)

    def test_drag_watcher_detects_move_and_settles(self):
        from forest_mint import snap

        class FakeCtl:
            prog = None
            internal = False

            def __init__(self):
                self.finished = []

            def programmatic_box(self, addr, now):
                return self.prog

            def is_internal(self, addr, now):
                return self.internal

            def clear_programmatic(self, addr):
                self.prog = None

            def finish_drag(self, addr, baseline, cursor):
                self.finished.append((addr, baseline, cursor))
                return True, "ok"

        ctl = FakeCtl()
        watcher = snap.DragSnapWatcher(ctl, settle=0.3)
        watcher._cursor = lambda: {"x": 1918, "y": 400}
        win = {"address": "0x1", "floating": True, "fullscreen": 0,
               "at": [600, 300], "size": [1000, 700]}
        watcher._tick(win, now=1.0)  # baseline
        watcher._tick(dict(win, at=[700, 300]), now=1.1)  # drag starts
        moved = dict(win, at=[1500, 300])
        watcher._tick(moved, now=1.2)
        watcher._tick(moved, now=1.3)
        self.assertEqual(ctl.finished, [])
        watcher._tick(moved, now=1.6)
        self.assertEqual(ctl.finished, [
            ("0x1", {"x": 600, "y": 300, "w": 1000, "h": 700}, {"x": 1918, "y": 400})
        ])
        # A resize (size changes) must not be treated as a titlebar drag.
        ctl.finished.clear()
        watcher._tick(dict(moved, at=[1500, 300]), now=1.8)
        watcher._tick(dict(moved, size=[1200, 700]), now=1.9)
        watcher._tick(dict(moved, size=[1200, 700]), now=2.4)
        self.assertEqual(ctl.finished, [])
        # Programmatic snap moves issued by the daemon are ignored.
        ctl.prog = {"x": 990, "y": 14, "w": 916, "h": 1052}
        ctl.internal = False
        watcher._tick({"address": "0x1", "floating": True, "fullscreen": 0,
                       "at": [990, 14], "size": [916, 1052]}, now=2.5)
        self.assertEqual(ctl.finished, [])

    def test_snap_cli_and_panel_wiring(self):
        try:
            from forest_mint import app as app_mod
        except Exception as exc:  # pragma: no cover - depends on GTK typelibs
            self.skipTest(f"app import unavailable: {exc}")
        from types import SimpleNamespace

        def resolve(*argv):
            cmd, *rest = argv
            return app_mod._resolve_cli_command(SimpleNamespace(ipc=None, command=cmd, rest=rest))

        self.assertEqual(resolve("snap"), "snap")
        self.assertEqual(resolve("snap", "left"), "snap:left")
        self.assertEqual(resolve("snap", "Top-Left"), "snap:top-left")
        self.assertEqual(resolve("snap", "quarters:bottom-right"), "snap:quarters:bottom-right")
        self.assertEqual(resolve("snap", "quarters", "bottom-right"), "snap:quarters:bottom-right")
        self.assertEqual(resolve("snap", "arrow", "left"), "snap:arrow:left")
        self.assertEqual(resolve("panel", "snap"), "open-panel:snap")

        # snap_action routes arrow:* commands to the Windows arrow state machine.
        class FakeSnap:
            def __init__(self):
                self.calls = []

            def arrow(self, direction, target=None):
                self.calls.append(("arrow", direction, target))
                return True, "ok"

            def snap(self, zone, target=None):
                self.calls.append(("snap", zone, target))
                return True, "ok"

        dummy = object.__new__(app_mod.ForestMintApp)
        dummy.snap = FakeSnap()
        dummy.show_toast = lambda *a, **k: None
        self.assertEqual(dummy.snap_action("arrow:left"), (True, "ok"))
        self.assertEqual(dummy.snap_action("max"), (True, "ok"))
        self.assertEqual(dummy.snap.calls, [
            ("arrow", "left", None), ("snap", "max", None),
        ])
        src = (ROOT / "forest_mint" / "panels.py").read_text(encoding="utf-8")
        self.assertIn("class SnapPanel", src)
        self.assertIn('"snap": SnapPanel', src)
        self.assertIn("Snap Layouts", src)


class IPCTests(unittest.TestCase):
    def test_socket_roundtrip(self):
        from forest_mint import ipc
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-ipc-"))
        old_runtime = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = str(tmp)
        sock_path = ipc.socket_path()
        self.assertEqual(sock_path, tmp / "forest-mint.sock")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(sock_path))
        server.listen(4)
        server.settimeout(5)
        stop = threading.Event()

        def serve():
            while not stop.is_set():
                try:
                    conn, _ = server.accept()
                except Exception:
                    break
                with conn:
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = conn.recv(1024)
                        if not chunk:
                            break
                        data += chunk
                    cmd = data.decode().strip()
                    reply = "pong" if cmd == "ping" else f"echo:{cmd}"
                    conn.sendall((reply + "\n").encode())

        th = threading.Thread(target=serve, daemon=True)
        th.start()
        try:
            self.assertTrue(ipc.daemon_running(timeout=1.0))
            self.assertEqual(ipc.send_command("status"), (True, "echo:status"))
            self.assertEqual(ipc.send_command("line1\nline2"), (True, "echo:line1 line2"))

            # Stop the fake server and remove its socket, then verify the client
            # reports not-running.  Still using the temp runtime dir so a real
            # daemon on /run/user/... cannot answer the ping.
            stop.set()
            server.close()
            sock_path.unlink()
            self.assertFalse(ipc.daemon_running(timeout=0.3))
        finally:
            stop.set()
            try:
                server.close()
            except Exception:
                pass
            try:
                sock_path.unlink()
            except Exception:
                pass
            if old_runtime is None:
                os.environ.pop("XDG_RUNTIME_DIR", None)
            else:
                os.environ["XDG_RUNTIME_DIR"] = old_runtime
        shutil.rmtree(tmp, ignore_errors=True)


class PrefsTests(unittest.TestCase):
    @unittest.skipUnless(HAVE_GTK, "GTK/Pango typelibs not available")
    def test_theme_label_markup_is_valid(self):
        from forest_mint.prefs import _theme_label
        from forest_mint.themes import THEME_PRESETS
        for key in THEME_PRESETS:
            for selected in (False, True):
                markup = _theme_label(key, selected)
                ok, _attrs, text, _accel = Pango.parse_markup(markup, -1, "\x00")
                self.assertTrue(ok, f"invalid markup for {key}: {markup}")
                self.assertIn(THEME_PRESETS[key]["label"], text)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.fake_home = Path(tempfile.mkdtemp(prefix="fm-test-home-"))
        hypr = self.fake_home / ".config" / "hypr"
        hypr.mkdir(parents=True)
        (hypr / "hyprland.lua").write_text(
            'hl.config({ general = { gaps_in = 2 } })\nrequire("autostart")\n', encoding="utf-8")
        self.cfg_dir = self.fake_home / ".config" / "forest-mint"
        self.cfg_dir.mkdir(parents=True)
        self.cfg_dir.joinpath("config.json").write_text('{"theme": "amber-moss", "city": "Oslo"}', encoding="utf-8")
        self.kitty_dir = self.fake_home / ".config" / "kitty"
        self.kitty_dir.mkdir(parents=True)
        self.kitty_dir.joinpath("kitty.conf").write_text(
            "# test kitty config\ninclude mywife-theme.conf\nfont_size 12\n", encoding="utf-8")
        self.starship_path = self.fake_home / ".config" / "starship.toml"
        self.starship_path.write_text(
            'palette = "noctalia"\n\n[palettes.noctalia]\n'
            'gold = "#ffd54b"\nvoid_deep = "#05050f"\nvoid = "#0f1024"\n'
            'void_surface = "#111320"\nvoid_border = "#1e2030"\n'
            'teal = "#10f2c1"\nteal_dim = "#0dd1a8"\nmint = "#e2f4e7"\n'
            'fg = "#e8e8f0"\nfg_dim = "#9a9cb0"\nfg_muted = "#6b6d80"\n'
            'red = "#ff6b6b"\nred_bg = "#2a0d0d"\ngold_bg = "#2a2408"\n'
            'teal_bg = "#052a22"\nmint_bg = "#0a2a12"\n\n'
            '[character]\nsuccess_symbol = "[❯](bold fg:gold)"\n',
            encoding="utf-8",
        )
        self.env = dict(os.environ)
        self.env["HOME"] = str(self.fake_home)
        self.env["XDG_CONFIG_HOME"] = str(self.fake_home / ".config")
        self.env.pop("STARSHIP_CONFIG", None)
        # Isolate the IPC socket so wrappers/uninstaller in the fake HOME can
        # never stop a real running Forest Mint daemon.
        run_dir = self.fake_home / "run"
        run_dir.mkdir()
        self.env["XDG_RUNTIME_DIR"] = str(run_dir)
        self.env.pop("FOREST_MINT_HOME", None)
        self.env.pop("FOREST_MINT_CONFIG_DIR", None)

    def tearDown(self):
        shutil.rmtree(self.fake_home, ignore_errors=True)

    def test_wallpaper_cli_uses_fake_awww(self):
        fake_bin = self.fake_home / "fakebin"
        fake_bin.mkdir()
        log = self.fake_home / "awww.log"
        fake_awww = fake_bin / "awww"
        fake_awww.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"" + str(log) + "\"\nexit 0\n",
            encoding="utf-8",
        )
        fake_awww.chmod(0o755)
        env = dict(self.env)
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
        res = subprocess.run([str(ROOT / "bin" / "forest-mint"), "wallpaper"], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        called = log.read_text(encoding="utf-8")
        self.assertIn("img", called)
        self.assertIn("forest-wallpaper.png", called)
        self.assertIn("crop", called)
        res_bad = subprocess.run([str(ROOT / "bin" / "forest-mint"), "wallpaper", "/nope/missing.png"],
                                 env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(res_bad.returncode, 0)

    def test_install_idempotent_and_uninstall(self):
        res = subprocess.run([str(ROOT / "install.sh"), "--skip-checks"], env=self.env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        app_dir = self.fake_home / ".local" / "share" / "forest-mint-hyprland"
        bin_dir = self.fake_home / ".local" / "bin"
        self.assertTrue((app_dir / "forest_mint" / "app.py").is_file())
        for name in ("forest-mint", "forest-mint-prefs", "forest-mint-data", "forest-mint-moss",
                     "forest-mint-uninstall"):
            self.assertTrue(os.access(bin_dir / name, os.X_OK), name)
        # Existing user config is preserved, missing data files are seeded.
        self.assertEqual(json.loads((self.cfg_dir / "config.json").read_text())["theme"], "amber-moss")
        for f in ("todos.json", "notes.json", "agenda.ics", "memory.json"):
            self.assertTrue((self.cfg_dir / f).is_file(), f)
        hypr_lua = self.fake_home / ".config" / "hypr" / "hyprland.lua"
        text = hypr_lua.read_text()
        self.assertEqual(text.count('require("forest-mint")'), 1)
        self.assertIn("forest-mint: begin", text)
        self.assertTrue((self.fake_home / ".config" / "hypr" / "hyprland.lua.bak.forest-mint").is_file())
        fragment_path = self.fake_home / ".config" / "hypr" / "forest-mint.lua"
        fragment = fragment_path.read_text()
        self.assertIn("hl.on(\"hyprland.start\"", fragment)
        # Centered floating windows + optional hyprbars titlebar loader/config.
        self.assertIn("forest-mint-float-all-windows", fragment)
        self.assertIn("SUPER + Z", fragment)
        self.assertIn('snap left', fragment)
        self.assertIn('snap top', fragment)
        self.assertIn('snap arrow ', fragment)
        self.assertIn('SUPER + CTRL + ', fragment)
        self.assertIn("hl.unbind", fragment)
        self.assertIn("snap max", fragment)
        self.assertIn("hyprbars", fragment)
        self.assertIn("add_button", fragment)
        # Regression: loading the plugin during config parse crashed Hyprland.
        self.assertNotIn("hl.plugin.load", fragment)
        self.assertTrue(os.access(app_dir / "hypr" / "build-hyprbars.sh", os.X_OK))

        # kitty + Starship are synced with the user's existing theme (amber-moss).
        kitty_conf = self.kitty_dir.joinpath("kitty.conf").read_text()
        self.assertEqual(kitty_conf.count("# forest-mint: begin"), 1)
        self.assertEqual(kitty_conf.count("include forest-mint-theme.conf"), 1)
        self.assertIn("include mywife-theme.conf", kitty_conf)  # original kept, overridden at end
        kitty_theme = self.kitty_dir.joinpath("forest-mint-theme.conf").read_text()
        self.assertIn("background #1c150a", kitty_theme)
        self.assertIn("cursor #fcd34d", kitty_theme)
        starship_conf = self.starship_path.read_text()
        self.assertIn('gold = "#fcd34d"', starship_conf)
        self.assertIn('void_deep = "#1c1406"', starship_conf)
        self.assertIn("[character]", starship_conf)

        # Wrappers work from the installed location.
        ver = subprocess.run([str(bin_dir / "forest-mint"), "--version"], env=self.env,
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIn("forest-mint 1.0.0", ver.stdout)

        # Second install is idempotent (no duplicate include, no config clobber).
        res2 = subprocess.run([str(ROOT / "install.sh"), "--skip-checks"], env=self.env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(res2.returncode, 0, res2.stderr + res2.stdout)
        self.assertEqual(hypr_lua.read_text().count('require("forest-mint")'), 1)
        self.assertEqual(json.loads((self.cfg_dir / "config.json").read_text())["theme"], "amber-moss")
        self.assertEqual(self.kitty_dir.joinpath("kitty.conf").read_text().count("# forest-mint: begin"), 1)
        self.assertEqual(self.kitty_dir.joinpath("kitty.conf").read_text().count("include forest-mint-theme.conf"), 1)

        # Uninstall --purge removes everything and strips the include block.
        res3 = subprocess.run([str(bin_dir / "forest-mint-uninstall"), "--purge"], env=self.env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(res3.returncode, 0, res3.stderr + res3.stdout)
        self.assertFalse(app_dir.exists())
        self.assertFalse((bin_dir / "forest-mint").exists())
        self.assertFalse(self.cfg_dir.exists())
        self.assertNotIn("forest-mint", hypr_lua.read_text())
        self.assertIn('require("autostart")', hypr_lua.read_text())
        self.assertFalse((self.fake_home / ".config" / "hypr" / "forest-mint.lua").exists())
        self.assertFalse(self.kitty_dir.joinpath("forest-mint-theme.conf").exists())
        kitty_after = self.kitty_dir.joinpath("kitty.conf").read_text()
        self.assertNotIn("forest-mint", kitty_after)
        self.assertIn("include mywife-theme.conf", kitty_after)
        self.assertIn("font_size 12", kitty_after)


if __name__ == "__main__":
    unittest.main()
