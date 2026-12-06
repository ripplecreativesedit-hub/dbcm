"""
analytics.py – Weekly Performance Analyzer and Feedback Loop.
Pulls views, watch time, and shares from YouTube & Instagram.
Ranks top 5 & bottom 5 reels, sends Telegram digest, and extracts
winning hook patterns to reinforce future script generation.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
import httpx

import database as db
from config import (
    DATA_DIR, LOGS_DIR, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET,
    YOUTUBE_REFRESH_TOKEN, INSTAGRAM_ACCESS_TOKEN
)
from telegram_bot import notify_telegram

logging.basicConfig(
    filename=str(LOGS_DIR / "analytics.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

HOOK_LEARNINGS_FILE = DATA_DIR / "hook_learnings.json"


def fetch_youtube_video_stats(video_id: str) -> dict:
    """Fetch views, likes, comment counts for a YouTube Short."""
    if not (YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN):
        return {"views": 0, "likes": 0, "comments": 0}
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=None,
            refresh_token=YOUTUBE_REFRESH_TOKEN,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=YOUTUBE_CLIENT_ID,
            client_secret=YOUTUBE_CLIENT_SECRET
        )
        youtube = build("youtube", "v3", credentials=creds)
        res = youtube.videos().list(part="statistics", id=video_id).execute()
        items = res.get("items", [])
        if items:
            stats = items[0].get("statistics", {})
            return {
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": int(stats.get("commentCount", 0))
            }
    except Exception as e:
        logger.error(f"Error fetching stats for YT {video_id}: {e}")
    return {"views": 0, "likes": 0, "comments": 0}


def fetch_instagram_reel_stats(media_id: str) -> dict:
    """Fetch views, plays, shares for an Instagram Reel."""
    if not INSTAGRAM_ACCESS_TOKEN:
        return {"views": 0, "shares": 0, "likes": 0}
    try:
        url = f"https://graph.facebook.com/v19.0/{media_id}/insights"
        params = {
            "metric": "plays,reach,saved,shares,likes",
            "access_token": INSTAGRAM_ACCESS_TOKEN
        }
        res = httpx.get(url, params=params, timeout=15)
        if res.status_code == 200:
            data = res.json().get("data", [])
            metrics = {item["name"]: item["values"][0]["value"] for item in data if "values" in item and item["values"]}
            return {
                "views": metrics.get("plays", metrics.get("reach", 0)),
                "shares": metrics.get("shares", 0),
                "likes": metrics.get("likes", 0)
            }
    except Exception as e:
        logger.error(f"Error fetching stats for IG {media_id}: {e}")
    return {"views": 0, "shares": 0, "likes": 0}


def run_weekly_review() -> dict:
    """
    Weekly cron task:
    1. Updates performance metrics for all posted renders.
    2. Identifies Top 5 and Bottom 5 reels.
    3. Saves winning hook patterns.
    4. Sends Telegram summary report.
    """
    conn = db.get_conn()
    renders = conn.execute("""
        SELECT r.id, r.yt_video_id, r.ig_media_id, s.hook, s.yt_title, r.created_at
        FROM renders r
        JOIN scripts s ON r.script_id = s.id
        WHERE r.status = 'posted'
    """).fetchall()

    if not renders:
        logger.info("No posted reels found to analyze.")
        return {}

    scored_reels = []
    for r in renders:
        yt_stats = fetch_youtube_video_stats(r["yt_video_id"]) if r["yt_video_id"] else {}
        ig_stats = fetch_instagram_reel_stats(r["ig_media_id"]) if r["ig_media_id"] else {}

        total_views = yt_stats.get("views", 0) + ig_stats.get("views", 0)
        total_shares = ig_stats.get("shares", 0)

        scored_reels.append({
            "id": r["id"],
            "title": r["yt_title"],
            "hook": r["hook"],
            "total_views": total_views,
            "total_shares": total_shares
        })

    # Sort by views
    scored_reels.sort(key=lambda x: x["total_views"], reverse=True)
    top_5 = scored_reels[:5]
    bottom_5 = scored_reels[-5:] if len(scored_reels) >= 5 else scored_reels

    # Extract winning patterns
    winning_hooks = [r["hook"] for r in top_5 if r["hook"]]
    patterns_data = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "top_hooks": winning_hooks,
        "advice": "Emphasize high curiosity gap, direct personal stakes, and under-10-word punchy phrasing."
    }
    HOOK_LEARNINGS_FILE.write_text(json.dumps(patterns_data, indent=2), encoding="utf-8")

    # Format Telegram Digest
    msg = "📊 *Weekly AI News Reels Performance Report*\n\n"
    msg += "🔥 *Top 5 Performers:*\n"
    for idx, r in enumerate(top_5, 1):
        msg += f"{idx}. *{r['title'][:40]}* — {r['total_views']} views\n   _Hook:_ \"{r['hook']}\"\n"

    msg += "\n📉 *Bottom 5 Performers:*\n"
    for idx, r in enumerate(bottom_5, 1):
        msg += f"{idx}. *{r['title'][:40]}* — {r['total_views']} views\n"

    msg += f"\n💡 *Learnings Saved:* {len(winning_hooks)} winning hook formulas fed back into script engine."

    notify_telegram(msg)
    conn.close()
    return patterns_data


if __name__ == "__main__":
    print("Testing weekly review...")
    run_weekly_review()
