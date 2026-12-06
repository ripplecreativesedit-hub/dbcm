"""
ranker.py – Score stories using an LLM API (OpenAI or Groq).
Scores on: novelty (0-10), why-normal-people-care (0-10), visual potential (0-10).
"""

import json
import logging
from typing import Optional

from openai import OpenAI
from groq import Groq

import database as db
from config import OPENAI_API_KEY, GROQ_API_KEY, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "ranker.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

RANKING_PROMPT = """You are an AI news editor for a short-form video channel aimed at a general audience (not just tech people).

Score each story on three dimensions (0-10 each):
1. **novelty**: How new/surprising is this? A major product launch = 9-10, a minor update = 2-3.
2. **appeal**: Why should a normal person care? If it changes daily life = 9-10, if it's only relevant to ML researchers = 2-3.
3. **visual**: How visually interesting could this be in a 30-second video? Demos/screenshots = 8-10, abstract research = 2-3.

Return ONLY a JSON array of objects with keys: "id", "novelty", "appeal", "visual", "reason" (one sentence).

Stories to score:
{stories_json}
"""


def _get_client():
    """Get whichever LLM client is available. Prefer Groq (free tier) for ranking."""
    if GROQ_API_KEY:
        return "groq", Groq(api_key=GROQ_API_KEY)
    elif OPENAI_API_KEY:
        return "openai", OpenAI(api_key=OPENAI_API_KEY)
    else:
        raise RuntimeError("No LLM API key set. Set GROQ_API_KEY or OPENAI_API_KEY in .env")


def _call_llm(prompt: str) -> str:
    """Call the LLM and return the response text."""
    provider, client = _get_client()

    model = "openai/gpt-oss-120b" if provider == "groq" else "gpt-4o-mini"
    logger.info(f"Using {provider}/{model}")

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=2000,
    )
    return response.choices[0].message.content.strip()


def rank_stories(batch_size: int = 10) -> int:
    """Score unscored stories in batches. Returns number of stories scored."""
    stories = db.get_unscored_stories(limit=batch_size)
    if not stories:
        print("ℹ️  No unscored stories to rank.")
        return 0

    # Prepare a slim version for the prompt
    slim = [
        {"id": s["id"], "title": s["title"], "summary": s["summary"][:200], "source": s["source"]}
        for s in stories
    ]

    prompt = RANKING_PROMPT.format(stories_json=json.dumps(slim, indent=2))

    try:
        raw = _call_llm(prompt)
        # Extract JSON from response (handle markdown code blocks)
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        scores = json.loads(raw)

        scored = 0
        for item in scores:
            try:
                db.update_story_scores(
                    story_id=item["id"],
                    novelty=float(item.get("novelty", 0)),
                    appeal=float(item.get("appeal", 0)),
                    visual=float(item.get("visual", 0)),
                )
                logger.info(
                    f"Scored #{item['id']}: N={item.get('novelty')}, A={item.get('appeal')}, "
                    f"V={item.get('visual')} — {item.get('reason', '')}"
                )
                scored += 1
            except Exception as e:
                logger.error(f"Error updating score for #{item.get('id')}: {e}")

        print(f"✅ Scored {scored}/{len(stories)} stories")
        return scored

    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error from LLM: {e}\nRaw: {raw[:500]}")
        print(f"❌ LLM returned invalid JSON. Check logs.")
        return 0
    except Exception as e:
        logger.error(f"Ranking error: {e}")
        print(f"❌ Ranking failed: {e}")
        return 0


def pick_top_stories(n: int = 2) -> list[dict]:
    """Pick top N stories and mark them as selected."""
    top = db.get_top_stories(n=n)
    for story in top:
        db.mark_story_selected(story["id"])
        print(f"🏆 Selected: [{story['source']}] {story['title']} (score: {story['score']:.1f})")
    return top


if __name__ == "__main__":
    db.init_db()
    rank_stories()
    print("\n--- Top stories ---")
    pick_top_stories()
