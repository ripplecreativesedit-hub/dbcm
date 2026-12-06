"""Test Step 3: LLM Ranking of stories."""
import sys
sys.path.insert(0, ".")

import database as db
import ranker

db.init_db()

# Show unscored count
unscored = db.get_unscored_stories(limit=100)
print(f"Unscored stories: {len(unscored)}")

# Rank them (in batches of 10 to stay under token limits)
total_scored = 0
while True:
    batch = db.get_unscored_stories(limit=10)
    if not batch:
        break
    scored = ranker.rank_stories(batch_size=10)
    total_scored += scored
    if scored == 0:
        break

print(f"\nTotal scored: {total_scored}")

# Show top stories
print("\n--- Top 5 Stories ---")
conn = db.get_conn()
rows = conn.execute(
    "SELECT id, title, source, score, novelty, appeal, visual FROM stories WHERE score > 0 ORDER BY score DESC LIMIT 5"
).fetchall()
for r in rows:
    print(f"  #{r['id']} [{r['source']}] score={r['score']:.1f} (N={r['novelty']:.0f} A={r['appeal']:.0f} V={r['visual']:.0f})")
    print(f"    {r['title'][:80]}")
conn.close()
