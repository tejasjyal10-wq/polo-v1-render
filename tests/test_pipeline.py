import json
import shutil
import subprocess
from pathlib import Path

import pytest

from polo.pipeline import assemble_video, motion_beats, scene_prompt, scene_negative_prompt, transition_bridge


def _make_clip(path: Path, colour: str = "red", audio: bool = False) -> None:
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", f"color=c={colour}:s=320x240:d=0.5:r=12",
    ]
    if audio:
        command.extend(["-f", "lavfi", "-i", "sine=frequency=440:duration=0.5"])
        command.extend(["-c:a", "aac", "-shortest"])
    command.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)])
    subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)


def test_assembly_refuses_to_silently_drop_a_missing_scene(tmp_path, monkeypatch):
    clip = tmp_path / "scene-1.mp4"
    clip.write_bytes(b"fake-video")
    output = tmp_path / "story.mp4"
    output.write_bytes(b"stale-output-from-previous-run")
    monkeypatch.setattr("polo.pipeline.shutil.which", lambda _name: "/usr/bin/ffmpeg")

    result = assemble_video([str(clip), str(tmp_path / "scene-2-missing.mp4")], str(output))

    assert result["assembled"] is False
    assert result["reason"] == "missing_scene_files"
    assert result["expected_scene_count"] == 2
    assert result["available_scene_count"] == 1
    assert len(result["missing_scene_files"]) == 1
    assert not output.exists(), "a stale or partial assembled video must not be left behind"
    saved_manifest = json.loads((tmp_path / "story.manifest.json").read_text(encoding="utf-8"))
    assert saved_manifest["reason"] == "missing_scene_files"


def test_assembly_reports_empty_input(tmp_path):
    result = assemble_video([], str(tmp_path / "empty.mp4"))
    assert result["assembled"] is False
    assert result["reason"] == "no_scene_files"
    assert result["expected_scene_count"] == 0


def test_assembly_rejects_nonempty_output_without_video_stream(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    clip = tmp_path / "input.mp4"
    clip.write_bytes(b"fixture")
    monkeypatch.setattr(
        "polo.pipeline.shutil.which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else ("/usr/bin/ffprobe" if name == "ffprobe" else None),
    )

    def fake_run(command, **_kwargs):
        if command[0] == "/usr/bin/ffprobe":
            inspected_path = Path(command[-1])
            streams = [] if inspected_path.name == "invalid.mp4" else [
                {"codec_type": "video", "width": 320, "height": 240, "duration": "0.5"}
            ]
            return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"streams": streams}))
        Path(command[-1]).write_bytes(b"non-empty-but-not-a-video")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("polo.pipeline.subprocess.run", fake_run)
    output = tmp_path / "invalid.mp4"
    result = assemble_video([str(clip)], str(output))

    assert result["assembled"] is False
    assert "no video stream" in result["reason"]
    assert not output.exists()


def test_ffmpeg_assembles_two_real_test_clips(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed in this environment")
    first = tmp_path / "scene-1.mp4"
    second = tmp_path / "scene-2.mp4"
    _make_clip(first, "red")
    _make_clip(second, "blue")

    result = assemble_video([str(first), str(second)], str(tmp_path / "story.mp4"))

    assert result["assembled"] is True
    assert result["method"] in {"stream_copy", "normalized_reencode"}
    assert Path(result["output"]).is_file()
    assert Path(result["output"]).stat().st_size > 0


def test_motion_and_transition_helpers_keep_scene_context():
    previous = {
        "scene_number": 1,
        "location": "Forest bridge",
        "action": "Aarav runs toward the broken bridge",
        "transition": "The camera follows Aarav across the bridge",
    }
    current = {
        "scene_number": 2,
        "location": "Riverbank",
        "action": "Aarav lands beside the river and looks back",
        "camera_movement": "low tracking shot",
        "visual_prompt": "A stylized riverbank at sunset",
        "character_ids": ["aarav"],
        "environment_details": "The same forest materials and riverbank vegetation continue in the new location.",
        "lighting": "Soft afternoon daylight from the west.",
        "key_props": ["blue compass"],
    }
    plan = {
        "title": "The Crossing",
        "visual_style": "Roblox-inspired 3D animation",
        "aspect_ratio": "9:16",
        "characters": [{"id": "aarav", "name": "Aarav", "appearance": "black hair", "outfit": "blue jacket"}],
        "world_bible": {"setting": "A connected forest and river world", "visual_palette": "deep green and blue",
                        "lighting": "soft afternoon daylight", "atmosphere": "adventurous", "recurring_elements": ["wooden bridges"]},
        "continuity_rules": ["Keep Aarav's outfit unchanged"],
    }
    bridge = transition_bridge(previous, current)
    prompt = scene_prompt(plan, current, previous)
    assert "Forest bridge" in bridge and "Riverbank" in bridge
    assert "Aarav's outfit unchanged" in prompt
    assert "blue jacket" in prompt
    assert "WORLD BIBLE" in prompt and "forest and river world" in prompt
    assert "ENVIRONMENT DETAILS" in prompt and "blue compass" in prompt
    negative = scene_negative_prompt(plan, current, "no blur, static pose")
    assert "outfit change" in negative
    assert "no blur" in negative
    assert negative.count("static pose") == 1
    beats = motion_beats(current)
    assert len(beats) == 4
    assert all(label in " ".join(beats) for label in ("ESTABLISH", "ACTION", "REACTION", "SETTLE"))


def test_assembly_rejects_truncated_video_output(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    clip = tmp_path / "scene.mp4"
    clip.write_bytes(b"fixture")
    monkeypatch.setattr(
        "polo.pipeline.shutil.which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else ("/usr/bin/ffprobe" if name == "ffprobe" else None),
    )

    def fake_run(command, **_kwargs):
        if command[0] == "/usr/bin/ffprobe":
            is_output = Path(command[-1]).name == "truncated.mp4"
            duration = "0.1" if is_output else "0.5"
            return SimpleNamespace(
                returncode=0,
                stderr="",
                stdout=json.dumps({"streams": [{
                    "codec_type": "video", "width": 320, "height": 240, "duration": duration,
                }], "format": {"duration": duration}}),
            )
        Path(command[-1]).write_bytes(b"non-empty-short-video")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("polo.pipeline.subprocess.run", fake_run)
    output = tmp_path / "truncated.mp4"
    result = assemble_video([str(clip)], str(output))

    assert result["assembled"] is False
    assert "duration mismatch" in result["reason"]
    assert not output.exists()


def test_assembly_falls_back_to_normalized_reencode(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    clip = tmp_path / "scene.mp4"
    clip.write_bytes(b"fake-video")
    ffmpeg_calls = []
    monkeypatch.setattr(
        "polo.pipeline.shutil.which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else ("/usr/bin/ffprobe" if name == "ffprobe" else None),
    )

    def fake_run(command, **_kwargs):
        if command[0] == "/usr/bin/ffprobe":
            return SimpleNamespace(
                returncode=0,
                stderr="",
                stdout=json.dumps({"streams": [{"codec_type": "video", "width": 320, "height": 240, "duration": "0.5"}], "format": {"duration": "0.5"}}),
            )
        ffmpeg_calls.append(command)
        if len(ffmpeg_calls) == 1:
            return SimpleNamespace(returncode=1, stderr="stream copy rejected", stdout="")
        Path(command[-1]).write_bytes(b"encoded-video")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("polo.pipeline.subprocess.run", fake_run)
    result = assemble_video([str(clip)], str(tmp_path / "reencoded.mp4"))

    assert result["assembled"] is True
    assert result["method"] == "normalized_reencode"
    assert len(ffmpeg_calls) == 2
    assert "libx264" in ffmpeg_calls[1]


@pytest.mark.parametrize("audio_first", [True, False])
def test_ffmpeg_preserves_audio_when_mixing_audio_and_silent_scenes(tmp_path, audio_first):
    import re

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg and ffprobe are required for the mixed-audio integration test")

    audio_clip = tmp_path / "scene-with-audio.mp4"
    silent_clip = tmp_path / "scene-without-audio.mp4"
    _make_clip(audio_clip, "red", audio=True)
    _make_clip(silent_clip, "blue", audio=False)
    clips = [audio_clip, silent_clip] if audio_first else [silent_clip, audio_clip]

    result = assemble_video([str(path) for path in clips], str(tmp_path / f"mixed-{audio_first}.mp4"))

    assert result["assembled"] is True
    assert result["audio_policy"] == "normalize_mixed_audio_and_insert_silence"
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json", result["output"]],
        check=True, capture_output=True, text=True, timeout=30,
    )
    streams = json.loads(probe.stdout)["streams"]
    assert {item["codec_type"] for item in streams} == {"video", "audio"}
    durations = [float(item["duration"]) for item in streams if item.get("duration")]
    assert durations and max(durations) - min(durations) < 0.12

    # Verify the audio is in the matching scene, not merely present somewhere
    # in the final file. AAC silence is expected to be near the -91 dB floor.
    expected = ["audio", "silent"] if audio_first else ["silent", "audio"]
    for index, kind in enumerate(expected):
        start = index * 0.5 + 0.05
        end = (index + 1) * 0.5 - 0.05
        measured = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", result["output"], "-af",
             f"atrim=start={start}:end={end},volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, timeout=30,
        )
        match = re.search(r"mean_volume: ([^ ]+) dB", measured.stderr)
        assert measured.returncode == 0 and match, measured.stderr
        mean_volume = float(match.group(1))
        if kind == "audio":
            assert mean_volume > -50
        else:
            assert mean_volume < -70


def test_ffmpeg_keeps_all_silent_scenes_video_only(tmp_path):
    ffprobe = shutil.which("ffprobe")
    if not shutil.which("ffmpeg") or not ffprobe:
        pytest.skip("FFmpeg and ffprobe are required for the silent-video integration test")
    first = tmp_path / "silent-1.mp4"
    second = tmp_path / "silent-2.mp4"
    _make_clip(first, "red")
    _make_clip(second, "blue")

    result = assemble_video([str(first), str(second)], str(tmp_path / "silent-story.mp4"))

    assert result["assembled"] is True
    assert result["audio_policy"] == "video_only"
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", result["output"]],
        check=True, capture_output=True, text=True, timeout=30,
    )
    assert {item["codec_type"] for item in json.loads(probe.stdout)["streams"]} == {"video"}


def test_assembly_resolves_relative_scene_and_output_paths(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("clips").mkdir()
    Path("outputs").mkdir()
    first = Path("clips/scene-1.mp4")
    second = Path("clips/scene-2.mp4")
    _make_clip(first, "red")
    _make_clip(second, "blue")

    result = assemble_video([str(first), str(second)], "outputs/story.mp4")

    assert result["assembled"] is True
    assert Path(result["output"]).is_absolute()
    manifest = json.loads(Path("outputs/story.manifest.json").read_text(encoding="utf-8"))
    assert all(Path(item).is_absolute() for item in manifest["scene_files"])

def test_ffmpeg_preserves_matching_audio_streams(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg and ffprobe are required for the audio integration test")

    clips = [tmp_path / "av-1.mp4", tmp_path / "av-2.mp4"]
    for index, clip in enumerate(clips):
        subprocess.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c={'red' if index == 0 else 'blue'}:s=320x240:d=0.5:r=12",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=0.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip),
        ], check=True, capture_output=True, timeout=30)

    output = tmp_path / "with-audio.mp4"
    result = assemble_video([str(path) for path in clips], str(output))
    assert result["assembled"] is True
    probe = subprocess.run([
        ffprobe, "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(output)
    ], check=True, capture_output=True, text=True, timeout=30)
    stream_types = {item["codec_type"] for item in json.loads(probe.stdout)["streams"]}
    assert stream_types == {"video", "audio"}
