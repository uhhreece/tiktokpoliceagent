# TikTok Police Interaction Repost Agent

Automatically discovers trending police-interaction videos from YouTube and Reddit,
reformats them for TikTok (9:16 vertical), burns in captions and a hook-text overlay,
then outputs a ready-to-review queue for manual posting.

---

## Prerequisites

| Requirement | Install |
|---|---|
| Python 3.10+ | python.org |
| ffmpeg + ffprobe | `winget install ffmpeg` or https://ffmpeg.org |
| Git Bash | (already installed) |

---

## Setup

```bash
cd tiktok-police-agent

# 1. Create a virtual environment
python -m venv .venv
source .venv/Scripts/activate   # Git Bash on Windows

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Configure credentials
cp .env.example .env
# Edit .env and fill in all four API keys
source .env
```

### API Keys

| Key | Where to get it |
|---|---|
| `YOUTUBE_API_KEY` | Google Cloud Console → APIs & Services → YouTube Data API v3 |
| `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` | reddit.com/prefs/apps → create "script" app |
| `ANTHROPIC_API_KEY` | console.anthropic.com |

---

## Usage

```bash
# Full pipeline (discover → download → process → caption → generate → queue)
python main.py

# Skip slow steps during testing
python main.py --skip-captions --skip-content --max-videos 3

# YouTube only
python main.py --skip-reddit

# Reddit only
python main.py --skip-youtube
```

### CLI flags

| Flag | Effect |
|---|---|
| `--skip-youtube` | Skip YouTube discovery |
| `--skip-reddit` | Skip Reddit discovery |
| `--skip-captions` | Skip Whisper transcription (faster) |
| `--skip-content` | Skip Claude API calls (use fallback text) |
| `--max-videos N` | Process at most N videos |

---

## Output

```
output/
├── raw/          ← raw downloaded MP4s (yt-dlp)
├── ready/        ← processed 9:16 vertical MP4s with hook text + captions
│   ├── video_001.mp4
│   ├── video_002.mp4
│   └── ...
├── queue.json    ← post queue with captions, hashtags, suggested times
└── processed.db  ← SQLite deduplication database
```

### queue.json entry

```json
{
  "video_file": "output/ready/video_001.mp4",
  "caption": "...",
  "hashtags": "#LivePD #CopsTV ...",
  "hook_text": "YOU WON'T BELIEVE THIS STOP",
  "source_url": "https://...",
  "suggested_post_time": "2026-03-02T18:00:00+00:00"
}
```

---

## Copyright Notice

LivePD and Cops content is owned by A&E / Paramount Network. Adding commentary
text and captions makes repurposed clips more transformative (fair use argument),
but TikTok may still flag or remove content. Always credit the original source
in your caption. Use at your own risk.

---

## Project Structure

```
tiktok-police-agent/
├── main.py               # Orchestrator
├── config.py             # Settings and API keys
├── sources/
│   ├── youtube_source.py # YouTube Data API v3 discovery
│   └── reddit_source.py  # PRAW Reddit discovery
├── downloader.py         # yt-dlp wrapper + SQLite dedup
├── processor.py          # ffmpeg: 9:16 reformat + hook text burn
├── captioner.py          # Whisper transcription + SRT burn
├── content_writer.py     # Claude API: hook text, caption, hashtags
└── queue_manager.py      # Finalize videos + write queue.json
```
