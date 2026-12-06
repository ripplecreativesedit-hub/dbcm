# Video Pipeline Status

## Current renderer
- `reference_style_renderer.py` is the only video renderer.
- The production video exports at 1080x1920, 30 fps, and 12 seconds. It uses full-width editorial visuals, three story beats, and a designed closing card. Graphics are designed at 720x1280 and upscaled with Lanczos during export.
- Python and Pillow draw the interface, cards, and text animation. FFmpeg assembles the clips, captions, narration, music, and sound cues.
- Voice timing drives karaoke captions and story-beat timing.
- Each of three story beats searches for a topic-specific video or image through Pixabay. Stills get camera motion; a missed search gets an animated topic graphic instead of an empty panel.
- Telegram creator input and final approval remain in the production flow. Publishing is attempted only after approval.

## Known video quality gaps
- Three main beats limit shot variety and can leave long stretches visually repetitive.
- Stock footage can be illustrative rather than footage of the specific event.
- Missing or weak search results lead to graphic-card fallbacks.
- Better beat-level footage, stricter relevance checks, and shorter shot pacing are the next improvement areas.
