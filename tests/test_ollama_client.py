import json
from polo.ollama_client import OllamaClient


def test_ollama_chat_uses_schema_constrained_json():
    client = OllamaClient("http://127.0.0.1:11434", "qwen3.5:4b")
    captured = {}
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
    def fake_request(path, payload=None):
        captured["path"] = path
        captured["payload"] = payload
        return {"message": {"content": '{"ok": true}'}}
    client._request = fake_request
    result = client.chat_json("system", "user", schema)
    assert result == {"ok": True}
    assert captured["path"] == "/api/chat"
    assert captured["payload"]["format"] == schema
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["model"] == "qwen3.5:4b"


def test_full_ollama_http_round_trip_with_local_mock_server():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from polo.ollama_client import OllamaClient

    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = json.dumps({"models": [{"name": "qwen3.5:4b"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            seen["body"] = json.loads(self.rfile.read(size).decode("utf-8"))
            payload = json.dumps({"message": {"content": '{"title":"Mock Plan"}'}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = OllamaClient(f"http://127.0.0.1:{server.server_port}", "qwen3.5:4b", timeout_seconds=2)
        assert client.list_models() == ["qwen3.5:4b"]
        schema = {"type": "object", "properties": {"title": {"type": "string"}}}
        assert client.chat_json("system", "user", schema) == {"title": "Mock Plan"}
        assert seen["body"]["model"] == "qwen3.5:4b"
        assert seen["body"]["format"] == schema
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
