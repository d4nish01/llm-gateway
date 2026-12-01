# LLM Gateway

One OpenAI-compatible front door for many LLM providers. Point your apps at the gateway instead of at OpenAI/Groq/Together directly, and get **auth, per-client rate limits, response caching, per-request cost tracking, and automatic provider fallback** without changing any app code.

## Why it exists

Any team calling LLM APIs from more than one place ends up needing the same five things: one place for keys, one place for spend numbers, protection against a runaway script, and a plan for when a provider falls over. This gateway is that layer, small enough to read in one sitting.

## Quickstart

```bash
pip install -e ".[dev]"
cp gateway.example.json gateway.json   # fill in real provider keys
llm-gateway --config gateway.json --port 9000
```

Then call it exactly like the OpenAI API:

```bash
curl localhost:9000/v1/chat/completions \
  -H "Authorization: Bearer change-me" \
  -H "Content-Type: application/json" \
  -d '{"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]}'
```

The response is the upstream body plus an `x-gateway` block:

```json
{"choices": [...], "x-gateway": {"cached": false, "provider": "openai", "cost_usd": 0.000012}}
```

Check spend per client key:

```bash
curl localhost:9000/usage -H "Authorization: Bearer change-me"
```

## What it does

- **Auth** - clients authenticate with gateway keys, not provider keys. Provider keys never leave the gateway.
- **Rate limiting** - per-client token bucket (`rate_limit_rpm`).
- **Caching** - exact-match cache on the full request payload for deterministic (`temperature: 0`) requests, with TTL.
- **Cost ledger** - every request logged to SQLite with tokens and USD cost from per-model pricing; `/usage` aggregates per client.
- **Fallback** - models can be served by several providers with priorities; on 5xx/429/timeout the next provider is tried automatically. Real client errors (4xx) are passed straight through.
- **Drop-in compatible** - `/v1/chat/completions` and `/v1/models` speak the OpenAI schema, so existing code just changes `base_url`.

## How it works

```
client -> gateway key check -> rate limit -> cache lookup (temp=0 only)
       -> provider[0] --5xx/timeout--> provider[1] -> ...
       -> usage + cost -> SQLite ledger -> response + x-gateway metadata
```

Design notes: [docs/architecture.md](docs/architecture.md).
Day-wise build plan: [docs/day-plan.md](docs/day-plan.md).

## Development

```bash
pip install -e ".[dev]"
pytest -q   # tests run against a built-in fake upstream, no real API keys needed
```

## Roadmap

- [ ] streaming (SSE) passthrough
- [ ] token-based (not just request-based) rate limits
- [ ] per-key budgets with hard cutoffs
- [ ] semantic cache (embedding similarity) behind the same cache interface
