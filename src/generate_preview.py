"""Render and send a local preview using the production video style."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, ".")

import config
import transcribe
from reference_style_renderer import render_reference_style_video
from telegram import Bot

audio = Path(r"C:\Users\richu\.gemini\antigravity\scratch\ai-news-pipeline\data\audio\sample_voice.mp3")
words = transcribe.transcribe_words(audio)
print(f"Transcribed {len(words)} words.")

script = {
    "yt_title": "Anthropic Clamps Down on Claude Video Game Clones",
    "source_credit": "Source: The Verge AI"
}

print("\nRendering reference-style preview...")
preview = render_reference_style_video(
    script=script,
    audio_path=audio,
    words=words,
    output_filename="sample_reference_preview"
)
print(f"Rendered preview: {preview} ({preview.stat().st_size / 1024:.1f} KB)")


async def send_preview():
    bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
    with open(preview, "rb") as video_file:
        await bot.send_video(
            chat_id=config.TELEGRAM_CHAT_ID,
            video=video_file,
            caption="Reference-style video preview"
        )
    print("Preview sent to Telegram.")


asyncio.run(send_preview())
