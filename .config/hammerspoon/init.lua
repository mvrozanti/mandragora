local aerospace = "/run/current-system/sw/bin/aerospace"

local function aero(args)
  local out, ok = hs.execute(aerospace .. " " .. args)
  if ok then
    return out
  end
end

local function lines(text)
  local list = {}
  for line in (text or ""):gmatch("[^\n]+") do
    list[#list + 1] = line
  end
  return list
end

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

local function dockIndex(bundle, path, apps)
  for i, entry in ipairs(apps) do
    if (bundle and entry.bundle == bundle) or (path and entry.path == path) then
      return i
    end
  end
end

local function truthy(value)
  return value == true or value == 1 or value == "1" or value == "YES" or value == "true"
end

local function isRegular(path)
  local info = path and path ~= "" and hs.application.infoForBundlePath(path)
  return info ~= nil and info ~= false and not truthy(info.LSUIElement) and not truthy(info.LSBackgroundOnly)
end

local function windows()
  local list = {}
  local format = "'%{window-id}|%{workspace}|%{app-bundle-id}|%{app-bundle-path}'"
  for _, line in ipairs(lines(aero("list-windows --monitor all --format " .. format))) do
    local id, workspace, bundle, path = line:match("^(%d+)|([^|]*)|([^|]*)|(.*)$")
    if id then
      list[#list + 1] = { id = tonumber(id), workspace = workspace, bundle = bundle, path = path }
    end
  end
  return list
end

local function freeDesktop(from, all)
  local used = {}
  for _, win in ipairs(all) do
    used[win.workspace] = true
  end
  local n = from
  while used[tostring(n)] do
    n = n + 1
  end
  return n
end

local function desktopFor(bundle, path, apps, all)
  local index = dockIndex(bundle, path, apps)
  if index then
    return index
  end
  if isRegular(path) then
    return freeDesktop(#apps + 1, all)
  end
end

local pending, retries = {}, {}

local function expect(app, n)
  pending[app:pid()] = { desktop = n, deadline = hs.timer.secondsSinceEpoch() + 10 }
end

local function place(win, n, tries)
  local id = win:id()
  retries[id] = nil
  if aero(string.format("move-node-to-workspace --focus-follows-window --window-id %d %d", id, n)) then
    return
  end
  if tries > 0 then
    retries[id] = hs.timer.doAfter(0.1, function()
      place(win, n, tries - 1)
    end)
  else
    print(string.format("desktop placement: window %d never reached desktop %d", id, n))
  end
end

local function sortAll()
  local apps, all = dockApps(), windows()
  local assigned, nextFree = {}, #apps + 1
  for _, win in ipairs(all) do
    local key = win.bundle ~= "" and win.bundle or win.path
    local n = assigned[key] or dockIndex(win.bundle, win.path, apps)
    if not n and isRegular(win.path) then
      n, nextFree = nextFree, nextFree + 1
    end
    if n then
      assigned[key] = n
      aero(string.format("move-node-to-workspace --window-id %d %d", win.id, n))
    end
  end
  print(string.format("desktop placement: sorted %d windows", #all))
end

local function openDockDesktop(i)
  local entry = dockApps()[i]
  if not entry then
    aero("workspace " .. i)
    return
  end
  local occupied, appWindows = false, 0
  for _, win in ipairs(windows()) do
    if win.workspace == tostring(i) then
      occupied = true
    end
    if (entry.bundle and win.bundle == entry.bundle) or win.path == entry.path then
      appWindows = appWindows + 1
    end
  end
  if appWindows > 0 and not occupied then
    hs.application.launchOrFocus(entry.path)
    return
  end
  aero("workspace " .. i)
  if appWindows == 0 then
    local running = entry.bundle and hs.application.get(entry.bundle)
    if running then
      expect(running, i)
    end
    hs.application.launchOrFocus(entry.path)
  end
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

local function collapseMacDesktops(tries)
  local extra = false
  for _, screen in ipairs(hs.screen.allScreens()) do
    local list = desktops(screen)
    if #list > 1 then
      extra = true
      if hs.spaces.activeSpaceOnScreen(screen) ~= list[1] then
        hs.spaces.gotoSpace(list[1])
      else
        for n = #list, 2, -1 do
          hs.spaces.removeSpace(list[n], n == 2)
        end
      end
    end
  end
  if extra and tries > 0 then
    collapseTimer = hs.timer.doAfter(2, function()
      pcall(collapseMacDesktops, tries - 1)
    end)
  end
end

for i = 1, 9 do
  hs.hotkey.bind({ "cmd" }, tostring(i), function()
    local ok, err = pcall(openDockDesktop, i)
    if not ok then
      print("desktop placement: cmd+" .. i .. " error: " .. tostring(err))
    end
  end)
  hs.hotkey.bind({ "cmd", "alt" }, tostring(i), function()
    aero("move-node-to-workspace --focus-follows-window " .. i)
  end)
end

hs.urlevent.bind("sort-desktops", function()
  local ok, err = pcall(sortAll)
  if not ok then
    print("desktop placement: sort error: " .. tostring(err))
  end
end)

configWatcher = hs.pathwatcher.new(os.getenv("HOME") .. "/.hammerspoon/", hs.reload)
configWatcher:start()

desktopPlacement = hs.application.watcher.new(function(_, event, app)
  if event ~= hs.application.watcher.launching or not app then
    return
  end
  local ok, n = pcall(function()
    return desktopFor(app:bundleID(), app:path(), dockApps(), windows())
  end)
  print(string.format("desktop placement: %s -> %s", app:bundleID() or "?", ok and tostring(n) or ("error: " .. tostring(n))))
  if ok and n then
    expect(app, n)
    aero("workspace " .. n)
  end
end)
desktopPlacement:start()

hs.window.filter.default:subscribe(hs.window.filter.windowCreated, function(win)
  local app = win and win:application()
  local expected = app and pending[app:pid()]
  if not expected then
    return
  end
  pending[app:pid()] = nil
  if hs.timer.secondsSinceEpoch() <= expected.deadline then
    place(win, expected.desktop, 20)
  end
end)

pcall(collapseMacDesktops, 5)

print(string.format("desktop placement ready: %d dock apps, aerospace %s", #dockApps(), aero("list-workspaces --focused") and "running" or "not running"))
