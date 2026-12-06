"""
transcribe.py – Groq Whisper API for word-level timestamped captions.
"""

import logging
from pathlib import Path
from groq import Groq
from config import GROQ_API_KEY, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "transcribe.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def transcribe_words(audio_path: Path) -> list[dict]:
    """
    Calls Groq Whisper API with verbose_json & word timestamps.
    Returns list of {'word': str, 'start': float, 'end': float}.
    """
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is required for Groq Whisper transcription.")

    client = Groq(api_key=GROQ_API_KEY)

    with open(audio_path, "rb") as f:
        transcription = client.audio.transcriptions.create(
            file=(audio_path.name, f),
            model="whisper-large-v3",
            response_format="verbose_json",
            timestamp_granularities=["word"],
            language="en"
        )

    # Groq returns words in transcription.words
    words_data = getattr(transcription, "words", None)
    if not words_data and isinstance(transcription, dict):
        words_data = transcription.get("words", [])

    results = []
    if words_data:
        for w in words_data:
            if isinstance(w, dict):
                results.append({
                    "word": w.get("word", "").strip(),
                    "start": float(w.get("start", 0)),
                    "end": float(w.get("end", 0))
                })
            else:
                results.append({
                    "word": getattr(w, "word", "").strip(),
                    "start": float(getattr(w, "start", 0)),
                    "end": float(getattr(w, "end", 0))
                })
    else:
        logger.warning("No word-level timestamps returned by Whisper.")

    logger.info(f"Transcribed {len(results)} words from {audio_path.name}")
    return results


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        res = transcribe_words(Path(sys.argv[1]))
        print(f"Sample words: {res[:5]}")
