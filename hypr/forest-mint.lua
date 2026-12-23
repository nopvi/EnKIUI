-- Forest Mint HUD + rail integration for Hyprland (Lua config, Hyprland 0.57+).
-- Installed/managed by forest-mint-hyprland's install.sh.  It is idempotent:
-- running the installer again overwrites this file with the current version.

local home = os.getenv("HOME")
local bin = home .. "/.local/bin/forest-mint"

-- Autostart the Forest Mint daemon at login.  The daemon exits immediately if
-- another instance is already listening on the IPC socket.
hl.on("hyprland.start", function()
    hl.exec_cmd(bin .. " --daemon")
end)

-- Preferences window: floating, centered, comfortable default size.
hl.window_rule({
    name = "forest-mint-prefs",
    match = { class = "^forest-mint-prefs$" },
    float = true,
    center = true,
    size = { "900", "720" },
    rounding = 14,
})

-- Frosted glass for popovers when decoration:blur is enabled, and no
-- Hyprland open/close animation on the layer surfaces (the HUD animates
-- itself; only the GTK popovers are affected).
hl.layer_rule({
    name = "forest-mint-panel-blur",
    match = { namespace = "^forest-mint-panel$" },
    blur = true,
    ignore_alpha = 0.2,
})
hl.layer_rule({
    name = "forest-mint-panel-no-anim",
    match = { namespace = "^forest-mint-panel$" },
    no_anim = true,
})

-- Optional keybinds (SUPER + ALT + ...).  Delete this block if you prefer to
-- bind the commands yourself; every action is also available via IPC:
--   forest-mint panel <hub|volume|brightness|wifi|power|theme|widgets|docker|smarthome|moss|ai>
hl.bind("SUPER + ALT + A",     hl.dsp.exec_cmd(bin .. " toggle-ai"))
hl.bind("SUPER + ALT + F",     hl.dsp.exec_cmd(bin .. " toggle-focus"))
hl.bind("SUPER + ALT + H",     hl.dsp.exec_cmd(bin .. " toggle-widgets"))
hl.bind("SUPER + ALT + R",     hl.dsp.exec_cmd(bin .. " panel hub"))
hl.bind("SUPER + ALT + P",     hl.dsp.exec_cmd(bin .. " prefs"))
hl.bind("SUPER + ALT + M",     hl.dsp.exec_cmd(bin .. " moss pet"))
hl.bind("SUPER + ALT + comma", hl.dsp.exec_cmd(bin .. " panel volume"))
