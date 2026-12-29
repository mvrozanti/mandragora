#!/usr/bin/env bash

state_dir="$HOME/.tmux/resurrect"
state_file="$state_dir/claude-sessions.tsv"
mode="${1:-}"

save() {
  mkdir -p "$state_dir"
  : > "$state_file"
  for pane_id in $(tmux list-panes -a -F '#{pane_id}'); do
    tty="$(tmux display-message -t "$pane_id" -p '#{pane_tty}')"
    sess="$(tmux display-message -t "$pane_id" -p '#{session_name}')"
    win="$(tmux display-message -t "$pane_id" -p '#{window_index}')"
    idx="$(tmux display-message -t "$pane_id" -p '#{pane_index}')"
    cwd="$(tmux display-message -t "$pane_id" -p '#{pane_current_path}')"
    for p in $(pgrep -x claude); do
      [ "$(readlink "/proc/${p}/fd/0" 2>/dev/null)" = "$tty" ] || continue
      path="$(ls -l "/proc/${p}/fd/" 2>/dev/null | grep -oE '/tmp/claude-[0-9]+/[^ ]+' | head -n1)"
      if [ -n "$path" ]; then
        sid="$(basename "$(dirname "$path")")"
        project="$(basename "$(dirname "$(dirname "$path")")")"
        transcript="$HOME/.claude/projects/$project/$sid.jsonl"
      else
        sid="$(tr '\0' '\n' <"/proc/${p}/cmdline" 2>/dev/null | grep -A1 -x -- '--resume' | sed -n 2p)"
        [ -n "$sid" ] || continue
        transcript="$(ls "$HOME"/.claude/projects/*/"$sid".jsonl 2>/dev/null | head -n1)"
      fi
      [ -f "$transcript" ] || continue
      model="$(grep -oE '"model":"[^"]*"' "$transcript" | grep -v '<synthetic>' | tail -n1 | cut -d'"' -f4)"
      effort="$(grep -oE '"effort":"[^"]*"' "$transcript" | tail -n1 | cut -d'"' -f4)"
      case "$(tr '\0' '\n' <"/proc/${p}/environ" 2>/dev/null | sed -n 's/^ANTHROPIC_BASE_URL=//p')" in
        https://api.deepseek.com*) backend=deepseek ;;
        http://127.0.0.1:11434*) backend=muse ;;
        *) backend=claude ;;
      esac
      printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$sess" "$win" "$idx" "$cwd" "$sid" "$backend" "$model" "$effort" >> "$state_file"
      break
    done
  done
}

restore() {
  [ -f "$state_file" ] || return 0
  while IFS=$'\t' read -r sess win idx cwd sid backend model effort; do
    [ -n "${sess}${sid}" ] || continue
    case "$backend" in
      deepseek) launcher=claude-deepseek ;;
      muse) launcher=muse ;;
      *) launcher=claude ;;
    esac
    cmd="exec $launcher --resume '$sid'"
    [ "$backend" = claude ] && [ -n "$model" ] && cmd="$cmd --model '$model'"
    [ -n "$effort" ] && cmd="$cmd --effort '$effort'"
    tmux respawn-pane -k -t "${sess}:${win}.${idx}" -c "$cwd" "$cmd" 2>/dev/null
  done < "$state_file"
}

case "$mode" in
  save) save ;;
  restore) restore ;;
esac
