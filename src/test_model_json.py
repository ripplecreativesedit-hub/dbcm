import json
import re
from groq import Groq
from config import GROQ_API_KEY

client = Groq(api_key=GROQ_API_KEY)

story = {
    "title": "42AI comes out of stealth with $62.5M and a world model that can predict human behavior",
    "source": "TechCrunch AI",
    "summary": "42AI, a startup founded by AI veterans, announced $62.5M in funding...",
    "url": "https://techcrunch.com/..."
}

prompt = f"""You are a scriptwriter for a 12-second vertical AI news reel.
Return ONLY valid JSON with keys: hook, body, payoff, loop_line, cta, yt_title, yt_desc, yt_hashtags, ig_caption, search_terms, source_credit.
Story: {story['title']}
Source: {story['source']}
"""

for model in ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]:
    print(f"\n--- Testing {model} ---")
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.7,
        )
        content = resp.choices[0].message.content
        print(f"Raw response length: {len(content)}")
        parsed = json.loads(content)
        print("Keys:", list(parsed.keys()))
        print("Hook:", parsed.get("hook"))
    except Exception as e:
        print(f"Error with {model}: {e}")
