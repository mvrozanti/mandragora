#!/usr/bin/env python3
import json
import os
import sys

STATE = os.environ["FAKE_STATE"]


def load():
    with open(STATE) as handle:
        return json.load(handle)


def save(state):
    with open(STATE, "w") as handle:
        json.dump(state, handle)


def field(fmt, name):
    return f"%{{{name}}}" in fmt


def monitor_by_id(state, mid):
    return next(m for m in state["monitors"] if m["id"] == mid)


def workspace_monitor(state, ws):
    for mid, shown in state["monitor_workspaces"].items():
        if shown == ws:
            return mid
    assigned = state.get("assigned_workspaces", {})
    if ws in assigned:
        return assigned[ws]
    for m in state["monitors"]:
        if m["is_main"]:
            return m["id"]
    return state["monitors"][0]["id"]


def main():
    state = load()
    args = sys.argv[1:]
    state.setdefault("calls", []).append(args)
    out = ""

    if args[0] == "list-windows" and "--all" in args:
        fmt = args[args.index("--format") + 1]
        rows = []
        for wid, window in state["windows"].items():
            rows.append({
                name: window.get(name, "")
                for name in ("window-id", "workspace", "app-bundle-id", "app-bundle-path")
                if field(fmt, name)
            })
        out = json.dumps(rows)

    elif args[0] == "list-windows" and "--focused" in args:
        wid = state.get("focused_window")
        if not wid:
            save(state)
            sys.exit(1)
        out = state["windows"][wid]["window-id"]

    elif args[0] == "list-monitors":
        key = "mouse_monitor" if "--mouse" in args else "focused_monitor"
        mid = state[key]
        fmt = args[args.index("--format") + 1] if "--format" in args else ""
        if field(fmt, "monitor-name"):
            out = f"{mid} {monitor_by_id(state, mid)['name']}"
        else:
            out = mid

    elif args[0] == "move-node-to-workspace":
        wid = args[args.index("--window-id") + 1]
        ws = args[-1]
        if wid in state["windows"]:
            state["windows"][wid]["workspace"] = ws

    elif args[0] == "fullscreen":
        wid = args[args.index("--window-id") + 1]
        if wid in state["windows"]:
            state["windows"][wid]["fullscreen"] = args[1] == "on"

    elif args[0] == "focus" and "--window-id" in args:
        wid = args[args.index("--window-id") + 1]
        if wid in state["windows"]:
            state["focused_window"] = wid
            state["focused_monitor"] = workspace_monitor(state, state["windows"][wid]["workspace"])

    elif args[0] == "focus-monitor":
        state["focused_monitor"] = args[-1]

    elif args[0] in ("summon-workspace", "workspace"):
        ws = args[-1]
        state["monitor_workspaces"][state["focused_monitor"]] = ws
        state.setdefault("assigned_workspaces", {})[ws] = state["focused_monitor"]

    save(state)
    if out:
        sys.stdout.write(out + "\n")


main()
