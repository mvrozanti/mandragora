[ -s "$HOME/.jabba/jabba.sh" ] && source "$HOME/.jabba/jabba.sh"
eval "$(fnm env --use-on-cd)"

_refresh_nix_env() {
  [[ -r /etc/zprofile ]] && . /etc/zprofile
  rehash
}
nrs() { mandragora-macos-switch "$@"; local r=$?; _refresh_nix_env; return $r }
nrc() { mandragora-macos-switch "$@"; local r=$?; _refresh_nix_env; return $r }
