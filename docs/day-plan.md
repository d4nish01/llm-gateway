# Day-wise build plan

## Day 1 - config and provider layer
- JSON config with providers, priorities, per-model pricing.
- OpenAI-compatible upstream client with typed UpstreamError.
- Fallback loop: 5xx/429/network try next provider; 4xx raises.

## Day 2 - rate limiting and cache
- Token-bucket limiter with injectable clock for tests.
- TTL response cache, canonical-JSON keys, hit/miss counters.
- Unit tests for refill, expiry, key-order stability.

## Day 3 - cost ledger
- SQLite request log: client, provider, model, tokens, cost, latency.
- Per-client usage aggregation.

## Day 4 - HTTP app
- FastAPI app factory: key auth dependency, /v1/models, /v1/chat/completions,
  /usage.
- x-gateway response metadata (cached, provider, cost_usd).

## Day 5 - testing without real APIs
- Fake upstream (http.server) with injectable failures.
- End-to-end tests: happy path, auth, 404, fallback, cache, rate limit,
  cost aggregation.

## Day 6 - packaging and docs
- pyproject with console script, example config, README, CI matrix.
