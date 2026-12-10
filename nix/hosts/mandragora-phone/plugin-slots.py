"""plugin-slots manager.

Runs every private flake found under ~/.local/state/plugin-slots/ (each a
symlink or directory with a flake.nix) on its own tailnet port, and serves a
registry the phone app polls for the list. The plugin flake themselves are
user state, not part of this repo — the repo only knows the generic slot
directory and the registry contract.
"""

import json
import os
import signal
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SLOTS_DIR = os.getenv("PLUGIN_SLOTS_DIR", "/home/m/.local/state/plugin-slots")
REGISTRY_PORT = int(os.getenv("PLUGIN_REGISTRY_PORT", "6690"))
BASE_PORT = int(os.getenv("PLUGIN_BASE_PORT", "6691"))
SPACING = int(os.getenv("PLUGIN_SPACING", "10"))
BIND = os.getenv("PLUGIN_BIND", "0.0.0.0")

REGISTRY = []  # [{"name": str, "port": int}] — filled at startup, read-only after
CHILDREN = []


def discover():
    out = []
    try:
        names = sorted(os.listdir(SLOTS_DIR))
    except OSError:
        return out
    for name in names:
        path = os.path.join(SLOTS_DIR, name)
        if not (os.path.islink(path) or os.path.isdir(path)):
            continue
        if not os.path.isfile(os.path.join(path, "flake.nix")):
            continue
        out.append((name, os.path.realpath(path)))
    return out


def stop_children(_signum, _frame):
    for proc in CHILDREN:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    sys.exit(0)


class Handler(BaseHTTPRequestHandler):
    server_version = "plugin-slots/1"

    def log_message(self, format, *args):  # noqa: A002
        pass

    def do_GET(self):
        if self.path != "/api/plugins":
            self.send_error(404)
            return
        body = json.dumps(REGISTRY).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    global REGISTRY
    signal.signal(signal.SIGTERM, stop_children)
    signal.signal(signal.SIGINT, stop_children)

    ports = {}
    for i, (name, path) in enumerate(discover()):
        port = BASE_PORT + i * SPACING
        env = dict(os.environ, PLUGIN_PORT=str(port))
        proc = subprocess.Popen(
            ["nix", "run", "--no-write-lock-file", path],
            env=env,
            start_new_session=True,
        )
        CHILDREN.append(proc)
        ports[name] = port
        print(f"[plugin-slots] {name} -> {BIND}:{port} (pid {proc.pid})", flush=True)

    REGISTRY = [{"name": name, "port": port} for name, port in sorted(ports.items())]
    httpd = ThreadingHTTPServer((BIND, REGISTRY_PORT), Handler)
    print(f"[plugin-slots] registry on {BIND}:{REGISTRY_PORT} {REGISTRY}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
