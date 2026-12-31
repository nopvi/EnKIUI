-- Forest Mint HUD + rail integration for Hyprland (Lua config, Hyprland 0.57+).
-- Installed/managed by forest-mint-hyprland's install.sh.  It is idempotent:
-- running the installer again overwrites this file with the current version.

local home = os.getenv("HOME")
local bin = home .. "/.local/bin/forest-mint"
local hyprbars_plugin = home .. "/.local/lib/hyprland/hyprbars.so"

-- Magnetic edge/window snapping while dragging or resizing floating windows
-- (Hyprland's native snapping; complements the Windows 11-style snap zones
-- from `forest-mint snap` / SUPER + Z below).
hl.config({
    general = {
        snap = {
            enabled = true,
            window_gap = 10,
            monitor_gap = 10,
            respect_gaps = true,
        },
    },
})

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

-- Windows-style windows: every app opens as a centered floating window so it
-- can be moved and resized freely with the mouse. Delete this rule to keep
-- Hyprland's tiling layout instead.
hl.window_rule({
    name = "forest-mint-float-all-windows",
    match = { class = ".*" },
    float = true,
    center = true,
})

-- Mouse-draggable title bars (hyprbars plugin, optional).
-- Build it with hypr/build-hyprbars.sh; without the plugin the floating rule
-- above still works and no title bars are shown. The plugin must be loaded
-- after startup via hyprctl — loading it through the plugin.load API while
-- the config is being parsed recurses through Hyprland's config reload and
-- crashes the compositor.
hl.on("hyprland.start", function()
    if not hl.plugin.hyprbars then
        hl.exec_cmd("test -f '" .. hyprbars_plugin .. "' && hyprctl plugin load '" .. hyprbars_plugin .. "'")
    end
end)

if hl.plugin.hyprbars then
    hl.config({
        plugin = {
            hyprbars = {
                enabled = true,
                bar_height = 32,
                bar_color = "rgba(071a14f2)",
                bar_text_font = "JetBrainsMono Nerd Font",
                bar_text_size = 12,
                bar_text_weight = "semibold",
                bar_text_align = "center",
                bar_padding = 12,
                bar_button_padding = 8,
                bar_buttons_alignment = "right",
                bar_part_of_window = true,
                icon_on_hover = false,
                inactive_button_color = "rgba(9cc4b044)",
                col = { text = "rgb(e6f4ea)" },
                -- Maximize/restore uses Forest Mint's Windows-style snap max:
                -- it fills the whole work area edge-to-edge (no gaps) and
                -- restores the previous geometry on a second click.
                on_double_click = bin .. " snap max",
            },
        },
    })

    -- Right-aligned: first added sits rightmost (close, then maximize).
    hl.plugin.hyprbars.add_button({
        bg_color = "rgb(f87171)",
        fg_color = "rgb(2b0a0a)",
        size = 12,
        icon = "✕",
        action = "hyprctl dispatch 'hl.dsp.window.close()'",
    })

    hl.plugin.hyprbars.add_button({
        bg_color = "rgb(9cf6c8)",
        fg_color = "rgb(061412)",
        size = 12,
        icon = "□",
        action = bin .. " snap max",
    })
end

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

-- Windows 11-style window snapping:
--   SUPER + Z            snap layouts picker (halves, thirds, quadrants, focus)
--   SUPER + arrows       Windows Aero Snap: Left/Right snap to the half,
--                        Up maximizes, Down restores; from a snapped half,
--                        Up/Down snap to the top/bottom quarter and the
--                        opposite side arrow restores the pre-snap window.
--   SUPER + ALT + arrows snap left/right/top/bottom half directly
--   Drag a titlebar to a screen edge or corner to snap, drag a snapped
--   window away to restore its previous size (handled by the daemon).
--
-- The base config binds SUPER + arrows to focus; replace those with the
-- Windows snap keys and keep directional focus on SUPER + CTRL + arrows.
for _, dir in ipairs({ "left", "right", "up", "down" }) do
    pcall(hl.unbind, "SUPER + " .. dir)
    hl.bind("SUPER + " .. dir,       hl.dsp.exec_cmd(bin .. " snap arrow " .. dir))
    hl.bind("SUPER + CTRL + " .. dir, hl.dsp.focus({ direction = dir }))
end
hl.bind("SUPER + Z",           hl.dsp.exec_cmd(bin .. " snap"))
hl.bind("SUPER + ALT + left",  hl.dsp.exec_cmd(bin .. " snap left"))
hl.bind("SUPER + ALT + right", hl.dsp.exec_cmd(bin .. " snap right"))
hl.bind("SUPER + ALT + up",    hl.dsp.exec_cmd(bin .. " snap top"))
hl.bind("SUPER + ALT + down",  hl.dsp.exec_cmd(bin .. " snap bottom"))
