"""Test media_manager.py on a real story from the database."""
import sys
sys.path.insert(0, ".")

import database as db
import media_manager

db.init_db()
conn = db.get_conn()
story = conn.execute("SELECT * FROM stories WHERE url LIKE '%theverge%' OR url LIKE '%techcrunch%' LIMIT 1").fetchone()
conn.close()

if not story:
    print("No story found!")
    sys.exit(1)

story_dict = dict(story)
print(f"Testing on story: {story_dict['title']}")
print(f"URL: {story_dict['url']}")

script = {
    "search_terms": ["artificial intelligence", "robotics technology"]
}

assets = media_manager.resolve_visual_assets(story_dict, script, "test_slug_01")
print("\n--- Visual Assets Resolved ---")
print("Hero image:", assets["hero_image"])
print("Screenshot:", assets["screenshot"])
print("B-Roll videos:", assets["broll_videos"])
print("Source used tag:", assets["source_used"])
