import asyncio
import json
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import poller
import sources
import stats
import inbox
import nuclear


logging.basicConfig(
    level=os.environ.get("WATCH_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("watch")


DATA_DIR = Path(os.environ.get("WATCH_DATA_DIR", "/data"))
DB_PATH = DATA_DIR / "watch.db"
STATIC_DIR = Path(__file__).parent / "static"
PUBLIC_BASE = os.environ.get("WATCH_PUBLIC_BASE", "https://watch.mvr.ac")
SUMMARY_MAX = int(os.environ.get("WATCH_SUMMARY_MAX", "16000"))
RELEASE_SOURCES = Path(
    os.environ.get("WATCH_RELEASE_SOURCES", str(Path(__file__).parent / "release-sources.txt"))
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


BUSY_TIMEOUT_MS = int(os.environ.get("WATCH_BUSY_TIMEOUT_MS", "5000"))


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    c.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    c.create_function("watch_counts", 6, poller.counts, deterministic=True)
    return c


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = conn()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS watchers (
          id INTEGER PRIMARY KEY,
          kind TEXT NOT NULL,
          target TEXT NOT NULL,
          name TEXT NOT NULL,
          cursor TEXT,
          enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL,
          last_polled_at TEXT,
          last_error TEXT,
          requires_ack INTEGER NOT NULL DEFAULT 0,
          reminder_interval INTEGER NOT NULL DEFAULT 3600,
          UNIQUE (kind, target)
        );
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY,
          watcher_id INTEGER NOT NULL REFERENCES watchers(id) ON DELETE CASCADE,
          external_id TEXT NOT NULL,
          title TEXT NOT NULL,
          summary TEXT,
          tags TEXT,
          link TEXT,
          occurred_at TEXT,
          received_at TEXT NOT NULL,
          raw TEXT,
          acked_at TEXT,
          last_reminder_at TEXT,
          UNIQUE (watcher_id, external_id)
        );
        CREATE INDEX IF NOT EXISTS events_watcher_id_desc
          ON events(watcher_id, id DESC);
        CREATE INDEX IF NOT EXISTS events_received_desc
          ON events(received_at DESC);
        CREATE TABLE IF NOT EXISTS watches (
          id INTEGER PRIMARY KEY,
          condition TEXT NOT NULL,
          created_at TEXT NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1,
          stop_after INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS meta (
          key TEXT PRIMARY KEY,
          value TEXT
        );
        """
    )
    for stmt in (
        "ALTER TABLE watchers ADD COLUMN requires_ack INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE watchers ADD COLUMN reminder_interval INTEGER NOT NULL DEFAULT 3600",
        "ALTER TABLE watchers ADD COLUMN ai_spec TEXT",
        "ALTER TABLE watchers ADD COLUMN push INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE watchers ADD COLUMN spec_lint TEXT",
        "ALTER TABLE watchers ADD COLUMN spec_lint_at TEXT",
        "ALTER TABLE watchers ADD COLUMN fail_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE watchers ADD COLUMN retry_after TEXT",
        "ALTER TABLE watchers ADD COLUMN must_mention TEXT",
        "ALTER TABLE events ADD COLUMN acked_at TEXT",
        "ALTER TABLE events ADD COLUMN last_reminder_at TEXT",
        "ALTER TABLE events ADD COLUMN tags TEXT",
        "ALTER TABLE events ADD COLUMN ai_verdict TEXT",
        "ALTER TABLE events ADD COLUMN ai_reason TEXT",
        "ALTER TABLE events ADD COLUMN ai_judged_at TEXT",
        "ALTER TABLE events ADD COLUMN ai_claimed_at TEXT",
        "ALTER TABLE events ADD COLUMN ai_claim TEXT",
        "ALTER TABLE events ADD COLUMN ai_subject TEXT",
        "ALTER TABLE events ADD COLUMN ai_incident TEXT",
        "ALTER TABLE events ADD COLUMN escalated_at TEXT",
        "ALTER TABLE events ADD COLUMN notified_at TEXT",
        "ALTER TABLE watchers ADD COLUMN stop_after INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE watchers ADD COLUMN watch_group TEXT",
        "ALTER TABLE watchers ADD COLUMN match_rule TEXT",
        "ALTER TABLE watchers ADD COLUMN condition TEXT",
        "ALTER TABLE watchers ADD COLUMN watch_id INTEGER",
        "ALTER TABLE watchers ADD COLUMN finished_at TEXT",
        "ALTER TABLE events ADD COLUMN baseline INTEGER NOT NULL DEFAULT 0",
    ):
        try:
            c.execute(stmt)
        except sqlite3.OperationalError:
            pass
    c.execute("UPDATE events SET ai_verdict = 'UNCLEAR' WHERE ai_verdict = 'MAYBE'")
    try:
        c.execute(
            "UPDATE watchers SET push = 0 WHERE kind = 'github_release' AND name = 'release: ' || target AND push = 1"
        )
    except sqlite3.OperationalError:
        pass
    c.execute("CREATE INDEX IF NOT EXISTS events_unacked ON events(acked_at, last_reminder_at)")
    c.execute("CREATE INDEX IF NOT EXISTS events_ai_verdict ON events(ai_verdict, ai_judged_at)")
    c.execute("CREATE INDEX IF NOT EXISTS watchers_group ON watchers(watch_group)")
    _migrate_must_mention_to_match(c)
    _migrate_conditions_to_watches(c)
    c.execute(
        "UPDATE watchers SET stop_after = (SELECT s.stop_after FROM watches s WHERE s.id = watch_id) "
        "WHERE watch_id IN (SELECT id FROM watches)"
    )
    c.close()


def _migrate_must_mention_to_match(c: sqlite3.Connection) -> None:
    import match as matcher

    rows = c.execute(
        "SELECT id, must_mention FROM watchers "
        "WHERE match_rule IS NULL AND must_mention IS NOT NULL AND TRIM(must_mention) != ''"
    ).fetchall()
    for row in rows:
        expr = matcher.from_must_mention(row["must_mention"])
        if expr:
            c.execute("UPDATE watchers SET match_rule = ? WHERE id = ?", (expr, row["id"]))
    if rows:
        log.info("migrated %d must_mention gates to match rules", len(rows))


def _migrate_conditions_to_watches(c: sqlite3.Connection) -> None:
    rows = c.execute(
        "SELECT DISTINCT condition FROM watchers "
        "WHERE watch_id IS NULL AND condition IS NOT NULL AND TRIM(condition) != ''"
    ).fetchall()
    for row in rows:
        condition = row["condition"]
        existing = c.execute(
            "SELECT id FROM watches WHERE condition = ?", (condition,)
        ).fetchone()
        if existing:
            watch_id = existing["id"]
        else:
            stop = c.execute(
                "SELECT MAX(stop_after) AS s FROM watchers WHERE condition = ?", (condition,)
            ).fetchone()["s"] or 0
            c.execute(
                "INSERT INTO watches (condition, created_at, enabled, stop_after) "
                "VALUES (?, ?, 1, ?)",
                (condition, now_iso(), int(stop)),
            )
            watch_id = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute(
            "UPDATE watchers SET watch_id = ? WHERE condition = ? AND watch_id IS NULL",
            (watch_id, condition),
        )
    if rows:
        log.info("migrated %d conditions into watches", len(rows))


def create_watch(c: sqlite3.Connection, condition: str, stop_after: int = 0) -> int:
    c.execute(
        "INSERT INTO watches (condition, created_at, enabled, stop_after) VALUES (?, ?, 1, ?)",
        (condition, now_iso(), int(stop_after or 0)),
    )
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def set_stop_after(c: sqlite3.Connection, wid: int, stop_after: int) -> None:
    # Once or repeat belongs to the watch, so it applies to every place the watch looks.
    row = c.execute("SELECT watch_id FROM watchers WHERE id = ?", (wid,)).fetchone()
    if row is None:
        return
    scope, key = ("watch_id", row["watch_id"]) if row["watch_id"] else ("id", wid)
    c.execute(f"UPDATE watchers SET stop_after = ? WHERE {scope} = ?", (stop_after, key))
    if stop_after == 0:
        c.execute(
            f"UPDATE watchers SET enabled = 1, finished_at = NULL WHERE {scope} = ? AND finished_at IS NOT NULL",
            (key,),
        )
    if row["watch_id"]:
        c.execute(
            "UPDATE watches SET stop_after = ?, enabled = MAX(enabled, ?) WHERE id = ?",
            (stop_after, 1 if stop_after == 0 else 0, row["watch_id"]),
        )


def bootstrap_release_sources() -> None:
    if not RELEASE_SOURCES.exists():
        return
    c = conn()
    added = 0
    for raw in RELEASE_SOURCES.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            target = sources.validate_target("github_release", line)
        except ValueError:
            log.warning("release-sources: bad repo %r", line)
            continue
        try:
            c.execute(
                "INSERT INTO watchers (kind, target, name, created_at, push) VALUES (?, ?, ?, ?, 0)",
                ("github_release", target, f"release: {target}", now_iso()),
            )
            added += 1
        except sqlite3.IntegrityError:
            pass
    c.close()
    if added:
        log.info("release-sources: registered %d release watchers", added)


VULN_WATCH_CONDITION = "a vulnerability affects one of my mandragora hosts"


def bootstrap_vuln_watch() -> None:
    import inventory

    c = conn()
    try:
        row = c.execute("SELECT id, match_rule FROM watchers WHERE kind = 'vuln_inventory' AND target = '*'").fetchone()
        if row:
            if row["match_rule"] in inventory.PREVIOUS_RULES:
                c.execute("UPDATE watchers SET match_rule = ? WHERE id = ?", (inventory.DEFAULT_RULE, row["id"]))
                log.info("vuln-watch: moved the stock match rule to the current default")
            return
        watch_id = create_watch(c, VULN_WATCH_CONDITION)
        c.execute(
            "INSERT INTO watchers (kind, target, name, created_at, push, requires_ack, match_rule, "
            "condition, watch_id) VALUES (?, ?, ?, ?, 1, 0, ?, ?, ?)",
            ("vuln_inventory", "*", "cves on mandragora hosts", now_iso(), inventory.DEFAULT_RULE,
             VULN_WATCH_CONDITION, watch_id),
        )
        log.info("vuln-watch: registered the vuln_inventory watcher")
    finally:
        c.close()


HEALTH_WATCH_CONDITION = "a scheduled job on one of my mandragora hosts went quiet"


def bootstrap_health_watch() -> None:
    import health

    c = conn()
    try:
        if c.execute("SELECT 1 FROM watchers WHERE kind = 'unit_health' AND target = '*'").fetchone():
            return
        watch_id = create_watch(c, HEALTH_WATCH_CONDITION)
        c.execute(
            "INSERT INTO watchers (kind, target, name, created_at, push, requires_ack, match_rule, "
            "condition, watch_id) VALUES (?, ?, ?, ?, 1, 0, ?, ?, ?)",
            ("unit_health", "*", "quiet jobs on mandragora hosts", now_iso(), health.DEFAULT_RULE,
             HEALTH_WATCH_CONDITION, watch_id),
        )
        log.info("health-watch: registered the unit_health watcher")
    finally:
        c.close()


def bootstrap_ea_app_watch() -> None:
    c = conn()
    try:
        if c.execute("SELECT 1 FROM watchers WHERE kind = 'ea_app_version' AND target = '*'").fetchone():
            return
        c.execute(
            "INSERT INTO watchers (kind, target, name, created_at, push) VALUES (?, ?, ?, ?, 1)",
            ("ea_app_version", "*", "ea app version", now_iso()),
        )
        log.info("ea-app-watch: registered the ea_app_version watcher")
    finally:
        c.close()


TASKS: dict[str, asyncio.Task] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    bootstrap_release_sources()
    bootstrap_vuln_watch()
    bootstrap_health_watch()
    bootstrap_ea_app_watch()
    nuclear.bootstrap(conn, create_watch)
    if not inbox.enabled():
        log.error("inbox unconfigured: WATCH_INBOX_URL is unset, nothing will notify the phone")
    TASKS.update(
        poller=asyncio.create_task(poller.run_forever(conn)),
        nuclear=asyncio.create_task(nuclear.run_forever(conn)),
        nuclear_delivery=asyncio.create_task(nuclear.deliver_forever(conn)),
    )
    try:
        yield
    finally:
        for t in TASKS.values():
            t.cancel()
        for t in TASKS.values():
            try:
                await t
            except asyncio.CancelledError:
                pass
        TASKS.clear()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def _spec_lint_dict(row: sqlite3.Row) -> dict | None:
    if "spec_lint" not in row.keys() or not row["spec_lint"]:
        return None
    try:
        return json.loads(row["spec_lint"])
    except ValueError:
        return None


TRIGGER_PREDICATE = (
    "(w.ai_spec IS NULL OR e.ai_verdict = 'GO' OR e.escalated_at IS NOT NULL)"
    " AND NOT (e.baseline = 1 AND w.push = 1)"
    " AND watch_counts(w.kind, e.raw, w.match_rule, e.title, e.summary, e.tags)"
)


def watcher_state(open_triggers: int, finished: bool) -> str:
    if open_triggers:
        return "triggered"
    if finished:
        return "done"
    return "waiting"


def watcher_dict(
    row: sqlite3.Row,
    event_count: int = 0,
    unacked: int = 0,
    triggers: int = 0,
    open_triggers: int = 0,
) -> dict:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "target": row["target"],
        "name": row["name"],
        "cursor": row["cursor"] if not row["cursor"] or len(row["cursor"]) <= 256 else f"<{len(row['cursor'])} bytes of state>",
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
        "last_polled_at": row["last_polled_at"],
        "last_error": row["last_error"],
        "fail_count": row["fail_count"] if "fail_count" in row.keys() else 0,
        "retry_after": row["retry_after"] if "retry_after" in row.keys() else None,
        "requires_ack": bool(row["requires_ack"]),
        "reminder_interval": int(row["reminder_interval"]),
        "ai_spec": row["ai_spec"] if "ai_spec" in row.keys() else None,
        "must_mention": row["must_mention"] if "must_mention" in row.keys() else None,
        "match_rule": row["match_rule"] if "match_rule" in row.keys() else None,
        "condition": row["condition"] if "condition" in row.keys() else None,
        "watch_id": row["watch_id"] if "watch_id" in row.keys() else None,
        "stop_after": row["stop_after"] if "stop_after" in row.keys() else 0,
        "push": bool(row["push"]) if "push" in row.keys() else True,
        "spec_lint": _spec_lint_dict(row),
        "event_count": event_count,
        "unacked_count": unacked,
        "trigger_count": triggers,
        "open_trigger_count": open_triggers,
        "finished": bool(row["finished_at"]),
        "state": watcher_state(open_triggers, bool(row["finished_at"])),
    }


def event_dict(row: sqlite3.Row, watcher: sqlite3.Row | None = None) -> dict:
    return {
        "id": row["id"],
        "watcher_id": row["watcher_id"],
        "watcher_name": watcher["name"] if watcher else None,
        "watcher_kind": watcher["kind"] if watcher else None,
        "watcher_target": watcher["target"] if watcher else None,
        "external_id": row["external_id"],
        "title": row["title"],
        "summary": row["summary"],
        "tags": row["tags"] if "tags" in row.keys() else "",
        "link": row["link"],
        "occurred_at": row["occurred_at"],
        "received_at": row["received_at"],
        "acked_at": row["acked_at"] if "acked_at" in row.keys() else None,
        "last_reminder_at": row["last_reminder_at"] if "last_reminder_at" in row.keys() else None,
    }


def task_states() -> dict[str, str]:
    states = {}
    for name, task in TASKS.items():
        if task.done():
            states[name] = "dead"
        else:
            states[name] = "alive"
    return states


@app.get("/healthz")
async def healthz() -> dict:
    states = task_states()
    degraded = [f"{name}_task_dead" for name, state in states.items() if state == "dead"]
    if not inbox.enabled():
        degraded.append("inbox_unconfigured")
    snapshot = stats.collect(conn)
    return {
        "ok": not degraded,
        "degraded": degraded,
        "inbox_enabled": inbox.enabled(),
        "undecidable_specs": stats.undecidable_specs(conn),
        "tasks": states,
        "runtime_model_calls": False,
        "registration_providers": __import__("llm").available(),
        **snapshot,
    }


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    html = (STATIC_DIR / "index.html").read_text()
    return HTMLResponse(html)


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/api/kinds")
async def list_kinds() -> dict:
    return {
        kind: {**meta, "emits": sources.SOURCE_EMITS.get(kind)}
        for kind, meta in sources.SOURCE_KINDS.items()
    }


@app.get("/api/watchers")
async def list_watchers() -> list[dict]:
    c = conn()
    rows = c.execute(
        f"""
        WITH hits AS MATERIALIZED (
          SELECT e.watcher_id, e.acked_at IS NULL AS open, {TRIGGER_PREDICATE} AS hit
          FROM events e JOIN watchers w ON w.id = e.watcher_id
        ), tally AS (
          SELECT watcher_id, COUNT(*) AS n, SUM(open) AS un, SUM(hit) AS trig, SUM(hit AND open) AS trig_open
          FROM hits GROUP BY watcher_id
        )
        SELECT w.*, COALESCE(t.n, 0) AS n, COALESCE(t.un, 0) AS un,
               COALESCE(t.trig, 0) AS trig, COALESCE(t.trig_open, 0) AS trig_open
        FROM watchers w LEFT JOIN tally t ON t.watcher_id = w.id
        ORDER BY w.created_at DESC
        """
    ).fetchall()
    out = [watcher_dict(r, r["n"], r["un"], r["trig"], r["trig_open"]) for r in rows]
    c.close()
    return out


@app.post("/api/compose/quick")
async def quick_watch(payload: dict) -> dict:
    import compose

    text = (payload.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text is required")
    if len(text) > 2000:
        raise HTTPException(400, "text too long")
    stop_after = payload.get("stop_after")
    if stop_after is not None and (not isinstance(stop_after, int) or stop_after < 0):
        raise HTTPException(400, "stop_after must be 0 (repeat) or a count")
    try:
        result = await compose.quick_create(text, stop_after)
    except compose.llm.NoProviderAvailable as exc:
        raise HTTPException(503, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        log.warning("quick watch failed: %s", exc)
        raise HTTPException(502, f"could not build a watch: {exc}")
    created = []
    taken = []
    c = conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        watch_id = create_watch(c, text, result["plan"]["stop_after"])
        for row in result["rows"]:
            try:
                c.execute(
                    "INSERT INTO watchers (kind, target, name, created_at, match_rule, push, "
                    "stop_after, watch_group, condition, watch_id) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                    (row["kind"], row["target"], row["name"], now_iso(), row["match_rule"],
                     row["stop_after"], row["watch_group"], row.get("condition"), watch_id),
                )
                created.append({**row, "id": c.execute(
                    "SELECT id FROM watchers WHERE kind = ? AND target = ?",
                    (row["kind"], row["target"]),
                ).fetchone()["id"]})
            except sqlite3.IntegrityError:
                log.info("quick watch: already watching %s:%s", row["kind"], row["target"])
                taken.append(c.execute(
                    "SELECT name, condition, finished_at, enabled FROM watchers WHERE kind = ? AND target = ?",
                    (row["kind"], row["target"]),
                ).fetchone())
        c.execute("COMMIT" if created else "ROLLBACK")
    finally:
        c.close()
    if not created:
        raise HTTPException(409, already_watched(taken))
    return {"ok": True, "watch_id": watch_id, "stop_after": result["plan"]["stop_after"], "created": created,
            "provider": result["provider"], "estimates": result["estimates"], "warnings": result["warnings"]}


def already_watched(taken: list[sqlite3.Row]) -> str:
    holder = taken[0]
    label = holder["condition"] or holder["name"]
    if holder["finished_at"]:
        return f"you already have this as {label!r}, which fired and stopped: open it and choose watch again"
    if not holder["enabled"]:
        return f"you already have this as {label!r}, which is paused: open it and resume it"
    return f"already watching that as {label!r}"


@app.post("/api/watchers")
async def create_watcher(payload: dict) -> dict:
    kind = (payload.get("kind") or "").strip()
    if kind not in sources.SOURCE_KINDS:
        raise HTTPException(400, f"unknown kind: {kind}")
    try:
        target = sources.validate_target(kind, payload.get("target") or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    name = (payload.get("name") or f"{kind}:{target}").strip()
    requires_ack = 1 if payload.get("requires_ack") else 0
    reminder_interval = int(payload.get("reminder_interval") or 3600)
    if reminder_interval < 60:
        reminder_interval = 60
    ai_spec = payload.get("ai_spec")
    if ai_spec is not None:
        ai_spec = str(ai_spec)[:4000] or None
    must_mention = payload.get("must_mention")
    if must_mention is not None:
        must_mention = str(must_mention)[:200] or None
    match_rule = payload.get("match_rule")
    if match_rule is not None:
        match_rule = str(match_rule)[:500].strip() or None
    if match_rule:
        import match as matcher

        ok, err = matcher.is_valid(match_rule)
        if not ok:
            raise HTTPException(400, f"match_rule will not parse: {err}")
    try:
        stop_after = max(0, int(payload.get("stop_after") or 0))
    except (TypeError, ValueError):
        stop_after = 0
    push = 0 if ("push" in payload and not payload["push"]) else 1
    c = conn()
    try:
        c.execute(
            "INSERT INTO watchers (kind, target, name, created_at, requires_ack, reminder_interval, "
            "ai_spec, push, must_mention, match_rule, stop_after) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, target, name, now_iso(), requires_ack, reminder_interval, ai_spec, push,
             must_mention, match_rule, stop_after),
        )
    except sqlite3.IntegrityError:
        c.close()
        raise HTTPException(409, "watcher already exists")
    row = c.execute(
        "SELECT * FROM watchers WHERE kind = ? AND target = ?",
        (kind, target),
    ).fetchone()
    c.close()
    return watcher_dict(row, 0)


@app.patch("/api/watchers/{wid}")
async def patch_watcher(wid: int, payload: dict) -> dict:
    fields = []
    params: list = []
    if "requires_ack" in payload:
        fields.append("requires_ack = ?")
        params.append(1 if payload["requires_ack"] else 0)
    if "reminder_interval" in payload:
        ri = int(payload["reminder_interval"])
        if ri < 60:
            ri = 60
        fields.append("reminder_interval = ?")
        params.append(ri)
    if "name" in payload:
        fields.append("name = ?")
        params.append(str(payload["name"])[:200])
    if "push" in payload:
        fields.append("push = ?")
        params.append(1 if payload["push"] else 0)
    if "must_mention" in payload:
        must = payload["must_mention"]
        if must in (None, ""):
            fields.append("must_mention = NULL")
        else:
            fields.append("must_mention = ?")
            params.append(str(must)[:200])
    if "match_rule" in payload:
        rule = payload["match_rule"]
        if rule in (None, ""):
            fields.append("match_rule = NULL")
        else:
            import match as matcher

            ok, err = matcher.is_valid(str(rule))
            if not ok:
                raise HTTPException(400, f"match_rule will not parse: {err}")
            fields.append("match_rule = ?")
            params.append(str(rule)[:500])
    stop_after = None
    if "stop_after" in payload:
        try:
            stop_after = max(0, int(payload["stop_after"] or 0))
        except (TypeError, ValueError):
            raise HTTPException(400, "stop_after must be 0 (repeat) or a count") from None
        fields.append("stop_after = ?")
        params.append(stop_after)
    if "ai_spec" in payload:
        spec = payload["ai_spec"]
        if spec in (None, ""):
            fields.append("ai_spec = NULL")
        else:
            fields.append("ai_spec = ?")
            params.append(str(spec)[:4000])
        fields.append("spec_lint = NULL")
        fields.append("spec_lint_at = NULL")
    if not fields:
        raise HTTPException(400, "nothing to update")
    params.append(wid)
    c = conn()
    cur = c.execute(f"UPDATE watchers SET {', '.join(fields)} WHERE id = ?", params)
    if cur.rowcount == 0:
        c.close()
        raise HTTPException(404, "watcher not found")
    if stop_after is not None:
        set_stop_after(c, wid, stop_after)
    row = c.execute("SELECT * FROM watchers WHERE id = ?", (wid,)).fetchone()
    counts = c.execute(
        f"""
        SELECT COUNT(*) AS n,
               SUM(CASE WHEN e.acked_at IS NULL THEN 1 ELSE 0 END) AS un,
               SUM(CASE WHEN {TRIGGER_PREDICATE} THEN 1 ELSE 0 END) AS trig,
               SUM(CASE WHEN {TRIGGER_PREDICATE} AND e.acked_at IS NULL THEN 1 ELSE 0 END) AS trig_open
        FROM events e JOIN watchers w ON w.id = e.watcher_id WHERE e.watcher_id = ?
        """,
        (wid,),
    ).fetchone()
    c.close()
    return watcher_dict(row, counts["n"] or 0, counts["un"] or 0, counts["trig"] or 0, counts["trig_open"] or 0)


@app.delete("/api/watchers/{wid}")
async def delete_watcher(wid: int) -> dict:
    c = conn()
    cur = c.execute("DELETE FROM watchers WHERE id = ?", (wid,))
    c.close()
    if cur.rowcount == 0:
        raise HTTPException(404, "watcher not found")
    return {"ok": True}


@app.delete("/api/watches/{wid}")
async def delete_watch(wid: int) -> dict:
    c = conn()
    try:
        watch = c.execute("SELECT condition FROM watches WHERE id = ?", (wid,)).fetchone()
        if watch is None:
            raise HTTPException(404, "watch not found")
        places = c.execute("DELETE FROM watchers WHERE watch_id = ?", (wid,)).rowcount
        c.execute("DELETE FROM watches WHERE id = ?", (wid,))
    finally:
        c.close()
    return {"ok": True, "condition": watch["condition"], "places": places}


@app.post("/api/watchers/{wid}/toggle")
async def toggle_watcher(wid: int) -> dict:
    c = conn()
    r = c.execute("SELECT * FROM watchers WHERE id = ?", (wid,)).fetchone()
    if not r:
        c.close()
        raise HTTPException(404, "watcher not found")
    new_val = 0 if r["enabled"] else 1
    c.execute("UPDATE watchers SET enabled = ?, finished_at = NULL WHERE id = ?", (new_val, wid))
    if new_val and r["watch_id"]:
        c.execute("UPDATE watches SET enabled = 1 WHERE id = ?", (r["watch_id"],))
    c.close()
    return {"ok": True, "enabled": bool(new_val)}


@app.post("/api/watchers/{wid}/poll")
async def poll_now(wid: int) -> dict:
    c = conn()
    r = c.execute("SELECT * FROM watchers WHERE id = ?", (wid,)).fetchone()
    if not r:
        c.close()
        raise HTTPException(404, "watcher not found")
    c.close()
    if r["kind"] == nuclear.KIND:
        result = await nuclear.look(conn)
        return {"ok": True, "inserted": result["raised"], "fetched": result["answering"]}
    try:
        events, new_cursor = await sources.fetch(r["kind"], r["target"], r["cursor"])
    except Exception as exc:
        raise HTTPException(502, f"fetch failed: {exc}")
    c = conn()
    inserted = 0
    suppress = r["cursor"] is None and new_cursor is not None
    for ev in events:
        try:
            c.execute(
                """
                INSERT INTO events (watcher_id, external_id, title, summary, link, occurred_at, received_at, raw, last_reminder_at, tags, baseline)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    wid,
                    ev.get("external_id", ""),
                    (ev.get("title") or "")[:500],
                    (ev.get("summary") or "")[:SUMMARY_MAX],
                    ev.get("link") or "",
                    ev.get("occurred_at") or now_iso(),
                    now_iso(),
                    json.dumps(ev.get("raw") or {})[:32768],
                    now_iso() if suppress else None,
                    (ev.get("tags") or "")[:1000],
                    1 if suppress else 0,
                ),
            )
            inserted += 1
        except sqlite3.IntegrityError:
            pass
    c.execute(
        "UPDATE watchers SET cursor = ?, last_polled_at = ?, last_error = NULL, "
        "fail_count = 0, retry_after = NULL WHERE id = ?",
        (new_cursor, now_iso(), wid),
    )
    c.close()
    return {"ok": True, "inserted": inserted, "fetched": len(events)}


@app.get("/api/alarm")
async def alarm_state(known: int | None = None, wait: float = 0.0) -> dict:
    return await nuclear.wait_state(conn, known, wait)


@app.post("/api/alarm/test")
async def alarm_test() -> dict:
    alarm = nuclear.raise_test(conn)
    if alarm is None:
        raise HTTPException(409, "the nuclear alarm is paused or deleted")
    return {"ok": True, "alarm": alarm}


@app.get("/api/events")
async def list_events(
    limit: int = Query(100, ge=1, le=500),
    before: int | None = None,
    watcher_id: int | None = None,
    unacked: int = 0,
    verdict: str | None = None,
    kind: str | None = None,
) -> list[dict]:
    c = conn()
    q = """
        SELECT e.*, w.name AS w_name, w.kind AS w_kind, w.target AS w_target, w.requires_ack AS w_req, w.ai_spec AS w_spec
        FROM events e JOIN watchers w ON w.id = e.watcher_id
    """
    where = []
    params: list = []
    if watcher_id is not None:
        where.append("e.watcher_id = ?")
        params.append(watcher_id)
    if before is not None:
        where.append("e.id < ?")
        params.append(before)
    if kind:
        where.append("w.kind = ?")
        params.append(kind)
    if unacked:
        where.append("e.acked_at IS NULL")
    if verdict:
        if verdict.lower() == "pending":
            where.append("e.ai_verdict IS NULL AND w.ai_spec IS NOT NULL")
        else:
            where.append("e.ai_verdict = ?")
            params.append(verdict.upper())
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY e.id DESC LIMIT ?"
    params.append(limit)
    rows = c.execute(q, params).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["id"],
            "watcher_id": r["watcher_id"],
            "watcher_name": r["w_name"],
            "watcher_kind": r["w_kind"],
            "watcher_target": r["w_target"],
            "watcher_requires_ack": bool(r["w_req"]),
            "watcher_has_ai": bool(r["w_spec"]),
            "external_id": r["external_id"],
            "title": r["title"],
            "summary": r["summary"],
            "tags": r["tags"] if "tags" in r.keys() else "",
            "link": r["link"],
            "occurred_at": r["occurred_at"],
            "received_at": r["received_at"],
            "acked_at": r["acked_at"],
            "last_reminder_at": r["last_reminder_at"],
            "ai_verdict": r["ai_verdict"],
            "ai_reason": r["ai_reason"],
            "ai_claim": r["ai_claim"],
            "ai_judged_at": r["ai_judged_at"],
            "escalated_at": r["escalated_at"],
        })
    c.close()
    return out


@app.get("/api/watchers/{wid}/triggers")
async def watcher_triggers(wid: int, limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    c = conn()
    rows = c.execute(
        f"""
        SELECT e.*, w.name AS w_name, w.kind AS w_kind, w.target AS w_target,
               w.requires_ack AS w_req, w.ai_spec AS w_spec
        FROM events e JOIN watchers w ON w.id = e.watcher_id
        WHERE e.watcher_id = ? AND {TRIGGER_PREDICATE}
        ORDER BY e.id DESC LIMIT ?
        """,
        (wid, limit),
    ).fetchall()
    c.close()
    return [
        {
            "id": r["id"],
            "watcher_id": r["watcher_id"],
            "title": r["title"],
            "summary": r["summary"],
            "tags": r["tags"] if "tags" in r.keys() else "",
            "link": r["link"],
            "occurred_at": r["occurred_at"],
            "received_at": r["received_at"],
            "acked_at": r["acked_at"],
            "ai_verdict": r["ai_verdict"],
            "ai_reason": r["ai_reason"],
            "ai_claim": r["ai_claim"],
            "escalated_at": r["escalated_at"],
        }
        for r in rows
    ]


@app.get("/api/triggers")
async def recent_triggers(
    limit: int = Query(20, ge=1, le=200),
    open_only: int = Query(1, alias="open"),
    pushing: int = 1,
) -> list[dict]:
    where = [TRIGGER_PREDICATE]
    if open_only:
        where.append("e.acked_at IS NULL")
    if pushing:
        where.append("w.push = 1 AND (w.enabled = 1 OR w.finished_at IS NOT NULL)")
    c = conn()
    rows = c.execute(
        f"""
        SELECT e.id, e.watcher_id, e.title, substr(e.summary, 1, 400) AS summary, e.link,
               e.occurred_at, e.received_at, e.acked_at, e.ai_verdict, e.ai_reason,
               w.name AS w_name, w.kind AS w_kind, w.target AS w_target, w.condition AS w_condition
        FROM events e JOIN watchers w ON w.id = e.watcher_id
        WHERE {" AND ".join(where)}
        ORDER BY e.id DESC LIMIT ?
        """,
        (limit,),
    ).fetchall()
    c.close()
    return [
        {
            "id": r["id"],
            "watcher_id": r["watcher_id"],
            "watcher_name": r["w_name"],
            "watcher_kind": r["w_kind"],
            "watcher_target": r["w_target"],
            "condition": r["w_condition"],
            "title": r["title"],
            "summary": r["summary"],
            "link": r["link"],
            "occurred_at": r["occurred_at"],
            "received_at": r["received_at"],
            "acked_at": r["acked_at"],
            "ai_verdict": r["ai_verdict"],
            "ai_reason": r["ai_reason"],
        }
        for r in rows
    ]


@app.get("/ack/{eid}", response_class=HTMLResponse)
async def ack_via_url(eid: int) -> HTMLResponse:
    c = conn()
    cur = c.execute(
        "UPDATE events SET acked_at = ? WHERE id = ? AND acked_at IS NULL",
        (now_iso(), eid),
    )
    row = c.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
    c.close()
    if not row:
        return HTMLResponse(f"<pre>event {eid} not found</pre>", status_code=404)
    state = "acked" if cur.rowcount > 0 else "already acked"
    title = (row["title"] or "")[:200]
    body = f"""<!DOCTYPE html><html><head><meta charset=utf-8><title>ack {eid}</title>
<style>body{{background:#050805;color:#b8ffc4;font-family:monospace;padding:2rem;text-align:center;}}
a{{color:#00ff66;}}h1{{color:#00ff66;font-weight:normal;}}</style></head>
<body><h1>{state}</h1><p>event {eid}: {title}</p>
<p><a href="{PUBLIC_BASE}/">← back to watch</a></p></body></html>"""
    return HTMLResponse(body)


@app.post("/api/events/{eid}/ack")
async def ack_event(eid: int) -> dict:
    c = conn()
    cur = c.execute(
        "UPDATE events SET acked_at = ? WHERE id = ? AND acked_at IS NULL",
        (now_iso(), eid),
    )
    exists = c.execute("SELECT id FROM events WHERE id = ?", (eid,)).fetchone()
    c.close()
    if not exists:
        raise HTTPException(404, "event not found")
    return {"ok": True, "acked": cur.rowcount > 0}


@app.post("/api/watchers/{wid}/ack-all")
async def ack_all(wid: int) -> dict:
    c = conn()
    cur = c.execute(
        "UPDATE events SET acked_at = ? WHERE watcher_id = ? AND acked_at IS NULL",
        (now_iso(), wid),
    )
    c.close()
    return {"ok": True, "acked": cur.rowcount}


