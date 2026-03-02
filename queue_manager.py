"""
queue_manager.py — Finalize videos (burn hook text) and write queue.json.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import processor

logger = logging.getLogger(__name__)


def _next_post_time(offset_days: int = 0) -> str:
    """Return an ISO-8601 string for the next suggested post time."""
    now = datetime.now(timezone.utc)
    post_date = now.date() + timedelta(days=offset_days + 1)
    post_dt = datetime.combine(
        post_date,
        datetime.min.time().replace(hour=config.SUGGESTED_POST_HOUR),
        tzinfo=timezone.utc,
    )
    return post_dt.isoformat()


def finalize_video(video: dict, index: int) -> dict | None:
    """
    Burn hook text into the captioned video and return the final video dict.
    """
    src_path = video.get("ready_path")
    hook_text = video.get("hook_text", "WATCH WHAT HAPPENS NEXT")
    video_id = video["video_id"]

    if not src_path or not os.path.exists(src_path):
        logger.error("Missing ready_path for %s", video_id)
        return None

    out_dir = Path(config.READY_OUTPUT_DIR)
    final_path = str(out_dir / f"video_{index:03d}.mp4")

    result = processor.burn_hook_text(src_path, hook_text, final_path)
    if result is None:
        logger.error("Hook text burn failed for %s — using uncaptioned file", video_id)
        # Still include in queue without hook text
        final_path = src_path

    return {**video, "final_path": final_path}


def build_queue(videos: list[dict], conn: sqlite3.Connection) -> list[dict]:
    """
    Finalize all videos and write queue.json.

    Returns the list of queue entries.
    """
    queue: list[dict] = []

    for i, video in enumerate(videos):
        final = finalize_video(video, i + 1)
        if final is None:
            continue

        # Update DB
        conn.execute(
            "UPDATE processed SET ready_path = ? WHERE video_id = ?",
            (final["final_path"], video["video_id"]),
        )

        entry = {
            "video_file": final["final_path"],
            "caption": final.get("caption", ""),
            "hashtags": final.get("hashtags", ""),
            "hook_text": final.get("hook_text", ""),
            "source_url": final.get("url", ""),
            "source": final.get("source", ""),
            "title": final.get("title", ""),
            "suggested_post_time": _next_post_time(i),
        }
        queue.append(entry)

    conn.commit()

    # Write queue.json
    queue_path = Path(config.QUEUE_JSON_PATH)
    queue_path.parent.mkdir(parents=True, exist_ok=True)

    # Load existing queue and merge (avoid duplicates by video_file)
    existing: list[dict] = []
    if queue_path.exists():
        try:
            with open(queue_path, encoding="utf-8") as f:
                existing = json.load(f)
        except (json.JSONDecodeError, OSError):
            existing = []

    existing_files = {e["video_file"] for e in existing}
    new_entries = [e for e in queue if e["video_file"] not in existing_files]
    merged = existing + new_entries

    with open(queue_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)

    logger.info("Queue updated: %d new entries → %s", len(new_entries), queue_path)
    return queue
