"""
reddit_source.py — Discover police-interaction video links via PRAW (Reddit API).
"""

from __future__ import annotations

import logging
import sqlite3
import time
from urllib.parse import urlparse

import praw

import config

logger = logging.getLogger(__name__)

# Domains that are directly downloadable by yt-dlp
_SUPPORTED_DOMAINS = {
    "youtube.com", "youtu.be",
    "v.redd.it", "reddit.com",
    "streamable.com",
    "gfycat.com",
    "rumble.com",
    "dailymotion.com",
    "twitter.com", "x.com",
    "tiktok.com",
    "instagram.com",
    "facebook.com",
    "clips.twitch.tv",
}


def _domain(url: str) -> str:
    return urlparse(url).netloc.lstrip("www.")


def _is_video_url(url: str) -> bool:
    d = _domain(url)
    return any(d == s or d.endswith("." + s) for s in _SUPPORTED_DOMAINS)


def _reddit_client() -> praw.Reddit:
    return praw.Reddit(
        client_id=config.REDDIT_CLIENT_ID,
        client_secret=config.REDDIT_CLIENT_SECRET,
        user_agent=config.REDDIT_USER_AGENT,
    )


def discover_videos(db_conn: sqlite3.Connection) -> list[dict]:
    """
    Browse configured subreddits for video posts from the last N hours.

    Returns a list of dicts:
        video_id (post id), title, url, subreddit, score, source
    Already-processed post IDs (stored in the DB) are skipped.
    """
    reddit = _reddit_client()
    cutoff = time.time() - config.REDDIT_HOURS_BACK * 3600
    results: list[dict] = []
    seen_ids: set[str] = set()

    cur = db_conn.cursor()

    for sub_name in config.REDDIT_SUBREDDITS:
        logger.info("Reddit scan: r/%s", sub_name)
        try:
            subreddit = reddit.subreddit(sub_name)
            posts = list(subreddit.hot(limit=config.REDDIT_POST_LIMIT))
        except Exception as exc:
            logger.error("Failed to fetch r/%s: %s", sub_name, exc)
            continue

        for post in posts:
            # Age filter
            if post.created_utc < cutoff:
                continue

            post_id = post.id
            if post_id in seen_ids:
                continue

            # DB dedup check
            cur.execute("SELECT 1 FROM processed WHERE video_id = ?", (post_id,))
            if cur.fetchone():
                logger.debug("Skipping %s — already processed", post_id)
                continue

            # Only posts that link directly to a video
            url = post.url
            if not _is_video_url(url):
                # Also check for Reddit-hosted video
                if not (hasattr(post, "is_video") and post.is_video):
                    continue

            seen_ids.add(post_id)
            results.append(
                {
                    "video_id": post_id,
                    "title": post.title,
                    "url": url,
                    "subreddit": sub_name,
                    "score": post.score,
                    "source": "reddit",
                }
            )

    logger.info("Reddit discovery complete — %d videos found", len(results))
    return results
