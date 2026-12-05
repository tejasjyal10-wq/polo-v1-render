"""POLO v0.8 continuity-aware prompting and robust clip assembly."""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def motion_beats(scene: dict[str, Any]) -> list[str]:
    """Create an actionable motion arc without pretending to run a vision model."""
    action = str(scene.get("action", "")).strip()
    words = re.findall(r"[A-Za-z0-9'-]+", action)
    subject = " ".join(words[:8]) or "the main subject"
    return [
        f"ESTABLISH: show the environment and {subject} preparing to act; use subtle environmental motion.",
        f"ACTION: make the main action visibly progress in stages; show body movement, contact and reaction, not a frozen pose.",
        "REACTION: show a clear consequence in the environment or another character; keep motion readable and physically coherent.",
        "SETTLE: end on a distinct pose or composition that can lead naturally into the next scene.",
    ]


def transition_bridge(previous_scene: dict[str, Any] | None, scene: dict[str, Any]) -> str:
    if not previous_scene:
        return "Opening scene: establish the world and characters clearly."
    explicit = str(previous_scene.get("transition", "")).strip() or str(scene.get("transition", "")).strip()
    prev_location = str(previous_scene.get("location", "the previous location"))
    next_location = str(scene.get("location", "the next location"))
    prev_action = str(previous_scene.get("action", "")).strip()
    previous_props = previous_scene.get("key_props", []) or []
    next_props = scene.get("key_props", []) or []
    prop_context = f" Previous scene props: {previous_props}. Current scene props: {next_props}."
    if explicit:
        return (f"Bridge from scene {previous_scene.get('scene_number')} at {prev_location} to scene "
                f"{scene.get('scene_number')} at {next_location}: {explicit} Preserve causal continuity from: {prev_action}."
                f" Carry forward character positions, travel direction, prop ownership and established world details.{prop_context}")
    if prev_location == next_location:
        return (f"Continue directly from the previous scene in {next_location}; carry forward the final pose, motion direction, "
                f"character positions and object positions. Previous action: {prev_action}.{prop_context}")
    return (f"Create a motivated visual transition from {prev_location} to {next_location}. "
            f"Carry forward the consequence of the previous action ({prev_action}) using a match cut, camera move, "
            f"or character movement. Preserve prop ownership and the same world design.{prop_context} "
            "Do not teleport characters or reset their outfits, carried objects or environment state.")


def scene_prompt(plan: dict[str, Any], scene: dict[str, Any], previous_scene: dict[str, Any] | None = None) -> str:
    """Build a model-agnostic scene prompt from story, character and world canon."""
    character_by_id = {c.get("id"): c for c in plan.get("characters", [])}
    canon = [character_by_id[cid] for cid in scene.get("character_ids", []) if cid in character_by_id]
    rules = plan.get("continuity_rules", [])
    world = plan.get("world_bible", {}) or {}
    beats = motion_beats(scene)
    bridge = transition_bridge(previous_scene, scene)
    parts = [
        f"TITLE: {plan.get('title', 'Story')}",
        f"VISUAL STYLE: {plan.get('visual_style', 'animated')}",
        f"ASPECT RATIO: {plan.get('aspect_ratio', '9:16')}",
        "WORLD BIBLE: " + json.dumps(world, ensure_ascii=False),
        f"SCENE {scene.get('scene_number')}: {scene.get('location', '')}",
        f"ACTION: {scene.get('action', '')}",
        f"CAMERA: {scene.get('camera_movement', '')}",
        f"VISUAL: {scene.get('visual_prompt', '')}",
        f"ENVIRONMENT DETAILS: {scene.get('environment_details', '')}",
        f"LIGHTING: {scene.get('lighting', '') or world.get('lighting', '')}",
        "KEY PROPS: " + json.dumps(scene.get("key_props", []), ensure_ascii=False),
        f"CONTINUITY: {scene.get('continuity_notes', '')}",
        f"SCENE TRANSITION: {bridge}",
        "MOTION BEATS:\n" + "\n".join(f"- {beat}" for beat in beats),
        "CHARACTER CANON: " + json.dumps(canon, ensure_ascii=False),
        "GLOBAL CONTINUITY RULES: " + json.dumps(rules, ensure_ascii=False),
        "RENDER DIRECTION: Keep character identity, face, body proportions, outfit, hair and accessories locked to character canon. "
        "Keep the world palette, lighting logic, architecture, material language and recurring props consistent. "
        "Show one readable continuous animated action with subject movement and environmental response; avoid a static portrait or slideshow. "
        "Do not use teleporting characters, unexplained object movement or unmotivated camera resets. "
        "Respect the requested stylized animation look and do not switch to photorealism. "
        "Use a clear beginning, active middle and resolved end within this scene.",
    ]
    return "\n".join(part for part in parts if part and not part.endswith(": "))


def scene_negative_prompt(
    plan: dict[str, Any], scene: dict[str, Any], user_negative_prompt: str = ""
) -> str:
    """Create reusable anti-drift constraints while preserving user-supplied negatives."""
    defaults = [
        "photorealism", "live action", "static pose", "still image", "slideshow", "character redesign",
        "face identity change", "hair change", "outfit change", "body proportion change", "unrequested extra characters",
        "duplicate characters", "prop teleportation", "objects appearing or disappearing without cause",
        "environment redesign", "lighting flicker", "unmotivated location change", "abrupt scene reset",
        "unreadable motion", "severe motion blur", "low resolution", "text artifacts", "watermarks",
    ]
    canon = {item.get("id"): item for item in plan.get("characters", [])}
    ids = [cid for cid in scene.get("character_ids", []) if cid in canon]
    if ids:
        defaults.append("changing or inconsistent canonical character designs")
    supplied = [part.strip() for part in user_negative_prompt.split(",") if part.strip()]
    combined: list[str] = []
    seen: set[str] = set()
    for item in [*defaults, *supplied]:
        normalized = item.casefold()
        if normalized not in seen:
            seen.add(normalized)
            combined.append(item)
    return ", ".join(combined)


def _probe_media(path: str, ffprobe: str) -> dict[str, Any]:
    """Return the first video stream's geometry and whether any audio exists."""
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "ffprobe could not inspect media")[-1000:])
    try:
        payload = json.loads(proc.stdout or "{}")
        streams = payload.get("streams", [])
    except (json.JSONDecodeError, AttributeError) as exc:
        raise RuntimeError(f"ffprobe returned invalid stream data: {exc}") from exc
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError("scene file contains no video stream")
    raw_duration = video.get("duration") or payload.get("format", {}).get("duration")
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0:
        raise RuntimeError("could not determine the video duration")
    return {
        "has_audio": any(item.get("codec_type") == "audio" for item in streams),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "duration": duration,
    }


def _verify_output(
    path: Path, ffprobe: str, require_audio: bool, expected_video_duration: float
) -> tuple[bool, str | None]:
    """Do not report success for a non-empty but unreadable or incomplete MP4."""
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return False, (proc.stderr or "ffprobe could not read the assembled output")[-1000:]
    try:
        payload = json.loads(proc.stdout or "{}")
        streams = payload.get("streams", [])
    except (json.JSONDecodeError, AttributeError) as exc:
        return False, f"ffprobe returned invalid output data: {exc}"
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if video is None:
        return False, "assembled output contains no video stream"
    kinds = {item.get("codec_type") for item in streams}
    if require_audio and "audio" not in kinds:
        return False, "assembled output lost the expected audio stream"
    raw_duration = video.get("duration") or payload.get("format", {}).get("duration")
    try:
        actual_duration = float(raw_duration)
    except (TypeError, ValueError):
        return False, "could not determine assembled video duration"
    tolerance = max(0.25, expected_video_duration * 0.01)
    if abs(actual_duration - expected_video_duration) > tolerance:
        return False, (
            f"assembled video duration mismatch: expected about {expected_video_duration:.3f}s, "
            f"found {actual_duration:.3f}s"
        )
    return True, None


def assemble_video(scene_files: list[str], output_path: str) -> dict[str, Any]:
    """Assemble every requested scene; normalize mixed audio and reject false success."""
    # Resolve relative scene and output paths once. The concat manifest must not
    # accidentally resolve a project-relative path relative to its own folder.
    requested = [str(Path(path).resolve()) for path in scene_files]
    existing = [path for path in requested if Path(path).is_file()]
    missing = [path for path in requested if not Path(path).is_file()]
    output = Path(output_path).resolve()
    manifest_path = output.with_suffix(".manifest.json")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "scene_files": existing,
        "missing_scene_files": missing,
        "expected_scene_count": len(requested),
        "available_scene_count": len(existing),
        "assembled": False,
        "output": None,
        "method": None,
        "audio_policy": None,
        "reason": None,
    }

    # A stale output from an earlier run must never be mistaken for this run's result.
    try:
        output.unlink(missing_ok=True)
    except OSError as exc:
        manifest["reason"] = f"could_not_clear_previous_output: {exc}"

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if manifest["reason"]:
        pass
    elif not requested:
        manifest["reason"] = "no_scene_files"
    elif missing:
        manifest["reason"] = "missing_scene_files"
    elif not ffmpeg:
        manifest["reason"] = "ffmpeg_not_installed"
    elif not ffprobe:
        manifest["reason"] = "ffprobe_not_installed"
    else:
        try:
            media_info = [_probe_media(path, ffprobe) for path in existing]
            audio_flags = [bool(item["has_audio"]) for item in media_info]
            mixed_audio = any(audio_flags) and not all(audio_flags)
            expected_audio = any(audio_flags)
            manifest["audio_policy"] = (
                "normalize_mixed_audio_and_insert_silence" if mixed_audio
                else ("preserve_audio" if expected_audio else "video_only")
            )

            with tempfile.TemporaryDirectory(prefix=".polo-assembly-", dir=str(output.parent)) as temp_name:
                temp_dir = Path(temp_name)
                concat_files = existing

                # A concat-demuxer stream-copy cannot safely combine clips where
                # some have audio and others do not. Normalize every segment to
                # identical H.264/AAC stream topology and insert silence where
                # necessary so the audio track remains aligned with the video.
                if mixed_audio:
                    width = media_info[0]["width"]
                    height = media_info[0]["height"]
                    if width < 2 or height < 2:
                        raise RuntimeError("first scene has invalid video dimensions")
                    width -= width % 2
                    height -= height % 2
                    video_filter = (
                        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
                        "setsar=1,fps=30,format=yuv420p"
                    )
                    normalized_files: list[str] = []
                    for index, (source, info) in enumerate(zip(existing, media_info), start=1):
                        normalized = temp_dir / f"scene-{index:04d}.mp4"
                        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", source]
                        if not info["has_audio"]:
                            command.extend([
                                "-f", "lavfi", "-i",
                                "anullsrc=channel_layout=stereo:sample_rate=48000",
                            ])
                        command.extend([
                            "-map", "0:v:0",
                            "-map", "0:a:0" if info["has_audio"] else "1:a:0",
                            "-vf", video_filter,
                            "-af", "apad",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                            "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-ar", "48000", "-ac", "2",
                            # Explicitly cap both padded audio and video to the
                            # probed video duration. Relying on -shortest with
                            # infinite apad/anullsrc can overrun AAC audio.
                            "-t", f"{info['duration']:.6f}",
                            "-movflags", "+faststart", str(normalized),
                        ])
                        proc = subprocess.run(command, capture_output=True, text=True, timeout=300)
                        if proc.returncode != 0 or not normalized.is_file() or normalized.stat().st_size == 0:
                            raise RuntimeError(
                                f"could not normalize scene {index}: "
                                f"{(proc.stderr or 'normalization failed')[-1000:]}"
                            )
                        normalized_files.append(str(normalized))
                    concat_files = normalized_files

                list_file = temp_dir / "scenes.concat.txt"
                list_file.write_text(
                    "\n".join("file '" + path.replace("'", "'\\''") + "'" for path in concat_files),
                    encoding="utf-8",
                )
                attempts = [
                    ("stream_copy", [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", "-movflags", "+faststart", str(output)]),
                    ("normalized_reencode", [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                                              "-vf", "scale='trunc(iw/2)*2':'trunc(ih/2)*2',setsar=1", "-c:v", "libx264",
                                              "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                                              "-c:a", "aac", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(output)]),
                ]
                errors = []
                for method, command in attempts:
                    try:
                        proc = subprocess.run(command, capture_output=True, text=True, timeout=300)
                        if proc.returncode == 0 and output.is_file() and output.stat().st_size > 0:
                            expected_duration = sum(float(item["duration"]) for item in media_info)
                            valid, validation_error = _verify_output(
                                output, ffprobe, expected_audio, expected_duration
                            )
                            if valid:
                                manifest.update(assembled=True, output=str(output), method=method)
                                break
                            errors.append(validation_error or "assembled output validation failed")
                        else:
                            errors.append((proc.stderr or f"{method}_failed")[-1200:])
                        output.unlink(missing_ok=True)
                    except (OSError, subprocess.TimeoutExpired) as exc:
                        errors.append(str(exc)[:1200])
                        output.unlink(missing_ok=True)
                if not manifest["assembled"]:
                    manifest["reason"] = " | ".join(errors)[-2000:] or "ffmpeg_failed"
        except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError) as exc:
            manifest["reason"] = f"media_inspection_or_normalization_failed: {str(exc)[:1600]}"
            output.unlink(missing_ok=True)

    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
