"""
uploader_youtube.py – Official YouTube Data API v3 Uploader.
Uploads vertical shorts, sets altered/synthetic media declaration,
enforces 2 posts/day cap.
"""

import logging
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

import database as db
from config import (
    YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN,
    MAX_POSTS_PER_DAY, LOGS_DIR
)

logging.basicConfig(
    filename=str(LOGS_DIR / "youtube.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def is_configured() -> bool:
    return bool(YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN)


def upload_youtube_short(video_path: Path, script: dict) -> str | None:
    """
    Uploads vertical video to YouTube Shorts using official YouTube Data API v3.
    Returns video ID if successful, or None.
    """
    if not is_configured():
        logger.warning("YouTube API credentials not configured in .env. Skipping upload.")
        return None

    # Check daily limit
    today_count = db.get_posts_today("youtube")
    if today_count >= MAX_POSTS_PER_DAY:
        logger.warning(f"YouTube daily post cap reached ({today_count}/{MAX_POSTS_PER_DAY}).")
        return None

    try:
        creds = Credentials(
            token=None,
            refresh_token=YOUTUBE_REFRESH_TOKEN,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=YOUTUBE_CLIENT_ID,
            client_secret=YOUTUBE_CLIENT_SECRET
        )
        youtube = build("youtube", "v3", credentials=creds)

        title = script.get("yt_title", "Breaking AI News")
        if not title.endswith("#Shorts") and not title.endswith("#shorts"):
            title = f"{title[:60]} #Shorts"

        description = script.get("yt_desc", "")
        # Append disclosure
        description += f"\n\n[AI Disclosure: This video contains AI-generated synthetic voice and graphics.]\n{script.get('source_credit', '')}"

        tags = [t.strip() for t in script.get("yt_hashtags", "AI,Tech,News").split(",") if t.strip()]
        tags.extend(["Shorts", "AINews", "ArtificialIntelligence"])

        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "28"  # Science & Technology
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
                # Declare altered / synthetic media per YouTube AI disclosure requirements
                "containsSyntheticMedia": True
            }
        }

        media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media
        )

        response = request.execute()
        video_id = response.get("id")
        logger.info(f"Uploaded YouTube Short: https://youtube.com/shorts/{video_id}")
        db.increment_posts_today("youtube")
        return video_id

    except Exception as e:
        logger.error(f"YouTube upload error: {e}")
        return None
