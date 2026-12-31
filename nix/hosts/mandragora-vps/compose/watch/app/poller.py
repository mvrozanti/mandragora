import asyncio
import functools
import json
import logging
import os
import random
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

import match as matcher
import sources
import stats
import inbox

log = logging.getLogger("watch.poller")

POLL_INTERVAL = int(os.environ.get("WATCH_POLL_INTERVAL", "300"))
SUMMARY_MAX = int(os.environ.get("WATCH_SUMMARY_MAX", "16000"))
WEBHOOK_URL = os.environ.get("WATCH_WEBHOOK_URL", "").strip()
PUBLIC_BASE = os.environ.get("WATCH_PUBLIC_BASE", "https://watch.mvr.ac")
USER_AGENT = os.environ.get(
    "WATCH_USER_AGENT",
    "mandragora-watch/0.1 (+https://watch.mvr.ac)",
)


BACKOFF_CAP_SECONDS = int(os.environ.get("WATCH_BACKOFF_CAP", "21600"))
REDDIT_PER_CYCLE = int(os.environ.get("WATCH_REDDIT_PER_CYCLE", "1"))
ALERT_PENDING = int(os.environ.get("WATCH_ALERT_PENDING", "200"))
ALERT_INTERVAL = int(os.environ.get("WATCH_ALERT_INTERVAL", "21600"))
# nuclear.py polls and delivers this kind itself: five minutes is too slow for it.
OWN_LOOP_KIND = "nuclear_alarm"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def backoff_seconds(fail_count: int, hinted: float | None = None) -> float:
    grown = POLL_INTERVAL * (2 ** max(0, fail_count - 1))
    wait = min(float(grown), float(BACKOFF_CAP_SECONDS))
    if hinted:
        wait = max(wait, min(float(hinted), float(BACKOFF_CAP_SECONDS)))
    jitter = wait * 0.1 * random.random()
    return wait + jitter


def retry_at_iso(seconds: float) -> str:
    moment = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def ration_reddit(rows: list, limit: int | None = None) -> list:
    cap = REDDIT_PER_CYCLE if limit is None else limit
    reddit = [r for r in rows if str(r["kind"]).startswith("reddit")]
    if len(reddit) <= cap:
        return rows
    oldest = sorted(reddit, key=lambda r: (r["last_polled_at"] or ""))[:cap]
    keep = {r["id"] for r in oldest}
    return [r for r in rows if not str(r["kind"]).startswith("reddit") or r["id"] in keep]


async def poll_once(conn_factory) -> dict[str, int]:
    stats = {"watchers": 0, "events": 0, "errors": 0, "pushed": 0, "reminders": 0, "alerts": 0}
    c = conn_factory()
    rows = c.execute(
        "SELECT * FROM watchers WHERE enabled = 1 AND kind != ? "
        "AND (retry_after IS NULL OR retry_after <= ?)",
        (OWN_LOOP_KIND, now_iso()),
    ).fetchall()
    c.close()
    rows = ration_reddit(rows)
    for row in rows:
        stats["watchers"] += 1
        try:
            events, new_cursor = await sources.fetch(row["kind"], row["target"], row["cursor"])
        except Exception as exc:
            stats["errors"] += 1
            fails = (row["fail_count"] or 0) + 1
            hinted = getattr(exc, "retry_after", None)
            wait = backoff_seconds(fails, hinted)
            log.warning(
                "poll failed kind=%s target=%s fails=%s backoff=%.0fs err=%s",
                row["kind"], row["target"], fails, wait, exc,
            )
            c = conn_factory()
            c.execute(
                "UPDATE watchers SET last_error = ?, last_polled_at = ?, fail_count = ?, "
                "retry_after = ? WHERE id = ?",
                (str(exc)[:500], now_iso(), fails, retry_at_iso(wait), row["id"]),
            )
            c.close()
            continue
        c = conn_factory()
        try:
            suppress = row["cursor"] is None and new_cursor is not None
            for ev in events:
                _insert_event(c, row["id"], ev, mark_seen=suppress)
                stats["events"] += 1
            c.execute(
                "UPDATE watchers SET cursor = ?, last_polled_at = ?, last_error = NULL, "
                "fail_count = 0, retry_after = NULL WHERE id = ?",
                (new_cursor, now_iso(), row["id"]),
            )
            _prune(c, row["id"])
        finally:
            c.close()
    pushed, reminded = await _push_pending(conn_factory)
    stats["pushed"] += pushed
    stats["reminders"] += reminded
    if await _health_alert(conn_factory):
        stats["alerts"] = 1
    return stats


async def _push_pending(conn_factory) -> tuple[int, int]:
    pushed = 0
    reminded = 0
    c = conn_factory()
    rows = c.execute(
        """
        SELECT e.*, w.id AS w_id, w.kind AS w_kind, w.target AS w_target, w.name AS w_name,
               w.requires_ack AS w_req, w.reminder_interval AS w_ri, w.ai_spec AS w_spec,
               w.push AS w_push, w.match_rule AS w_match
        FROM events e JOIN watchers w ON w.id = e.watcher_id
        WHERE e.acked_at IS NULL AND e.baseline = 0 AND w.push = 1 AND w.kind != ?
          AND (w.enabled = 1 OR (w.finished_at IS NOT NULL AND e.notified_at IS NOT NULL))
        ORDER BY e.id ASC
        """,
        (OWN_LOOP_KIND,),
    ).fetchall()
    c.close()
    now_ts = datetime.now(timezone.utc).timestamp()
    stopped: set[int] = set()
    for r in rows:
        if r["w_id"] in stopped:
            continue
        if not counts(r["w_kind"], r["raw"], r["w_match"], r["title"], r["summary"], r["tags"]):
            continue
        if r["w_spec"] and r["ai_verdict"] != "GO" and not r["escalated_at"]:
            continue
        last = r["last_reminder_at"]
        if last is None:
            due = True
            is_reminder = False
        elif r["w_req"]:
            try:
                last_ts = datetime.fromisoformat(last.replace("Z", "+00:00")).timestamp()
            except Exception:
                last_ts = 0.0
            if now_ts - last_ts >= int(r["w_ri"]):
                due = True
                is_reminder = True
            else:
                due = False
                is_reminder = False
        else:
            due = False
            is_reminder = False
        if not due:
            continue
        watcher_proxy = {
            "id": r["w_id"],
            "kind": r["w_kind"],
            "target": r["w_target"],
            "name": r["w_name"],
            "requires_ack": r["w_req"],
        }
        ev_proxy = {
            "id": r["id"],
            "external_id": r["external_id"],
            "title": r["title"],
            "summary": r["summary"],
            "link": r["link"],
            "occurred_at": r["occurred_at"],
            "is_reminder": is_reminder,
            "is_last": not is_reminder and _is_last(conn_factory, r["w_id"]),
            "ai_verdict": r["ai_verdict"],
            "ai_reason": r["ai_reason"],
            "escalated_at": r["escalated_at"],
        }
        channels = 0
        delivered = True
        if WEBHOOK_URL:
            channels += 1
            if not await _fanout(watcher_proxy, ev_proxy):
                delivered = False
        if inbox.enabled():
            channels += 1
            if not await inbox.push_event(watcher_proxy, ev_proxy):
                delivered = False
        if channels and not delivered:
            log.warning("delivery unconfirmed, retrying next cycle event_id=%s", r["id"])
            continue
        if channels:
            pushed += 1
            stats.set_meta(conn_factory, "last_push_at", now_iso())
            c = conn_factory()
            try:
                c.execute("UPDATE events SET notified_at = ? WHERE id = ?", (now_iso(), r["id"]))
            finally:
                c.close()
            # A reminder repeats an old item, so it must not use up a watch set to fire once.
            if not is_reminder:
                stopped |= _honour_stop_condition(conn_factory, r["w_id"])
        if is_reminder:
            reminded += 1
        c = conn_factory()
        c.execute("UPDATE events SET last_reminder_at = ? WHERE id = ?", (now_iso(), r["id"]))
        c.close()
    return pushed, reminded


_warned_rules: set[str] = set()


def counts(kind: str | None, raw: str | None, rule: str | None, title: str | None,
           summary: str | None, tags: str | None) -> bool:
    # The one gate for "this event is a trigger": push delivery and every count and list the
    # API serves (registered as the watch_counts SQL function) go through it, so the number a
    # client shows is the number of things that could have paged.
    if kind == "github_release":
        try:
            if json.loads(raw or "{}").get("prerelease"):
                return False
        except (ValueError, TypeError, AttributeError):
            pass
    if not (rule or "").strip():
        return True
    return _rule_hit(rule, title or "", summary or "", tags or "")


# Every count and list re-reads all events, and an event's text never changes,
# so a rule's verdict on it is kept rather than re-run on each request.
@functools.lru_cache(maxsize=32768)
def _rule_hit(rule: str, title: str, summary: str, tags: str) -> bool:
    try:
        return matcher.matches(rule, title, summary, tags)
    except (matcher.MatchError, re.error) as exc:
        if rule not in _warned_rules:
            _warned_rules.add(rule)
            log.warning("bad match rule %r (%s): letting its events through", rule, exc)
        return True


def group_delivery_count(conn_factory, watcher_id: int) -> tuple[int, int, str | None]:
    watch_id = None
    c = conn_factory()
    try:
        row = c.execute(
            "SELECT w.stop_after AS row_stop, w.watch_group, w.watch_id, s.stop_after AS watch_stop "
            "FROM watchers w LEFT JOIN watches s ON s.id = w.watch_id WHERE w.id = ?",
            (watcher_id,),
        ).fetchone()
        if row is None:
            return 0, 0, None
        stop_after = int(row["watch_stop"] or row["row_stop"] or 0)
        group = row["watch_group"]
        watch_id = row["watch_id"]
        if stop_after <= 0:
            return stop_after, 0, group
        if watch_id:
            delivered = c.execute(
                "SELECT COUNT(*) AS n FROM events e JOIN watchers w ON w.id = e.watcher_id "
                "WHERE w.watch_id = ? AND e.notified_at IS NOT NULL",
                (watch_id,),
            ).fetchone()["n"]
        elif group:
            delivered = c.execute(
                "SELECT COUNT(*) AS n FROM events e JOIN watchers w ON w.id = e.watcher_id "
                "WHERE w.watch_group = ? AND e.notified_at IS NOT NULL",
                (group,),
            ).fetchone()["n"]
        else:
            delivered = c.execute(
                "SELECT COUNT(*) AS n FROM events WHERE watcher_id = ? AND notified_at IS NOT NULL",
                (watcher_id,),
            ).fetchone()["n"]
    finally:
        c.close()
    return stop_after, int(delivered), group


def _is_last(conn_factory, watcher_id: int) -> bool:
    stop_after, delivered, _ = group_delivery_count(conn_factory, watcher_id)
    return stop_after > 0 and delivered + 1 >= stop_after


def _honour_stop_condition(conn_factory, watcher_id: int) -> set[int]:
    stop_after, delivered, group = group_delivery_count(conn_factory, watcher_id)
    if stop_after <= 0 or delivered < stop_after:
        return set()
    c = conn_factory()
    try:
        wrow = c.execute("SELECT watch_id FROM watchers WHERE id = ?", (watcher_id,)).fetchone()
        watch_id = wrow["watch_id"] if wrow else None
        if watch_id:
            rows = c.execute(
                "SELECT id, name FROM watchers WHERE watch_id = ? AND enabled = 1", (watch_id,)
            ).fetchall()
            c.execute("UPDATE watches SET enabled = 0 WHERE id = ?", (watch_id,))
        elif group:
            rows = c.execute(
                "SELECT id, name FROM watchers WHERE watch_group = ? AND enabled = 1", (group,)
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT id, name FROM watchers WHERE id = ? AND enabled = 1", (watcher_id,)
            ).fetchall()
        ids = {r["id"] for r in rows}
        for wid in ids:
            c.execute("UPDATE watchers SET enabled = 0, finished_at = ? WHERE id = ?", (now_iso(), wid))
            # What else matched in the same poll stays listed but never pushes, not even when
            # the watch is started again.
            c.execute(
                "UPDATE events SET last_reminder_at = ? WHERE watcher_id = ? AND last_reminder_at IS NULL",
                (now_iso(), wid),
            )
    finally:
        c.close()
    if ids:
        log.info("watch complete, stopping name=%s watchers=%s", rows[0]["name"], sorted(ids))
    return ids


def _insert_event(c: sqlite3.Connection, watcher_id: int, ev: dict[str, Any], mark_seen: bool = False) -> None:
    try:
        c.execute(
            """
            INSERT INTO events (watcher_id, external_id, title, summary, link, occurred_at, received_at, raw, last_reminder_at, tags, baseline)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                watcher_id,
                ev.get("external_id", ""),
                (ev.get("title") or "")[:500],
                (ev.get("summary") or "")[:SUMMARY_MAX],
                ev.get("link") or "",
                ev.get("occurred_at") or now_iso(),
                now_iso(),
                json.dumps(ev.get("raw") or {})[:32768],
                now_iso() if mark_seen else None,
                (ev.get("tags") or "")[:1000],
                1 if mark_seen else 0,
            ),
        )
    except sqlite3.IntegrityError:
        pass


def _prune(c: sqlite3.Connection, watcher_id: int) -> None:
    cap = int(os.environ.get("WATCH_MAX_EVENTS_PER_WATCHER", "500"))
    held_factor = max(1, int(os.environ.get("WATCH_UNJUDGED_KEEP_FACTOR", "4")))
    c.execute(
        """
        DELETE FROM events
        WHERE watcher_id = ? AND ai_verdict IS NOT NULL AND id NOT IN (
          SELECT id FROM events
          WHERE watcher_id = ?
          ORDER BY id DESC
          LIMIT ?
        )
        """,
        (watcher_id, watcher_id, cap),
    )
    c.execute(
        """
        DELETE FROM events
        WHERE watcher_id = ? AND id NOT IN (
          SELECT id FROM events
          WHERE watcher_id = ?
          ORDER BY id DESC
          LIMIT ?
        )
        """,
        (watcher_id, watcher_id, cap * held_factor),
    )


def _alert_due(conn_factory, now_ts: float) -> bool:
    last = stats.get_meta(conn_factory, "last_health_alert_at")
    if not last:
        return True
    try:
        last_ts = datetime.fromisoformat(last.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return True
    return now_ts - last_ts >= ALERT_INTERVAL


async def _health_alert(conn_factory) -> bool:
    if ALERT_PENDING <= 0 or not inbox.enabled():
        return False
    pending = stats.pending_unjudged(conn_factory)
    if pending < ALERT_PENDING:
        return False
    if not _alert_due(conn_factory, datetime.now(timezone.utc).timestamp()):
        return False
    escalated = stats.escalated_open(conn_factory)
    last_push = stats.get_meta(conn_factory, "last_push_at") or "never"
    text = (
        f"{pending} events waiting on a verdict · {escalated} escalated unjudged\n"
        f"last push: {last_push}"
    )
    if not await inbox.broadcast(text, title="watch backlog", level="alert", link=f"{PUBLIC_BASE.rstrip('/')}/healthz"):
        return False
    stats.set_meta(conn_factory, "last_health_alert_at", now_iso())
    return True


async def _fanout(watcher: Any, ev: dict[str, Any]) -> bool:
    payload = {
        "source": "mandragora-watch",
        "kind": watcher["kind"],
        "target": watcher["target"],
        "name": watcher["name"],
        "event_id": ev.get("id"),
        "external_id": ev.get("external_id"),
        "title": ev.get("title"),
        "summary": ev.get("summary"),
        "link": ev.get("link"),
        "occurred_at": ev.get("occurred_at"),
        "requires_ack": bool(watcher["requires_ack"]),
        "is_reminder": bool(ev.get("is_reminder")),
        "ack_url": f"{PUBLIC_BASE.rstrip('/')}/ack/{ev.get('id')}" if ev.get("id") else None,
        "ai_verdict": ev.get("ai_verdict"),
        "ai_reason": ev.get("ai_reason"),
    }
    try:
        async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as c:
            r = await c.post(WEBHOOK_URL, json=payload)
        if r.status_code >= 400:
            log.warning("fanout non-2xx: %s %s", r.status_code, r.text[:200])
            return False
        return True
    except Exception as exc:
        log.warning("fanout failed: %s", exc)
        return False


async def run_forever(conn_factory) -> None:
    log.info("poller starting interval=%ss webhook=%s", POLL_INTERVAL, bool(WEBHOOK_URL))
    while True:
        try:
            stats = await poll_once(conn_factory)
            log.info("poll done %s", stats)
        except Exception as exc:
            log.exception("poll loop error: %s", exc)
        await asyncio.sleep(POLL_INTERVAL)
