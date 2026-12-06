# Automated AI-News Short-Form Video Pipeline

An autonomous short-form video generation and publishing pipeline. It gathers breaking AI stories, ranks them, drafts video scripts, synthesizes voiceovers, captures dynamic visuals/screenshots/B-roll, renders 12-second 1080x1920 vertical shorts via FFmpeg, sends them to Telegram for human review, and upon approval automatically publishes them to YouTube Shorts and Instagram Reels.

The pipeline is configured to run **four times daily** on GitHub Actions at 9:55 a.m., 12:30 p.m., 5:00 p.m., and 9:00 p.m. IST, without requiring your laptop to remain powered on.

---

## 🏗️ Architecture & Stack

- **Cloud Runner & Automation:** GitHub Actions (`ubuntu-latest`) running four scheduled workflows per day with concurrency locking.
- **State Persistence:** SQLite (`data/news.db`) persisted across GitHub Actions runner instances using rolling cache keys and automated WAL checkpointing, supplemented by 14-day workflow artifact backups.
- **News Sources:** RSS feeds & REST APIs (OpenAI, Anthropic, Google AI, Meta AI, The Verge AI, TechCrunch AI, Ars Technica, Hacker News, HuggingFace daily papers, Reddit r/LocalLLaMA).
- **LLM Ranking & Scripting:** Groq (`openai/gpt-oss-120b` & `qwen/qwen3.8-27b`) via JSON mode.
- **Voice Narration:** ElevenLabs with high-fidelity Microsoft Edge TTS (`edge-tts`) as zero-cost fallback.
- **Captions:** Groq Whisper API (`whisper-large-v3`) with word-level timestamps burned in via ASS subtitle format.
- **Visuals & Motion Engine:**
  - Playwright headless Chromium for real article OpenGraph hero photos & source screenshots (auto-terminates).
  - FFmpeg Ken Burns continuous camera push-in zoom on every scene.
  - Ambient lo-fi tech background music with automatic ducking under narration (-22dB).
  - Pixabay API video & image integration for instant topic-matched B-roll.
- **Rendering Engine:** FFmpeg direct stream rendering (optimized for low RAM footprint).
- **Human-in-the-Loop Review:** Telegram Bot approval flow with interactive buttons ("Approve & Post 🚀" / "Reject ❌") ensuring uploads happen **only** after creator sign-off.
- **Publishing:** Official YouTube Data API v3 and Instagram Graph API with synthetic media disclosures.

### Video Edit Quality

Each 12-second, 1080×1920 reel is edited as **10 full-screen visual cuts minimum**: three quick phrase-matched shots for each of the hook, finding, and impact beats, followed by a short animated close. Footage fills the 9:16 frame edge to edge; there are no surrounding cards, headers, or duplicate story headlines. One word-timed caption track sits in the lower safe area. The renderer requests up to three distinct Pixabay clips for each beat, uses stills with animated camera moves when only images are available, and draws moving topic graphics locally when no suitable assets are found. It never leaves a beat as a blank frame.

The AI News robot logo is stored as a transparent **4096×4096 PNG** at `assets/brand/logo_4k.png` and fades in above the final comment CTA in every rendered reel.

Cuts within each spoken beat stay direct and motion-matched. The three larger story turns use brief, varied FFmpeg blends; text animates once per beat instead of restarting on every cut. Quiet sound cues mark those story turns, word-timed karaoke captions stay over the narration, and background music ducks under the voice. The editing and motion-graphic renderer uses **FFmpeg and Pillow**, both free and open source. Pixabay footage is optional; without a Pixabay key, locally generated motion graphics still fill every shot.

---

## ☁️ GitHub Actions Cloud Setup Guide

Follow these steps to run the pipeline automatically on GitHub Actions without keeping your laptop on.

### 1. Create a Private GitHub Repository

> [!IMPORTANT]
> Keep the repository **PRIVATE**. Do not create a public repository, as this contains your custom pipeline logic and automation configuration.

1. Go to [GitHub - New Repository](https://github.com/new).
2. Choose a repository name (e.g., `ai-news-pipeline`).
3. Set the visibility to **Private**.
4. Leave "Add a README file", ".gitignore", and "license" unchecked (we already have these locally).
5. Click **Create repository**.

### 2. Connect Your Local Project to GitHub

Open PowerShell and navigate to the project directory:

```powershell
cd C:\Users\richu\.gemini\antigravity\scratch\ai-news-pipeline

# Initialize git if not already done
git init -b main

# Add all files (the updated .gitignore will automatically exclude your local .env, caches, and databases)
git add .

# Verify that .env is NOT staged
git status

# Commit the code
git commit -m "feat: setup automated GitHub Actions workflow and dependencies"

# Link to your private GitHub repository and push
git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/ai-news-pipeline.git
git push -u origin main
```

---

## 🔐 Required Secrets & Variables Setup

In your GitHub repository, navigate to:
**Settings → Secrets and variables → Actions**

Add the following credentials under the **Repository secrets** tab:

### Repository Secrets (`secrets.<NAME>`)

| Secret Name | Required? | Description |
| :--- | :---: | :--- |
| `TELEGRAM_BOT_TOKEN` | **Yes** | Telegram bot token obtained from [@BotFather](https://t.me/BotFather). Required for sending script previews, approval buttons, and failure notifications. |
| `TELEGRAM_CHAT_ID` | **Yes** | Your numeric Telegram chat ID obtained from [@userinfobot](https://t.me/userinfobot) or your bot. |
| `GROQ_API_KEY` | **Yes** | Groq API key for story ranking, script generation, and Whisper word-level timestamping. |
| `OPENAI_API_KEY` | Optional | OpenAI API key (used if Groq is unavailable or for alternative LLM evaluation). |
| `ELEVENLABS_API_KEY` | Optional | ElevenLabs API key for AI voiceover. If omitted, the pipeline defaults to free high-quality `edge-tts`. |
| `ELEVENLABS_VOICE_ID` | Optional | ElevenLabs Voice ID (defaults to 'Adam' / `pNInz6obpgDQGcFmaJgB`). |
| `PIXABAY_API_KEY` | Optional | Pixabay API key for fetching vertical stock video footage. |
| `YOUTUBE_CLIENT_ID` | Optional* | Google OAuth Client ID for YouTube Shorts uploading (*required if auto-posting to YouTube). |
| `YOUTUBE_CLIENT_SECRET` | Optional* | Google OAuth Client Secret for YouTube Shorts uploading. |
| `YOUTUBE_REFRESH_TOKEN` | Optional* | Google OAuth Refresh Token for YouTube Shorts uploading. |
| `INSTAGRAM_ACCESS_TOKEN` | Optional* | Meta Graph API Page Access Token (Never-expiring) for Instagram Reels (*required if auto-posting to Instagram). |
| `INSTAGRAM_BUSINESS_ACCOUNT_ID` | Optional* | Meta Instagram Business Account ID. |

### Repository Variables (`vars.<NAME>`) *(Optional)*

Under the **Variables** tab (or leave unset to use defaults):

| Variable Name | Default | Description |
| :--- | :---: | :--- |
| `TELEGRAM_TAKE_TIMEOUT` | `900` | Timeout in seconds (15 minutes) to wait for an optional creator take response before continuing. |
| `TELEGRAM_APPROVAL_TIMEOUT` | `1800` | Timeout in seconds (30 minutes) to wait for video Approve/Reject button clicks. |

> [!CAUTION]
> **Never commit your `.env` file to version control.** Secrets must only be stored in GitHub Secrets.

---

## ⏱️ Workflow Schedule & Concurrency

The workflow file is located at [`.github/workflows/pipeline.yml`](file:///.github/workflows/pipeline.yml).

### Schedule Configuration
The pipeline is scheduled four times per day in **Indian Standard Time (Asia/Kolkata)**:
- **Target IST Run Times:** `09:55`, `12:30`, `17:00`, and `21:00`.
- **Cron entries:** `55 9,17,21 * * *` and `30 12 * * *`, each using the `Asia/Kolkata` timezone in the workflow file.
- GitHub Actions may start a scheduled run later during busy periods, particularly for jobs scheduled on the hour.

### Concurrency Protection
```yaml
concurrency:
  group: ai-news-pipeline
  cancel-in-progress: false
```
This ensures only one pipeline job runs at any given time, preventing database write conflicts, duplicate story processing, or overlapping Telegram review requests.

### Turning On Cloud Runs
The schedule is already enabled in `.github/workflows/pipeline.yml`, but GitHub will only run it after the workflow is committed and pushed to the repository's **default branch**. Add the required GitHub Secrets first, then commit and push. Scheduled runs use the latest version on that branch. See [GitHub's schedule event documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) for details.

---

## 🔘 How to Run a Manual Workflow

You can trigger the pipeline manually at any time to test changes or generate an immediate video:

1. Open your repository on GitHub in a web browser.
2. Click the **Actions** tab at the top.
3. In the left sidebar, click **AI News Video Pipeline**.
4. Click the **Run workflow** dropdown button on the right.
5. Select branch `main` and click **Run workflow**.

---

## 💾 Preserving State (`data/news.db`) Across Runs

GitHub Actions runners are ephemeral (all local files are discarded when a job finishes). To preserve story history, deduplication hashes, and daily posting counts:

1. **Restoration:** At the start of the job, `actions/cache/restore@v4` searches for the most recently saved cache matching the prefix `news-db-` and restores `data/news.db` (including any `-wal` and `-shm` companion files).
2. **WAL Checkpointing:** At the end of the job, Python triggers `PRAGMA wal_checkpoint(TRUNCATE)` to ensure all committed SQLite transactions are cleanly flushed from the write-ahead log into the main database file.
3. **Saving Cache:** `actions/cache/save@v4` writes the updated database to a unique key:
   `news-db-${{ github.run_id }}-${{ github.run_attempt }}`
   This guarantees that every run generates a fresh cache entry without cache-key collisions.
4. **Artifact Backup:** `actions/upload-artifact@v4` uploads the database as a workflow artifact retained for 14 days, providing a downloadable fallback if caches ever expire.

---

## 📱 Telegram Approval Flow in CI

The pipeline never publishes autonomously without creator approval:

1. **Creator Take Prompt:** The runner formats the draft script and sends an interactive message with buttons: `[Yes, add take]` / `[No, skip]`. If you click "Yes", you can reply with your angle via Telegram.
2. **Video Approval Prompt:** Once the video is rendered via FFmpeg, the runner uploads the MP4 directly into your Telegram chat alongside `[Approve & Post 🚀]` and `[Reject ❌]` buttons.
3. **Outcome:**
   - **Approve:** The runner uploads the reel to YouTube Shorts and Instagram Reels, updates the database status to `posted`, increments the daily post counter, and deletes the local render.
   - **Reject:** The render is marked as `rejected` in the database and discarded without posting.
   - **Timeout:** If no button is clicked within the timeout window (default 30 min in CI), the run safely times out, marks the video as unapproved, and exits without posting.

---

## 📊 Free-Run-Time Allowance & Quota Guidelines

Four runs per day is about **120 workflow runs per month**. Actual runner-minute use depends on how many stories reach rendering and how long Telegram approvals take. If you often miss approval prompts, lower `TELEGRAM_APPROVAL_TIMEOUT` so scheduled jobs do not wait as long.

### Tips to Maximize Efficiency:
- **Respond promptly on Telegram:** Reviewing within 1–2 minutes of receiving the notification keeps runner execution time minimal.
- **Configurable Timeouts:** If you are frequently away, keep `TELEGRAM_APPROVAL_TIMEOUT` set to `1800` (30 mins) or lower so unattended runs do not consume unnecessary minutes.
- **Job Hard Timeout:** The workflow specifies `timeout-minutes: 60` to guarantee that a runner will never hang indefinitely.

---

## 🛠️ Local Development & Testing

You can still run individual steps or full cycles locally on your machine whenever needed:

```powershell
# Run one full cycle locally
python src/pipeline.py

# Test individual components
python src/feed_fetcher.py        # Fetch fresh RSS/news
python src/ranker.py              # Score stories with LLM
python src/script_generator.py    # Generate script
python src/voice.py               # Test voice generation
python src/test_render.py         # Test FFmpeg video render
```
