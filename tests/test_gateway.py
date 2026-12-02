import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from llm_gateway.app import create_app
from llm_gateway.config import GatewayConfig

from conftest import FakeUpstream, make_config


def _client(upstream, tmp_path, **overrides):
    cfg = make_config(upstream, **overrides)
    app = create_app(cfg, ledger_path=str(tmp_path / "gw.db"))
    return TestClient(app)


def _ask(c, content="hello", key="gw-test"):
    return c.post("/v1/chat/completions",
                  json={"model": "fake-model",
                        "messages": [{"role": "user", "content": content}]},
                  headers={"Authorization": f"Bearer {key}"})


def test_happy_path(upstream, tmp_path):
    c = _client(upstream, tmp_path)
    r = _ask(c, "ping")
    assert r.status_code == 200
    body = r.json()
    assert body["choices"][0]["message"]["content"] == "echo: ping"
    assert body["x-gateway"] == {"cached": False, "provider": "primary",
                                 "cost_usd": round((10 * 1.0 + 5 * 2.0) / 1e6, 6)}


def test_auth_required(upstream, tmp_path):
    c = _client(upstream, tmp_path)
    assert _ask(c, key="wrong-key").status_code == 401
    assert _ask(c, key="").status_code == 401


def test_unknown_model_is_404(upstream, tmp_path):
    c = _client(upstream, tmp_path)
    r = c.post("/v1/chat/completions",
               json={"model": "nope", "messages": [{"role": "user", "content": "x"}]},
               headers={"Authorization": "Bearer gw-test"})
    assert r.status_code == 404


def test_fallback_to_backup_on_5xx(upstream, tmp_path):
    FakeUpstream.failures_before_success = 1
    c = _client(upstream, tmp_path)
    r = _ask(c)
    assert r.status_code == 200
    assert r.json()["x-gateway"]["provider"] == "backup"


def test_cache_serves_second_identical_request(upstream, tmp_path):
    c = _client(upstream, tmp_path)
    _ask(c, "same question")
    _ask(c, "same question")
    assert len(FakeUpstream.requests_seen) == 1  # second hit the cache
    usage = c.get("/usage", headers={"Authorization": "Bearer gw-test"}).json()
    assert usage["cache"] == {"hits": 1, "misses": 1}
    assert usage["requests"] == 2


def test_rate_limit(upstream, tmp_path):
    c = _client(upstream, tmp_path, rate_limit_rpm=2)
    assert _ask(c, "a").status_code == 200
    assert _ask(c, "b").status_code == 200
    # cache is off for distinct payloads here, so the third is limited
    assert _ask(c, "c").status_code == 429


def test_usage_tracks_cost(upstream, tmp_path):
    c = _client(upstream, tmp_path)
    _ask(c, "one")
    _ask(c, "two")
    usage = c.get("/usage", headers={"Authorization": "Bearer gw-test"}).json()
    assert usage["requests"] == 2
    assert usage["input_tokens"] == 20
    assert usage["output_tokens"] == 10
    assert usage["cost_usd"] == pytest.approx(2 * 20 / 1e6, abs=1e-9)
