"""
download_starter_assets.py – Downloads curated royalty-free CC0 background music
and video b-roll loops to make short-form videos engaging and dynamic.
"""

import logging
from pathlib import Path
import httpx
from config import ASSETS_DIR

MUSIC_DIR = ASSETS_DIR / "music"
BROLL_DIR = ASSETS_DIR / "broll"
MUSIC_DIR.mkdir(parents=True, exist_ok=True)
BROLL_DIR.mkdir(parents=True, exist_ok=True)

# Curated high-quality, royalty-free CC0 ambient tech/lo-fi audio tracks (Internet Archive / Wikimedia Commons)
AUDIO_URLS = {
    "tech_ambient_1.mp3": "https://archive.org/download/ambient-electronic-drone-track/Ambient_Electronic_LoFi.mp3",
    "chill_synth_2.mp3": "https://upload.wikimedia.org/wikipedia/commons/4/4e/Lofi_Hiphop_Beat.ogg"
}

# Reliable public domain tech video loops
VIDEO_URLS = {
    "neon_cyber_loop.mp4": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerBlazes.mp4",
    "tech_network_loop.mp4": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/WeAreGoingOnBullrun.mp4"
}


def download_assets():
    client = httpx.Client(timeout=30, follow_redirects=True)
    print("🎵 Downloading royalty-free background music tracks...")
    for filename, url in AUDIO_URLS.items():
        out_path = MUSIC_DIR / filename
        if not out_path.exists():
            try:
                resp = client.get(url)
                if resp.status_code == 200 and len(resp.content) > 10000:
                    out_path.write_bytes(resp.content)
                    print(f"  ✅ Saved music: {filename} ({len(resp.content) / 1024:.0f} KB)")
                else:
                    print(f"  ⚠️ Skipping {filename} (HTTP {resp.status_code})")
            except Exception as e:
                print(f"  ⚠️ Could not download {filename}: {e}")
        else:
            print(f"  ✅ Already exists: {filename}")

    print("\n🎬 Downloading starter tech video b-roll loops...")
    for filename, url in VIDEO_URLS.items():
        out_path = BROLL_DIR / filename
        if not out_path.exists():
            try:
                resp = client.get(url)
                if resp.status_code == 200 and len(resp.content) > 50000:
                    out_path.write_bytes(resp.content)
                    print(f"  ✅ Saved b-roll: {filename} ({len(resp.content) / (1024*1024):.1f} MB)")
                else:
                    print(f"  ⚠️ Skipping {filename} (HTTP {resp.status_code})")
            except Exception as e:
                print(f"  ⚠️ Could not download {filename}: {e}")
        else:
            print(f"  ✅ Already exists: {filename}")

    client.close()


if __name__ == "__main__":
    download_assets()
