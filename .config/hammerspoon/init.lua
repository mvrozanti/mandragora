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

local function desktops()
  local list = {}
  for _, id in ipairs(hs.spaces.spacesForScreen(hs.screen.mainScreen()) or {}) do
    if hs.spaces.spaceType(id) == "user" then
      list[#list + 1] = id
    end
  end
  return list
end

local function ensureDesktops(count)
  for _ = 1, count do
    if #desktops() >= count then
      return
    end
    hs.spaces.addSpaceToScreen(hs.screen.mainScreen(), true)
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

local function freeDesktop(from)
  ensureDesktops(from)
  local used, list = occupiedSpaces(), desktops()
  for n = from, #list do
    if not used[list[n]] then
      return n
    end
  end
  ensureDesktops(#list + 1)
  return #list + 1
end

local function desktopFor(app)
  local apps = dockApps()
  local index = dockIndex(app, apps)
  if index then
    ensureDesktops(index)
    return index
  end
  if isRegular(app) then
    return freeDesktop(#apps + 1)
  end
end

local function whenModifiersReleased(action)
  hs.timer.waitUntil(function()
    local mods = hs.eventtap.checkKeyboardModifiers()
    return not (mods.cmd or mods.alt or mods.shift or mods.ctrl or mods.fn)
  end, action, 0.02)
end

local function whenOnSpace(space, action)
  local deadline = hs.timer.secondsSinceEpoch() + 1.5
  hs.timer.waitUntil(function()
    return hs.spaces.focusedSpace() == space or hs.timer.secondsSinceEpoch() > deadline
  end, action, 0.03)
end

local function goToDesktop(n, after)
  local space = desktops()[n]
  if not space or space == hs.spaces.focusedSpace() then
    if after then
      after()
    end
    return
  end
  whenModifiersReleased(function()
    if n <= 9 then
      hs.eventtap.keyStroke({ "ctrl" }, tostring(n), 20000)
    else
      hs.spaces.gotoSpace(space)
    end
    if after then
      whenOnSpace(space, after)
    end
  end)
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
  ensureDesktops(i)
  print(string.format("desktop placement: cmd+%d %s -> %d", i, entry.bundle or entry.path, i))
  goToDesktop(i, function()
    hs.application.launchOrFocus(entry.path)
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
  local ok, n = pcall(desktopFor, app)
  print(string.format("desktop placement: %s -> %s", app:bundleID() or "?", ok and tostring(n) or ("error: " .. tostring(n))))
  if ok and n then
    goToDesktop(n)
  end
end)
desktopPlacement:start()

local ok, err = pcall(ensureDesktops, #dockApps() + 1)
print(string.format("desktop placement ready: %d desktops, %d dock apps%s", #desktops(), #dockApps(), ok and "" or (", error: " .. tostring(err))))
