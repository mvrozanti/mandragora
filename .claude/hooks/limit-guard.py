#!/usr/bin/env python3
"""Refuse a bare "continue"/"retry" while the session is still inside a usage limit.

Claude Code has no "limit reached" hook event. The limit message is written to the
transcript as a short assistant line, e.g.:

    "You've hit your weekly limit · resets Dec 19, 5pm (America/Sao_Paulo)"
    "You've hit your 5-hour limit · resets 10:10pm (America/Sao_Paulo)"

A limit-bound session left in auto mode re-submits "continue" every turn, which
does nothing until the reset. This UserPromptSubmit hook reads the transcript; while
the last limit message's reset time is still in the future it blocks the bare
"continue" (exit 2 -> stderr shown to the user) and prints the reset time instead of
letting the loop spam.

Fails open: bad stdin, missing/unreadable transcript, or no limit message -> exit 0.
Fails closed only on a recognised limit message whose reset time it cannot parse
(the format is stable; blocking there is safer than letting the spam through).
"""

import datetime
import json
import os
import re
import sys

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

DEFAULT_TZ = "America/Sao_Paulo"

CONTINUE_PROMPTS = {"continue", "(continue)", "[continue]", "retry", "(retry)", "[retry]"}

# "You've hit your weekly limit" / "You've hit your 5-hour limit"
LIMIT = re.compile(r"You've hit your\s+.+?\s+limit")
# "resets <spec> (<tz>)"
RESET = re.compile(r"resets\s+(.+?)\s*(?:\(([^)]+)\))?\s*$", re.I)

MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
        1,
    )
}

DATE_TIME = re.compile(r"([A-Za-z]{3,9})\s+(\d{1,2}),\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)
TIME_ONLY = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)
RELATIVE = re.compile(r"in\s+(\d+)d(?:\s+(\d+)h)?(?:\s+(\d+)m)?", re.I)

TAIL_BYTES = 256 * 1024


def tz_for(name):
    if ZoneInfo is None:
        return None
    for candidate in (name or DEFAULT_TZ, DEFAULT_TZ):
        try:
            return ZoneInfo(candidate)
        except Exception:
            continue
    return None


def now_in(tz):
    return datetime.datetime.now(tz) if tz is not None else datetime.datetime.now()


def to_24(hour, minute, ap):
    hour = int(hour)
    minute = int(minute or 0)
    if ap:
        ap = ap.lower()
        if ap == "am":
            hour = 0 if hour == 12 else hour
        else:  # pm
            hour = hour if hour == 12 else hour + 12
    return hour, minute


def parse_reset(spec, tz_name):
    """Return the reset datetime, or None if relative/unparseable."""
    spec = spec.strip().strip(",").strip()
    if RELATIVE.match(spec):
        return None  # a relative duration cannot be anchored without the write time
    tz = tz_for(tz_name)
    now = now_in(tz)

    m = DATE_TIME.match(spec)
    if m:
        mon = MONTHS.get(m.group(1).lower()[:3])
        day = int(m.group(2))
        hour, minute = to_24(m.group(3), m.group(4), m.group(5))
        if mon is None:
            return None
        dt = (
            datetime.datetime(now.year, mon, day, hour, minute)
            if tz is None
            else datetime.datetime(now.year, mon, day, hour, minute, tzinfo=tz)
        )
        # Weekly resets are at most ~7 days out; a date more than 10 days behind
        # now means the year rolled over (e.g. "Jan 2" read in late December).
        if dt < now - datetime.timedelta(days=10):
            dt = dt.replace(year=dt.year + 1)
        return dt

    m = TIME_ONLY.match(spec)
    if m:
        hour, minute = to_24(m.group(1), m.group(2), m.group(3))
        if tz is None:
            return datetime.datetime(now.year, now.month, now.day, hour, minute)
        return datetime.datetime(now.year, now.month, now.day, hour, minute, tzinfo=tz)

    return None


def transcript_lines(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            f.seek(max(0, end - TAIL_BYTES))
            data = f.read()
    except OSError:
        return []
    return data.decode("utf-8", "replace").splitlines()


def last_limit_message(path):
    """Return (text, reset_spec, tz_name) of the latest assistant limit message, or None."""
    for line in reversed(transcript_lines(path)):
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if obj.get("type") != "assistant":
            continue
        msg = obj.get("message") or {}
        content = msg.get("content")
        text = None
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text = part.get("text")
                    break
        if not text or not LIMIT.search(text):
            continue
        m = RESET.search(text)
        if not m:
            return (text, None, None)
        return (text, m.group(1), m.group(2))
    return None


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if payload.get("hook_event_name") != "UserPromptSubmit":
        return 0

    prompt = (payload.get("prompt") or "").strip().lower()
    if prompt not in CONTINUE_PROMPTS:
        return 0

    transcript = payload.get("transcript_path")
    if not transcript:
        return 0

    found = last_limit_message(transcript)
    if found is None:
        return 0

    text, spec, tz_name = found
    reset = parse_reset(spec, tz_name) if spec is not None else None

    if reset is not None and now_in(tz_for(tz_name)) >= reset:
        return 0  # already reset; let it through

    print(
        f"Usage limit still active - refusing \"{prompt}\". {text}. Wait for the reset, then resume.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
