"""Technical video inspection for POLO Video Intelligence V1.

This first version checks container/stream metadata, black intervals and frozen
segments with FFmpeg. It deliberately does not claim semantic visual understanding;
that requires a configured vision-capable model in a later adapter.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


class VideoInspectionError(RuntimeError):
    pass


def _run(command: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise VideoInspectionError(f"Required executable is not installed: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoInspectionError(f"Video inspection timed out while running {command[0]}.") from exc


def inspect_video(path: str | Path) -> dict[str, Any]:
    """Inspect a local video file and return actionable technical findings."""
    source = Path(path)
    if not source.is_file():
        raise VideoInspectionError("Video file was not found.")
    size = source.stat().st_size
    if size <= 0:
        raise VideoInspectionError("The uploaded video is empty.")
    if not shutil.which("ffprobe"):
        raise VideoInspectionError("FFprobe is unavailable on this server; install FFmpeg/FFprobe to inspect videos.")

    probe = _run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,format_name:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(source),
    ])
    if probe.returncode != 0:
        raise VideoInspectionError("FFprobe could not read this file as a valid media container.")
    try:
        metadata = json.loads(probe.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise VideoInspectionError("FFprobe returned invalid metadata.") from exc

    streams = metadata.get("streams") or []
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    if not video_streams:
        raise VideoInspectionError("No video stream was found in the uploaded file.")
    stream = video_streams[0]
    try:
        duration = float((metadata.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0:
        raise VideoInspectionError("The video duration could not be determined.")

    findings: list[dict[str, Any]] = []
    if duration > 900:
        findings.append({"code": "duration_over_limit", "severity": "warning", "message": "Video exceeds the 15-minute V1 inspection limit."})
    width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
    if width < 480 or height < 480:
        findings.append({"code": "low_resolution", "severity": "warning", "message": f"Video resolution is {width}x{height}; check whether this is sufficient for the intended platform."})

    ffmpeg_available = bool(shutil.which("ffmpeg"))
    filter_log = ""
    if ffmpeg_available and duration <= 900:
        scan = _run([
            "ffmpeg", "-hide_banner", "-i", str(source), "-vf",
            "blackdetect=d=0.20:pix_th=0.10,freezedetect=n=-50dB:d=1.0",
            "-an", "-f", "null", "-",
        ], timeout=90)
        filter_log = (scan.stderr or "")[-30000:]
        for match in re.finditer(r"black_start:([0-9.]+) black_end:([0-9.]+) black_duration:([0-9.]+)", filter_log):
            start, end, span = map(float, match.groups())
            findings.append({
                "code": "black_interval", "severity": "warning",
                "start_seconds": round(start, 3), "end_seconds": round(end, 3),
                "duration_seconds": round(span, 3),
                "message": "A near-black interval was detected; check for an unintended blank or fade.",
            })
        for match in re.finditer(r"freeze_start:([0-9.]+)", filter_log):
            start = float(match.group(1))
            end_match = re.search(r"freeze_end:([0-9.]+) freeze_duration:([0-9.]+)", filter_log[match.end():])
            end = float(end_match.group(1)) if end_match else None
            span = float(end_match.group(2)) if end_match else None
            findings.append({
                "code": "possible_freeze", "severity": "warning",
                "start_seconds": round(start, 3),
                "end_seconds": round(end, 3) if end is not None else None,
                "duration_seconds": round(span, 3) if span is not None else None,
                "message": "A prolonged low-motion interval was detected; verify that the scene is not unintentionally frozen.",
            })

    return {
        "ok": True,
        "inspector_version": "1.0.0",
        "inspection_level": "technical",
        "semantic_analysis_available": False,
        "media": {
            "format": (metadata.get("format") or {}).get("format_name"),
            "duration_seconds": round(duration, 3),
            "file_size_bytes": size,
            "width": width,
            "height": height,
            "video_codec": stream.get("codec_name"),
            "frame_rate": stream.get("r_frame_rate"),
            "audio_present": any(item.get("codec_type") == "audio" for item in streams),
        },
        "checks": {
            "ffprobe_available": True,
            "ffmpeg_available": ffmpeg_available,
            "black_interval_scan": bool(ffmpeg_available and duration <= 900),
            "freeze_scan": bool(ffmpeg_available and duration <= 900),
        },
        "findings": findings,
        "summary": {
            "finding_count": len(findings),
            "status": "review" if findings else "technical_checks_passed",
        },
        "limitations": [
            "This scan cannot determine whether a character performed the intended action.",
            "It cannot verify collisions, object contact, identity consistency, facial expressions or story meaning.",
            "A vision-capable temporal analysis adapter is required for semantic and motion-quality review.",
        ],
    }
