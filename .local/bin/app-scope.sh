#!/usr/bin/env bash
name=
if [ "${1:-}" = --name ]; then
    name=${2:-}
    shift 2
fi
[ "${1:-}" = -- ] && shift
if [ "$#" -eq 0 ]; then
    echo "usage: app-scope [--name NAME] [--] COMMAND [ARGS...]" >&2
    exit 2
fi

if [ -z "$name" ]; then
    for arg in "$@"; do
        case $arg in
            env | *=* | -*) continue ;;
        esac
        name=$arg
        break
    done
fi
name=${name##*/}
name=${name//xdg-/}
name=${name//[^A-Za-z0-9_.-]/_}
name=${name##_}
name=${name%%_}
name=${name:-app}

read -r cgroup </proc/self/cgroup
case $cgroup in
    */app-*-"$$".scope) exec "$@" ;;
esac

choom -n 0 -p $$ >/dev/null 2>&1 || :

bus=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/bus
if [ -S "$bus" ] && command -v systemd-run >/dev/null 2>&1; then
    exec systemd-run --user --scope --slice=app.slice --collect --quiet \
        --unit="app-$name-$$" -p ManagedOOMPreference=avoid -- env -- "$@"
fi
exec "$@"
