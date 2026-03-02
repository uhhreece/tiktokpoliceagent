"""
downloader.py — Download videos using yt-dlp with deduplication via SQLite.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

import yt_dlp

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def init_db(db_path: str = config.DB_PATH) -> sqlite3.Connection:
    """Create (or open) the SQLite deduplication database."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS processed (
            video_id    TEXT PRIMARY KEY,
            source      TEXT,
            title       TEXT,
            url         TEXT,
            raw_path    TEXT,
            ready_path  TEXT,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    return conn


def mark_downloaded(conn: sqlite3.Connection, video: dict, raw_path: str) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO processed (video_id, source, title, url, raw_path)
        VALUES (:video_id, :source, :title, :url, :raw_path)
        """,
        {**video, "raw_path": raw_path},
    )
    conn.commit()


def mark_ready(conn: sqlite3.Connection, video_id: str, ready_path: str) -> None:
    conn.execute(
        "UPDATE processed SET ready_path = ? WHERE video_id = ?",
        (ready_path, video_id),
    )
    conn.commit()


def is_already_processed(conn: sqlite3.Connection, video_id: str) -> bool:
    cur = conn.execute("SELECT 1 FROM processed WHERE video_id = ?", (video_id,))
    return cur.fetchone() is not None


# ---------------------------------------------------------------------------
# Downloader
# ---------------------------------------------------------------------------

def download_video(video: dict, conn: sqlite3.Connection) -> str | None:
    """
    Download a single video using yt-dlp.

    Returns the local file path on success, or None if skipped / failed.
    """
    video_id = video["video_id"]
    url = video["url"]

    if is_already_processed(conn, video_id):
        logger.info("Skipping %s — already in DB", video_id)
        return None

    out_dir = Path(config.RAW_OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    output_template = str(out_dir / f"{video_id}.%(ext)s")

    ydl_opts = {
        "format": config.YTDLP_FORMAT,
        "outtmpl": output_template,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "merge_output_format": "mp4",
        "ffmpeg_location": str(Path(config.FFMPEG_BIN).parent),
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            # Resolve the actual output filename
            ext = info.get("ext", "mp4")
            raw_path = str(out_dir / f"{video_id}.{ext}")
            if not os.path.exists(raw_path):
                # Fallback — look for any file matching video_id
                candidates = list(out_dir.glob(f"{video_id}.*"))
                raw_path = str(candidates[0]) if candidates else raw_path

        mark_downloaded(conn, video, raw_path)
        logger.info("Downloaded: %s → %s", video_id, raw_path)
        return raw_path

    except yt_dlp.utils.DownloadError as exc:
        logger.error("yt-dlp failed for %s (%s): %s", video_id, url, exc)
        return None


def download_all(videos: list[dict], conn: sqlite3.Connection) -> list[dict]:
    """
    Download all videos in the list.

    Returns enriched video dicts with a 'raw_path' key for successfully
    downloaded files.
    """
    downloaded: list[dict] = []
    for video in videos:
        path = download_video(video, conn)
        if path:
            downloaded.append({**video, "raw_path": path})
    logger.info("Downloaded %d / %d videos", len(downloaded), len(videos))
    return downloaded
