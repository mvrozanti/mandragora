"""Read the encrypted messages people leave at gpg.mvr.ac, with the key in the local keyring."""

import argparse
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime

REMOTE = shlex.split(
    os.environ.get(
        "GPG_INBOX_REMOTE",
        "ssh -o BatchMode=yes -o ConnectTimeout=10 opc@mandragora-vps docker exec gpg python admin.py",
    )
)


def remote(*args: str) -> str:
    done = subprocess.run([*REMOTE, *args], capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"gpg-inbox: the server did not answer: {done.stderr.strip() or done.returncode}")
    return done.stdout


def harmless(text: str) -> str:
    """A stranger wrote this: without its control characters it cannot drive the terminal."""
    return "".join(c if c in "\n\t" or (c.isprintable() and c != "\x7f") else "\N{REPLACEMENT CHARACTER}" for c in text)


def when(stamp: str) -> str:
    return datetime.fromisoformat(stamp).astimezone().strftime("%a %d %b %Y, %H:%M")


def decrypt(armored: str) -> tuple[str, str]:
    done = subprocess.run(["gpg", "--quiet", "--decrypt"], input=armored.encode(), capture_output=True)
    return ("" if done.returncode else done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace").strip())


def show(message: dict) -> bool:
    print(f"\n── message {message['id']}, {when(message['received_at'])} " + "─" * 20)
    if not message["openable"]:
        print(f"Can't be opened: it was encrypted to a key you no longer use ({', '.join(message['recipients']) or 'unknown'}).")
        return False
    text, problem = decrypt(json.loads(remote("get", str(message["id"])))["armored"])
    if not text:
        print(f"Can't be opened: {harmless(problem) or 'it is empty'}")
        return False
    print(harmless(text).rstrip())
    if not message["read_at"]:
        remote("read", str(message["id"]))
    return True


def main() -> None:
    parser = argparse.ArgumentParser(prog="gpg-inbox", description=__doc__)
    parser.add_argument("action", nargs="?", choices=["unread", "list", "show", "rm"], default="unread",
                        help="unread (default): open what is new; list: every message; show/rm: the given ones")
    parser.add_argument("ids", nargs="*", type=int, metavar="id")
    args = parser.parse_args()
    if args.action in ("show", "rm") and not args.ids:
        parser.error(f"{args.action} needs at least one message id")

    messages = sorted(json.loads(remote("list")), key=lambda m: m["id"])
    missing = set(args.ids) - {m["id"] for m in messages}
    if missing:
        sys.exit(f"gpg-inbox: no message {', '.join(map(str, sorted(missing)))}")

    if args.action == "rm":
        remote("rm", *map(str, args.ids))
        print(f"deleted {', '.join(map(str, args.ids))}")
    elif args.action == "list":
        for m in messages:
            state = "can't be opened" if not m["openable"] else "read" if m["read_at"] else "unread"
            print(f"{m['id']:>4}  {when(m['received_at'])}  {m['size']:>6} bytes  {state}")
        if not messages:
            print("no messages")
    else:
        chosen = [m for m in messages if (m["id"] in args.ids if args.action == "show" else not m["read_at"])]
        if not chosen:
            print("nothing unread")
        elif not all([show(m) for m in chosen]):
            sys.exit(1)


if __name__ == "__main__":
    main()
