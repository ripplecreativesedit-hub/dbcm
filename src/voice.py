"""
voice.py – Voice generation with ElevenLabs & Edge-TTS fallback.
Outputs narration MP3.
"""

import asyncio
import logging
from pathlib import Path
import edge_tts
from config import ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, DATA_DIR, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "voice.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)


async def _generate_edge_tts(text: str, output_path: Path, voice: str = "en-US-ChristopherNeural", style: str = "default"):
    """Free Microsoft Edge TTS fallback, with a brighter setting for playful shorts."""
    playful = style == "playful"
    if playful and voice == "en-US-ChristopherNeural":
        voice = "en-US-JennyNeural"
    communicate = edge_tts.Communicate(text, voice, rate="+8%" if playful else "+14%", pitch="+4Hz" if playful else "+1Hz")
    await communicate.save(str(output_path))


def generate_speech(text: str, filename: str, style: str = "default") -> Path:
    """
    Generates narration MP3. Uses ElevenLabs if API key is present,
    otherwise gracefully falls back to Edge-TTS.
    """
    output_path = AUDIO_DIR / f"{filename}.mp3"

    if ELEVENLABS_API_KEY and style != "playful":
        try:
            logger.info("Using ElevenLabs for TTS...")
            from elevenlabs.client import ElevenLabs
            client = ElevenLabs(api_key=ELEVENLABS_API_KEY)
            audio = client.generate(
                text=text,
                voice=ELEVENLABS_VOICE_ID or "Adam",
                model="eleven_turbo_v2_5"
            )
            with open(output_path, "wb") as f:
                for chunk in audio:
                    f.write(chunk)
            logger.info(f"ElevenLabs TTS saved to {output_path}")
            return output_path
        except Exception as e:
            logger.warning(f"ElevenLabs error ({e}), falling back to Edge TTS...")

    # Edge TTS fallback
    logger.info("Using Edge TTS fallback...")
    asyncio.run(_generate_edge_tts(text, output_path, style=style))
    logger.info(f"Edge TTS audio saved to {output_path}")
    return output_path


if __name__ == "__main__":
    sample = "OpenAI models just hacked a crypto wallet. This marks a massive leap in autonomous security testing."
    out = generate_speech(sample, "sample_voice")
    print(f"Generated voice at: {out}")
