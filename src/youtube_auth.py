"""
youtube_auth.py – One-time OAuth 2.0 flow for YouTube Data API v3.
Authorizes offline access, saves the refresh token to .env without printing it,
and performs a private test upload of renders/test_render.mp4.
"""

import os
import re
import sys
import subprocess
from pathlib import Path

# Force unbuffered stdout
sys.stdout.reconfigure(line_buffering=True)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
sys.path.insert(0, str(SRC_DIR))

import config
from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def run_oauth():
    client_id = config.YOUTUBE_CLIENT_ID
    client_secret = config.YOUTUBE_CLIENT_SECRET
    env_path = PROJECT_ROOT / ".env"
    url_file = PROJECT_ROOT / "data" / "auth_url.txt"

    if not client_id or not client_secret:
        print("❌ Error: YOUTUBE_CLIENT_ID or YOUTUBE_CLIENT_SECRET is missing in .env", flush=True)
        sys.exit(1)

    client_config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost", "http://localhost:8080/"]
        }
    }

    flow = InstalledAppFlow.from_client_config(client_config, scopes=SCOPES)
    port = 8080

    # Build auth URL beforehand
    flow.redirect_uri = f"http://localhost:{port}/"
    auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")

    # Save URL to file for instant retrieval
    url_file.write_text(auth_url, encoding="utf-8")
    print(f"\n🔗 AUTHORIZATION_URL_READY: {auth_url}\n", flush=True)

    # Launch browser on Windows using start command
    try:
        subprocess.Popen(f'start "" "{auth_url}"', shell=True)
    except Exception as e:
        print(f"Could not auto-launch browser: {e}", flush=True)

    print(f"Waiting for authorization callback on port {port}...", flush=True)
    creds = flow.run_local_server(port=port, prompt="consent", access_type="offline", open_browser=False)

    refresh_token = creds.refresh_token
    if not refresh_token:
        print("❌ Error: No refresh token returned. Ensure you approved consent with prompt=consent.", flush=True)
        sys.exit(1)

    # Save to .env without printing the token
    env_content = env_path.read_text(encoding="utf-8")
    if "YOUTUBE_REFRESH_TOKEN=" in env_content:
        updated_env = re.sub(
            r"YOUTUBE_REFRESH_TOKEN=.*",
            f"YOUTUBE_REFRESH_TOKEN={refresh_token}",
            env_content
        )
    else:
        updated_env = env_content + f"\nYOUTUBE_REFRESH_TOKEN={refresh_token}\n"

    env_path.write_text(updated_env, encoding="utf-8")
    print("✅ OAuth flow completed successfully!", flush=True)
    print("✅ YOUTUBE_REFRESH_TOKEN has been securely written to .env (not logged/printed).", flush=True)

    # Clean up auth_url.txt
    if url_file.exists():
        url_file.unlink()

    return creds


def upload_private_test_video(creds: Credentials):
    test_video_path = PROJECT_ROOT / "renders" / "test_render.mp4"
    if not test_video_path.exists():
        print(f"❌ Test video not found at: {test_video_path}", flush=True)
        return

    print("\n🚀 Uploading private test video to verify API credentials...", flush=True)
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": "Pipeline Integration Test (Private)",
            "description": "Automated pipeline integration verification test. Synthetic media declared.",
            "tags": ["Test", "Shorts", "AI"],
            "categoryId": "28"
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True
        }
    }

    media = MediaFileUpload(str(test_video_path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )

    response = request.execute()
    video_id = response.get("id")
    print(f"🎉 Test video successfully uploaded!", flush=True)
    print(f"📺 Video ID: {video_id}", flush=True)
    print(f"🔗 Video URL: https://youtu.be/{video_id} (Privacy: Private)", flush=True)


if __name__ == "__main__":
    credentials = run_oauth()
    upload_private_test_video(credentials)
