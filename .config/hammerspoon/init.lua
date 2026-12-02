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

configWatcher = hs.pathwatcher.new(os.getenv("HOME") .. "/.hammerspoon/", hs.reload)
configWatcher:start()

pcall(collapseMacDesktops, 5)
