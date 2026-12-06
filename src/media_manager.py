"""
media_manager.py – Unified Visual Asset Resolver.
Implements strict priority ordering and resilient fallback handling:
Priority 1: Real article hero image / photo (extracted via OpenGraph/Twitter meta/article DOM).
Priority 2: Topic-matched Pixabay video or photo (if PIXABAY_API_KEY is configured).
Priority 3: Playwright verified website screenshot (for source review).
Priority 4: Procedural branded cyber/tech visual card.

All downloaded media is cached locally in data/cache/.
"""

import hashlib
import logging
from pathlib import Path
from typing import Optional

from config import DATA_DIR, LOGS_DIR
from screenshot import capture_source_assets
from pixabay import fetch_pixabay_videos, fetch_pixabay_images

logging.basicConfig(
    filename=str(LOGS_DIR / "media.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

import urllib.request
import urllib.parse
import json


def _download(url: str, dest: Path) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r, open(dest, "wb") as f:
            f.write(r.read())
        return dest.exists() and dest.stat().st_size > 1000
    except Exception as e:
        logger.warning(f"Download failed {url}: {e}")
        return False


def fetch_unsplash_image(query: str, slug: str) -> Path | None:
    dest = CACHE_DIR / f"{slug}_unsplash.jpg"
    q = urllib.parse.quote(query)
    url = f"https://source.unsplash.com/1080x1920/?{q}"
    return dest if _download(url, dest) else None


def fetch_pollinations_image(query: str, slug: str) -> Path | None:
    dest = CACHE_DIR / f"{slug}_pollinations.jpg"
    prompt = urllib.parse.quote(f"cinematic tech news photo about {query}, high detail")
    url = f"https://image.pollinations.ai/prompt/{prompt}?width=1080&height=1920&nologo=true"
    return dest if _download(url, dest) else None


def fetch_wikimedia_image(query: str, slug: str) -> Path | None:
    dest = CACHE_DIR / f"{slug}_wikimedia.jpg"
    try:
        api = "https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6&gsrsearch=" + urllib.parse.quote(query) + "&gsrlimit=1&prop=imageinfo&iiprop=url&format=json"
        with urllib.request.urlopen(api, timeout=20) as r:
            data = json.loads(r.read())
        pages = data.get("query", {}).get("pages", {})
        for p in pages.values():
            ii = p.get("imageinfo", [{}])[0]
            url = ii.get("url")
            if url and _download(url, dest):
                return dest
    except Exception as e:
        logger.warning(f"Wikimedia fetch failed: {e}")
    return None


def get_topic_search_query(script: dict, story: dict) -> str:
    """Extracts topic-focused search keywords for stock footage matching."""
    search_terms = script.get("search_terms", [])
    if search_terms and isinstance(search_terms, list) and len(search_terms) > 0:
        return search_terms[0]

    title = story.get("title", "")
    # Fallback to headline nouns
    words = [w for w in title.split() if len(w) > 3 and w.lower() not in ("with", "from", "that", "this", "first")]
    return " ".join(words[:3]) if words else "technology artificial intelligence"


def resolve_visual_assets(story: dict, script: dict, slug: str, include_videos: bool = True) -> dict:
    """
    Resolves all visual assets for the story with prioritized fallbacks.
    Returns:
    {
        "hero_image": Path | None,      # Priority 1: Real article hero image
        "screenshot": Path | None,      # Priority 4: Verified article screenshot
        "broll_videos": list[Path],     # Topic-matched Pixabay videos
        "stock_images": list[Path],     # Secondary stock images
        "source_used": str              # Summary tag for logging & transparency
    }
    """
    resolved = {
        "hero_image": None,
        "screenshot": None,
        "broll_videos": [],
        "stock_images": [],
        "source_used": "procedural"
    }

    url = story.get("url", "")
    query = get_topic_search_query(script, story)
    logger.info(f"Resolving visuals for: '{story.get('title')}' | Topic query: '{query}'")

    # Step 1: Capture Article Assets (Priority 1: Real Hero Image + Priority 4: Page Screenshot)
    if url:
        try:
            logger.info(f"Extracting real article assets from {url}...")
            assets = capture_source_assets(url, slug)
            if assets.get("hero_image") and assets["hero_image"].exists():
                resolved["hero_image"] = assets["hero_image"]
                resolved["source_used"] = "article_hero_image"
                logger.info(f"✅ Found real article hero image: {assets['hero_image'].name}")

            if assets.get("screenshot") and assets["screenshot"].exists():
                resolved["screenshot"] = assets["screenshot"]
                if resolved["source_used"] == "procedural":
                    resolved["source_used"] = "article_screenshot"
        except Exception as e:
            logger.warning(f"Article asset capture failed for {url}: {e}. Falling back...")

    # Step 2: Try Pixabay B-Roll (Priority 2, only if API key present)
    try:
        pixabay_vids = fetch_pixabay_videos(query, max_clips=2) if include_videos else []
        if pixabay_vids:
            resolved["broll_videos"].extend(pixabay_vids)
            resolved["source_used"] += "+pixabay_video"
            logger.info(f"✅ Matched {len(pixabay_vids)} Pixabay video(s) for query '{query}'")
        else:
            # Also check Pixabay images if hero image wasn't found in article
            if not resolved["hero_image"]:
                pix_imgs = fetch_pixabay_images(query, max_images=1)
                if pix_imgs:
                    resolved["hero_image"] = pix_imgs[0]
                    resolved["source_used"] += "+pixabay_image"
                    logger.info(f"✅ Using Pixabay topic image fallback: {pix_imgs[0].name}")
    except Exception as e:
        logger.warning(f"Pixabay visual resolution failed: {e}. Falling back...")

    # Step 3: Gather extra image sources (Unsplash, Pollinations, Wikimedia)
    try:
        for fetcher in (fetch_unsplash_image, fetch_pollinations_image, fetch_wikimedia_image):
            img = fetcher(query, slug)
            if img:
                resolved["stock_images"].append(img)
                logger.info(f"Added stock image: {img.name}")
    except Exception as e:
        logger.warning(f"Extra image sources failed: {e}")

    # Cap b-roll to 4 clips total
    resolved["broll_videos"] = resolved["broll_videos"][:4]
    resolved["stock_images"] = resolved["stock_images"][:12]
    logger.info(f"Visual asset resolution summary: {resolved['source_used']} | images={len(resolved['stock_images'])} videos={len(resolved['broll_videos'])}")
    return resolved


def resolve_scene_assets(scenes, story, script, slug, include_images=True):
    mapping = []
    used = set()
    for sc in scenes:
        sid = sc.get("scene_id")
        query = " ".join(sc.get("asset_search_terms", []) or []) or sc.get("visual_description", "") or story.get("title", "")
        query = query.strip() or "technology artificial intelligence"
        assets = []
        asset_path = None
        asset_type = "image"
        source = "none"
        # Each narrated beat can draw from several distinct stock clips.
        try:
            vids = fetch_pixabay_videos(query, max_clips=3, allow_fallback=False)
            for path in vids:
                if str(path) not in used and Path(path).exists():
                    assets.append({"asset_path": str(path), "asset_type": "video", "source": "pixabay"})
                    used.add(str(path))
        except Exception:
            pass
        if len(assets) < 3:
            low = f"{query} {story.get('title', '')}".lower()
            if any(term in low for term in ("3d", "view", "scene", "diffusion", "render", "synthesis")):
                fallback_queries = ["3d animation rendering", "virtual reality 3d scene"]
            elif any(term in low for term in ("chip", "compute", "server", "data center", "semiconductor")):
                fallback_queries = ["data center server racks", "computer chip closeup"]
            elif any(term in low for term in ("security", "password", "cyber", "attack", "breach")):
                fallback_queries = ["cybersecurity computer code", "digital security lock"]
            else:
                fallback_queries = ["computer coding workstation", "digital data visualization"]
            for fallback_query in fallback_queries:
                try:
                    vids = fetch_pixabay_videos(fallback_query, max_clips=3-len(assets), allow_fallback=False)
                    for path in vids:
                        if str(path) not in used and Path(path).exists():
                            assets.append({"asset_path": str(path), "asset_type": "video", "source": "pixabay_illustrative"})
                            used.add(str(path))
                    if len(assets) >= 3:
                        break
                except Exception:
                    continue
        # Free image sources supplement motion clips; the renderer animates stills.
        if len(assets) < 3 and include_images:
            for fetcher, srcname in ((fetch_pixabay_images, "pixabay"), (fetch_unsplash_image, "unsplash"),
                                    (fetch_pollinations_image, "pollinations"), (fetch_wikimedia_image, "wikimedia")):
                try:
                    if fetcher is fetch_pixabay_images:
                        imgs = fetcher(query, max_images=1, allow_fallback=False)
                        img = imgs[0] if imgs else None
                    else:
                        img = fetcher(query, f"{slug}_s{sid}")
                    if img and Path(img).exists() and str(img) not in used:
                        assets.append({"asset_path": str(img), "asset_type": "image", "source": srcname})
                        used.add(str(img))
                        break
                except Exception:
                    pass
        if assets:
            asset_path = assets[0]["asset_path"]
            asset_type = assets[0]["asset_type"]
            source = assets[0]["source"]
        mapping.append({
            "scene_id": sid,
            "asset_path": str(asset_path) if asset_path else None,
            "asset_type": asset_type,
            "source": source,
            "assets": assets,
            "query": query,
            "relevance": "scene_specific"
        })
    return mapping
