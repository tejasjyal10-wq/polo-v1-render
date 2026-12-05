from polo.video.comfyui import ComfyUIEngine


def test_placeholder_replacement_is_recursive():
    source = {"1": {"inputs": {"text": "{{PROMPT}}", "seed": "{{SEED}}"}}, "2": ["{{NEGATIVE_PROMPT}}"]}
    result = ComfyUIEngine._replace(source, {"PROMPT": "A moving character", "SEED": "123", "NEGATIVE_PROMPT": "blur"})
    assert result["1"]["inputs"]["text"] == "A moving character"
    assert result["1"]["inputs"]["seed"] == "123"
    assert result["2"][0] == "blur"


def test_video_outputs_are_discovered():
    outputs = {"node": {"videos": [{"filename": "clip.mp4", "subfolder": "", "type": "output"}]}}
    found = ComfyUIEngine._find_video_files(outputs)
    assert found == [{"filename": "clip.mp4", "subfolder": "", "type": "output"}]


def test_video_artifact_can_be_returned_in_images_field():
    outputs = {"node": {"images": [
        {"filename": "preview.png", "subfolder": "", "type": "output"},
        {"filename": "render.mp4", "subfolder": "clips", "type": "output"},
    ]}}
    found = ComfyUIEngine._find_video_files(outputs)
    assert len(found) == 1
    assert found[0]["filename"] == "render.mp4"


def test_submit_workflow_replaces_tokens_and_sends_api_prompt(tmp_path):
    import json
    workflow_path = tmp_path / "workflow.json"
    workflow_path.write_text(json.dumps({
        "7": {"class_type": "TextEncode", "inputs": {
            "text": "{{PROMPT}}",
            "negative": "{{NEGATIVE_PROMPT}}",
            "seed": "{{SEED}}",
            "scene": "{{SCENE_NUMBER}}",
            "duration": "{{DURATION_SECONDS}}",
            "ratio": "{{ASPECT_RATIO}}",
        }}
    }), encoding="utf-8")
    engine = ComfyUIEngine("http://127.0.0.1:8188", str(workflow_path))
    captured = {}
    def fake_request(path, payload=None):
        captured["path"] = path
        captured["payload"] = payload
        return {"prompt_id": "comfy-prompt-42"}
    engine._json_request = fake_request
    prompt_id = engine.submit_workflow("A moving scene", "no blur", 42, bindings={
        "SCENE_NUMBER": 3, "DURATION_SECONDS": 8, "ASPECT_RATIO": "9:16",
    })
    assert prompt_id == "comfy-prompt-42"
    assert captured["path"] == "/prompt"
    node = captured["payload"]["prompt"]["7"]["inputs"]
    assert node == {
        "text": "A moving scene", "negative": "no blur", "seed": 42,
        "scene": 3, "duration": 8, "ratio": "9:16",
    }


def test_wait_for_video_downloads_history_artifact(tmp_path):
    from polo.video.comfyui import ComfyUIEngine

    engine = ComfyUIEngine("http://comfy.local", "workflow.json", str(tmp_path), poll_seconds=0)
    engine._json_request = lambda path: {
        "task-1": {
            "status": {"status_str": "success"},
            "outputs": {"node": {"videos": [{"filename": "final.mp4", "subfolder": "", "type": "output"}]}},
        }
    }
    engine._download_file = lambda _file: str(tmp_path / "downloaded.mp4")

    result = engine.wait_for_video("task-1")

    assert result == {
        "prompt_id": "task-1", "files": [str(tmp_path / "downloaded.mp4")], "status": "completed"
    }


def test_wait_for_video_surfaces_comfyui_workflow_error():
    import pytest
    from polo.video.comfyui import ComfyUIEngine, VideoEngineError

    engine = ComfyUIEngine("http://comfy.local", "workflow.json", poll_seconds=0)
    engine._json_request = lambda _path: {
        "task-2": {"status": {"status_str": "error"}, "outputs": {}}
    }
    with pytest.raises(VideoEngineError, match="workflow error"):
        engine.wait_for_video("task-2")


def test_submit_workflow_reports_missing_workflow_file(tmp_path):
    import pytest
    from polo.video.comfyui import ComfyUIEngine, VideoEngineError

    engine = ComfyUIEngine("http://comfy.local", str(tmp_path / "not-there.json"))
    with pytest.raises(VideoEngineError, match="Workflow file not found"):
        engine.submit_workflow("A moving character")


def test_full_comfyui_http_round_trip_with_local_mock_server(tmp_path):
    import json
    from pathlib import Path
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from urllib.parse import urlparse
    from polo.video.comfyui import ComfyUIEngine

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(size).decode("utf-8"))
            assert self.path == "/prompt"
            assert body["prompt"]["node"]["inputs"]["text"] == "A moving test scene"
            payload = json.dumps({"prompt_id": "mock-comfy-task"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = urlparse(self.path)
            if path.path == "/history/mock-comfy-task":
                payload = json.dumps({
                    "mock-comfy-task": {
                        "status": {"status_str": "success"},
                        "outputs": {"node": {"videos": [{"filename": "scene.mp4", "subfolder": "", "type": "output"}]}},
                    }
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            elif path.path == "/view":
                payload = b"mock-comfyui-video-bytes"
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            else:
                self.send_error(404)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        workflow = tmp_path / "workflow.json"
        workflow.write_text(json.dumps({"node": {"inputs": {"text": "{{PROMPT}}"}}}), encoding="utf-8")
        engine = ComfyUIEngine(f"http://127.0.0.1:{server.server_port}", str(workflow), str(tmp_path / "clips"), poll_seconds=0)
        result = engine.submit_scene("A moving test scene")
        assert result["prompt_id"] == "mock-comfy-task"
        assert result["status"] == "completed"
        saved = Path(result["files"][0])
        assert saved.is_file()
        assert saved.read_bytes() == b"mock-comfyui-video-bytes"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_unresolved_workflow_binding_fails_before_submission(tmp_path):
    import json
    import pytest
    from polo.video.comfyui import ComfyUIEngine, VideoEngineError

    workflow_path = tmp_path / "workflow.json"
    workflow_path.write_text(json.dumps({"node": {"inputs": {"text": "{{PROMPT}}", "width": "{{WIDTH}}"}}}), encoding="utf-8")
    engine = ComfyUIEngine("http://comfy.local", str(workflow_path))
    submitted = []
    engine._json_request = lambda *args, **kwargs: submitted.append(args) or {"prompt_id": "nope"}
    with pytest.raises(VideoEngineError, match="WIDTH"):
        engine.submit_workflow("A moving animated scene")
    assert submitted == []


def test_workflow_must_be_an_api_format_object(tmp_path):
    import json
    import pytest
    from polo.video.comfyui import ComfyUIEngine, VideoEngineError

    workflow_path = tmp_path / "workflow.json"
    workflow_path.write_text(json.dumps([{"node": "not-an-api-workflow"}]), encoding="utf-8")
    engine = ComfyUIEngine("http://comfy.local", str(workflow_path))
    with pytest.raises(VideoEngineError, match="JSON object"):
        engine.submit_workflow("A moving animated scene")


def test_video_output_discovery_deduplicates_repeated_artifacts():
    outputs = {"node_a": {"videos": [{"filename": "clip.mp4"}]},
               "node_b": {"videos": [{"filename": "clip.mp4"}]}}
    found = ComfyUIEngine._find_video_files(outputs)
    assert len(found) == 1
