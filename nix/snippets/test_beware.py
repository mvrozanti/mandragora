import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

TOOL = sys.argv.pop(1)
ME, PEER, OTHER = "11111111-me", "22222222-peer", "33333333-other"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=master", "-c", "commit.gpgsign=false"]


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


class Beware(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(os.path.realpath(tmp.name))
        (self.home / ".claude/sessions").mkdir(parents=True)
        (self.home / ".claude/projects/p").mkdir(parents=True)
        self.repo = self.home / "repo"
        self.git(self.home, "init", "-q", "repo")
        self.commit(self.repo, "a.txt", "chore: start")
        self.t = time.time() - 600
        self.n = 0
        self.tips = {}
        self.session(ME, "my own work")
        self.session(PEER, "wallet scanner")

    def git(self, folder, *args):
        return subprocess.run([*GIT, "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, folder, name, message):
        (folder / name).write_text(message)
        self.git(folder, "add", name)
        self.git(folder, "commit", "-qm", message)

    def session(self, sid, name, start=None):
        stat = Path("/proc/self/stat")
        real = stat.read_text().rsplit(")", 1)[1].split()[19] if stat.exists() else "unknown"
        (self.home / f".claude/sessions/{sid}.json").write_text(json.dumps(
            {"pid": os.getpid(), "procStart": start or real, "sessionId": sid, "name": name, "status": "busy", "statusUpdatedAt": time.time() * 1000}))
        self.write(sid, {"type": "ai-title", "aiTitle": name})

    def write(self, sid, rec, parent=None):
        self.n += 1
        self.t += 1
        rec = {"timestamp": stamp(self.t), "uuid": f"u{self.n}", "parentUuid": parent or self.tips.get(sid), "cwd": str(self.home), **rec}
        if rec["type"] in ("user", "assistant", "attachment"):
            self.tips[sid] = rec["uuid"]
        with open(self.home / f".claude/projects/p/{sid}.jsonl", "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec["uuid"]

    def ask(self, sid, text, parent=None, **extra):
        return self.write(sid, {"type": "user", "origin": {"kind": "human"}, "message": {"content": text}, **extra}, parent)

    def tool(self, sid, name, when=None, done=None, **given):
        when = when or self.t
        self.write(sid, {"type": "assistant", "timestamp": stamp(when), "message": {"content": [{"type": "tool_use", "id": f"c{self.n}", "name": name, "input": given}]}})
        self.write(sid, {"type": "user", "timestamp": stamp(done or when), "message": {"content": [{"type": "tool_result", "tool_use_id": f"c{self.n - 1}", "content": "ok"}]}})

    def beware(self, *words, stdin=None):
        env = {**os.environ, "HOME": str(self.home), "CLAUDE_CODE_SESSION_ID": ME, "XDG_STATE_HOME": str(self.home / "state")}
        env.pop("CLAUDE_PID", None)
        env.pop("CLAUDE_CONFIG_DIR", None)
        run = subprocess.run([TOOL, *words], capture_output=True, text=True, env=env, cwd=self.home, input=stdin)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        return run.stdout

    def test_quotes_only_what_the_user_said_there(self):
        self.ask(PEER, "scan the wallets")
        self.write(PEER, {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"}, "prompt": "use four cores"}})
        self.write(PEER, {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "robot noise"}})
        self.write(PEER, {"type": "user", "isMeta": True, "message": {"content": "meta noise"}})
        out = self.beware("-", stdin="the wallet one, it's \"related\" `x` $(y)")
        self.assertIn('"scan the wallets"', out)
        self.assertIn('"use four cores"', out)
        self.assertNotIn("noise", out)

    def test_rewound_ask_is_dropped(self):
        first = self.ask(PEER, "keep this")
        self.ask(PEER, "taken back")
        self.ask(PEER, "said instead", parent=first)
        out = self.beware("wallet scanner")
        self.assertIn("keep this", out)
        self.assertIn("said instead", out)
        self.assertNotIn("taken back", out)

    def test_second_look_prints_only_news(self):
        self.ask(PEER, "scan the wallets")
        self.beware("wallet scanner")
        self.assertIn("nothing new since", self.beware("wallet scanner"))
        self.ask(PEER, "stop at noon")
        out = self.beware("wallet scanner")
        self.assertIn("stop at noon", out)
        self.assertNotIn("scan the wallets", out)
        self.assertIn("scan the wallets", self.beware("--full", "wallet scanner"))

    def test_never_guesses_between_two(self):
        self.session(OTHER, "wallet export")
        self.ask(PEER, "scan the wallets")
        out = self.beware("wallet")
        self.assertIn("fits these equally", out)
        self.assertIn("wallet scanner", out)
        self.assertIn("wallet export", out)
        self.assertNotIn("##", out)

    def test_same_name_twice_is_listed_until_the_id_is_given(self):
        self.session(OTHER, "wallet scanner")
        out = self.beware("wallet scanner")
        self.assertIn("(id 22222222)", out)
        self.assertIn("(id 33333333)", out)
        self.assertNotIn("##", out)
        self.assertIn("## wallet scanner (id 33333333)", self.beware("33333333"))

    def test_filler_words_do_not_match(self):
        self.session(OTHER, "what is that thing doing")
        self.assertIn("## wallet scanner", self.beware("the wallet one, what is it doing?"))

    def test_reused_pid_is_not_alive(self):
        self.session(PEER, "wallet scanner", start="1")
        os.utime(self.home / f".claude/sessions/{PEER}.json", (0, 0))
        self.assertIn("no other live session", self.beware())
        self.assertIn("ended", self.beware("wallet scanner"))

    def test_same_file_in_two_worktrees(self):
        for sid, tree in ((ME, "wt-me"), (PEER, "wt-peer")):
            self.git(self.repo, "worktree", "add", "-q", "-b", tree, str(self.home / tree))
            (self.home / tree / "a.txt").write_text(sid)
            self.tool(sid, "Edit", file_path=str(self.home / tree / "a.txt"))
        out = self.beware("wallet scanner")
        self.assertIn("SAME FILES as you in repo: a.txt", out)
        self.assertIn("worktree ~/wt-peer (wt-peer,", out)

    def test_commit_credit(self):
        now = time.time()
        self.commit(self.repo, "mine.txt", "feat: by the peer")
        self.commit(self.repo, "theirs.txt", "feat: by someone else\n\nClaude-Session: https://claude.ai/code/session_ELSE")
        self.tool(PEER, "Bash", when=now - 2, done=time.time() + 1, command=f"git -C {self.repo} commit -m x; cat {self.repo}/a.txt")
        self.tool(PEER, "Read", file_path=str(self.repo / "a.txt"))
        self.tool(PEER, "Edit", file_path=str(self.repo / "a.txt"))
        out = self.beware("wallet scanner")
        self.assertIn("feat: by the peer", out)
        self.assertIn("mine.txt", out)
        self.assertNotIn("someone else", out)
        self.assertNotIn("theirs.txt", out)

    def test_long_tokens_are_masked(self):
        self.ask(PEER, "use key " + "a1" * 32)
        out = self.beware("wallet scanner")
        self.assertIn("[long token]", out)
        self.assertNotIn("a1a1", out)


if __name__ == "__main__":
    unittest.main()
