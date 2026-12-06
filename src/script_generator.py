"""
script_generator.py – Generate video scripts from selected stories using an LLM.
Outputs structured JSON for the rendering pipeline.
"""

import json
import re
import logging
from datetime import datetime, timezone

from openai import OpenAI
from groq import Groq

import database as db
from config import OPENAI_API_KEY, GROQ_API_KEY, LOGS_DIR, DATA_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "scriptgen.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

SCRIPT_PROMPT = """You are a scriptwriter for a 12-second vertical AI news reel.
The target audience is curious, non-technical adults who want to know why AI matters to THEM.

Write a script for this story:
Title: {title}
Source: {source}
Summary: {summary}
URL: {url}

Requirements:
1. **hook** (first second): A punchy, curiosity-driven opening that stops the scroll. Under 7 words.
2. **body**: One clear, conversational sentence of at most 10 words. No jargon. Tell them what changed.
3. **payoff**: One short sentence of at most 7 words on why it matters to the viewer.
4. **loop_line**: A final line that visually/thematically loops back to the hook (makes people rewatch); it is not part of the 12-second narration.
5. **cta**: A short comment keyword CTA, such as "Comment 'LEARN'".
6. **yt_title**: YouTube Shorts title (max 70 chars). Curiosity gap + keyword.
7. **yt_desc**: YouTube description (~150 words) with source credit and relevant hashtags.
8. **yt_hashtags**: 5-8 hashtags as comma-separated string.
9. **ig_caption**: Instagram caption (~100 words) with emojis, source credit, hashtags at end.
10. **creator_take**: Leave this as an EMPTY string "". The creator will fill this in.
11. **search_terms**: exactly 3 concise, concrete stock-footage searches, in order for the hook, key fact, and viewer impact. Each must describe a different visual scene directly tied to that beat; avoid generic terms like “technology”, “AI”, or “futuristic”.
12. **voice and tone**: lively, conversational, sharp, and fast-paced. Sound like a confident human creator, not a template. Use humor only when the story naturally invites it; never force an analogy.
12. **source_credit**: "Source: [Source Name]" — always credit the original source.

CRITICAL RULES:
- No fabricated claims. Only state what the source reports.
- Credit the source in both yt_desc and ig_caption.
- The spoken narration is hook + body + payoff + a two-word comment CTA. Aim for 23–26 spoken words so the 12-second edit stays paced and purposeful; never pad with filler.
- Make each story's hook structurally different from generic AI-news hooks. Avoid canned openings such as “What if…”, “Meet…”, “X just changed everything”, or “This is huge”. Lead with the surprising concrete detail when the source supports it.
- Write narration that can be cut into three clear visual beats: a striking image for the hook, a concrete action or reveal for the fact, and a consequence for the payoff. Avoid repeating the same noun or sentence pattern across beats.
- Keep spoken language easy to caption in quick cuts: short clauses, pronounceable names, and no stacked technical terms. Do not add words merely to fill time.

Return ONLY valid JSON with these exact keys. No markdown, no explanation.
"""


def _get_client():
    if GROQ_API_KEY:
        return "groq", Groq(api_key=GROQ_API_KEY)
    elif OPENAI_API_KEY:
        return "openai", OpenAI(api_key=OPENAI_API_KEY)
    else:
        raise RuntimeError("No LLM API key set.")


def _call_llm(prompt: str) -> str:
    provider, client = _get_client()
    model = "openai/gpt-oss-120b" if provider == "groq" else "gpt-4o-mini"
    logger.info(f"Using {provider}/{model}")

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=2000,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Failed with {model}, falling back to qwen/qwen3.8-27b: {e}")
        response = client.chat.completions.create(
            model="qwen/qwen3.8-27b",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=2000,
        )
        return response.choices[0].message.content.strip()


def generate_script(story: dict) -> dict | None:
    """Generate a video script for a story. Returns parsed script dict or None."""
    learnings_hint = ""
    hook_file = DATA_DIR / "hook_learnings.json"
    if hook_file.exists():
        try:
            learnings = json.loads(hook_file.read_text(encoding="utf-8"))
            hooks = learnings.get("top_hooks", [])
            if hooks:
                learnings_hint = f"\nProven high-retention hook styles to model:\n- " + "\n- ".join(hooks[:3])
        except Exception:
            pass

    prompt = SCRIPT_PROMPT.format(
        title=story["title"],
        source=story["source"],
        summary=story.get("summary", ""),
        url=story["url"],
    )
    if learnings_hint:
        prompt += learnings_hint

    try:
        raw = _call_llm(prompt)

        # Handle markdown code blocks if present
        if "```" in raw:
            match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
            if match:
                raw = match.group(1)
            else:
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]

        script = json.loads(raw)

        # Validate required fields
        required = ["hook", "body", "payoff", "loop_line", "cta",
                     "yt_title", "yt_desc", "yt_hashtags", "ig_caption"]
        for field in required:
            if field not in script:
                logger.error(f"Missing field '{field}' in generated script")
                return None

        # Ensure creator_take is empty
        script["creator_take"] = ""

        # Add metadata
        script["story_id"] = story["id"]
        script["source_credit"] = script.get("source_credit", f"Source: {story['source']}")
        script["search_terms"] = script.get("search_terms", ["technology", "ai", "futuristic"])

        # Word count check for the 12-second spoken cut.
        narration = f"{script['hook']} {script['body']} {script['payoff']}"
        word_count = len(narration.split()) + 2  # Add the two-word spoken comment CTA.
        if word_count > 26:
            logger.warning(f"Script is long ({word_count} words), may exceed 12s")

        script["word_count"] = word_count

        # Save to database
        script_id = db.insert_script(story["id"], script)
        script["script_id"] = script_id

        logger.info(f"Generated script for story #{story['id']}: {word_count} words")
        print(f"✅ Script generated for: {story['title'][:60]}... ({word_count} words)")
        return script

    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e}\nRaw: {raw[:500]}")
        print(f"❌ Script generation returned invalid JSON. Check logs.")
        return None
    except Exception as e:
        logger.error(f"Script generation error: {e}")
        print(f"❌ Script generation failed: {e}")
        return None


def generate_scripts_for_top_stories(n: int = 2) -> list[dict]:
    """Generate scripts for the top N selected stories."""
    from ranker import pick_top_stories

    stories = pick_top_stories(n=n)
    if not stories:
        print("ℹ️  No stories to generate scripts for.")
        return []

    scripts = []
    for story in stories:
        script = generate_script(story)
        if script:
            scripts.append(script)

    print(f"\n📝 Generated {len(scripts)}/{len(stories)} scripts")
    return scripts


if __name__ == "__main__":
    db.init_db()
    scripts = generate_scripts_for_top_stories()
    for s in scripts:
        print(f"\n{'='*60}")
        print(f"Hook: {s['hook']}")
        print(f"Body: {s['body'][:100]}...")
        print(f"Words: {s['word_count']}")
