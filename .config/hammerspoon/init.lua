local function decode(url)
  return url:gsub("%%(%x%x)", function(h)
    return string.char(tonumber(h, 16))
  end)
end

local function dockApps()
  local ok, data = pcall(hs.plist.read, os.getenv("HOME") .. "/Library/Preferences/com.apple.dock.plist")
  if not ok then
    return {}
  end
  local apps = {}
  for _, item in ipairs(data["persistent-apps"] or {}) do
    local fd = (item["tile-data"] or {})["file-data"]
    if fd and fd["_CFURLString"] then
      apps[#apps + 1] = decode(fd["_CFURLString"]:gsub("^file://", ""))
    end
  end
  return apps
end

local apps = dockApps()
for i = 1, 9 do
  hs.hotkey.bind({ "cmd" }, tostring(i), function()
    if apps[i] then
      hs.application.launchOrFocus(apps[i])
    end
  end)
end
