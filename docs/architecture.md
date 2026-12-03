# Architecture and trade-offs

## Drop-in compatibility over features

The gateway speaks the OpenAI schema on `/v1/chat/completions` and
`/v1/models` so adoption cost is changing one `base_url`. Anything
provider-specific (tools, response_format, logprobs) passes through in the
payload untouched.

## Fallback semantics

Only infrastructure failures (5xx, 429, network) trigger the next provider.
A 4xx is the client's bug - retrying it on another provider would double the
confusion and the bill, so it is raised immediately. Providers are ordered
by an explicit `priority`, not discovered, so the fallback chain is
predictable in an incident.

## Caching only deterministic requests

Cache keys are a SHA-256 of the canonical (sorted-key) JSON payload, and only
`temperature: 0` requests are cached. A cached response for a sampling
request would silently change the product's behaviour, so those always go
upstream.

## Cost accounting is per request, in the ledger

Every request writes one SQLite row: client, provider, model, tokens, USD
cost (from configured per-model prices), latency, cache flag. `/usage` is a
plain aggregation over that table, which means the numbers are auditable -
you can always open the database and check the rows behind a total.

## Rate limiting is deliberately simple

One token bucket per client key, in-process. For a multi-replica deployment
this becomes Redis; the limiter is one class with `allow(key)` so that swap
touches nothing else.

## Known limits

- No streaming (SSE) yet: the gateway buffers full responses.
- In-process cache and limiter: single-replica only.
- Exact-match cache: paraphrases of the same question miss.
