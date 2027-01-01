"""Runs the real server, the page's own crypto code and the desktop reader against throwaway keys."""

import http.client
import http.server
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
READER = os.environ["GPG_INBOX"]
LIBRARY = os.environ["GPG_OPENPGP_JS"]
BROWSER = os.environ["GPG_BROWSER"]


def run(*args, stdin=b"", env=None, check=True):
    done = subprocess.run([str(a) for a in args], input=stdin, capture_output=True, env={**os.environ, **(env or {})}, timeout=180)
    if check and done.returncode:
        raise AssertionError(f"{args}: {done.stderr.decode()}")
    return done


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Keyring:
    def __init__(self, base, name):
        self.home = Path(base) / name
        self.home.mkdir(mode=0o700)
        self.gpg("--passphrase", "", "--quick-gen-key", name, "ed25519", "cert", "never")
        self.fingerprint = next(line.split(":")[9] for line in self.gpg("-K", "--with-colons").decode().splitlines() if line.startswith("fpr"))
        for algo, use in (("cv25519", "encr"), ("ed25519", "sign")):
            self.gpg("--passphrase", "", "--quick-add-key", self.fingerprint, algo, use, "never")
        self.public = self.home / "public.asc"
        self.public.write_bytes(self.gpg("--armor", "--export"))

    def gpg(self, *args, stdin=b""):
        return run("gpg", "--homedir", self.home, "--batch", "--pinentry-mode", "loopback", "--trust-model", "always", *args, stdin=stdin).stdout

    def stop(self):
        run("gpgconf", "--homedir", self.home, "--kill", "all", check=False)


class Desktop:
    def __init__(self):
        self.got = []
        self.port = free_port()
        self.server = None

    def start(self):
        got = self.got

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


class Site:
    def __init__(self, key, data, **env):
        self.port, self.data = free_port(), Path(data)
        self.env = {
            "GPG_DATA_DIR": str(data), "GPG_PUBKEY": str(key.public), "GPG_RATE_PER_MIN": "1000", "GPG_RATE_PER_DAY": "1000",
            "PYTHONDONTWRITEBYTECODE": "1", **env,
        }
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", str(self.port), "--log-level", "warning"],
            cwd=APP, env={**os.environ, **self.env},
        )
        for _ in range(100):
            try:
                self.ask("GET", "/healthz")
                return
            except OSError:
                time.sleep(0.1)
        raise AssertionError("the server did not start")

    def ask(self, method, path, body=None, headers=None, owner=False):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request(method, path, body, {**(headers or {}), **({"Remote-User": "m"} if owner else {})})
        r = c.getresponse()
        text = r.read().decode()
        c.close()
        return r.status, r.headers, text

    def leave(self, armored, **headers):
        return self.ask("POST", "/inbox", armored, {"Content-Type": "text/plain", **headers})

    def messages(self):
        return json.loads(self.ask("GET", "/api/messages", owner=True)[2])

    def stop(self):
        self.process.terminate()
        self.process.wait(10)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.mine, cls.other = (Keyring(cls.tmp.name, n) for n in ("mine", "other"))
        cls.addClassCleanup(cls.mine.stop)
        cls.addClassCleanup(cls.other.stop)

    def site(self, **env):
        data = tempfile.mkdtemp(dir=self.tmp.name)
        site = Site(self.mine, data, **env)
        self.addCleanup(site.stop)
        return site

    def page(self, verb, stdin, key=None):
        return run("node", APP / "tests" / "page.cjs", LIBRARY, APP / "static" / "pgp-page.js", key or self.mine.public, verb, stdin=stdin).stdout.decode()

    def seal(self, text="hello", **more):
        return self.page("seal", json.dumps({"message": text, **more}).encode())

    def check(self, signed, key=None):
        return json.loads(self.page("check", signed, key))

    def reader(self, site, *args, keyring=None, check=True):
        remote = f"env GPG_DATA_DIR={site.env['GPG_DATA_DIR']} GPG_PUBKEY={site.env['GPG_PUBKEY']} {sys.executable} {APP}/admin.py"
        return run(READER, *args, env={"GPG_INBOX_REMOTE": remote, "GNUPGHOME": str((keyring or self.mine).home)}, check=check)


class Letters(Base):
    def test_a_letter_goes_from_the_page_to_the_desktop(self):
        site = self.site()
        self.assertEqual(site.leave(self.seal("olá, this is private", name="Ana", reply="ana on the phone"))[0], 200)
        self.assertEqual([m["read_at"] for m in site.messages()], [None])
        shown = self.reader(site).stdout.decode()
        for part in ("From: Ana", "Reply to: ana on the phone", "olá, this is private"):
            self.assertIn(part, shown)
        self.assertIsNotNone(site.messages()[0]["read_at"])
        self.assertIn("nothing unread", self.reader(site).stdout.decode())
        self.reader(site, "rm", "1")
        self.assertEqual(site.messages(), [])

    def test_any_text_comes_back_except_for_blank_edges(self):
        limit = int(self.page("limit", b""))
        for text in ("a", "ação, naïve, 日本語, עברית, 🔐👩‍👩‍👧", "two\nlines\n\n  and spaces  \n", "-----BEGIN PGP MESSAGE-----\n- dashes", "From: not me\n\nReply to: nobody", "tab\t\x00zero", "é" * (limit // 2)):
            with self.subTest(text[:20]):
                self.assertEqual(self.mine.gpg("-d", stdin=self.seal(text).encode()).decode(), text.strip() + "\n")

    def test_gpg_on_a_terminal_can_leave_one_too(self):
        site = self.site()
        sent = self.mine.gpg("-ear", self.mine.fingerprint, stdin=b"from a shell")
        self.assertEqual(site.leave(sent, **{"Content-Type": "application/x-www-form-urlencoded"})[0], 200)
        self.assertEqual(site.leave(self.mine.gpg("-eaR", self.mine.fingerprint, stdin=b"hidden recipient"))[0], 200)
        self.assertIn("hidden recipient", self.reader(site).stdout.decode())

    def test_the_letter_cannot_drive_the_terminal(self):
        site = self.site()
        site.leave(self.seal("before\x1b]0;owned\x07\x9b2Jafter"))
        self.assertFalse(set(b"\x1b\x07") & set(self.reader(site).stdout))

    def test_only_ciphertext_size_and_time_are_kept(self):
        site = self.site()
        site.leave(self.seal("secret text", name="Ana Lúcia"), **{"X-Forwarded-For": "203.0.113.9"})
        with sqlite3.connect(site.data / "inbox.db") as c:
            names = {r[1] for r in c.execute("PRAGMA table_info(messages)")}
            row = repr(c.execute("SELECT * FROM messages").fetchall())
        self.assertEqual(names, {"id", "received_at", "size", "armored", "read_at", "recipients", "notified"})
        # Each holds a character base64 lacks: a bare "Ana" turns up in it by chance.
        for private in ("Ana Lúcia", "secret text", "203.0.113.9"):
            self.assertNotIn(private, row)

    def test_a_letter_to_another_key_is_refused(self):
        site = self.site()
        status, _, why = site.leave(self.other.gpg("-ear", self.other.fingerprint, stdin=b"lost"))
        self.assertEqual(status, 400)
        self.assertIn(self.mine.fingerprint, why)
        self.assertEqual(site.messages(), [])

    def test_junk_is_refused_and_never_an_error(self):
        site = self.site()
        armor = "-----BEGIN PGP MESSAGE-----\n\n%s\n-----END PGP MESSAGE-----"
        for junk in ("", "hi", armor % "", armor % "not base64!", armor % "AAAA", armor % "hQ==", armor % "wcBM"):
            self.assertEqual(site.leave(junk)[0], 400, junk)
        for body in ("[]", "{", '"x"', "{}", '{"ciphertext": 5}'):
            self.assertEqual(site.leave(body, **{"Content-Type": "application/json"})[0], 400, body)

    def test_the_longest_letter_the_page_allows_fits(self):
        self.assertEqual(self.site().leave(self.page("fill", b""))[0], 200)

    def test_a_huge_upload_is_cut_off_early(self):
        site = self.site()
        sent = 0
        with socket.create_connection(("127.0.0.1", site.port), timeout=20) as s:
            s.sendall(b"POST /inbox HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n")
            try:
                for sent in range(1, 61):
                    s.sendall(b"100000\r\n" + b"x" * 0x100000 + b"\r\n")
                s.sendall(b"0\r\n\r\n")
                self.assertIn(b"413", s.recv(100))
            except OSError:
                pass
        memory = int(re.search(r"VmHWM:\s+(\d+)", Path(f"/proc/{site.process.pid}/status").read_text())[1])
        self.assertLess(memory, 120_000)

    def test_a_full_inbox_keeps_what_is_unread(self):
        site = self.site(GPG_MAX_MESSAGES="2")
        for _ in range(2):
            self.assertEqual(site.leave(self.seal())[0], 200)
        self.assertEqual(site.leave(self.seal())[0], 507)
        self.assertEqual([m["id"] for m in site.messages()], [2, 1])
        site.ask("POST", "/api/messages/2/read", owner=True)
        self.assertEqual(site.leave(self.seal())[0], 200)
        self.assertEqual(len(site.messages()), 2)
        self.assertIn(1, [m["id"] for m in site.messages()])

    def test_an_old_inbox_is_carried_over(self):
        data = Path(tempfile.mkdtemp(dir=self.tmp.name))
        lost = self.other.gpg("-ear", self.other.fingerprint, stdin=b"lost").decode()
        with sqlite3.connect(data / "inbox.db") as c:
            c.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, received_at TEXT NOT NULL, from_name TEXT, size INTEGER NOT NULL, ip_hash TEXT, armored TEXT NOT NULL, read_at TEXT)")
            c.execute("INSERT INTO messages VALUES (1, '2026-07-25T02:08:09Z', '', 500, 'abc', ?, NULL)", (lost,))
        site = Site(self.mine, data)
        self.addCleanup(site.stop)
        (old,) = site.messages()
        self.assertFalse(old["openable"])
        self.assertEqual(len(old["recipients"]), 1)
        told = self.reader(site, check=False)
        self.assertEqual(told.returncode, 1)
        self.assertIn("a key you no longer use", told.stdout.decode())


class Visitor(Base):
    def test_what_is_typed_in_the_form_opens_on_the_desktop(self):
        site = self.site()
        message = "Olá! 🔐 This is private.\n\n-- second paragraph, 100% \"quoted\" <b>text</b>"
        signed = self.mine.gpg("--clearsign", stdin=b"I wrote this\n").decode()
        asked = {"sizes": [[2304, 1180], [1280, 800], [1000, 900], [384, 830]], "message": message, "name": "Ana Lúcia", "reply": "ana on the phone", "signed": signed}
        seen = json.loads(run("node", APP / "tests" / "browser.mjs", BROWSER, f"http://127.0.0.1:{site.port}/", stdin=json.dumps(asked).encode()).stdout)
        self.assertEqual(seen["problems"], [])

        stored = json.loads(site.ask("GET", "/api/messages/1", owner=True)[2])["armored"]
        self.assertEqual(seen["sealed"].strip(), stored.strip())
        self.assertNotIn("Ana Lúcia", stored)
        opened = self.mine.gpg("-d", stdin=stored.encode()).decode()
        self.assertEqual(opened, f"From: Ana Lúcia\nReply to: ana on the phone\n\n{message}\n")
        shown = self.reader(site).stdout.decode()
        for part in ("From: Ana Lúcia", "Reply to: ana on the phone", *message.split("\n")):
            self.assertIn(part, shown)

        self.assertEqual((seen["verdict"], seen["signedText"].strip()), ("I signed this", "I wrote this"))
        for width, size in seen["sizes"].items():
            self.assertEqual(size, {"sideways": 0, "unseen": []}, f"{width} pixels wide")


    def test_a_browser_that_dies_or_hangs_is_named_as_the_problem(self):
        asked = json.dumps({"sizes": [], "message": "", "name": "", "reply": "", "signed": ""}).encode()
        for does, told in (("sys.exit('no such library')", "no such library"), ("time.sleep(60)", "not done after 2 s")):
            browser = Path(tempfile.mkdtemp(dir=self.tmp.name)) / "browser"
            browser.write_text(f"#!{sys.executable}\nimport sys, time\n{does}\n")
            browser.chmod(0o755)
            seen = json.loads(run("node", APP / "tests" / "browser.mjs", browser, "about:blank", stdin=asked, env={"GPG_BROWSER_SECONDS": "2"}).stdout)
            self.assertEqual(len(seen["problems"]), 1)
            self.assertIn(told, seen["problems"][0])


class Notices(Base):
    def wait(self, test, seconds=15):
        end = time.time() + seconds
        while time.time() < end and not test():
            time.sleep(0.05)
        self.assertTrue(test())

    def test_it_says_so_even_when_the_desktop_was_asleep(self):
        desktop = Desktop()
        self.addCleanup(desktop.stop)
        site = self.site(GPG_NOTIFY_URL=f"http://127.0.0.1:{desktop.port}/", GPG_NOTIFY_GAP="0.2")
        for _ in range(3):
            site.leave(self.seal("private words"))
        time.sleep(0.5)
        desktop.start()
        self.wait(lambda: desktop.got)
        time.sleep(1)
        self.assertEqual([n["title"] for n in desktop.got], ["3 new encrypted messages"])
        self.assertNotIn("private words", json.dumps(desktop.got))
        site.leave(self.seal())
        self.wait(lambda: len(desktop.got) == 2)


class Signatures(Base):
    def test_my_signature_and_only_mine(self):
        for how in ("--clearsign", "-as"):
            mine = self.mine.gpg(how, stdin=b"I wrote this\n")
            good = self.check(mine)
            self.assertEqual((good["state"], good["text"].strip()), ("valid", "I wrote this"))
            self.assertEqual(self.check(self.other.gpg(how, stdin=b"I wrote this\n"))["state"], "other")
        changed = self.mine.gpg("--clearsign", stdin=b"pay 10\n").replace(b"pay 10", b"pay 99")
        self.assertEqual(self.check(changed)["state"], "invalid")
        self.assertEqual(self.check(b"just text")["state"], "unsigned")

    def test_added_text_is_never_shown_as_signed(self):
        """CVE-2025-47934: the page checks a real signed text but is handed a second one, in a compressed packet."""
        signed = self.mine.gpg("--compress-algo", "none", "-s", stdin=b"real")
        text = b"b\0" + bytes(4) + b"forged"
        literal = b"\xcb" + bytes([len(text)]) + text
        compressed = b"\xc8" + bytes([1 + len(literal)]) + b"\0" + literal
        for glued in (signed + compressed, compressed + signed, signed + literal, literal + signed):
            armored = self.mine.gpg("--enarmor", stdin=glued).replace(b"PGP ARMORED FILE", b"PGP MESSAGE")
            self.assertNotIn("forged", self.check(armored).get("text", ""))


class Pages(Base):
    def test_the_page_shows_the_fingerprint_of_the_key_it_serves(self):
        site = self.site()
        _, headers, page = site.ask("GET", "/", headers={"Accept": "text/html"})
        self.assertEqual(re.search(r'id="fingerprint"[^>]*>([^<]+)<', page)[1].replace(" ", ""), self.mine.fingerprint)
        self.assertNotIn("{{", page)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Vary"], "Accept")
        for path in ("/", "/pubkey.asc"):
            self.assertEqual(site.ask("GET", path, headers={"Accept": "*/*"})[2], self.mine.public.read_text())
            self.assertEqual(site.ask("HEAD", path)[0], 200)

    def test_everything_the_pages_load_exists(self):
        site = self.site()
        for path, owner in (("/", False), ("/messages", True)):
            page = site.ask("GET", path, headers={"Accept": "text/html"}, owner=owner)[2]
            for asset in re.findall(r'(?:src|href)="(/static/[^"]+|/pubkey.asc)"', page):
                self.assertEqual(site.ask("GET", asset)[0], 200, asset)

    def test_the_inbox_needs_the_owner(self):
        site = self.site()
        for method, path in (("GET", "/messages"), ("GET", "/api/messages"), ("GET", "/api/messages/1"), ("POST", "/api/messages/1/read"), ("DELETE", "/api/messages/1")):
            self.assertEqual(site.ask(method, path)[0], 401, path)

    def test_the_published_key_can_sign_and_encrypt(self):
        uses = json.loads(self.page("uses", b"", APP / "static" / "pubkey.asc"))
        self.assertEqual(set(uses), {"sign", "encrypt"})


if __name__ == "__main__":
    unittest.main()
