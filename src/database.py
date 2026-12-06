"""
database.py – SQLite storage for news stories, scripts, and render state.
"""

import sqlite3
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import DB_PATH

def get_conn() -> sqlite3.Connection:
    """Get a connection with WAL mode and row factory."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist."""
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS stories (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        url         TEXT UNIQUE NOT NULL,
        url_hash    TEXT UNIQUE NOT NULL,
        title       TEXT NOT NULL,
        summary     TEXT,
        source      TEXT NOT NULL,
        published   TEXT,
        fetched_at  TEXT NOT NULL,
        score       REAL DEFAULT 0,
        novelty     REAL DEFAULT 0,
        appeal      REAL DEFAULT 0,
        visual      REAL DEFAULT 0,
        selected    INTEGER DEFAULT 0,
        skip_reason TEXT
    );

    CREATE TABLE IF NOT EXISTS scripts (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        story_id    INTEGER NOT NULL REFERENCES stories(id),
        hook        TEXT,
        body        TEXT,
        payoff      TEXT,
        loop_line   TEXT,
        cta         TEXT,
        yt_title    TEXT,
        yt_desc     TEXT,
        yt_hashtags TEXT,
        ig_caption  TEXT,
        creator_take TEXT DEFAULT '',
        status      TEXT DEFAULT 'draft',  -- draft, approved, rejected, rendered, posted
        created_at  TEXT NOT NULL,
        UNIQUE(story_id)
    );

    CREATE TABLE IF NOT EXISTS renders (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        script_id   INTEGER NOT NULL REFERENCES scripts(id),
        file_path   TEXT,
        duration_s  REAL,
        layout      TEXT,
        status      TEXT DEFAULT 'pending',  -- pending, rendering, done, approved, rejected, posted, deleted
        created_at  TEXT NOT NULL,
        yt_video_id TEXT,
        ig_media_id TEXT
    );

    CREATE TABLE IF NOT EXISTS analytics (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        render_id   INTEGER NOT NULL REFERENCES renders(id),
        platform    TEXT NOT NULL,  -- youtube, instagram
        views       INTEGER DEFAULT 0,
        avg_watch_s REAL DEFAULT 0,
        shares      INTEGER DEFAULT 0,
        fetched_at  TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS daily_posts (
        date        TEXT NOT NULL,
        platform    TEXT NOT NULL,
        count       INTEGER DEFAULT 0,
        PRIMARY KEY (date, platform)
    );
    """)
    conn.commit()
    conn.close()


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def story_exists(url: str) -> bool:
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM stories WHERE url_hash = ?", (url_hash(url),)).fetchone()
    conn.close()
    return row is not None


def insert_story(title: str, url: str, summary: str, source: str, published: Optional[str] = None) -> bool:
    """Insert a story if it doesn't exist. Returns True if inserted."""
    if story_exists(url):
        return False
    conn = get_conn()
    try:
        conn.execute(
            """INSERT INTO stories (url, url_hash, title, summary, source, published, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (url, url_hash(url), title, summary or "", source, published or "",
             datetime.now(timezone.utc).isoformat())
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_unscored_stories(limit: int = 50) -> list[dict]:
    """Get stories that haven't been scored yet."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM stories WHERE score = 0 ORDER BY fetched_at DESC LIMIT ?",
        (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_story_scores(story_id: int, novelty: float, appeal: float, visual: float):
    """Update scores for a story."""
    total = (novelty + appeal + visual) / 3
    conn = get_conn()
    conn.execute(
        """UPDATE stories SET novelty=?, appeal=?, visual=?, score=? WHERE id=?""",
        (novelty, appeal, visual, total, story_id)
    )
    conn.commit()
    conn.close()


def get_top_stories(n: int = 2, days: int = 2) -> list[dict]:
    """Get top N unselected stories from the last `days` days."""
    conn = get_conn()
    rows = conn.execute(
        """SELECT * FROM stories
           WHERE score > 0 AND selected = 0
             AND fetched_at > datetime('now', ?)
           ORDER BY score DESC LIMIT ?""",
        (f"-{days} days", n)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_story_selected(story_id: int):
    conn = get_conn()
    conn.execute("UPDATE stories SET selected = 1 WHERE id = ?", (story_id,))
    conn.commit()
    conn.close()


def insert_script(story_id: int, script_data: dict) -> int:
    conn = get_conn()
    cur = conn.execute(
        """INSERT OR REPLACE INTO scripts
           (story_id, hook, body, payoff, loop_line, cta,
            yt_title, yt_desc, yt_hashtags, ig_caption, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (story_id, script_data.get("hook", ""), script_data.get("body", ""),
         script_data.get("payoff", ""), script_data.get("loop_line", ""),
         script_data.get("cta", ""), script_data.get("yt_title", ""),
         script_data.get("yt_desc", ""), script_data.get("yt_hashtags", ""),
         script_data.get("ig_caption", ""),
         datetime.now(timezone.utc).isoformat())
    )
    script_id = cur.lastrowid
    conn.commit()
    conn.close()
    return script_id


def get_posts_today(platform: str) -> int:
    """How many posts have we made today on this platform?"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn = get_conn()
    row = conn.execute(
        "SELECT count FROM daily_posts WHERE date = ? AND platform = ?",
        (today, platform)
    ).fetchone()
    conn.close()
    return row["count"] if row else 0


def increment_posts_today(platform: str):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn = get_conn()
    conn.execute(
        """INSERT INTO daily_posts (date, platform, count) VALUES (?, ?, 1)
           ON CONFLICT(date, platform) DO UPDATE SET count = count + 1""",
        (today, platform)
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"✅ Database initialized at {DB_PATH}")
