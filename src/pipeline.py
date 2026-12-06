"""
pipeline.py – Master orchestrator for the AI news video pipeline.
Runs stages sequentially to keep RAM under 3GB and prevent system overload.
"""

import sys
import gc
import logging
import traceback
from datetime import datetime, timezone
from pathlib import Path

# Add src to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
import database as db
from config import LOGS_DIR, RENDERS_DIR, MAX_POSTS_PER_DAY
from telegram_bot import notify_error, request_creator_take, request_video_approval
from media_manager import resolve_scene_assets
from voice import generate_speech
from reference_copy import build_reference_copy
from transcribe import transcribe_words
from reference_style_renderer import render_reference_style_video
from uploader_youtube import upload_youtube_short
from uploader_instagram import upload_instagram_reel

logging.basicConfig(
    filename=str(LOGS_DIR / "pipeline.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("pipeline")
_fh = logging.FileHandler(str(LOGS_DIR / "pipeline.log"), encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
logger.addHandler(_fh)



def run_full_pipeline():
    """
    Executes the full automated news short-form video cycle:
    1. Fetch news from RSS/APIs
    2. Rank stories via LLM
    3. Generate script for top stories (max 2)
    4. Send to Telegram for creator take
    5. Screenshot + Voice + Whisper + B-roll
    6. FFmpeg 1080x1920 render (one at a time, <300MB RAM)
    7. Send video to Telegram for final Approve/Reject
    8. Post to YouTube Shorts & Instagram Reels on approval
    """
    db.init_db()
    logger.info("Starting AI News Video Pipeline cycle...")

    try:
        # Check daily posting caps
        yt_posted = db.get_posts_today("youtube")
        ig_posted = db.get_posts_today("instagram")
        if yt_posted >= MAX_POSTS_PER_DAY and ig_posted >= MAX_POSTS_PER_DAY:
            print(f"ℹ️ Daily cap reached ({MAX_POSTS_PER_DAY} posts already made today). Skipping cycle.")
            return

        # Stage 1: Fetch
        print("\n📡 [1/8] Fetching fresh news stories...")
        import feed_fetcher
        feed_results = feed_fetcher.fetch_all()

        # Stage 2: Rank
        print("\n🧠 [2/8] Scoring unscored stories with LLM...")
        import ranker
        ranker.rank_stories(batch_size=15)

        # Stage 3 & 4: Select top story & generate script
        print("\n📝 [3/8] Generating script for top story...")
        import script_generator
        top_stories = ranker.pick_top_stories(n=1)
        if not top_stories:
            print("ℹ️ No eligible top stories found.")
            return

        story = top_stories[0]
        script = script_generator.generate_script(story)
        if not script:
            print("❌ Failed to generate script.")
            return

        # Creator review is part of every production run.
        print("\n📱 [4/8] Sending script to Telegram for creator take...")
        creator_take = request_creator_take(script)
        if creator_take:
            script["creator_take"] = creator_take
            script["body"] = f"{script['body']} Here's my take: {creator_take}."
            print("✅ Injected creator take into script.")

        slug = f"story_{story['id']}_{int(datetime.now().timestamp())}"
        print("\n🎙️ [5/8] Generating an engaging voiceover...")
        reference_copy = build_reference_copy(script)
        script["_reference_copy"] = reference_copy
        narration_text = reference_copy["narration"]
        audio_path = generate_speech(narration_text, f"{slug}_voice", style="playful")
        try:
            words = transcribe_words(audio_path)
        except Exception as exc:
            logger.warning("Word timing transcription failed; renderer will estimate caption timing: %s", exc)
            words = []
        scenes = [
            {"scene_id": i + 1,
             "visual_description": text,
             "asset_search_terms": [reference_copy["search_queries"][i]]}
            for i, text in enumerate([reference_copy["hook"], reference_copy["detail"], reference_copy["payoff"]])
        ]
        print("\n🖼️ Resolving three story-specific visual beats...")
        scene_assets = resolve_scene_assets(scenes, story, script, slug, include_images=True)
        logger.info("Reference scene assets: %s", len(scene_assets))

        # Stage 7: Video Render (One at a time, strict RAM control)
        print("\n🎬 [7/8] Rendering cinematic vertical reel with motion & music...")
        video_path = render_reference_style_video(
            script=script,
            audio_path=audio_path,
            words=words,
            output_filename=slug,
            scene_assets=scene_assets
        )

        # Free memory aggressively
        gc.collect()

        # Record render in database
        conn = db.get_conn()
        cur = conn.execute(
            "INSERT INTO renders (script_id, file_path, layout, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (script.get("script_id", 1), str(video_path), "rotating_3", datetime.now(timezone.utc).isoformat())
        )
        render_id = cur.lastrowid
        conn.commit()
        conn.close()

        # Stage 8: Telegram Approval
        print("\n📲 [8/8] Sending rendered video to Telegram for Approve/Reject...")
        approved = request_video_approval(video_path, script)

        if approved:
            print("\n🚀 Approved! Uploading to official APIs...")
            yt_id = upload_youtube_short(video_path, script)
            ig_id = upload_instagram_reel(video_path, script)

            conn = db.get_conn()
            conn.execute(
                "UPDATE renders SET status='posted', yt_video_id=?, ig_media_id=? WHERE id=?",
                (yt_id, ig_id, render_id)
            )
            conn.commit()
            conn.close()

            # Delete old renders after upload to preserve disk space
            try:
                if video_path.exists():
                    video_path.unlink()
                    logger.info(f"Deleted local render after upload: {video_path}")
            except Exception as e:
                logger.warning(f"Could not delete local render: {e}")

            print(f"🎉 Complete! Video posted to YouTube ({yt_id}) and Instagram ({ig_id}).")
        else:
            print("🚫 Video not approved. Kept in database as rejected.")
            conn = db.get_conn()
            conn.execute("UPDATE renders SET status='rejected' WHERE id=?", (render_id,))
            conn.commit()
            conn.close()

    except Exception as e:
        err_msg = traceback.format_exc()
        logger.error(f"Pipeline execution error: {err_msg}")
        notify_error(f"Pipeline crashed: {e}\n\n{err_msg[-500:]}")
        print(f"❌ Error during pipeline execution: {e}")


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    run_full_pipeline()
