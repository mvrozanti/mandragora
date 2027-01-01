"""Publishing the vault never asks its owner to do anything.

Usage: test_vault_publish.py <mandragora-vault>

Runs the real tool on a made-up vault with a stand-in model, website and
notify-send. A claim that only mentions something private must not stop a
publish. A real one must stop it, tell whoever ran the command how to fix it,
and raise no desktop notice. At the end it puts the old behaviour back in a copy
of the tool and demands that the same cases fail.
"""

import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading

MODEL = """#!{python}
import json, os, pathlib, sys
system = sys.argv[sys.argv.index("--system-prompt") + 1]
plan = json.loads(pathlib.Path(os.environ["PLAN"]).read_text())
text = sys.stdin.read()
judge = "first reviewer" in system
if judge and plan.get("judge") == "down":
    sys.exit("no connection")
if judge:
    claims = range(1, text.count("Claim ") + 1)
    print(json.dumps({{"claims": [{{"claim": n, "shown": plan["judge"]}} for n in claims]}}))
else:
    print("Here it is:", json.dumps({{"hold": plan.get("hold", [])}}))
"""


class Site(http.server.BaseHTTPRequestHandler):
    status = 200

    def do_GET(self):
        self.send_response(self.status)
        self.end_headers()

    def log_message(self, *_):
        pass


class Vault:
    def __init__(self, tool, probe):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.vault = self.root / "vault"
        self.bin = self.root / "bin"
        for d in (self.vault / "programs", self.bin, self.root / "home"):
            d.mkdir(parents=True)
        self.tool = tool
        self.plan = self.root / "plan.json"
        self.notices = self.root / "notices"
        self.deploys = self.root / "deploys"
        self.script("claude", MODEL.format(python=sys.executable))
        self.script("notify-send", f'#!{self.sh()}\necho "$@" >> {self.notices}\n')
        self.script("deploy", f'#!{self.sh()}\nls -R "$VAULT" > {self.deploys}\n')
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.root / "home"), "XDG_STATE_HOME": str(self.root / "state"),
            "MANDRAGORA_VAULT": str(self.vault), "MANDRAGORA_VAULT_DEPLOY": str(self.bin / "deploy"), "MANDRAGORA_VAULT_PROBE": probe,
            "MANDRAGORA_AGENT": "test", "PLAN": str(self.plan), "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        self.git("init", "-q", "-b", "master")
        for n in range(20):
            self.write(f"note {n}", "\n".join(f"line {i} of note {n}" for i in range(30)))
        self.commit()
        self.git("update-ref", "refs/heads/published", "HEAD")

    @staticmethod
    def sh():
        return subprocess.run(["sh", "-c", "command -v sh"], capture_output=True, text=True, check=True).stdout.strip()

    def script(self, name, text):
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.vault), *args], env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def write(self, name, body):
        (self.vault / "programs" / f"{name}.md").write_text(f"---\ntype: program\nera: multi-host\ntags: [x]\n---\n\n# {name}\n\n{body}\n")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "docs: x")

    def publish(self, **plan):
        self.plan.write_text(json.dumps(plan))
        for f in (self.notices, self.deploys):
            f.unlink(missing_ok=True)
        done = subprocess.run([self.tool, "publish"], env=self.env, capture_output=True, text=True, timeout=60)
        return {
            "code": done.returncode, "said": done.stdout + done.stderr, "deployed": self.deploys.exists(),
            "live": self.git("rev-parse", "published") == self.git("rev-parse", "HEAD"),
            "notices": self.notices.read_text() if self.notices.exists() else "",
        }

    def vault_commit(self, name, body, **plan):
        self.plan.write_text(json.dumps(plan))
        self.write(name, body)
        path = f"programs/{name}.md"
        done = subprocess.run([self.tool, "commit", "-m", "docs(programs): note", path],
                              env=self.env, capture_output=True, text=True, timeout=60)
        committed = self.git("status", "--porcelain", "--", path).strip() == ""
        return {"code": done.returncode, "said": done.stdout + done.stderr, "committed": committed}


def claim(reason, file="programs/new.md"):
    return [{"file": file, "excerpt": "the old key was ***", "reason": reason}]


def run(tool, probe):
    wrong = []

    def expect(what, got, published, notice=False, says=()):
        problems = []
        if (got["live"] and got["deployed"]) != published:
            problems.append("was published" if got["live"] else "was not published")
        if bool(got["notices"]) != notice:
            problems.append(f"raised the desktop notice: {got['notices'].strip()}" if got["notices"] else "raised no desktop notice")
        problems += [f"did not say {s!r}" for s in says if s not in got["said"]]
        if problems:
            wrong.append(f"{what}: {'; '.join(problems)}\n{got['said'].strip()}")

    def expect_commit(what, got, committed, says=()):
        problems = []
        if got["committed"] != committed:
            problems.append("was committed" if got["committed"] else "was not committed")
        problems += [f"did not say {s!r}" for s in says if s not in got["said"]]
        if problems:
            wrong.append(f"{what}: {'; '.join(problems)}\n{got['said'].strip()}")

    v = Vault(tool, probe)
    v.write("new", "The old key is lost.\nIt was replaced in January.\nNobody can use it.")
    v.commit()
    expect("the second reviewer is unreachable", v.publish(hold=claim("key"), judge="down"), published=False)
    fix = ("Fix this yourself", "programs/new.md", "mandragora-vault publish")
    expect("a real leak", v.publish(hold=claim("key"), judge="hunter2"), published=False, says=fix)
    expect("the same leak again", v.publish(hold=claim("key"), judge="hunter2"), published=False, says=fix)
    expect("a mere mention", v.publish(hold=claim("key"), judge=""), published=True)

    v.write("new", "A token: ghp_" + "a1B2" * 9 + "\nin a note\nby mistake")
    v.commit()
    expect("a token no model noticed", v.publish(judge=""), published=False, says=("programs/new.md",))
    v.write("new", "A token was here\nand is gone\nfrom this note")
    v.git("add", "-A")
    v.git("commit", "-q", "--amend", "-m", "docs: x")
    expect("the token taken out", v.publish(judge=""), published=True)

    (v.vault / "programs" / "note 0.md").unlink()
    v.write("note 1", "cut down to this")
    v.commit()
    expect("one note deleted, one cut down", v.publish(judge=""), published=True)
    for n in range(2, 14):
        (v.vault / "programs" / f"note {n}.md").unlink()
    v.commit()
    expect("most of the vault gone", v.publish(judge=""), published=False, says=("12 notes",))
    v.git("revert", "--no-edit", "HEAD")

    Site.status = 500
    v.write("new", "one more\nsmall\nchange")
    v.commit()
    expect("the website broken afterwards", v.publish(judge=""), published=True, notice=True)
    Site.status = 200

    # An agent's commit must prove the note will merge: a note the reviewer holds
    # is refused at commit, before it can ever be held at publish.
    cg = v.vault_commit("gate1", "The old key is lost.\nIt was replaced in January.\nNobody can use it.",
                        hold=claim("key", "programs/gate1.md"), judge="hunter2")
    expect_commit("an agent's note the reviewer holds", cg, committed=False, says=("nothing committed", "programs/gate1.md"))
    cg = v.vault_commit("gate2", "The old key is lost.\nIt was replaced in January.\nNobody can use it.",
                        hold=claim("key", "programs/gate2.md"), judge="")
    expect_commit("a mere mention", cg, committed=True)
    cg = v.vault_commit("gate3", "The old key is lost.\nIt was replaced in January.\nNobody can use it.",
                        hold=claim("key", "programs/gate3.md"), judge="down")
    expect_commit("no reviewer to decide", cg, committed=False, says=("not committed",))

    v.tmp.cleanup()
    return wrong


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    probe = f"http://127.0.0.1:{server.server_port}/"
    wrong = run(sys.argv[1], probe)
    if wrong:
        sys.exit("publishing the vault bothers its owner, or lets something through:\n\n" + "\n\n".join(wrong))

    source = pathlib.Path(sys.argv[1]).read_text()
    faults = {
        "a notice on a hold": ("        save_held(head, holds)\n", '        save_held(head, holds)\n        notify("held", "look")\n'),
        "no second reviewer": ("        holds += confirmed(flagged, chunk)\n", "        holds += flagged\n"),
        "the second reviewer always clears": ('if a.get("shown") == ""}', "}"),
        "deletions wait for the owner": ("if len(lost) <= MASS_LOSS:", "if not lost:"),
        "the commit review missing": ("        holds = worktree_review(changes)\n", "        holds = []\n"),
    }
    with tempfile.TemporaryDirectory() as tmp:
        for name, (good, bad) in faults.items():
            if source.count(good) != 1:
                sys.exit(f"can't plant the fault '{name}': the code it changes has moved, update this test")
            copy = pathlib.Path(tmp) / "mandragora-vault"
            copy.write_text(source.replace(good, bad))
            copy.chmod(0o755)
            if not run(str(copy), probe):
                sys.exit(f"this test did not notice a planted fault: {name}")
    print(f"12 cases pass, {len(faults)} planted faults caught")


if __name__ == "__main__":
    main()
