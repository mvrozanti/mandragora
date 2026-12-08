state=$(hyprctl activewindow -j | jq -r .floating)
if [ "$state" = "false" ]; then
  hyprctl dispatch 'hl.dsp.window.float({ action = "toggle" })'
  hyprctl dispatch 'hl.dsp.window.resize({ x = 1400, y = 800 })'
  hyprctl dispatch 'hl.dsp.window.center()'
else
  hyprctl dispatch 'hl.dsp.window.float({ action = "toggle" })'
fi
