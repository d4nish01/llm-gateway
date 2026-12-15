import json

from llm_gateway.cache import ResponseCache
from llm_gateway.config import load_config
from llm_gateway.ledger import Ledger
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


def test_cache_ttl_and_key_stability():
    clock = FakeClock()
    cache = ResponseCache(ttl_seconds=10, clock=clock)
    payload = {"b": 2, "a": 1}
    cache.put(payload, {"ok": True})
    assert cache.get({"a": 1, "b": 2}) == {"ok": True}  # key order irrelevant
    clock.now += 11
    assert cache.get({"a": 1, "b": 2}) is None


def test_cache_stays_bounded_when_full():
    clock = FakeClock()
    cache = ResponseCache(ttl_seconds=10, max_entries=3, clock=clock)
    for i in range(10):
        cache.put({"i": i}, {"ok": i})
        clock.now += 1
    assert len(cache) == 3
    # the newest entries are the ones that survive
    assert cache.get({"i": 9}) == {"ok": 9}
    assert cache.get({"i": 0}) is None


def test_cache_purges_expired_before_evicting_live_entries():
    clock = FakeClock()
    cache = ResponseCache(ttl_seconds=10, max_entries=2, clock=clock)
    cache.put({"i": 0}, {"ok": 0})
    clock.now += 11  # the first entry is stale by the time the cache fills
    cache.put({"i": 1}, {"ok": 1})
    cache.put({"i": 2}, {"ok": 2})
    assert cache.get({"i": 1}) == {"ok": 1}
    assert cache.get({"i": 2}) == {"ok": 2}


def test_ledger_aggregation(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.record(client_key="a", provider="p", model="m", input_tokens=100,
               output_tokens=50, cost_usd=0.01, cached=False, status="ok", latency_ms=5)
    led.record(client_key="a", provider="p", model="m", input_tokens=200,
               output_tokens=50, cost_usd=0.02, cached=True, status="ok", latency_ms=0)
    u = led.usage("a")
    assert u == {"requests": 2, "input_tokens": 300, "output_tokens": 100,
                 "cost_usd": 0.03}
    led.close()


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
