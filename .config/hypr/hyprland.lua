-- ── Hyprland Configuration (Lua) ─────────────────────────────

local home = os.getenv("HOME")

-- Generated files may be missing (first login before matugen ran, no
-- nwg-displays layout yet); a missing or broken one must not take the
-- whole config down with it.
local function load_optional(path)
    local chunk = loadfile(path)
    if not chunk then
        return nil
    end
    local ok, result = pcall(chunk)
    if ok then
        return result
    end
    print("hyprland.lua: " .. path .. ": " .. tostring(result))
    return nil
end

local colors = load_optional(home .. "/.cache/matugen/colors-hyprland.lua") or {}
-- Runtime tweaks (gaps, brightness) are persisted here so a hyprctl reload —
-- fired when this file changes on switch — re-applies them instead of the
-- defaults below.
local gaps_state = load_optional(home .. "/.local/state/hypr/gaps.lua") or {}
local brightness_state = load_optional(home .. "/.local/state/hypr/brightness.lua") or {}

local mainMod = "SUPER"

local function exec(cmd)
    return hl.dsp.exec_cmd(cmd)
end

hl.monitor({ output = "", mode = "highres", position = "auto", scale = 1 })
-- matched by description, not connector: the KVM/cable swap renames HDMI-A-1/2 and the rule silently fell back to scale 1
hl.monitor({ output = "desc:Dell Inc. DELL S2725QS BFLVT84", mode = "3840x2160@120", position = "0x0", scale = 1.67 })
-- nwg-displays writes its layout here
load_optional(home .. "/.config/hypr/monitors.lua")

hl.env("XCURSOR_THEME", "Bibata-Modern-Classic")
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_THEME", "Bibata-Modern-Classic")
hl.env("HYPRCURSOR_SIZE", "24")
hl.env("QT_QPA_PLATFORM", "wayland")

hl.on("hyprland.start", function()
    hl.exec_cmd("restore-theme")
    hl.exec_cmd("hyprctl setcursor Bibata-Modern-Classic 24")
    hl.exec_cmd("obsidian-workspace-watcher")
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")
    hl.exec_cmd("~/.config/waybar/scripts/brightness.sh restore")
    hl.exec_cmd("fcitx5 -d --replace")
end)

-- A nudged mouse must not light a dark room, a moved one must wake the panel.
-- While dark the pointer waits mid-screen, since travel into a screen edge
-- never reaches the cursor position, and focus is frozen so it cannot shift.
local WAKE_TRAVEL_PX = 300
local WAKE_SAMPLE_MS = 100
local WAKE_REST_SAMPLES = 5
local FOLLOW_MOUSE = 1
local dark = nil

local function dark_monitor()
    for _, monitor in ipairs(hl.get_monitors()) do
        if not monitor.dpms_status then
            return monitor
        end
    end
    return nil
end

local function wait_mid_screen(monitor)
    hl.dispatch(hl.dsp.cursor.move({
        x = math.floor(monitor.x + monitor.width / monitor.scale / 2),
        y = math.floor(monitor.y + monitor.height / monitor.scale / 2),
    }))
    dark.last, dark.travel, dark.rest = hl.get_cursor_pos(), 0, 0
end

local function wake_on_mouse_travel()
    local monitor = dark_monitor()
    if not monitor then
        if dark then
            hl.dispatch(hl.dsp.cursor.move(dark.home))
            hl.config({ input = { follow_mouse = FOLLOW_MOUSE } })
            dark = nil
        end
        return
    end
    if not dark then
        local pos = hl.get_cursor_pos()
        dark = { home = { x = math.floor(pos.x), y = math.floor(pos.y) } }
        hl.config({ input = { follow_mouse = 0 } })
        wait_mid_screen(monitor)
        return
    end

    local pos = hl.get_cursor_pos()
    local moved = math.sqrt((pos.x - dark.last.x) ^ 2 + (pos.y - dark.last.y) ^ 2)
    dark.last = pos
    dark.travel = dark.travel + moved
    dark.rest = moved > 0 and 0 or dark.rest + 1

    if dark.travel >= WAKE_TRAVEL_PX then
        hl.dispatch(hl.dsp.dpms({ action = "on" }))
    elseif dark.travel > 0 and dark.rest >= WAKE_REST_SAMPLES then
        wait_mid_screen(monitor)
    end
end

hl.timer(wake_on_mouse_travel, { timeout = WAKE_SAMPLE_MS, type = "repeat" })

hl.config({
    cursor = {
        inactive_timeout = 3,
        hide_on_key_press = true,
    },

    input = {
        kb_layout = "us",
        kb_variant = "intl",
        numlock_by_default = true,
        repeat_rate = 50,
        repeat_delay = 300,
        follow_mouse = FOLLOW_MOUSE,
        touchpad = {
            natural_scroll = false,
        },
    },

    general = {
        gaps_in = gaps_state.gaps_in or 5,
        gaps_out = gaps_state.gaps_out or 20,
        border_size = 1,
        col = {
            active_border = colors.color1 and { colors = { colors.color1, colors.color2 }, angle = 45 } or nil,
            inactive_border = colors.background,
        },
        layout = "dwindle",
    },

    decoration = {
        rounding = 10,
        active_opacity = 0.90,
        inactive_opacity = 0.90,
        screen_shader = brightness_state.shader ~= "" and brightness_state.shader or nil,
        blur = {
            enabled = true,
            size = 8,
            passes = 3,
            ignore_opacity = true,
            xray = false,
            brightness = 1.0,
            contrast = 1.0,
            noise = 0.01,
            vibrancy = 0.2,
            popups = true,
            popups_ignorealpha = 0.2,
        },
        shadow = {
            enabled = true,
            range = 15,
            render_power = 3,
            color = "rgba(1a1a1aee)",
        },
    },

    animations = {
        enabled = true,
    },

    misc = {
        animate_manual_resizes = true,
        animate_mouse_windowdragging = true,
        focus_on_activate = false,
        on_focus_under_fullscreen = 0,
        -- Its threshold is one pixel; wake_on_mouse_travel above replaces it.
        mouse_move_enables_dpms = false,
        key_press_enables_dpms = true,
    },

    -- Auto-HDR on fullscreen makes the NVIDIA 620 driver re-send the HDMI
    -- infoframe (hdr=1 colorspace=1), which blanks the monitor and drops the
    -- HDMI audio stream every time a fullscreen surface (mpv, games) appears.
    render = {
        cm_auto_hdr = 0,
    },

    -- At fractional scale (1.5), Xwayland renders at the logical 2560x1440 and
    -- gets upscaled to 4K, blurring Steam and Proton games. Force native 1x so
    -- they render crisp at 3840x2160 (UI is small — Steam's interface scale
    -- compensates).
    xwayland = {
        force_zero_scaling = true,
    },

    ecosystem = {
        no_update_news = true,
        no_donation_nag = true,
    },

    dwindle = {
        preserve_split = true,
    },
})

hl.device({ name = "logitech-pro-gaming-keyboard", repeat_rate = 50, repeat_delay = 300 })
hl.device({ name = "logitech-pro-gaming-keyboard-1", repeat_rate = 50, repeat_delay = 300 })

hl.curve("myBezier", { type = "bezier", points = { { 0.05, 0.9 }, { 0.1, 1.05 } } })
hl.curve("slow", { type = "bezier", points = { { 0, 0.85 }, { 0.3, 1 } } })
hl.curve("overshot", { type = "bezier", points = { { 0.7, 0.6 }, { 0.1, 1.1 } } })
hl.curve("bounce", { type = "bezier", points = { { 0.34, 1.56 }, { 0.64, 1 } } })
hl.curve("laggy", { type = "bezier", points = { { 0.5, 0 }, { 0.5, 1 } } })

hl.animation({ leaf = "windows", enabled = true, speed = 7, bezier = "myBezier" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 7, bezier = "default", style = "popin 80%" })
hl.animation({ leaf = "border", enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "borderangle", enabled = true, speed = 8, bezier = "default" })
hl.animation({ leaf = "fade", enabled = true, speed = 7, bezier = "default" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 6, bezier = "default" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 6, bezier = "myBezier" })
hl.animation({ leaf = "layersIn", enabled = true, speed = 6, bezier = "bounce" })
hl.animation({ leaf = "layersOut", enabled = true, speed = 4, bezier = "default" })

hl.layer_rule({ name = "waybar-blur", match = { namespace = "^(waybar)$" }, blur = true, ignore_alpha = 0.0 })
hl.layer_rule({
    name = "mandragora-toast-blur",
    match = { namespace = "^(mandragora-toast)$" },
    blur = true,
    ignore_alpha = 0.6,
    animation = "slide right",
})
hl.layer_rule({
    name = "mandragora-popup-blur",
    match = { namespace = "^(mandragora-popup)$" },
    blur = true,
    ignore_alpha = 0.6,
    animation = "fade",
})
hl.layer_rule({
    name = "rofi-blur",
    match = { namespace = "^(rofi)$" },
    blur = true,
    ignore_alpha = 0.0,
    animation = "slide bottom",
})

-- ── Keybindings ──────────────────────────────────────────────

-- Core
hl.bind(mainMod .. " + Q", hl.dsp.window.close())
hl.bind(mainMod .. " + Return", exec("biggest-pane"))
hl.bind(mainMod .. " + SHIFT + Return", exec("biggest-pane 2"))
hl.bind(mainMod .. " + F", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
hl.bind(mainMod .. " + Delete", hl.dsp.exit())
hl.bind(mainMod .. " + Tab", hl.dsp.window.cycle_next())
hl.bind(mainMod .. " + Tab", hl.dsp.window.bring_to_top())
hl.bind(mainMod .. " + Space", hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + SHIFT + Space", exec("pop"))
hl.bind("ALT + Tab", hl.dsp.focus({ workspace = "previous" }))

-- Apps
hl.bind(mainMod .. " + 1", exec("smart-launch firefox firefox"))
hl.bind(mainMod .. " + 2", exec('smart-launch _yazi_ "kitty --class _yazi_ --title _yazi_ -o close_on_child_death=yes -e yazi"'))
hl.bind(mainMod .. " + SHIFT + 2", exec("smart-launch nemo nemo"))
hl.bind(mainMod .. " + 3", exec('smart-launch _zsh_ "kitty --class _zsh_ --title _zsh_"'))
hl.bind(mainMod .. " + 4", exec('smart-launch _aerc_ "[workspace 5] kitty --class _aerc_ --title _aerc_ -o close_on_child_death=yes -e aerc"'))
hl.bind(mainMod .. " + 5", exec("smart-launch org.telegram.desktop Telegram"))
hl.bind(mainMod .. " + U", exec("smart-launch vesktop vesktop"))
hl.bind(mainMod .. " + V", exec("smart-launch es.nico.degenview degenview"))
hl.bind(mainMod .. " + Scroll_Lock", exec("shell-popup clipboard -- clipboard-menu"))
hl.bind(mainMod .. " + SHIFT + F", exec('smart-launch whatsapp-web "whatsapp-web"'))
hl.bind(mainMod .. " + O", exec("obsidian-launch"))
hl.bind(mainMod .. " + SHIFT + O", exec("smart-launch libreoffice libreoffice"))

-- Launchers
hl.bind(mainMod .. " + R", exec("vicinae toggle"))
hl.bind(mainMod .. " + SHIFT + D", exec("ide-picker"))
hl.bind(mainMod .. " + P", exec("smart-launch org.pwmt.zathura tool-picker"))
hl.bind(mainMod .. " + SHIFT + P", exec("tool-picker"))
hl.bind(mainMod .. " + CTRL + D", exec("db-picker"))
hl.bind(mainMod .. " + D", exec("desktop-toggle"))

-- Window Management
hl.bind(mainMod .. " + E", hl.dsp.layout("togglesplit"))
hl.bind(mainMod .. " + SHIFT + E", hl.dsp.layout("togglesplit"))
hl.bind(mainMod .. " + CTRL + E", hl.dsp.layout("togglesplit"))
hl.bind(mainMod .. " + T", hl.dsp.layout("togglesplit"))

hl.bind(mainMod .. " + left", hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up", hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down", hl.dsp.focus({ direction = "down" }))

hl.bind(mainMod .. " + H", hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + L", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + K", hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + J", hl.dsp.focus({ direction = "down" }))

hl.bind(mainMod .. " + SHIFT + H", hl.dsp.window.move({ direction = "left" }))
hl.bind(mainMod .. " + SHIFT + L", hl.dsp.window.move({ direction = "right" }))
hl.bind(mainMod .. " + SHIFT + K", hl.dsp.window.move({ direction = "up" }))
hl.bind(mainMod .. " + SHIFT + J", hl.dsp.window.move({ direction = "down" }))

hl.bind(mainMod .. " + comma", hl.dsp.focus({ monitor = "-1" }))
hl.bind(mainMod .. " + period", hl.dsp.focus({ monitor = "+1" }))
hl.bind(mainMod .. " + SHIFT + comma", hl.dsp.window.move({ monitor = "-1" }))
hl.bind(mainMod .. " + SHIFT + period", hl.dsp.window.move({ monitor = "+1" }))

-- Workspaces (1-5 handled by smart-launch, 6+ direct)
hl.bind(mainMod .. " + 6", exec('smart-launch chess-com "chess-com"'))
hl.bind(mainMod .. " + 7", hl.dsp.focus({ workspace = 8 }))
hl.bind(mainMod .. " + 8", hl.dsp.focus({ workspace = 9 }))
hl.bind(mainMod .. " + 9", hl.dsp.focus({ workspace = 10 }))
hl.bind(mainMod .. " + 0", hl.dsp.focus({ workspace = 11 }))

hl.bind(mainMod .. " + SHIFT + 1", hl.dsp.window.move({ workspace = 2 }))
-- SHIFT+2 reserved for nemo launcher above (workspace 3 is yazi's home)
-- SHIFT+3 reserved for the kitty launcher below (workspace 4 is kitty's smart-launch target)
hl.bind(mainMod .. " + SHIFT + 4", hl.dsp.window.move({ workspace = 5 }))
hl.bind(mainMod .. " + SHIFT + 5", hl.dsp.window.move({ workspace = 6 }))
hl.bind(mainMod .. " + SHIFT + 6", hl.dsp.window.move({ workspace = 10 }))
hl.bind(mainMod .. " + SHIFT + 7", hl.dsp.window.move({ workspace = 8 }))
hl.bind(mainMod .. " + SHIFT + 8", hl.dsp.window.move({ workspace = 9 }))
hl.bind(mainMod .. " + SHIFT + 9", hl.dsp.window.move({ workspace = 10 }))
hl.bind(mainMod .. " + SHIFT + 0", hl.dsp.window.move({ workspace = 11 }))

-- Media
hl.bind("XF86AudioNext", exec("mpc next"))
hl.bind("XF86AudioPlay", exec("mpc toggle"))
hl.bind("XF86AudioPrev", exec("mpc prev"))
hl.bind("XF86AudioMute", exec("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle && pkill -RTMIN+10 waybar"))
hl.bind("XF86AudioRaiseVolume", exec("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 4%+ && pkill -RTMIN+10 waybar"), { repeating = true, transparent = true })
hl.bind("XF86AudioLowerVolume", exec("wpctl set-volume @DEFAULT_AUDIO_SINK@ 4%- && pkill -RTMIN+10 waybar"), { repeating = true, transparent = true })

-- Soundboard -> virtual mic
hl.bind(mainMod .. " + B", exec("soundboard menu"))
hl.bind(mainMod .. " + SHIFT + B", exec("soundboard stop"))
-- Sound slots: SUPER+F4..F12 -> soundboard slot N (slot number = F-key)
hl.bind(mainMod .. " + F4", exec("soundboard slot 4 75"))

-- Utilities
hl.bind("Print", exec("capture shot-full"))
hl.bind("SHIFT + Print", exec("capture shot-region"))
hl.bind("ALT + Print", exec("capture shot-window"))
hl.bind(mainMod .. " + Print", exec("capture toggle"))
hl.bind(mainMod .. " + Home", exec("hyprlock"))
hl.bind(mainMod .. " + F12", exec("screenkey-toggle"))
hl.bind(mainMod .. " + G", exec("setbg"))
hl.bind(mainMod .. " + ALT + C", exec("cycle-audio-output"))
hl.bind(mainMod .. " + CTRL + SHIFT + 1", exec("window-to-corner top-left"))
hl.bind(mainMod .. " + CTRL + SHIFT + 2", exec("window-to-corner top-right"))
hl.bind(mainMod .. " + CTRL + SHIFT + 3", exec("window-to-corner bottom-left"))
hl.bind(mainMod .. " + CTRL + SHIFT + 4", exec("window-to-corner bottom-right"))

hl.bind(mainMod .. " + grave", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + S", hl.dsp.window.pin())
hl.bind(mainMod .. " + C", exec("scratchpad"))
hl.bind(mainMod .. " + SHIFT + C", exec("scratchpad-summon"))
hl.bind(mainMod .. " + BackSpace", exec([[sleep 0.6 && hyprctl dispatch 'hl.dsp.dpms({ action = "off" })']]))
hl.bind(mainMod .. " + Pause", exec("shell-popup power -- rofi-power-menu"))
hl.bind("CTRL + " .. mainMod .. " + Pause", exec("notify-send 'Power off in 15 seconds' && sleep 15 && systemctl poweroff"))
hl.bind(mainMod .. " + F1", exec("wpctl set-volume @DEFAULT_AUDIO_SINK@ 4%- && pkill -RTMIN+10 waybar"), { repeating = true, transparent = true })
hl.bind(mainMod .. " + F2", exec("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 4%+ && pkill -RTMIN+10 waybar"), { repeating = true, transparent = true })

hl.bind(mainMod .. " + CTRL + H", hl.dsp.window.resize({ x = -30, y = 0, relative = true }), { repeating = true })
hl.bind(mainMod .. " + CTRL + J", hl.dsp.window.resize({ x = 0, y = 30, relative = true }), { repeating = true })
hl.bind(mainMod .. " + CTRL + K", hl.dsp.window.resize({ x = 0, y = -30, relative = true }), { repeating = true })
hl.bind(mainMod .. " + CTRL + L", hl.dsp.window.resize({ x = 30, y = 0, relative = true }), { repeating = true })

hl.bind(mainMod .. " + SHIFT + A", hl.dsp.focus({ workspace = "e-1" }))
hl.bind(mainMod .. " + SHIFT + S", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + ALT + SHIFT + A", hl.dsp.window.move({ workspace = "e-1" }))
hl.bind(mainMod .. " + ALT + SHIFT + S", hl.dsp.window.move({ workspace = "e+1" }))

hl.bind(mainMod .. " + W", exec('smart-launch ncmpcpp "kitty --class ncmpcpp -o close_on_child_death=yes -e ncmpcpp"'))
hl.bind(mainMod .. " + ALT + W", exec("app-scope --name ncmpcpp-float -- kitty --class ncmpcpp-float -o close_on_child_death=yes -e ncmpcpp"))
hl.bind(mainMod .. " + SHIFT + R", exec("hyprctl reload"))
hl.bind(mainMod .. " + I", exec('smart-launch irssi "kitty --class irssi -e irssi"'))
hl.bind(mainMod .. " + ALT + P", exec("killall -SIGUSR1 waybar"))
hl.bind(mainMod .. " + ALT + SHIFT + P", exec("killall -SIGUSR1 waybar"))
hl.bind(mainMod .. " + End", exec("killall -SIGUSR1 waybar"))
hl.bind(mainMod .. " + SHIFT + 3", exec("app-scope -- kitty"))
hl.bind(mainMod .. " + ALT + 3", exec("app-scope --name tmux-float -- kitty --class tmux-float -o font_size=10"))
hl.bind(mainMod .. " + A", exec("db-picker"))
hl.bind(mainMod .. " + CTRL + P", exec("app-scope -- scrcpy-phone"))
hl.bind("CTRL + " .. mainMod .. " + F", function()
    hl.dispatch(hl.dsp.window.float({ action = "toggle" }))
    hl.dispatch(hl.dsp.window.resize({ x = 1920, y = 1080 }))
    hl.dispatch(hl.dsp.window.center())
end)

hl.bind(mainMod .. " + M", exec("shell-notif close-latest"))
hl.bind(mainMod .. " + SHIFT + N", exec("shell-popup notifications"))
hl.bind(mainMod .. " + SHIFT + M", exec("shell-notif clear"))
hl.bind(mainMod .. " + SHIFT + I", exec("shell-notif invoke-latest"))
hl.bind("CTRL + " .. mainMod .. " + M", exec("shell-notif dnd toggle"))

hl.bind(mainMod .. " + CTRL + Scroll_Lock", exec("screencap shot-region"))
hl.bind("CTRL + " .. mainMod .. " + Print", exec('wf-recorder -g "$(slurp)" -f /tmp/recording-$(date +%s).mp4'))

hl.bind(mainMod .. " + minus", exec("gap-adjust all minus"), { repeating = true })
hl.bind(mainMod .. " + equal", exec("gap-adjust all plus"), { repeating = true })
hl.bind(mainMod .. " + parenright", exec("gap-adjust all zero"))

-- Mode-dependent gaps (bspwm parity: all = global, local = active workspace)
hl.bind(mainMod .. " + SHIFT + G", hl.dsp.submap("gaps-all"))
hl.bind(mainMod .. " + CTRL + G", hl.dsp.submap("gaps-local"))

hl.define_submap("gaps-all", function()
    hl.bind("Z", exec("gap-adjust all zero"))
    hl.bind("Z", hl.dsp.submap("reset"))
    hl.bind("S", exec("gap-adjust all 100"))
    hl.bind("S", hl.dsp.submap("reset"))
    hl.bind("SHIFT + I", exec("gap-adjust all 40"))
    hl.bind("SHIFT + I", hl.dsp.submap("reset"))
    hl.bind("J", exec("gap-adjust all minus"), { repeating = true })
    hl.bind("K", exec("gap-adjust all plus"), { repeating = true })
    hl.bind("escape", hl.dsp.submap("reset"))
    hl.bind("return", hl.dsp.submap("reset"))
end)

hl.define_submap("gaps-local", function()
    hl.bind("Z", exec("gap-adjust local zero"))
    hl.bind("Z", hl.dsp.submap("reset"))
    hl.bind("S", exec("gap-adjust local 100"))
    hl.bind("S", hl.dsp.submap("reset"))
    hl.bind("SHIFT + I", exec("gap-adjust local 40"))
    hl.bind("SHIFT + I", hl.dsp.submap("reset"))
    hl.bind("J", exec("gap-adjust local minus"), { repeating = true })
    hl.bind("K", exec("gap-adjust local plus"), { repeating = true })
    hl.bind("escape", hl.dsp.submap("reset"))
    hl.bind("return", hl.dsp.submap("reset"))
end)

hl.bind(mainMod .. " + ALT + K", exec("opacity-adjust 0.05"), { repeating = true })
hl.bind(mainMod .. " + ALT + J", exec("opacity-adjust -0.05"), { repeating = true })
hl.bind("CTRL + " .. mainMod .. " + space", exec("opacity-adjust -0.05"), { repeating = true })
hl.bind("CTRL + " .. mainMod .. " + ALT + space", exec("opacity-adjust 0.05"), { repeating = true })
hl.bind(mainMod .. " + CTRL + bracketleft", exec("blur-adjust -1"), { repeating = true })
hl.bind(mainMod .. " + CTRL + bracketright", exec("blur-adjust +1"), { repeating = true })
hl.bind(mainMod .. " + CTRL + backslash", exec("blur-adjust toggle"))

hl.bind(mainMod .. " + ALT + G", exec("wallpaper-picker"))

hl.bind("ALT + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind("ALT + mouse:273", hl.dsp.window.resize(), { mouse = true })

hl.bind("mouse:276", exec("hid-wrapper --on"))
hl.bind("mouse:275", exec("hid-wrapper --off"))
hl.bind(mainMod .. " + mouse:276", exec("light toggle"))
hl.bind(mainMod .. " + mouse:275", exec("light-picker"))

-- ── Window Rules ─────────────────────────────────────────────

local function rule(name, match, effects)
    effects.name = name
    effects.match = match
    hl.window_rule(effects)
end

local opaque = "1.0 override 1.0 override"

rule("terminal-opaque", { class = "^(kitty|_yazi_|_zsh_|_aerc_|ncmpcpp|ncmpcpp-float|irssi|tmux-float)$" }, { opacity = opaque })
rule("firefox-rule", { class = "firefox" }, { workspace = "2", opacity = opaque })
rule("yazi-rule", { class = "_yazi_" }, { workspace = "3" })
rule("kitty-rule", { class = "_zsh_" }, { workspace = "4" })
rule("aerc-rule", { class = "_aerc_" }, { workspace = "5" })
rule("ranger-rule", { class = "ranger" }, { workspace = "3" })
rule("thunar-rule", { class = "Thunar" }, { workspace = "3" })
rule("aerc-rule-bare", { class = "aerc" }, { workspace = "5" })
rule("whatsapp-web-rule", { class = "whatsapp-web" }, { workspace = "7", opacity = opaque })
rule("satty-rule", { class = "^com\\.gabm\\.satty$" }, { opacity = opaque })
rule("chess-com-rule", { class = "chess-com" }, { workspace = "10" })
rule("telegram-rule", { class = "org.telegram.desktop" }, { workspace = "6" })
rule("telegram-beauty", { class = "^(org\\.telegram\\.desktop|Telegram)$" }, { opacity = "0.90 0.80" })
rule("pinta-rule", { class = "pinta" }, { workspace = "20" })
rule("gimp-rule", { class = "Gimp" }, { workspace = "20" })
rule("jetbrains-rule", { class = "^(jetbrains-.*)$" }, { workspace = "8" })
rule("code-rule", { class = "code" }, { workspace = "8" })
rule("slack-rule", { class = "Slack" }, { workspace = "9" })
rule("steam-app-rule", { class = "^(steam_app.*)$" }, { workspace = "9", center = true })
rule("minecraft-rule", { class = "^(Minecraft.*)$" }, { workspace = "9" })
rule("ragnarok-rule", { class = "^(ragexe\\.exe)$" }, { workspace = "9" })
rule("ragnarok-fullscreen", { class = "^(ragexe\\.exe)$", title = "^Ragnarok$" }, { fullscreen = true })
rule("mysql-rule", { class = "mysql-workbench" }, { workspace = "11" })
rule("mongodb-rule", { class = "MongoDB Compass" }, { workspace = "11" })
rule("beekeeper-rule", { class = "beekeeper-studio" }, { workspace = "11" })
rule("thunderbird-rule", { class = "thunderbird" }, { workspace = "12" })
rule("geary-rule", { class = "Geary" }, { workspace = "12" })
rule("postman-rule", { class = "Postman" }, { workspace = "13" })
rule("bruno-rule", { class = "bruno" }, { workspace = "13" })
rule("steam-rule", { class = "steam" }, { workspace = "15", center = true })
-- Steam's own HiDPI toast-position math is broken (toasts land mid-screen),
-- so anchor the notification toasts to the bottom-right corner ourselves.
rule("steam-toast-rule", { class = "steam", title = "^notificationtoasts_.*_desktop$" }, { float = true, move = "100%-w-16 100%-h-52" })
rule("lutris-rule", { class = "^([Ll]utris|net\\.lutris\\.Lutris)$" }, { workspace = "16" })
rule("vesktop-rule", { class = "vesktop" }, { workspace = "8" })
rule("weather-menu-float", { title = "^(weather-menu)$" }, { float = true, pin = true, size = "36% 60%", move = "100%-w-12 100%-h-52" })
rule("degenview-rule", { class = "^(DegenView|degenview|es\\.nico\\.degenview)$" }, { workspace = "18" })
rule("zathura-rule", { class = "^(org.pwmt.zathura|Zathura)$" }, { workspace = "19" })
rule("libreoffice-rule", { class = "^(libreoffice.*)$" }, { workspace = "21" })
rule("obs-rule", { class = "com.obsproject.Studio" }, { workspace = "23" })
rule("screenrecord-rule", { class = "simplescreenrecorder" }, { workspace = "23" })
rule("transmission-rule", { class = "transmission-gtk" }, { workspace = "26" })
rule("qbittorrent-rule", { class = "qBittorrent" }, { workspace = "26" })
rule("spotify-rule", { class = "^(Spotify|spotify)$" }, { workspace = "27" })
rule("cursor-rule", { class = "^(Cursor|cursor)$" }, { workspace = "28" })
rule("obsidian-rule", { initial_title = "^(.* - )?Obsidian.*$" }, { workspace = "41 silent" })
rule("golly-rule", { class = "^(golly|Golly)$" }, { workspace = "22" })

-- ── Floating & Specific Rules ──────────────────────────────

rule("fullscreen-no-steal", { workspace = "f[0]" }, { no_initial_focus = true })
rule("mpv-float", { class = "mpv" }, { float = true })
rule("galculator-float", { class = "galculator" }, { float = true })
rule("zenity-float", { class = "zenity" }, { float = true, pin = true })
rule("kmag-float", { class = "kmag" }, { float = true, pin = true, size = "400 300" })
rule("matplotlib-float", { class = "matplotlib" }, { float = true, pin = true })
rule("rebuild-float", { class = "rebuild" }, { float = true })
rule("tmux-float", { class = "tmux-float" }, { float = true })
rule("ncmpcpp-float", { class = "ncmpcpp-float" }, { float = true, pin = true })
rule("irssi-rule", { class = "irssi" }, { workspace = "9" })
