"""The gateway HTTP application."""
from __future__ import annotations

import time

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from .cache import ResponseCache
from .config import GatewayConfig
from .ledger import Ledger
from .providers import UpstreamError, chat_with_fallback
from .ratelimit import RateLimiter


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    temperature: float | None = None
    max_tokens: int | None = None


def create_app(config: GatewayConfig, ledger_path: str = "gateway.db") -> FastAPI:
    app = FastAPI(title="LLM Gateway", version="0.1.0")
    cache = ResponseCache(ttl_seconds=config.cache_ttl_seconds)
    limiter = RateLimiter(config.rate_limit_rpm)
    ledger = Ledger(ledger_path)

    def client_key(request: Request) -> str:
        auth = request.headers.get("authorization", "")
        token = auth.removeprefix("Bearer ").strip()
        if not config.gateway_keys:
            return token or "anonymous"
        if token not in config.gateway_keys:
            raise HTTPException(status_code=401, detail="invalid gateway API key")
        return token

    @app.get("/v1/models")
    def models(key: str = Depends(client_key)) -> dict:
        seen: dict[str, list[str]] = {}
        for p in config.providers:
            for m in p.models:
                seen.setdefault(m, []).append(p.name)
        return {
            "object": "list",
            "data": [
                {"id": m, "object": "model", "owned_by": "+".join(sorted(ps))}
                for m, ps in sorted(seen.items())
            ],
        }

    @app.get("/usage")
    def usage(key: str = Depends(client_key)) -> dict:
        return {"client": key, **ledger.usage(key),
                "cache": {"hits": cache.hits, "misses": cache.misses}}

    @app.post("/v1/chat/completions")
    def chat(req: ChatRequest, request: Request, key: str = Depends(client_key)) -> dict:
        if not limiter.allow(key):
            raise HTTPException(status_code=429, detail="rate limit exceeded")

        payload = req.model_dump(exclude_none=True)
        providers = config.providers_for(req.model)
        if not providers:
            raise HTTPException(status_code=404,
                                detail=f"no provider serves model '{req.model}'")

        # only deterministic requests are cacheable
        cacheable = (req.temperature or 0) == 0
        if cacheable:
            hit = cache.get(payload)
            if hit is not None:
                ledger.record(client_key=key, provider="cache", model=req.model,
                              input_tokens=0, output_tokens=0, cost_usd=0.0,
                              cached=True, status="ok", latency_ms=0.0)
                return {**hit, "x-gateway": {"cached": True, "provider": "cache"}}

        started = time.monotonic()
        try:
            provider, body = chat_with_fallback(providers, payload)
        except UpstreamError as exc:
            ledger.record(client_key=key, provider=exc.provider, model=req.model,
                          input_tokens=0, output_tokens=0, cost_usd=0.0,
                          cached=False, status="error",
                          latency_ms=(time.monotonic() - started) * 1000)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        latency_ms = (time.monotonic() - started) * 1000
        usage = body.get("usage") or {}
        in_tok = usage.get("prompt_tokens", 0)
        out_tok = usage.get("completion_tokens", 0)
        price = config.price(provider, req.model)
        cost = (in_tok * price.input_per_million
                + out_tok * price.output_per_million) / 1_000_000
        ledger.record(client_key=key, provider=provider.name, model=req.model,
                      input_tokens=in_tok, output_tokens=out_tok, cost_usd=cost,
                      cached=False, status="ok", latency_ms=latency_ms)
        if cacheable:
            cache.put(payload, body)
        return {**body, "x-gateway": {"cached": False, "provider": provider.name,
                                      "cost_usd": round(cost, 6)}}

    return app
