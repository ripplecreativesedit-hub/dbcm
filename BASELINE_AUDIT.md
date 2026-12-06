# Current Pipeline Audit

## Production flow
- `pipeline.py` fetches and ranks stories, generates a concise script and voiceover, finds beat-specific footage, renders a vertical video, and sends it to Telegram for approval.
- `reference_style_renderer.py` is the sole production renderer. It builds full-width editorial visuals, animated captions, a designed closing card, and mixes narration, music, and sound cues before exporting through FFmpeg.
- Output format is 1080x1920 at 30 fps for 12 seconds.
- `media_manager.py` searches Pixabay for three story-specific motion clips and images. When a beat has no asset, the renderer uses animated graphics.
- Uploaders run only after Telegram approval.

## Current limitations
- The edit uses three main story beats, so shot variety is limited.
- Footage quality and relevance depend on the external video searches and available API keys.
- A missing video search now falls back to a moving still or an animated topic graphic instead of an empty media window.
- Visual quality should be improved by adding more beat-level footage, stronger relevance checks, and tighter shot pacing.
