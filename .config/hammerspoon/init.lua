local function decode(url)
  return (url:gsub("%%(%x%x)", function(h)
    return string.char(tonumber(h, 16))
  end))
end

local function dockApps()
  local ok, data = pcall(hs.plist.read, os.getenv("HOME") .. "/Library/Preferences/com.apple.dock.plist")
  if not ok or not data then
    return {}
  end
  local apps = {}
  for _, item in ipairs(data["persistent-apps"] or {}) do
    local tile = item["tile-data"] or {}
    local fd = tile["file-data"]
    if fd and fd["_CFURLString"] then
      local path = decode(fd["_CFURLString"]:gsub("^file://", "")):gsub("/$", "")
      apps[#apps + 1] = { path = path, bundle = tile["bundle-identifier"] }
    end
  end
  return apps
end

local function dockIndex(app, apps)
  local bundle, path = app:bundleID(), app:path()
  for i, entry in ipairs(apps) do
    if (bundle and entry.bundle == bundle) or (path and entry.path == path) then
      return i
    end
  end
end

local function truthy(value)
  return value == true or value == 1 or value == "1" or value == "YES" or value == "true"
end

local function isRegular(app)
  local path = app:path()
  local info = path and hs.application.infoForBundlePath(path)
  return info ~= nil and not truthy(info.LSUIElement) and not truthy(info.LSBackgroundOnly)
end

local function targetScreen()
  return hs.mouse.getCurrentScreen() or hs.screen.mainScreen()
end

local function sameScreen(a, b)
  return a ~= nil and b ~= nil and a:id() == b:id()
end

local function desktops(screen)
  local list = {}
  for _, id in ipairs(hs.spaces.spacesForScreen(screen) or {}) do
    if hs.spaces.spaceType(id) == "user" then
      list[#list + 1] = id
    end
  end
  return list
end

local function ensureDesktops(count, screen)
  for _ = 1, count do
    if #desktops(screen) >= count then
      return
    end
    hs.spaces.addSpaceToScreen(screen, true)
  end
end

local function occupiedSpaces()
  local used = {}
  for _, win in ipairs(hs.window.filter.default:getWindows()) do
    for _, space in ipairs(hs.spaces.windowSpaces(win) or {}) do
      used[space] = true
    end
  end
  return used
end

local function freeDesktop(from, screen)
  ensureDesktops(from, screen)
  local used, list = occupiedSpaces(), desktops(screen)
  for n = from, #list do
    if not used[list[n]] then
      return n
    end
  end
  ensureDesktops(#list + 1, screen)
  return #list + 1
end

local function desktopFor(app, screen)
  local apps = dockApps()
  local index = dockIndex(app, apps)
  if index then
    ensureDesktops(index, screen)
    return index
  end
  if isRegular(app) then
    return freeDesktop(#apps + 1, screen)
  end
end

local function whenModifiersReleased(action)
  hs.timer.waitUntil(function()
    local mods = hs.eventtap.checkKeyboardModifiers()
    return not (mods.cmd or mods.alt or mods.shift or mods.ctrl or mods.fn)
  end, action, 0.02)
end

local function whenShowing(space, screen, seconds, action)
  local deadline = hs.timer.secondsSinceEpoch() + seconds
  hs.timer.waitUntil(function()
    return hs.spaces.activeSpaceOnScreen(screen) == space or hs.timer.secondsSinceEpoch() > deadline
  end, action, 0.03)
end

local function goToDesktop(n, screen, after)
  local space = desktops(screen)[n]
  local function done()
    if after then
      after()
    end
  end
  if not space or hs.spaces.activeSpaceOnScreen(screen) == space then
    done()
    return
  end
  whenModifiersReleased(function()
    if n <= 9 and sameScreen(screen, hs.screen.primaryScreen()) then
      hs.eventtap.keyStroke({ "ctrl" }, tostring(n), 20000)
      whenShowing(space, screen, 0.8, function()
        if hs.spaces.activeSpaceOnScreen(screen) ~= space then
          hs.spaces.gotoSpace(space)
          whenShowing(space, screen, 1.5, done)
        else
          done()
        end
      end)
    else
      hs.spaces.gotoSpace(space)
      whenShowing(space, screen, 1.5, done)
    end
  end)
end

local function keepOnScreen(bundle, screen)
  local deadline = hs.timer.secondsSinceEpoch() + 5
  local function window()
    local app = bundle and hs.application.get(bundle)
    return app and app:focusedWindow()
  end
  hs.timer.waitUntil(function()
    return window() ~= nil or hs.timer.secondsSinceEpoch() > deadline
  end, function()
    local win = window()
    if win and not sameScreen(win:screen(), screen) then
      win:moveToScreen(screen)
      win:focus()
    end
  end, 0.05)
end

local function hasWindows(app)
  if #app:allWindows() > 0 then
    return true
  end
  for _, win in ipairs(hs.window.filter.default:getWindows()) do
    if win:application() == app then
      return true
    end
  end
  return false
end

local function openDockApp(i)
  local entry = dockApps()[i]
  if not entry then
    return
  end
  local running = entry.bundle and hs.application.get(entry.bundle)
  if running and hasWindows(running) then
    hs.application.launchOrFocus(entry.path)
    return
  end
  local screen = targetScreen()
  ensureDesktops(i, screen)
  print(string.format("desktop placement: cmd+%d %s -> %d on %s", i, entry.bundle or entry.path, i, screen:name()))
  goToDesktop(i, screen, function()
    hs.application.launchOrFocus(entry.path)
    keepOnScreen(entry.bundle, screen)
  end)
end

for i = 1, 9 do
  hs.hotkey.bind({ "cmd" }, tostring(i), function()
    local ok, err = pcall(openDockApp, i)
    if not ok then
      print("desktop placement: cmd+" .. i .. " error: " .. tostring(err))
      local entry = dockApps()[i]
      if entry then
        hs.application.launchOrFocus(entry.path)
      end
    end
  end)
end

configWatcher = hs.pathwatcher.new(os.getenv("HOME") .. "/.hammerspoon/", hs.reload)
configWatcher:start()

desktopPlacement = hs.application.watcher.new(function(_, event, app)
  if event ~= hs.application.watcher.launching or not app then
    return
  end
  local screen = targetScreen()
  local ok, n = pcall(desktopFor, app, screen)
  print(string.format("desktop placement: %s -> %s", app:bundleID() or "?", ok and tostring(n) or ("error: " .. tostring(n))))
  if ok and n then
    goToDesktop(n, screen, function()
      keepOnScreen(app:bundleID(), screen)
    end)
  end
end)
desktopPlacement:start()

local primary = hs.screen.primaryScreen()
local ok, err = pcall(ensureDesktops, #dockApps() + 1, primary)
print(string.format("desktop placement ready: %d screens, %d desktops on the primary, %d dock apps%s", #hs.screen.allScreens(), #desktops(primary), #dockApps(), ok and "" or (", error: " .. tostring(err))))
