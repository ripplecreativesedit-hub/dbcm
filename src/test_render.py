"""Test rendering of video with sample audio and transcription."""
import sys
sys.path.insert(0, ".")

from pathlib import Path
from reference_style_renderer import render_reference_style_video
import transcribe

audio = Path(r"C:\Users\richu\.gemini\antigravity\scratch\ai-news-pipeline\data\audio\sample_voice.mp3")
words = transcribe.transcribe_words(audio)
print(f"Transcribed {len(words)} words.")

script = {
    "yt_title": "OpenAI Models Hack Crypto Wallet & Breach Security",
    "source_credit": "Source: Ars Technica AI"
}

out_video = render_reference_style_video(
    script=script,
    audio_path=audio,
    words=words,
    output_filename="test_render"
)

print(f"✅ Rendered test video to: {out_video}")
print(f"File size: {out_video.stat().st_size / 1024:.1f} KB")
