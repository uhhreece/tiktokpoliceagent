"""
content_writer.py — Generate hook text, TikTok captions, and hashtags via Ollama (local, free).
"""

from __future__ import annotations

import json
import logging
import urllib.request
import urllib.error

import config

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a social media content writer specializing in law-enforcement and true-crime \
content for TikTok. Your writing is punchy, informative, and encourages civic engagement \
and respect for due process. You always credit original sources and never glorify \
illegal behavior.

When given video metadata and a transcript excerpt, respond with ONLY valid JSON — \
no markdown fences, no extra text — in this exact schema:

{
  "hook_text": "<6-8 words, ALL CAPS, punchy opener for on-screen text>",
  "caption": "<2-3 sentence TikTok caption that provides context and encourages engagement. Include a call to action. Credit the original source.>",
  "hashtags": "<space-separated string of 10-15 relevant hashtags>"
}
"""

_USER_TEMPLATE = """\
Video title: {title}
Source: {source} ({url})
Duration: {duration} seconds
Transcript excerpt (first ~300 chars): {transcript}

Generate the JSON content for this video.
"""


def _call_ollama(prompt: str) -> str:
    """Send a request to the local Ollama API and return the response text."""
    payload = json.dumps({
        "model": config.OLLAMA_MODEL,
        "prompt": _SYSTEM_PROMPT + "\n\n" + prompt,
        "stream": False,
    }).encode()

    req = urllib.request.Request(
        f"{config.OLLAMA_HOST}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read())
        return data["response"]


def generate_content(video: dict) -> dict:
    """
    Call Ollama to generate hook_text, caption, and hashtags for one video.

    Returns a dict with those three keys, or defaults on failure.
    """
    title = video.get("title", "Police Interaction Video")
    source = video.get("source", "unknown")
    url = video.get("url", "")
    duration = video.get("duration_seconds", 0)
    transcript = (video.get("transcript", "") or "")[:300]

    user_msg = _USER_TEMPLATE.format(
        title=title,
        source=source,
        url=url,
        duration=duration,
        transcript=transcript if transcript else "(no transcript available)",
    )

    try:
        raw = _call_ollama(user_msg).strip()
        # Strip markdown fences if the model includes them
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        logger.info("Content generated for: %s", title[:60])
        return {
            "hook_text": data.get("hook_text", "YOU WON'T BELIEVE THIS").upper(),
            "caption": data.get("caption", ""),
            "hashtags": data.get("hashtags", "#police #lawenforcement"),
        }
    except (json.JSONDecodeError, KeyError, urllib.error.URLError, TimeoutError) as exc:
        logger.error("Content generation failed for %r: %s", title[:60], exc)
        return _fallback_content(title)


def _fallback_content(title: str) -> dict:
    return {
        "hook_text": "WATCH WHAT HAPPENS NEXT",
        "caption": (
            f"Check out this incredible police interaction: {title}. "
            "Know your rights and stay informed. Credit to original creator."
        ),
        "hashtags": (
            "#police #lawenforcement #knowyourrights #policeinteraction "
            "#LivePD #cops #bodycam #trafficstop #viral #foryou"
        ),
    }


def generate_all(videos: list[dict]) -> list[dict]:
    """Generate content metadata for every video. Returns enriched dicts."""
    enriched: list[dict] = []
    for video in videos:
        content = generate_content(video)
        enriched.append({**video, **content})
    return enriched
