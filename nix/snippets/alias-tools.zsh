# aa / sa — quick alias helpers (loaded on every host: desktop, wsl, macos, vps).
#
# aa <name> <command...>  append an alias to the persistent local file and
#                         activate it in the current shell immediately.
# sa <name>               print the current definition of an alias or function.
#
# The local file is an override layer on top of the Nix-declared aliases: use it
# for throwaway aliases; anything worth keeping belongs in Nix (user/zsh.nix).

_AA_ALIASES="$HOME/.config/zsh/aliases.local.zsh"
mkdir -p "${_AA_ALIASES:h}" 2>/dev/null
[[ -r "$_AA_ALIASES" ]] && source "$_AA_ALIASES"

aa() {
  [[ -z "$1" || -z "$2" ]] && { print -u2 "usage: aa <name> <command...>"; return 1; }
  local cmd="${(j: :)@:2}"
  print -r -- "alias $1=${(q)cmd}" >> "$_AA_ALIASES"
  source "$_AA_ALIASES"
}

sa() {
  [[ -z "$1" ]] && { print -u2 "usage: sa <name>"; return 1; }
  if alias "$1" >/dev/null 2>&1; then
    alias "$1"
  elif whence -f "$1" >/dev/null 2>&1; then
    whence -f "$1"
  else
    print -u2 "sa: $1: not an alias or function"
    return 1
  fi
}
