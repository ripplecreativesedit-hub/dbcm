"""
uploader_instagram.py – Official Instagram Graph API (Reels) Uploader.
Uploads Reels for Instagram Business Accounts using the official Graph API.
Enforces 2 posts/day cap.
"""

import time
import logging
from pathlib import Path
import httpx

import database as db
from config import (
    INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_BUSINESS_ACCOUNT_ID,
    MAX_POSTS_PER_DAY, LOGS_DIR
)

logging.basicConfig(
    filename=str(LOGS_DIR / "instagram.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v19.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


def is_configured() -> bool:
    return bool(INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_BUSINESS_ACCOUNT_ID)


def upload_instagram_reel(video_path: Path, script: dict) -> str | None:
    """
    Uploads a Reel to Instagram via the official Graph API Resumable Upload protocol.
    Returns published media ID or None.
    """
    if not is_configured():
        logger.warning("Instagram Graph API credentials not configured in .env. Skipping upload.")
        return None

    today_count = db.get_posts_today("instagram")
    if today_count >= MAX_POSTS_PER_DAY:
        logger.warning(f"Instagram daily post cap reached ({today_count}/{MAX_POSTS_PER_DAY}).")
        return None

    caption = script.get("ig_caption", "")
    account_id = INSTAGRAM_BUSINESS_ACCOUNT_ID
    token = INSTAGRAM_ACCESS_TOKEN
    file_size = video_path.stat().st_size

    client = httpx.Client(timeout=60)

    try:
        # Step 1: Create Resumable Upload Container
        init_url = f"{GRAPH_BASE}/{account_id}/media"
        init_params = {
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": caption,
            "access_token": token
        }
        res = client.post(init_url, data=init_params)
        res_data = res.json()
        if "uri" not in res_data and "id" not in res_data:
            logger.error(f"Failed to initialize IG container: {res_data}")
            return None

        container_id = res_data.get("id")
        upload_uri = res_data.get("uri")

        # Step 2: Upload Video Bytes
        if upload_uri:
            with open(video_path, "rb") as f:
                video_data = f.read()

            upload_headers = {
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(file_size)
            }
            up_res = client.post(upload_uri, headers=upload_headers, content=video_data)
            if up_res.status_code not in (200, 201):
                logger.error(f"Failed to stream reel bytes: {up_res.text}")
                return None

        # Step 3: Wait for Container Processing
        status_url = f"{GRAPH_BASE}/{container_id}"
        for _ in range(20):
            time.sleep(5)
            s_res = client.get(status_url, params={"fields": "status_code", "access_token": token})
            status_data = s_res.json()
            code = status_data.get("status_code")
            logger.info(f"Instagram container {container_id} status: {code}")
            if code == "FINISHED":
                break
            elif code == "ERROR":
                logger.error(f"Instagram processing failed: {status_data}")
                return None

        # Step 4: Publish Reel
        pub_url = f"{GRAPH_BASE}/{account_id}/media_publish"
        pub_res = client.post(pub_url, data={
            "creation_id": container_id,
            "access_token": token
        })
        pub_data = pub_res.json()
        media_id = pub_data.get("id")

        if media_id:
            logger.info(f"Published Instagram Reel: https://instagram.com/p/{media_id}")
            db.increment_posts_today("instagram")
            return media_id
        else:
            logger.error(f"Failed to publish Instagram Reel: {pub_data}")
            return None

    except Exception as e:
        logger.error(f"Instagram upload exception: {e}")
        return None
    finally:
        client.close()
