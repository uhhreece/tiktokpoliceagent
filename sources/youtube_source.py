"""
youtube_source.py — Discover police-interaction videos via YouTube Data API v3.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Generator

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import config

logger = logging.getLogger(__name__)

# ISO-8601 duration parsing (enough for HH:MM:SS ranges)
def _parse_iso8601_duration(duration: str) -> int:
    """Return duration in seconds from an ISO 8601 duration string (e.g. PT4M13S)."""
    import re
    pattern = re.compile(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", re.IGNORECASE
    )
    match = pattern.match(duration)
    if not match:
        return 0
    hours, minutes, seconds = (int(g or 0) for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _published_after_str(days: int) -> str:
    """Return RFC 3339 timestamp for N days ago."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")


def discover_videos(max_per_term: int = config.YOUTUBE_MAX_RESULTS) -> list[dict]:
    """
    Search YouTube for police-interaction videos and return a deduplicated list
    of metadata dicts.

    Each dict contains:
        video_id, title, url, duration_seconds, channel, published_at, source
    """
    youtube = build("youtube", "v3", developerKey=config.YOUTUBE_API_KEY)
    published_after = _published_after_str(config.YOUTUBE_PUBLISHED_WITHIN_DAYS)

    seen_ids: set[str] = set()
    results: list[dict] = []

    for term in config.YOUTUBE_SEARCH_TERMS:
        logger.info("YouTube search: %r", term)
        try:
            search_resp = (
                youtube.search()
                .list(
                    q=term,
                    part="id,snippet",
                    type="video",
                    order="viewCount",
                    publishedAfter=published_after,
                    maxResults=max_per_term,
                    videoDuration="medium",   # 4–20 min; adjust if needed
                )
                .execute()
            )
        except HttpError as exc:
            logger.error("YouTube search failed for %r: %s", term, exc)
            continue

        video_ids = [
            item["id"]["videoId"]
            for item in search_resp.get("items", [])
            if item["id"].get("videoId") not in seen_ids
        ]
        if not video_ids:
            continue

        # Batch-fetch content details (duration)
        try:
            details_resp = (
                youtube.videos()
                .list(part="contentDetails,snippet", id=",".join(video_ids))
                .execute()
            )
        except HttpError as exc:
            logger.error("YouTube videos.list failed: %s", exc)
            continue

        for item in details_resp.get("items", []):
            vid_id = item["id"]
            if vid_id in seen_ids:
                continue
            seen_ids.add(vid_id)

            snippet = item["snippet"]
            duration_sec = _parse_iso8601_duration(
                item["contentDetails"]["duration"]
            )
            # Skip very short (<30 s) or very long (>20 min) clips
            if duration_sec < 30 or duration_sec > 1200:
                logger.debug("Skipping %s — duration %ds out of range", vid_id, duration_sec)
                continue

            results.append(
                {
                    "video_id": vid_id,
                    "title": snippet["title"],
                    "url": f"https://www.youtube.com/watch?v={vid_id}",
                    "duration_seconds": duration_sec,
                    "channel": snippet.get("channelTitle", ""),
                    "published_at": snippet.get("publishedAt", ""),
                    "source": "youtube",
                }
            )

    logger.info("YouTube discovery complete — %d videos found", len(results))
    return results
