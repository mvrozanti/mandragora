import asyncio
import os
import random
import shlex
import signal
import socket
import subprocess
import sys
import time

LISTEN_FD = 3
LISTEN_FDS = int(os.environ.get("LISTEN_FDS", "0") or "0")

UPSTREAM_ADDR = os.environ.get("UPSTREAM_ADDR", "127.0.0.1")
# "auto", or a range like 28093-28100 when a firewall rule has to name the ports. A free
# one is picked on every start and written over @UPSTREAM_PORT@ in the child's arguments
# and environment. One fixed port is refused: another program can have it.
UPSTREAM_PORT = os.environ.get("UPSTREAM_PORT", "auto")
PORT_MARK = "@UPSTREAM_PORT@"
IDLE_TIMEOUT = float(os.environ.get("IDLE_TIMEOUT", "900"))
STARTUP_TIMEOUT = float(os.environ.get("STARTUP_TIMEOUT", "180"))
BUSY_CHECK = shlex.split(os.environ.get("BUSY_CHECK", ""))


def free_port(wanted):
    low, dash, high = wanted.partition("-")
    if wanted == "auto":
        candidates = [0]
    elif dash and int(low) < int(high):
        candidates = random.sample(range(int(low), int(high) + 1), int(high) - int(low) + 1)
    else:
        sys.exit(f'UPSTREAM_PORT is {wanted}: use "auto" or a range, another program can have a single port')
    for port in candidates:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("", port))
            except OSError:
                continue
            return sock.getsockname()[1]
    sys.exit(f"other programs hold every port in {wanted}, so the service could not start")


def listening_sockets(port):
    found = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(table) as file:
                rows = [line.split() for line in file.readlines()[1:]]
        except OSError:
            continue
        for row in rows:
            if row[3] == "0A" and int(row[1].rsplit(":", 1)[1], 16) == port:
                found.add(f"socket:[{row[9]}]")
    return found


def process_tree(root):
    children = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat") as file:
                parent = int(file.read().rpartition(")")[2].split()[1])
        except OSError:
            continue
        children.setdefault(parent, []).append(int(pid))
    tree = [root]
    for pid in tree:
        tree.extend(children.get(pid, []))
    return tree


def holds_any(pid, sockets):
    try:
        fds = os.listdir(f"/proc/{pid}/fd")
    except OSError:
        return False
    for fd in fds:
        try:
            if os.readlink(f"/proc/{pid}/fd/{fd}") in sockets:
                return True
        except OSError:
            continue
    return False


class IdleSupervisor:
    def __init__(self):
        self.child = None
        self.port = free_port(UPSTREAM_PORT)
        self.last_activity = time.monotonic()
        self.exit_code = 0

    def start_child(self):
        port = str(self.port)
        self.child = subprocess.Popen(
            [arg.replace(PORT_MARK, port) for arg in sys.argv[1:]],
            env={
                **{k: v.replace(PORT_MARK, port) for k, v in os.environ.items()},
                "UPSTREAM_PORT": port,
            },
        )

    def busy(self):
        if not BUSY_CHECK:
            return False
        probe = subprocess.run(
            BUSY_CHECK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        return probe.returncode == 0

    def child_alive(self):
        return self.child is not None and self.child.poll() is None

    # Connecting proves only that someone listens. On 2026-12-31 that was another
    # program, and it was handed the screenshots meant for the OCR service.
    def child_listens(self):
        sockets = listening_sockets(self.port)
        return bool(sockets) and any(
            holds_any(pid, sockets) for pid in process_tree(self.child.pid)
        )

    def report_early_exit(self):
        if listening_sockets(self.port):
            print(
                f"port {self.port} is held by another program, so the service could not start",
                file=sys.stderr,
            )

    def stop_child(self):
        if self.child is None or self.child.poll() is not None:
            return
        self.child.terminate()
        try:
            self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()

    async def wait_ready(self):
        deadline = time.monotonic() + STARTUP_TIMEOUT
        while time.monotonic() < deadline:
            if not self.child_alive():
                self.report_early_exit()
                self.exit_code = self.child.returncode or 1
                return False
            if self.child_listens():
                return True
            await asyncio.sleep(0.2)
        self.exit_code = 1
        return False

    async def copy(self, reader, writer):
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                self.last_activity = time.monotonic()
                writer.write(data)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            pass

    async def proxy(self, client_reader, client_writer):
        self.last_activity = time.monotonic()
        # Once the child is dead its port is anyone's.
        if not self.child_alive():
            client_writer.close()
            return
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(
                UPSTREAM_ADDR, self.port
            )
        except OSError:
            client_writer.close()
            return
        try:
            upstream_to_client = asyncio.create_task(
                self.copy(upstream_reader, client_writer)
            )
            client_to_upstream = asyncio.create_task(
                self.copy(client_reader, upstream_writer)
            )
            await asyncio.wait(
                {upstream_to_client, client_to_upstream},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in (upstream_to_client, client_to_upstream):
                task.cancel()
        finally:
            for writer in (client_writer, upstream_writer):
                try:
                    writer.close()
                except OSError:
                    pass


async def run():
    if len(sys.argv) < 2:
        return 2
    if LISTEN_FDS < 1:
        return 0

    supervisor = IdleSupervisor()
    supervisor.start_child()
    if not await supervisor.wait_ready():
        supervisor.stop_child()
        return supervisor.exit_code

    loop = asyncio.get_running_loop()
    listen_sock = socket.socket(fileno=LISTEN_FD)
    listen_sock.setblocking(False)
    server = await asyncio.start_server(supervisor.proxy, sock=listen_sock)

    stop = asyncio.Event()

    def request_stop():
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, request_stop)

    async def watchdog():
        while True:
            await asyncio.sleep(5)
            if not supervisor.child_alive():
                supervisor.exit_code = supervisor.child.returncode or 1
                stop.set()
                return
            if time.monotonic() - supervisor.last_activity > IDLE_TIMEOUT:
                if supervisor.busy():
                    supervisor.last_activity = time.monotonic()
                    continue
                supervisor.exit_code = 0
                stop.set()
                return

    watcher = asyncio.create_task(watchdog())
    await stop.wait()

    watcher.cancel()
    server.close()
    await server.wait_closed()
    supervisor.stop_child()
    return supervisor.exit_code


def main():
    sys.exit(asyncio.run(run()))


if __name__ == "__main__":
    main()
