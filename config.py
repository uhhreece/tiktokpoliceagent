"""
config.py — API keys, search terms, and pipeline settings.
Copy this file and fill in your credentials before running.
"""

import os

# ---------------------------------------------------------------------------
# API credentials (read from environment variables or hard-code for local dev)
# ---------------------------------------------------------------------------
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "YOUR_YOUTUBE_API_KEY")
# ---------------------------------------------------------------------------
# Ollama settings (local, free — https://ollama.com)
# ---------------------------------------------------------------------------
OLLAMA_HOST = "http://localhost:11434"
OLLAMA_MODEL = "llama3.2"  # change to any model you've pulled, e.g. "mistral"

# ---------------------------------------------------------------------------
# Discovery settings
# ---------------------------------------------------------------------------
YOUTUBE_SEARCH_TERMS = [
    "LivePD police interaction",
    "Cops TV show arrest",
    "police traffic stop caught on camera",
    "police bodycam interaction",
    "police encounter video",
]
YOUTUBE_MAX_RESULTS = 10          # results per search term
YOUTUBE_PUBLISHED_WITHIN_DAYS = 7 # only videos published in last N days

# ---------------------------------------------------------------------------
# Download settings
# ---------------------------------------------------------------------------
RAW_OUTPUT_DIR = r"D:\Videos\tiktok-police-agent\raw"
READY_OUTPUT_DIR = r"D:\Videos\tiktok-police-agent\ready"
DB_PATH = r"D:\Videos\tiktok-police-agent\processed.db"

# ffmpeg binary path
FFMPEG_BIN = r"C:\Users\reece\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe"
FFPROBE_BIN = r"C:\Users\reece\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin\ffprobe.exe"

# yt-dlp format: best mp4 up to 1080p
YTDLP_FORMAT = "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4][height<=1080]/best"

# ---------------------------------------------------------------------------
# Video processing settings
# ---------------------------------------------------------------------------
TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
MAX_DURATION_SECONDS = 60         # trim to this length for TikTok
BLUR_STRENGTH = 20                # gaussian blur radius for background bars
BACKGROUND_DARKEN = 0.4           # multiply factor (0=black, 1=original)

# ---------------------------------------------------------------------------
# Whisper settings
# ---------------------------------------------------------------------------
WHISPER_MODEL = "base"            # "tiny", "base", "small", "medium", "large"

# ---------------------------------------------------------------------------
# Queue settings
# ---------------------------------------------------------------------------
QUEUE_JSON_PATH = r"D:\Videos\tiktok-police-agent\queue.json"
SUGGESTED_POST_HOUR = 18          # 6 PM local time
