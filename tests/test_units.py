import json

from llm_gateway.config import load_config
from llm_gateway.ratelimit import RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_rate_limiter_refills():
    clock = FakeClock()
    rl = RateLimiter(1, clock=clock)  # capacity 1, refills 1 token per 60s
    assert rl.allow("k") is True
    assert rl.allow("k") is False
    clock.now += 60.0
    assert rl.allow("k") is True


def test_load_config(tmp_path):
    cfg_file = tmp_path / "gw.json"
    cfg_file.write_text(json.dumps({
        "gateway_keys": ["k1"],
        "providers": [{"name": "p", "base_url": "http://x/v1/", "api_key": "s",
                       "models": {"m": {"input_per_million": 1,
                                        "output_per_million": 2}}}],
    }))
    cfg = load_config(cfg_file)
    assert cfg.gateway_keys == {"k1"}
    assert cfg.providers[0].base_url == "http://x/v1"  # trailing slash stripped
    assert cfg.providers_for("m")[0].name == "p"
    assert cfg.providers_for("other") == []
