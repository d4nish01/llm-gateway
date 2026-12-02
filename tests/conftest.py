import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from llm_gateway.config import GatewayConfig, ModelPrice, Provider


class FakeUpstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    """Minimal OpenAI-compatible fake used by every test."""
    failures_before_success = 0   # class-level: respond 500 this many times
    requests_seen: list[dict] = []

    def log_message(self, *args):  # silence
        pass

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(length))
        type(self).requests_seen.append(payload)
        if type(self).failures_before_success > 0:
            type(self).failures_before_success -= 1
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"error": "upstream exploded"}')
            return
        content = f"echo: {payload['messages'][-1]['content']}"
        body = {
            "id": "chatcmpl-fake",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                          "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
        blob = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)


@pytest.fixture()
def upstream():
    FakeUpstream.failures_before_success = 0
    FakeUpstream.requests_seen = []
    server = HTTPServer(("127.0.0.1", 0), FakeUpstream)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


def make_config(base_url: str, **overrides) -> GatewayConfig:
    return GatewayConfig(
        providers=[
            Provider(name="primary", base_url=base_url, api_key="up-1", priority=0,
                     models={"fake-model": ModelPrice(1.0, 2.0)}),
            Provider(name="backup", base_url=base_url, api_key="up-2", priority=1,
                     models={"fake-model": ModelPrice(1.0, 2.0)}),
        ],
        gateway_keys={"gw-test"},
        rate_limit_rpm=overrides.get("rate_limit_rpm", 60),
        cache_ttl_seconds=overrides.get("cache_ttl_seconds", 3600),
    )
