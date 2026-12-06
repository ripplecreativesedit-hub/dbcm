"""Render a preview with the production video renderer."""
import sys
sys.path.insert(0, ".")

from pathlib import Path
from reference_style_renderer import render_reference_style_video
import transcribe

audio = Path(r"C:\Users\richu\.gemini\antigravity\scratch\ai-news-pipeline\data\audio\sample_voice.mp3")
words = transcribe.transcribe_words(audio)
print(f"Transcribed {len(words)} words.")

script = {
    "yt_title": "Google's Orbital AI Server: First Signal Received",
    "source_credit": "Source: The Verge AI"
}

out_video = render_reference_style_video(
    script=script,
    audio_path=audio,
    words=words,
    output_filename="cinematic_test_render"
)

print(f"✅ Rendered cinematic video to: {out_video}")
print(f"File size: {out_video.stat().st_size / 1024:.1f} KB")
