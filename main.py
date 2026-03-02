"""
main.py — Orchestrator for the TikTok Police Interaction Repost Agent.

Pipeline:
  1. Discover videos (YouTube)
  2. Download (yt-dlp, deduplicated via SQLite)
  3. Process (reformat to 9:16 vertical with blur background)
  4. Caption (Whisper transcription + burned-in SRT)
  5. Generate content (Ollama — hook text, caption, hashtags)
  6. Finalize & queue (burn hook text, write queue.json)
"""

from __future__ import annotations

import argparse
import logging
import sys

# Configure logging before any local imports so all modules inherit the handler
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("main")

import config  # noqa: E402
import downloader  # noqa: E402
import processor  # noqa: E402
import captioner  # noqa: E402
import content_writer  # noqa: E402
import queue_manager  # noqa: E402
from sources import youtube_source  # noqa: E402


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="TikTok Police Interaction Repost Agent")
    p.add_argument(
        "--skip-youtube", action="store_true",
        help="Skip YouTube discovery"
    )
    p.add_argument(
        "--skip-captions", action="store_true",
        help="Skip Whisper transcription (faster, no burned-in captions)"
    )
    p.add_argument(
        "--skip-content", action="store_true",
        help="Skip Claude content generation (use fallback text)"
    )
    p.add_argument(
        "--max-videos", type=int, default=None,
        help="Cap total number of videos to process (default: unlimited)"
    )
    return p.parse_args()


def run(args: argparse.Namespace) -> None:
    logger.info("=== TikTok Police Interaction Repost Agent ===")

    # ------------------------------------------------------------------
    # 0. Database init
    # ------------------------------------------------------------------
    conn = downloader.init_db()
    logger.info("Database ready: %s", config.DB_PATH)

    # ------------------------------------------------------------------
    # 1. Discovery
    # ------------------------------------------------------------------
    discovered: list[dict] = []

    if not args.skip_youtube:
        logger.info("--- Step 1: YouTube Discovery ---")
        yt_videos = youtube_source.discover_videos()
        logger.info("Found %d YouTube videos", len(yt_videos))
        discovered.extend(yt_videos)
    else:
        logger.info("Skipping YouTube discovery")

    if not discovered:
        logger.warning("No videos discovered. Check API keys and search terms.")
        return

    # Dedup across sources by URL
    seen_urls: set[str] = set()
    unique: list[dict] = []
    for v in discovered:
        if v["url"] not in seen_urls:
            seen_urls.add(v["url"])
            unique.append(v)
    logger.info("Unique videos after cross-source dedup: %d", len(unique))

    if args.max_videos:
        unique = unique[: args.max_videos]
        logger.info("Capped to %d videos", len(unique))

    # ------------------------------------------------------------------
    # 2. Download
    # ------------------------------------------------------------------
    logger.info("--- Step 2: Download ---")
    downloaded = downloader.download_all(unique, conn)
    if not downloaded:
        logger.warning("No videos downloaded. Exiting.")
        return

    # ------------------------------------------------------------------
    # 3. Process (reformat to 9:16)
    # ------------------------------------------------------------------
    logger.info("--- Step 3: Video Processing ---")
    processed = processor.process_all(downloaded)
    if not processed:
        logger.warning("No videos processed successfully.")
        return

    # ------------------------------------------------------------------
    # 4. Captions (Whisper + ffmpeg)
    # ------------------------------------------------------------------
    if not args.skip_captions:
        logger.info("--- Step 4: Auto-Captions (Whisper) ---")
        captioned = captioner.caption_all(processed)
    else:
        logger.info("Skipping captions")
        captioned = processed

    # ------------------------------------------------------------------
    # 5. Content generation (Claude)
    # ------------------------------------------------------------------
    if not args.skip_content:
        logger.info("--- Step 5: Content Generation (Claude) ---")
        enriched = content_writer.generate_all(captioned)
    else:
        logger.info("Skipping content generation — using fallback text")
        enriched = [
            {
                **v,
                "hook_text": "WATCH WHAT HAPPENS NEXT",
                "caption": f"Check out this police interaction: {v.get('title', '')}",
                "hashtags": "#police #lawenforcement #knowyourrights #bodycam #foryou",
            }
            for v in captioned
        ]

    # ------------------------------------------------------------------
    # 6. Finalize & queue
    # ------------------------------------------------------------------
    logger.info("--- Step 6: Finalize & Queue ---")
    queue = queue_manager.build_queue(enriched, conn)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    logger.info("")
    logger.info("=== PIPELINE COMPLETE ===")
    logger.info("Discovered : %d", len(unique))
    logger.info("Downloaded : %d", len(downloaded))
    logger.info("Processed  : %d", len(processed))
    logger.info("Captioned  : %d", len([v for v in captioned if v.get("transcript") is not None]))
    logger.info("Queued     : %d", len(queue))
    logger.info("")
    logger.info("Review videos in : %s/", config.READY_OUTPUT_DIR)
    logger.info("Queue file       : %s", config.QUEUE_JSON_PATH)
    logger.info("")
    logger.info("When satisfied, post videos manually to TikTok using queue.json")

    conn.close()


if __name__ == "__main__":
    run(_parse_args())
