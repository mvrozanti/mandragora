import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pgp

DATA_DIR = Path(os.environ.get("GPG_DATA_DIR", "/data"))
DB_PATH = DATA_DIR / "inbox.db"
PUBKEY_PATH = Path(os.environ.get("GPG_PUBKEY", Path(__file__).parent / "static" / "pubkey.asc"))
MAX_MESSAGES = int(os.environ.get("GPG_MAX_MESSAGES", "5000"))
MAX_TOTAL_BYTES = int(os.environ.get("GPG_MAX_TOTAL_BYTES", str(256 * 1024 * 1024)))

KEY = pgp.PublicKey(PUBKEY_PATH.read_text(encoding="utf-8"))


class Full(Exception):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(conn()) as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
              id INTEGER PRIMARY KEY,
              received_at TEXT NOT NULL,
              size INTEGER NOT NULL,
              armored TEXT NOT NULL,
              read_at TEXT,
              recipients TEXT NOT NULL DEFAULT '',
              notified INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        columns = {row["name"] for row in c.execute("PRAGMA table_info(messages)")}
        for gone in columns & {"from_name", "ip_hash"}:
            c.execute(f"ALTER TABLE messages DROP COLUMN {gone}")
        if "notified" not in columns:
            c.execute("ALTER TABLE messages ADD COLUMN notified INTEGER NOT NULL DEFAULT 0")
            c.execute("UPDATE messages SET notified = 1")
        if "recipients" not in columns:
            c.execute("ALTER TABLE messages ADD COLUMN recipients TEXT NOT NULL DEFAULT ''")
            for row in c.execute("SELECT id, armored FROM messages").fetchall():
                try:
                    c.execute("UPDATE messages SET recipients = ? WHERE id = ?", (" ".join(pgp.recipients(row["armored"])), row["id"]))
                except pgp.NotPgp:
                    pass


def add(armored: str, recipients: list[str]) -> None:
    size = len(armored)
    with closing(conn()) as c:
        c.execute("BEGIN IMMEDIATE")
        count, total = c.execute("SELECT COUNT(*), COALESCE(SUM(size), 0) FROM messages").fetchone()
        while count + 1 > MAX_MESSAGES or total + size > MAX_TOTAL_BYTES:
            old = c.execute("SELECT id, size FROM messages WHERE read_at IS NOT NULL ORDER BY id LIMIT 1").fetchone()
            if not old:
                c.execute("ROLLBACK")
                raise Full
            c.execute("DELETE FROM messages WHERE id = ?", (old["id"],))
            count, total = count - 1, total - old["size"]
        c.execute(
            "INSERT INTO messages (received_at, size, armored, recipients) VALUES (?, ?, ?, ?)",
            (now_iso(), size, armored, " ".join(recipients)),
        )
        c.execute("COMMIT")


def listing() -> list[dict]:
    with closing(conn()) as c:
        rows = [dict(r) for r in c.execute("SELECT id, received_at, size, read_at, recipients FROM messages ORDER BY id DESC")]
    for row in rows:
        row["recipients"] = row["recipients"].split()
        row["openable"] = KEY.opens(row["recipients"])
    return rows


def get(mid: int) -> dict | None:
    with closing(conn()) as c:
        row = c.execute("SELECT id, received_at, size, read_at, armored FROM messages WHERE id = ?", (mid,)).fetchone()
    return dict(row) if row else None


def mark_read(mid: int) -> None:
    with closing(conn()) as c:
        c.execute("UPDATE messages SET read_at = ? WHERE id = ? AND read_at IS NULL", (now_iso(), mid))


def delete(mid: int) -> bool:
    with closing(conn()) as c:
        return bool(c.execute("DELETE FROM messages WHERE id = ?", (mid,)).rowcount)


def unannounced() -> list[int]:
    with closing(conn()) as c:
        return [r["id"] for r in c.execute("SELECT id FROM messages WHERE notified = 0 AND read_at IS NULL")]


def mark_announced(ids: list[int]) -> None:
    with closing(conn()) as c:
        c.executemany("UPDATE messages SET notified = 1 WHERE id = ?", [(i,) for i in ids])
