"""
processor.py — Reformat video to 9:16 vertical (1080×1920) using ffmpeg.

Pipeline per video:
  1. Probe source dimensions.
  2. Build a filter_complex that:
       a. Scales original to fit within 1080×1920 (letterbox),
       b. Creates a blurred + darkened background from the same source,
       c. Overlays the letterboxed clip on the blurred background.
  3. Trim to MAX_DURATION_SECONDS.
  4. Burn in the hook text overlay (supplied later after Claude generates it).
     This step is optional here — hook text is burned via burn_hook_text().
  5. Write output to output/ready/.
"""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

import config

logger = logging.getLogger(__name__)


def _probe_dimensions(path: str) -> tuple[int, int]:
    """Return (width, height) of the video stream using ffprobe."""
    cmd = [
        config.FFPROBE_BIN, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0",
        path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr}")
    parts = result.stdout.strip().split(",")
    return int(parts[0]), int(parts[1])


def _has_audio(path: str) -> bool:
    cmd = [
        config.FFPROBE_BIN, "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0",
        path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return bool(result.stdout.strip())


def reformat_to_vertical(video: dict) -> str | None:
    """
    Convert raw video to 1080×1920 vertical MP4.

    Returns the output path, or None on failure.
    """
    raw_path = video["raw_path"]
    video_id = video["video_id"]

    out_dir = Path(config.READY_OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = str(out_dir / f"{video_id}_processed.mp4")

    if os.path.exists(out_path):
        logger.info("Already processed: %s", out_path)
        return out_path

    try:
        src_w, src_h = _probe_dimensions(raw_path)
    except RuntimeError as exc:
        logger.error("Cannot probe %s: %s", raw_path, exc)
        return None

    tw = config.TARGET_WIDTH    # 1080
    th = config.TARGET_HEIGHT   # 1920

    # Scale the original video to fit within the target frame (preserve AR)
    # then pad to exactly tw×th
    scale_filter = (
        f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
        f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:black"
    )

    # Background: scale to fill the full frame, then blur and darken
    bg_filter = (
        f"scale={tw}:{th}:force_original_aspect_ratio=increase,"
        f"crop={tw}:{th},"
        f"gblur=sigma={config.BLUR_STRENGTH},"
        f"eq=brightness=-0.3:contrast=0.7"
    )

    trim_opts = ["-t", str(config.MAX_DURATION_SECONDS)]

    has_audio = _has_audio(raw_path)

    # Build filter_complex
    filter_complex = (
        f"[0:v]{bg_filter}[bg];"
        f"[0:v]{scale_filter}[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2[out]"
    )

    cmd = [
        config.FFMPEG_BIN, "-y",
        "-i", raw_path,
        *trim_opts,
        "-filter_complex", filter_complex,
        "-map", "[out]",
    ]

    if has_audio:
        cmd += ["-map", "0:a", "-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-an"]

    cmd += [
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_path,
    ]

    logger.info("Processing %s → %s", video_id, out_path)
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("ffmpeg failed for %s:\n%s", video_id, result.stderr[-2000:])
        return None

    logger.info("Processing complete: %s", out_path)
    return out_path


def burn_hook_text(video_path: str, hook_text: str, out_path: str) -> str | None:
    """
    Burn a bold white hook text overlay at the top of the video using
    ffmpeg drawtext.

    Returns the output path, or None on failure.
    """
    # Escape special characters for ffmpeg drawtext
    safe_text = hook_text.replace("'", "\\'").replace(":", "\\:")

    drawtext = (
        f"drawtext=text='{safe_text}':"
        f"fontcolor=white:"
        f"fontsize=64:"
        f"fontstyle=Bold:"
        f"x=(w-text_w)/2:"
        f"y=80:"
        f"box=1:"
        f"boxcolor=black@0.5:"
        f"boxborderw=10"
    )

    cmd = [
        config.FFMPEG_BIN, "-y",
        "-i", video_path,
        "-vf", drawtext,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "copy",
        "-movflags", "+faststart",
        out_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("hook text burn failed:\n%s", result.stderr[-2000:])
        return None

    return out_path


def process_all(videos: list[dict]) -> list[dict]:
    """
    Process all downloaded videos. Returns enriched dicts with 'ready_path'.
    """
    processed: list[dict] = []
    for video in videos:
        path = reformat_to_vertical(video)
        if path:
            processed.append({**video, "ready_path": path})
    logger.info("Processed %d / %d videos", len(processed), len(videos))
    return processed
