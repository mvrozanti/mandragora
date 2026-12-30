import fcntl
import importlib.util
import multiprocessing
import os
import pathlib
import pty
import random
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest

HERE = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("mtop", HERE / "mtop.py")
mtop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mtop)
MIB = mtop.MIB


def row(mem, cpu=0, disk=0, up=60):
    return {"mem": mem * MIB, "cpu": cpu, "disk": disk, "up": up}


def crowd(seed, count=200):
    """Many programs, a few of them huge, with every kind of name."""
    rng = random.Random(seed)
    words = ["key", "board", "scanner", "daemon", "x86", "portal", "a", "Worker", "ultimate"]
    table = {"x86_64-linux-gnu-a-very-long-launcher-service-name": row(700)}
    for i in range(count):
        name = rng.choice("-_. ").join(rng.sample(words, rng.randint(1, 5))) + str(i)
        table[name] = row(rng.paretovariate(0.7) * 5, rng.random() * 9, rng.random() * 1e8)
    return table


def screen(view, table, w=100, h=30):
    canvas = mtop.Canvas(w, h)
    view.draw(canvas, table)
    return canvas.text()


class Names(unittest.TestCase):
    def test_programs_get_the_name_a_person_would_use(self):
        store = "/nix/store/mfjrns80sivaah74kkc0gndd4s8xq6ll-"
        cases = [
            ([store + "python3-3.14.10-env/bin/python3", "keyboard_scan.py", "--fast"], "keyboard_scan"),
            ([store + "firefox-162.0.1/bin/firefox", "-P", "x"], "firefox"),
            ([store + "firefox-162.0.1/lib/firefox/firefox -contentproc -isForBrowser /a/browser 8 tab"], "firefox"),
            (["java", "-Xmx3g", "-jar", "/srv/chess-lens-0.0.1.jar"], "chess-lens"),
            (["java", "--add-opens", "java.base/sun.nio.ch=ALL-UNNAMED", "org.gradle.launcher.GradleDaemon"], "GradleDaemon"),
            (["java", "@/tmp/classpath123txt", "worker.org.gradle.GradleWorkerMain"], "GradleWorkerMain"),
            (["node", "/home/u/claude-hud/0.1.0/dist/index.js"], "claude-hud"),
            (["bash", "/etc/bin/watcher.sh"], "watcher"),
            (["python3", "/nix/store/zzcd9ni65bkm05gwzf903yqhs032raza-meme-src/server.py"], "meme"),
            (["python3", "/home/u/lenia-experiments/serve.py", "--port", "1"], "lenia-experiments"),
            (["bash", "-lc", "long command | with pipes"], "bash"),
            (["python3", "-m", "http.server"], "http.server"),
            (["-zsh"], "zsh"),
            (["nginx: worker process"], "nginx"),
            (["C:\\windows\\system32\\winedevice.exe"], "winedevice"),
            (["/proc/self/exe --type=zygote"], "slack"),
            ([""], "comm"),
            ([], "comm"),
        ]
        for argv, want in cases:
            self.assertEqual(mtop.program_name(argv, "comm", lambda: "/opt/slack/slack"), want, argv)

    # Three services were one program called "store", and a shell was "gjs".
    def test_a_script_without_a_name_goes_by_its_service(self):
        store = "/nix/store/z8pgc2waaqc50xdhxc4jsalw9xfbwgwh-"
        unnamed = [
            ["python3", store + "app.py"],
            ["python3", "-P", store + "source/server.py"],
            ["node", "server.mjs"],
            ["gjs", "-m", "/run/user/1000/dmFyIF-ags.js"],
            ["bash", "-lc", "python3 pipeline.py run"],
        ]
        linux = mtop.Linux()
        for argv in unnamed + [["python3", "/home/u/stt-core/main.py"]]:
            linux.argv = lambda pid, argv=argv: argv
            linux.service = lambda pid: "the-service"
            want = "the-service" if argv in unnamed else "stt-core"
            self.assertEqual(linux.name("1", "comm"), want, argv)
            linux.service = lambda pid: None
            self.assertNotIn(linux.name("1", "comm"), ("store", "source", "the-service"), argv)

    def test_a_command_line_shows_no_passwords(self):
        store = "/nix/store/mfjrns80sivaah74kkc0gndd4s8xq6ll-"
        for line, want in (
            (store + "bitcoind/bin/bitcoind -server -rpcauth=m:5f$7a -par=1", "bitcoind/bin/bitcoind -server -rpcauth=*** -par=1"),
            ("curl --api-key abc --password=x y", "curl --api-key *** --password=*** y"),
            ("java -Xmx3g -jar /srv/a.jar", "java -Xmx3g -jar /srv/a.jar"),
        ):
            self.assertEqual(mtop.command(line), want)

    def test_a_title_cannot_carry_escape_codes(self):
        name = mtop.program_name(["/bin/evil\033]0;owned\007\033[2J日本"], "x")
        self.assertTrue(name.isprintable() and name.isascii(), name)


class Totals(unittest.TestCase):
    def test_processes_add_up_and_shared_memory_counts_once(self):
        names = {("1", 0, "a"): "app", ("2", 0, "a"): "app", ("3", 0, "b"): "root"}
        before = (0.0, {("1", 0, "a"): (1.0, 100, 10, 50, 5)})
        after = (2.0, {
            ("1", 0, "a"): (3.0, 300, 10, 50, 7),
            ("2", 0, "a"): (0.0, 40, 20, 50, 1),
            ("3", 0, "b"): (0.0, None, 1, 0, 9),
        })
        table = mtop.programs(names, before, after)
        self.assertEqual(table["app"]["mem"], 80)
        self.assertEqual(table["app"]["up"], 7)
        self.assertAlmostEqual(table["app"]["cpu"], 100 / mtop.CPUS)
        self.assertAlmostEqual(table["app"]["disk"], 120)
        self.assertEqual(mtop.show("disk", table["root"]), "?")

    @unittest.skipUnless(sys.platform == "linux", "reads /proc")
    def test_this_very_process_is_found(self):
        self.assertIn("test_mtop", mtop.Machine().table())

    @unittest.skipUnless(sys.platform == "linux", "reads /proc")
    def test_a_worker_process_counts_as_the_program_that_started_it(self):
        worker = multiprocessing.get_context("spawn").Process(target=time.sleep, args=(60,))
        worker.start()
        try:
            self.assertEqual(mtop.Linux().name(str(worker.pid), "python3"), "test_mtop")
        finally:
            worker.kill()
            worker.join()


class Map(unittest.TestCase):
    SIZES = ((40, 10), (60, 24), (84, 20), (100, 30), (160, 45), (296, 70))

    def test_names_are_whole_and_arrows_reach_every_program(self):
        for seed in range(3):
            table = crowd(seed)
            for w, h in self.SIZES:
                view, seen = mtop.View(table), set()
                screen(view, table, w, h)
                for _ in range(len(table)):
                    view.key("down", table)
                    text = screen(view, table, w, h)
                    picked = view.picked
                    seen.add(picked)
                    above = "\n".join(text[:-1])
                    list_w = w if w < 84 else min(w // 2, max(map(len, table)) + mtop.NUMBERS)
                    whole = all(part in above for part in re.findall(r"[^-_. ]+", picked))
                    self.assertTrue(whole or all(part in above for part in mtop.list_rows(picked, list_w)),
                                    (w, h, picked))
                self.assertEqual(seen, set(table), (w, h))

    # 2026-12-29: "it says this at the very bottom. why"
    def test_nothing_is_picked_until_an_arrow_is_pressed(self):
        table, view = {"big": row(900), "small": row(100)}, mtop.View({})
        self.assertNotIn("big", screen(view, table)[-1])
        view.key("down", table)
        self.assertRegex(screen(view, table)[-1], "^big +mem 900M")
        view.key("down", table)
        self.assertRegex(screen(view, table)[-1], "^small +mem 100M")

    def picked(self, view, table, *pressed):
        for key in pressed:
            view.key(key, table)
        screen(view, table)
        return view.picked

    def test_vim_keys_move_through_the_programs(self):
        table = {f"p{i:02}": row(5000 // (i + 1)) for i in range(40)}
        view = mtop.View(table)
        screen(view, table)
        for pressed, want in (
            ("j", "p00"), ("j", "p01"), ("k", "p00"), ("k", "p39"), ("j", "p00"),
            ("\x04", "p10"), ("\x04", "p20"), ("\x15", "p10"), ("G", "p39"), ("\x04", "p39"),
            ("gg", "p00"), ("\x15", "p00"), ("lh", "p00"), (["pgdn"], "p10"), (["esc"], None), ("G", "p39"),
        ):
            self.assertEqual(self.picked(view, table, *pressed), want, pressed)

    def test_search_finds_a_program_by_name(self):
        table = {"firefox": row(900), "fireplace": row(500), "quake": row(300), "Campfire": row(200)}
        view = mtop.View(table)
        screen(view, table)
        self.assertEqual(self.picked(view, table, "j", *"/fire"), "firefox")
        self.assertTrue(screen(view, table)[-1].startswith("/fire"))
        self.assertEqual(self.picked(view, table, "\n", "n"), "fireplace")
        self.assertEqual(self.picked(view, table, "n"), "Campfire")
        self.assertEqual(self.picked(view, table, "n"), "firefox")
        self.assertEqual(self.picked(view, table, "N"), "Campfire")
        # In here q, m and space are letters, not commands.
        for key in "/q m":
            self.assertFalse(view.key(key, table))
        self.assertIn("nothing is called that", screen(view, table)[-1])
        self.assertEqual(self.picked(view, table, "\x7f", "\x7f"), "quake")
        self.assertEqual(self.picked(view, table, "esc"), "Campfire")
        self.assertTrue(view.key("q", table))

    def test_keys_arrive_whole(self):
        for sent, want in (
            (b"j\033[Bq", ["j", "down", "q"]), (b"\033", ["esc"]), (b"\033OA", ["up"]), (b"\033[5~", ["pgup"]),
            (b"\033[1;5C\033[15~", []), (b"/a\n", ["/", "a", "\n"]), (b"\x04", ["\x04"]), (b"\033[Hx", ["home", "x"]),
        ):
            self.assertEqual(list(mtop.keys(sent)), want, sent)

    def test_every_key_is_in_the_help(self):
        view = mtop.View({"a": row(9)})
        for w, h in self.SIZES[1:]:
            view.key("?", {})
            text = "\n".join(screen(view, {}, w, h))
            for key in ("j k", "g G", "^d ^u", "/", "n N", "enter", "m c d", "space", "esc", "?", "q"):
                self.assertRegex(text, rf"(?m)^{re.escape(key)} +\w", (w, h))
            self.assertFalse(view.key("q", {}))

    def test_a_block_that_cannot_hold_its_name_is_refused(self):
        self.assertIsNone(mtop.block_text("keyboard_scanner", "10G", "", 8, 9))
        self.assertIsNone(mtop.block_text("keyboard_scanner", "10G", "+1.0G", 12, 3))
        self.assertIsNotNone(mtop.block_text("keyboard_scanner", "10G", "+1.0G", 12, 4))

    def test_blocks_tile_the_map_without_overlap(self):
        items = [(str(i), v) for i, v in enumerate((900, 160, 130, 80, 79, 50, 9))]
        cells = [(i, j) for _, _, x, y, w, h in mtop.squarify(items, 0, 0, 70, 20)
                 for i in range(x, x + w) for j in range(y, y + h)]
        self.assertEqual(len(cells), 70 * 20)
        self.assertEqual(len(set(cells)), 70 * 20)

    def test_changes_since_it_was_opened(self):
        old = {"grew": row(100), "shrank": row(500), "same": row(300), "died": row(90)}
        new = {"grew": row(400), "shrank": row(200), "same": row(301), "born": row(80)}
        view = mtop.View(old)
        text = "\n".join(screen(view, new, 120, 30))
        for want in ("+300M", "-300M", "stopped", "new"):
            self.assertIn(want, text)
        view.key(" ", new)
        text = "\n".join(screen(view, new, 120, 30))
        for gone in ("+300M", "-300M", "stopped", "new"):
            self.assertNotIn(gone, text)

    def test_every_size_and_column_draws(self):
        tables = [crowd(1), crowd(2, 3), {"idle": row(0)}, {}]
        for w, h in self.SIZES:
            for table in tables:
                view = mtop.View(crowd(3))
                for key in "mcd m\033x":
                    view.key(key, table)
                    self.assertEqual({len(line) for line in screen(view, table, w, h)}, {w})

    def test_the_hint_never_runs_into_the_list(self):
        for w in range(40, 200):
            view = mtop.View(crowd(1))
            first = screen(view, crowd(1), w, 24)[0]
            self.assertRegex(first, r"Memory  CPU  Disk +\+.* since 0s( ago)?(, space resets)? *(\d+ smaller .*)?$", w)

    def test_similar_blocks_do_not_trade_places(self):
        view = mtop.View({})
        screen(view, {"a": row(100), "b": row(95)})
        screen(view, {"a": row(95), "b": row(100)})
        self.assertEqual(view.order, ["a", "b"])
        screen(view, {"a": row(50), "b": row(100)})
        self.assertEqual(view.order, ["b", "a"])


VICTIM = """
import subprocess, sys, time
if len(sys.argv) < 2:
    subprocess.Popen([sys.executable, __file__, "child"])
time.sleep(60)
"""


@unittest.skipUnless(sys.platform == "linux", "reads /proc")
class Ending(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.script = pathlib.Path(folder.name, "zz_victim.py")
        self.script.write_text(VICTIM)

    def start(self):
        victim = subprocess.Popen([sys.executable, str(self.script)], cwd=self.script.parent, start_new_session=True)
        self.addCleanup(victim.wait)
        self.addCleanup(self.kill_all, victim.pid)
        return victim

    @staticmethod
    def kill_all(pid):
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def page(self, processes):
        for _ in range(100):
            machine = mtop.Machine()
            if sum(len(copy.keys) for copy in machine.copies("zz_victim")) == processes:
                return mtop.Details(machine, "zz_victim")
            time.sleep(0.05)
        self.fail("the test programs did not start")

    def look(self, page, w=100, h=30):
        page.machine.table()
        canvas = mtop.Canvas(w, h)
        page.draw(canvas, {"zz_victim": row(20)})
        return "\n".join(canvas.text())

    def test_the_screen_says_what_it_is_and_draws_at_every_size(self):
        victim = self.start()
        page = self.page(2)
        text = self.look(page)
        for want in ("zz_victim", str(self.script), str(self.script.parent), "> test_mtop", "x ask it", "X force"):
            self.assertIn(want, text)
        page.key("x")
        self.assertIn(f"Ask zz_victim ({victim.pid}) to quit?", self.look(page))
        for w, h in Map.SIZES:
            self.assertIn("y yes", self.look(page, w, h))
        page.key("n")
        for w, h in Map.SIZES:
            self.assertRegex(self.look(page, w, h), r"X force.*esc")

    def test_nothing_ends_without_a_yes(self):
        victim, page = self.start(), self.page(2)
        for keys in ("xn", "Xq", "xx", "X\n", "y"):
            for key in keys:
                self.assertTrue(page.key(key))
            self.assertIsNone(page.asking)
        time.sleep(0.2)
        self.assertIsNone(victim.poll())
        self.assertFalse(page.key("q"))

    def test_ask_reaches_the_first_process_and_force_reaches_all(self):
        victim, page = self.start(), self.page(2)
        for key in "xy":
            page.key(key)
        self.assertEqual(victim.wait(5), -signal.SIGTERM)
        self.assertIn("It has ended.", self.look(page))
        self.assertIn("child", self.look(page))
        victim = self.start()
        page = self.page(3)
        page.at = next(copy.key for copy in page.copies if len(copy.keys) == 2)
        for key in "Xy":
            page.key(key)
        self.assertEqual(victim.wait(5), -signal.SIGKILL)
        self.page(1)

    def test_only_the_picked_copy_ends(self):
        victims = [self.start(), self.start()]
        page = self.page(4)
        page.panes = {str(victims[0].pid): "work:3 the one"}
        text = self.look(page)
        self.assertIn("2 separate copies", text)
        self.assertRegex(text, rf"{victims[0].pid} .* tmux work:3 the one")
        self.assertRegex(text, rf"{victims[1].pid} .* {self.script.parent}")
        page.copies.reverse()
        self.assertEqual(page.copy(), page.copies[-1])
        page.copies.reverse()
        page.key("G")
        last = page.copies[-1].key[0]
        for key in "xy":
            page.key(key)
        ended, spared = sorted(victims, key=lambda victim: str(victim.pid) != last)
        self.assertEqual(ended.wait(5), -signal.SIGTERM)
        self.assertIsNone(spared.poll())

    def test_a_reused_process_number_is_left_alone(self):
        victim, page = self.start(), self.page(2)
        (pid, started, comm), keys, mem, up = page.copies[0]
        old = mtop.Copy((pid, started - 1, comm), [(pid, started - 1, comm)], mem, up)
        for force in (False, True):
            self.assertIsNone(page.machine.end(old, force))
        time.sleep(0.2)
        self.assertIsNone(victim.poll())

    def test_the_question_names_what_else_would_end(self):
        page = self.page_of_this_test()
        page.key("x")
        self.assertIn("zz_victim", page.asking[0])
        self.assertIn("This mtop runs inside it.", page.asking[0])

    def page_of_this_test(self):
        self.start()
        self.page(2)
        return mtop.Details(mtop.Machine(), "test_mtop")

    def test_stopping_a_service_goes_through_systemd(self):
        self.start()
        page, asked = self.page(2), []
        service = {"name": "zz", "unit": "zz.service", "mine": True, "path": "/zz.service", "Restart": "always",
                   "MainPID": page.copies[0].key[0], "Description": "A test service"}
        page.machine.system.about = lambda pid: {"uid": os.geteuid(), "service": service}
        self.addCleanup(setattr, mtop, "systemctl", mtop.systemctl)
        mtop.systemctl = lambda mine, *args: asked.append((mine, args)) or (False, "Access denied\nmore")
        page.key("x")
        self.assertIn("Its service will start it again", page.asking[0])
        page.key("n")
        self.assertIn("A test service", self.look(page))
        for key in "sn":
            page.key(key)
        self.assertEqual(asked, [])
        for key in "sy":
            page.key(key)
        self.assertEqual(asked, [(True, ("stop", "--no-block", "--", "zz.service"))])
        self.assertIn("Access denied", self.look(page))


class OnAMac(unittest.TestCase):
    PS = {
        ("pid", "rss", "time", "etime", "comm"): [
            "    1  20480   3:10.50 05-02:03:04 /sbin/launchd",
            "  501 512000 120:00.25    01:02:03 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "  502 256000   0:09.00       00:31 /Applications/Google Chrome.app/Contents/Frameworks/G.framework/Helpers/Google Chrome Helper.app/Contents/MacOS/Google Chrome Helper",
            "  503 100000   0:01.00       00:30 /nix/store/x/Python.app/Contents/MacOS/Python",
            "  504   4096   0:00.10       00:30 -zsh",
            "  505  50000   0:01.00       00:20 /nix/store/x/Python.app/Contents/MacOS/Python",
            "garbage",
        ],
        ("pid", "ppid", "args"): [
            "    1     0 /sbin/launchd",
            "  503     1 /nix/store/x/Python.app/Contents/MacOS/Python /Users/u/scan_all.py --fast",
            "  504     1 -zsh",
            "  505   503 /nix/store/x/Python.app/Contents/MacOS/Python -c from multiprocessing.spawn import spawn_main; spawn_main(pipe_handle=7)",
        ],
    }

    def table(self, usage):
        mac = mtop.Mac()
        mac.ps = lambda *columns: self.PS[columns]
        mac.usage = usage
        return mtop.programs(mac.names, mac.sample(), mac.sample())

    def test_ps_output_becomes_programs(self):
        table = self.table(lambda pid: None)
        self.assertEqual(set(table), {"launchd", "Google Chrome", "scan_all", "zsh"})
        self.assertEqual(table["Google Chrome"]["mem"], 768000 * 1024)
        self.assertEqual(table["scan_all"]["mem"], 150000 * 1024)
        self.assertEqual(mtop.show("up", table["Google Chrome"]), "1h")
        self.assertEqual(mtop.show("disk", table["launchd"]), "?")

    def test_libproc_numbers_win_over_ps(self):
        table = self.table(lambda pid: (7 * MIB, 0) if pid in ("503", "505") else None)
        self.assertEqual(table["scan_all"]["mem"], 14 * MIB)
        self.assertEqual(mtop.show("disk", table["scan_all"]), "-")

    def test_clocks(self):
        for text, want in (("0:09.50", 9.5), ("120:00.25", 7200.25), ("01:02:03", 3723), ("3-04:05:06", 273906)):
            self.assertAlmostEqual(mtop.seconds(text), want)


@unittest.skipUnless(sys.platform == "linux", "drives the real screen")
class Terminal(unittest.TestCase):
    def read(self, fd, wanted, limit=10):
        out, end = "", time.monotonic() + limit
        while time.monotonic() < end and wanted not in out:
            if select.select([fd], [], [], 0.2)[0]:
                try:
                    out += os.read(fd, 65536).decode(errors="replace")
                except OSError:
                    break
        self.assertIn(wanted, out)
        return out

    def test_keys_resize_and_quit(self):
        pid, fd = pty.fork()
        if pid == 0:
            os.execv(sys.executable, [sys.executable, str(HERE / "mtop.py")])
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 150, 0, 0))
        self.read(fd, "space resets")
        os.write(fd, b"/test_mt\n\n")
        self.read(fd, "esc back")
        os.write(fd, b"q")
        self.read(fd, "space resets")
        os.write(fd, b"c\033[B\033OB")
        self.read(fd, "\033[1;4mC")
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 5, 20, 0, 0))
        self.read(fd, "Too small for a map", limit=1)
        os.write(fd, b"q")
        self.read(fd, "\033[?25h\033[?1049l")
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
