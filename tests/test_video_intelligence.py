import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from polo.video import inspector
from polo.api import create_app
from polo.memory import MemoryStore
from polo.planner import PoloPlanner


def test_inspector_reports_black_and_frozen_intervals(tmp_path, monkeypatch):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"video")
    monkeypatch.setattr(inspector.shutil, "which", lambda name: f"/usr/bin/{name}")
    probe = {
        "format": {"duration": "8.0", "format_name": "mov,mp4"},
        "streams": [{
            "codec_type": "video", "codec_name": "h264",
            "width": 1080, "height": 1920, "r_frame_rate": "30/1",
        }],
    }
    logs = (
        "black_start:6.000 black_end:7.000 black_duration:1.000\n"
        "freeze_start:2.000 freeze_end:3.500 freeze_duration:1.500"
    )

    def fake_run(command, timeout=45):
        if command[0] == "ffprobe":
            return SimpleNamespace(returncode=0, stdout=json.dumps(probe), stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr=logs)

    monkeypatch.setattr(inspector, "_run", fake_run)
    result = inspector.inspect_video(video)
    codes = [item["code"] for item in result["findings"]]
    assert result["inspection_level"] == "technical"
    assert "black_interval" in codes
    assert "possible_freeze" in codes
    assert result["semantic_analysis_available"] is False


def test_inspect_endpoint_accepts_video_and_returns_report(tmp_path, monkeypatch):
    import polo.api as api_module

    expected = {
        "ok": True, "inspection_level": "technical",
        "semantic_analysis_available": False, "findings": [],
    }
    monkeypatch.setattr(api_module, "inspect_video", lambda _path: expected)
    db = str(tmp_path / "inspect-api.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.post(
        "/api/v1/video/inspect",
        files={"file": ("clip.mp4", b"fake-video-bytes", "video/mp4")},
    )
    assert response.status_code == 200
    assert response.json() == expected


def test_inspect_endpoint_rejects_non_video_upload(tmp_path):
    db = str(tmp_path / "inspect-invalid.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.post(
        "/api/v1/video/inspect",
        files={"file": ("notes.txt", b"not a video", "text/plain")},
    )
    assert response.status_code == 415
