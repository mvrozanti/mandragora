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
    if tile["bundle-identifier"] ~= "com.apple.finder" then
      local fd = tile["file-data"]
      if fd and fd["_CFURLString"] then
        local path = decode(fd["_CFURLString"]:gsub("^file://", "")):gsub("/$", "")
        apps[#apps + 1] = { path = path, bundle = tile["bundle-identifier"] }
      end
    end
  end
  return apps
end

local function maximizeWhenItAppears(bundle)
  local deadline = hs.timer.secondsSinceEpoch() + 10
  hs.timer.waitUntil(function()
    local app = bundle and hs.application.get(bundle)
    local win = app and app:mainWindow()
    return win ~= nil or hs.timer.secondsSinceEpoch() > deadline
  end, function()
    local app = bundle and hs.application.get(bundle)
    local win = app and app:mainWindow()
    local screen = win and win:screen()
    if win and screen then
      win:setFrame(screen:frame())
      win:focus()
    end
  end, 0.05)
end

local function openDockApp(i)
  local entry = dockApps()[i]
  if not entry then
    return
  end
  local app = entry.bundle and hs.application.get(entry.bundle)
  if app and #app:allWindows() > 0 then
    hs.application.launchOrFocus(entry.path)
  else
    hs.application.launchOrFocus(entry.path)
    maximizeWhenItAppears(entry.bundle)
  end
end

for i = 1, 9 do
  hs.hotkey.bind({ "cmd" }, tostring(i), function()
    local ok, err = pcall(openDockApp, i)
    if not ok then
      print("cmd+" .. i .. " error: " .. tostring(err))
    end
  end)
end

configWatcher = hs.pathwatcher.new(os.getenv("HOME") .. "/.hammerspoon/", hs.reload)
configWatcher:start()
