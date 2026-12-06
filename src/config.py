"""
config.py – Central configuration loader.
Reads .env from the project root, provides typed access to all settings.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RENDERS_DIR = PROJECT_ROOT / "renders"
LOGS_DIR = PROJECT_ROOT / "logs"
ASSETS_DIR = PROJECT_ROOT / "assets"

# Ensure dirs exist
for d in [DATA_DIR, RENDERS_DIR, LOGS_DIR, ASSETS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Ensure FFmpeg bin is in PATH
import shutil
if not shutil.which("ffmpeg"):
    winget_ffmpeg_bin = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages" / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe" / "ffmpeg-9.0.2-full_build" / "bin"
    if winget_ffmpeg_bin.exists():
        os.environ["PATH"] = f"{winget_ffmpeg_bin};{os.environ['PATH']}"


# Load .env
load_dotenv(PROJECT_ROOT / ".env")


def env(key: str, default: str = "") -> str:
    """Get an env var, warn if empty and no default."""
    val = os.getenv(key, default)
    if not val:
        import sys
        try:
            print(f"WARNING: {key} is not set in .env")
        except UnicodeEncodeError:
            sys.stderr.write(f"WARNING: {key} is not set in .env\n")
    return val


# --- API Keys ---
OPENAI_API_KEY = env("OPENAI_API_KEY")
GROQ_API_KEY = env("GROQ_API_KEY")
ELEVENLABS_API_KEY = env("ELEVENLABS_API_KEY")
ELEVENLABS_VOICE_ID = env("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB")  # default: Adam
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")

# --- YouTube ---
YOUTUBE_CLIENT_ID = env("YOUTUBE_CLIENT_ID")
YOUTUBE_CLIENT_SECRET = env("YOUTUBE_CLIENT_SECRET")
YOUTUBE_REFRESH_TOKEN = env("YOUTUBE_REFRESH_TOKEN")

# --- Instagram ---
INSTAGRAM_ACCESS_TOKEN = env("INSTAGRAM_ACCESS_TOKEN")
INSTAGRAM_BUSINESS_ACCOUNT_ID = env("INSTAGRAM_BUSINESS_ACCOUNT_ID")

# --- Database ---
DB_PATH = DATA_DIR / "news.db"

# --- Brand ---
BRAND_BG = "#FFF8F0"       # warm off-white
BRAND_PRIMARY = "#1E1B4B"  # deep indigo
BRAND_ACCENT = "#FF6B6B"   # coral accent

# --- Limits ---
MAX_POSTS_PER_DAY = 2
MAX_RAM_MB = 3000  # 3 GB limit for renders
MAX_RENDER_SECONDS = 180  # 3 min
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
TARGET_DURATION = (20, 35)  # seconds
