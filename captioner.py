"""
captioner.py — Transcribe audio with OpenAI Whisper and burn subtitles via ffmpeg.
"""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

import whisper

import config

logger = logging.getLogger(__name__)

_whisper_model: whisper.Whisper | None = None


def _get_model() -> whisper.Whisper:
    global _whisper_model
    if _whisper_model is None:
        logger.info("Loading Whisper model '%s'…", config.WHISPER_MODEL)
        _whisper_model = whisper.load_model(config.WHISPER_MODEL)
    return _whisper_model


def _format_timestamp(seconds: float) -> str:
    """Convert seconds to SRT timestamp format: HH:MM:SS,mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def transcribe(video_path: str) -> tuple[str, str]:
    """
    Transcribe audio from *video_path* using Whisper.

    Returns (srt_content, plain_transcript).
    """
    model = _get_model()
    logger.info("Transcribing: %s", video_path)
    result = model.transcribe(video_path, verbose=False)

    segments = result.get("segments", [])
    plain_parts: list[str] = []
    srt_lines: list[str] = []

    for i, seg in enumerate(segments, start=1):
        start = _format_timestamp(seg["start"])
        end = _format_timestamp(seg["end"])
        text = seg["text"].strip()
        plain_parts.append(text)
        srt_lines.append(f"{i}\n{start} --> {end}\n{text}\n")

    srt_content = "\n".join(srt_lines)
    plain_transcript = " ".join(plain_parts)
    return srt_content, plain_transcript


def save_srt(srt_content: str, video_path: str) -> str:
    """Save SRT alongside the video file and return the .srt path."""
    srt_path = str(Path(video_path).with_suffix(".srt"))
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write(srt_content)
    return srt_path


def burn_subtitles(video_path: str, srt_path: str, out_path: str) -> str | None:
    """
    Burn the SRT subtitles into the video using ffmpeg's subtitles filter.

    Style: large white bold text, black outline, bottom-center.
    Returns the output path, or None on failure.
    """
    # ffmpeg subtitles filter with ASS-style overrides
    subtitle_filter = (
        f"subtitles='{srt_path.replace(chr(92), '/').replace(':', '\\:')}':"
        f"force_style='"
        f"Fontname=Arial,"
        f"Bold=1,"
        f"Fontsize=22,"
        f"PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H00000000,"
        f"Outline=3,"
        f"Shadow=1,"
        f"MarginV=80,"
        f"Alignment=2"
        f"'"
    )

    cmd = [
        config.FFMPEG_BIN, "-y",
        "-i", video_path,
        "-vf", subtitle_filter,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "copy",
        "-movflags", "+faststart",
        out_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("Subtitle burn failed:\n%s", result.stderr[-2000:])
        return None

    return out_path


def add_captions(video: dict) -> dict:
    """
    Full captioning pipeline for one video.

    Adds 'srt_path', 'transcript', and updates 'ready_path' to the
    captioned version.  Returns the updated video dict.
    """
    video_path = video["ready_path"]
    video_id = video["video_id"]

    out_dir = Path(video_path).parent
    captioned_path = str(out_dir / f"{video_id}_captioned.mp4")
    srt_path_candidate = str(Path(video_path).with_suffix(".srt"))

    # Transcribe
    try:
        srt_content, transcript = transcribe(video_path)
    except Exception as exc:
        logger.error("Whisper failed for %s: %s", video_id, exc)
        return video

    srt_path = save_srt(srt_content, video_path)

    # Burn in subtitles
    if not srt_content.strip():
        logger.warning("No speech detected in %s — skipping subtitle burn", video_id)
        return {**video, "srt_path": srt_path, "transcript": ""}

    result_path = burn_subtitles(video_path, srt_path, captioned_path)
    if result_path:
        return {**video, "ready_path": captioned_path, "srt_path": srt_path, "transcript": transcript}
    else:
        # Fall back to uncaptioned version
        return {**video, "srt_path": srt_path, "transcript": transcript}


def caption_all(videos: list[dict]) -> list[dict]:
    """Add captions to all processed videos."""
    return [add_captions(v) for v in videos]
