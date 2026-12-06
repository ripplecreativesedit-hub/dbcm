"""
feed_fetcher.py – Fetch AI news from RSS feeds and APIs.
Deduplicates by URL hash before inserting into SQLite.
"""

import json
import logging
import re
from datetime import datetime, timezone
from typing import Optional

import feedparser
import httpx

import database as db

from config import LOGS_DIR as _LOGS_DIR

logging.basicConfig(
    filename=str(_LOGS_DIR / "fetcher.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# ── RSS Feed Sources ──────────────────────────────────────────────────
RSS_FEEDS = {
    "OpenAI Blog":       "https://openai.com/blog/rss.xml",
    "Anthropic Blog":    "https://www.anthropic.com/rss.xml",
    "Google AI Blog":    "https://blog.google/technology/ai/rss/",
    "Meta AI Blog":      "https://ai.meta.com/blog/rss/",
    "The Verge AI":      "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "TechCrunch AI":     "https://techcrunch.com/category/artificial-intelligence/feed/",
    "Ars Technica AI":   "https://feeds.arstechnica.com/arstechnica/technology-lab",
}

# ── API-Based Sources ─────────────────────────────────────────────────
HN_TOP_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{}.json"
HF_PAPERS_URL = "https://huggingface.co/api/daily_papers"
REDDIT_URL = "https://www.reddit.com/r/LocalLLaMA/hot.json"

AI_KEYWORDS = re.compile(
    r"\b(ai|llm|gpt|claude|gemini|llama|mistral|transformer|diffusion|"
    r"neural|deep.?learn|machine.?learn|openai|anthropic|hugging.?face|"
    r"artificial.?intel|language.?model|multimodal|rag|fine.?tun|"
    r"token|embedding|agent|rlhf|benchmark|open.?source.*model)\b",
    re.IGNORECASE
)


def is_ai_related(title: str, summary: str = "") -> bool:
    """Quick keyword check to filter non-AI stories from general feeds."""
    text = f"{title} {summary}"
    return bool(AI_KEYWORDS.search(text))


def parse_date(entry) -> Optional[str]:
    """Try to extract a date from a feed entry."""
    for field in ("published_parsed", "updated_parsed"):
        val = getattr(entry, field, None)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc).isoformat()
            except Exception:
                pass
    return None


def fetch_rss_feeds() -> int:
    """Fetch all RSS feeds and insert new stories. Returns count of new items."""
    new_count = 0
    client = httpx.Client(timeout=15, follow_redirects=True,
                          headers={"User-Agent": "AINewsPipeline/1.0"})

    for source, url in RSS_FEEDS.items():
        try:
            resp = client.get(url)
            feed = feedparser.parse(resp.text)
            for entry in feed.entries[:15]:  # cap per feed
                title = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                summary = entry.get("summary", "").strip()[:500]

                if not title or not link:
                    continue

                # Filter general feeds for AI relevance
                if source in ("Ars Technica AI",) and not is_ai_related(title, summary):
                    continue

                published = parse_date(entry)
                if db.insert_story(title, link, summary, source, published):
                    new_count += 1
                    logger.info(f"NEW: [{source}] {title}")
        except Exception as e:
            logger.error(f"RSS error for {source}: {e}")

    client.close()
    return new_count


def fetch_hacker_news(limit: int = 30) -> int:
    """Fetch top HN stories, filter for AI relevance."""
    new_count = 0
    client = httpx.Client(timeout=15)

    try:
        resp = client.get(HN_TOP_URL)
        top_ids = resp.json()[:limit]

        for item_id in top_ids:
            try:
                item = client.get(HN_ITEM_URL.format(item_id)).json()
                title = item.get("title", "")
                url = item.get("url", f"https://news.ycombinator.com/item?id={item_id}")

                if not is_ai_related(title):
                    continue

                if db.insert_story(title, url, "", "Hacker News",
                                   datetime.fromtimestamp(item.get("time", 0),
                                                         tz=timezone.utc).isoformat()):
                    new_count += 1
                    logger.info(f"NEW: [HN] {title}")
            except Exception as e:
                logger.error(f"HN item {item_id} error: {e}")
    except Exception as e:
        logger.error(f"HN top stories error: {e}")

    client.close()
    return new_count


def fetch_huggingface_papers() -> int:
    """Fetch daily papers from HuggingFace."""
    new_count = 0
    client = httpx.Client(timeout=15)

    try:
        resp = client.get(HF_PAPERS_URL)
        papers = resp.json()

        for paper in papers[:15]:
            p = paper.get("paper", paper)  # API format may vary
            title = p.get("title", "").strip()
            paper_id = p.get("id", "")
            url = f"https://huggingface.co/papers/{paper_id}" if paper_id else ""
            summary = p.get("summary", "")[:500]

            if not title or not url:
                continue

            if db.insert_story(title, url, summary, "HuggingFace Papers"):
                new_count += 1
                logger.info(f"NEW: [HF] {title}")
    except Exception as e:
        logger.error(f"HuggingFace papers error: {e}")

    client.close()
    return new_count


def fetch_reddit_localllama() -> int:
    """Fetch hot posts from r/LocalLLaMA."""
    new_count = 0
    client = httpx.Client(timeout=15,
                          headers={"User-Agent": "AINewsPipeline/1.0 (by /u/ainewsbot)"})

    try:
        resp = client.get(REDDIT_URL)
        data = resp.json()
        posts = data.get("data", {}).get("children", [])

        for post in posts[:20]:
            d = post.get("data", {})
            title = d.get("title", "").strip()
            url = d.get("url", "")
            selftext = d.get("selftext", "")[:500]
            permalink = d.get("permalink", "")

            if not title:
                continue

            # Use permalink as canonical URL for self-posts
            if not url or "reddit.com" in url:
                url = f"https://www.reddit.com{permalink}"

            created_utc = d.get("created_utc", 0)
            published = datetime.fromtimestamp(created_utc, tz=timezone.utc).isoformat() if created_utc else None

            if db.insert_story(title, url, selftext, "r/LocalLLaMA", published):
                new_count += 1
                logger.info(f"NEW: [Reddit] {title}")
    except Exception as e:
        logger.error(f"Reddit r/LocalLLaMA error: {e}")

    client.close()
    return new_count


def fetch_all() -> dict:
    """Run all fetchers. Returns counts by source type."""
    db.init_db()
    results = {
        "rss": fetch_rss_feeds(),
        "hacker_news": fetch_hacker_news(),
        "huggingface": fetch_huggingface_papers(),
        "reddit": fetch_reddit_localllama(),
    }
    total = sum(results.values())
    logger.info(f"Fetch complete: {total} new stories ({results})")
    print(f"✅ Fetched {total} new stories: {json.dumps(results, indent=2)}")
    return results


if __name__ == "__main__":
    fetch_all()
