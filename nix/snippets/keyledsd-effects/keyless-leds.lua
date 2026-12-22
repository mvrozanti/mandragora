-- keyless-leds: reflect Caps Lock / Scroll Lock state on the keyboard's
-- dedicated indicator LEDs (the "modes" block). The `fill: black` base layer
-- blanks every LED, including those indicators, so they need re-lighting from
-- the kernel lock state. State is tracked from key events: every CAPSLOCK /
-- SCROLLLOCK press is a kernel-level toggle.
--
-- Colours are configurable via top-level `colorCapsLock` / `colorScrollLock`
-- (a hex or named colour); both default to white.

local colorCapsLock = tocolor(keyleds.config.colorCapsLock) or tocolor("ffffff")
local colorScrollLock = tocolor(keyleds.config.colorScrollLock) or tocolor("ffffff")
local transparent = tocolor("00000000")

local capsOn = false
local scrollOn = false

local buffer = RenderTarget:new()

local function redraw()
    buffer["CAPSLOCKLED"] = capsOn and colorCapsLock or transparent
    buffer["SCROLLLOCKLED"] = scrollOn and colorScrollLock or transparent
end

function onKeyEvent(key, isPress)
    if not isPress then return end
    if key.name == "CAPSLOCK" then
        capsOn = not capsOn
        redraw()
    elseif key.name == "SCROLLLOCK" then
        scrollOn = not scrollOn
        redraw()
    end
end

redraw()

function render(ms, target)
    target:blend(buffer)
end
