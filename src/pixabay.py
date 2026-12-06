"""
pixabay.py – Pixabay API video & image b-roll fetcher.
Downloads high-energy vertical 1080p/720p tech & AI b-roll clips.
Key features:
- Graceful non-mandatory operation (works with or without API key)
- Local caching to prevent re-downloads
- Fallback keyword hierarchy (specific topic -> broad category)
"""

import logging
import re
from pathlib import Path
import httpx
from config import env, DATA_DIR, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "pixabay.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)
# Pixabay requires the API key in the query string; suppress HTTP URL logs so it
# cannot be copied into application logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

PIXABAY_DIR = DATA_DIR / "pixabay"
PIXABAY_DIR.mkdir(parents=True, exist_ok=True)


def _clean_query(query: str) -> str:
    """Sanitize query for Pixabay API (alphanumeric and spaces, max 100 chars)."""
    clean = re.sub(r"[^a-zA-Z0-9\s]", "", query).strip()
    return clean[:80]


def fetch_pixabay_videos(query: str, max_clips: int = 2, allow_fallback: bool = True) -> list[Path]:
    """
    Searches Pixabay for vertical tech/AI video clips.
    Gracefully returns [] if PIXABAY_API_KEY is not configured or query returns no results.
    Broad queries are used only when allow_fallback is true.
    """
    key = env("PIXABAY_API_KEY")
    if not key:
        logger.info("PIXABAY_API_KEY not configured. Skipping Pixabay video fetch.")
        return []

    url = "https://pixabay.com/api/videos/"
    candidate_queries = [_clean_query(query)]
    if allow_fallback:
        candidate_queries.extend(["artificial intelligence", "technology digital", "cyber network"])
    downloaded = []
    client = httpx.Client(timeout=20)

    try:
        for q in candidate_queries:
            if not q or len(downloaded) >= max_clips:
                break

            params = {
                "key": key,
                "q": q,
                "video_type": "all",
                "per_page": 6,
                "safesearch": "true"
            }

            try:
                res = client.get(url, params=params)
                if res.status_code != 200:
                    logger.warning(f"Pixabay video query '{q}' status: {res.status_code}")
                    continue

                hits = res.json().get("hits", [])
                for hit in hits:
                    if len(downloaded) >= max_clips:
                        break
                    if not allow_fallback:
                        query_words = {w.lower() for w in re.findall(r"[a-zA-Z0-9]+", q) if len(w) > 3}
                        tag_words = {w.lower() for w in re.findall(r"[a-zA-Z0-9]+", str(hit.get("tags", "")))}
                        if len(query_words & tag_words) < min(2, len(query_words)):
                            continue

                    videos = hit.get("videos", {})
                    # Find vertical or 16:9 MP4 (medium or small)
                    target_obj = videos.get("medium") or videos.get("small") or videos.get("tiny")
                    if not target_obj:
                        continue

                    target_url = target_obj.get("url")
                    clip_id = hit.get("id")
                    out_file = PIXABAY_DIR / f"pixabay_vid_{clip_id}.mp4"

                    # Local cache check
                    if not out_file.exists():
                        with client.stream("GET", target_url) as stream:
                            with open(out_file, "wb") as f:
                                for chunk in stream.iter_bytes():
                                    f.write(chunk)
                        logger.info(f"Cached Pixabay video: {out_file.name}")

                    if out_file not in downloaded:
                        downloaded.append(out_file)

            except Exception as e:
                logger.error(f"Error querying Pixabay videos for '{q}': {e}")

    finally:
        client.close()

    return downloaded


def fetch_pixabay_images(query: str, max_images: int = 2, allow_fallback: bool = True) -> list[Path]:
    """
    Searches Pixabay for vertical high-resolution imagery.
    Gracefully returns [] if PIXABAY_API_KEY is not configured.
    """
    key = env("PIXABAY_API_KEY")
    if not key:
        return []

    url = "https://pixabay.com/api/"
    candidate_queries = [_clean_query(query)]
    if allow_fallback:
        candidate_queries.extend(["artificial intelligence technology", "cyber tech"])
    downloaded = []
    client = httpx.Client(timeout=15)

    try:
        for q in candidate_queries:
            if not q or len(downloaded) >= max_images:
                break

            params = {
                "key": key,
                "q": q,
                "image_type": "photo",
                "orientation": "vertical",
                "per_page": 5,
                "safesearch": "true"
            }

            try:
                res = client.get(url, params=params)
                if res.status_code != 200:
                    continue

                hits = res.json().get("hits", [])
                for hit in hits:
                    if len(downloaded) >= max_images:
                        break

                    img_url = hit.get("largeImageURL") or hit.get("webformatURL")
                    img_id = hit.get("id")
                    out_path = PIXABAY_DIR / f"pixabay_img_{img_id}.jpg"

                    # Local cache check
                    if not out_path.exists():
                        with client.stream("GET", img_url) as stream:
                            with open(out_path, "wb") as f:
                                for chunk in stream.iter_bytes():
                                    f.write(chunk)
                        logger.info(f"Cached Pixabay image: {out_path.name}")

                    if out_path not in downloaded:
                        downloaded.append(out_path)

            except Exception as e:
                logger.error(f"Error querying Pixabay images for '{q}': {e}")

    finally:
        client.close()

    return downloaded


if __name__ == "__main__":
    print("Testing pixabay module...")
    vids = fetch_pixabay_videos("artificial intelligence")
    print(f"Videos returned: {len(vids)}")
