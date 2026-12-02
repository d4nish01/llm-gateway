"""Upstream provider calls over the OpenAI-compatible chat API."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .config import Provider


class UpstreamError(Exception):
    def __init__(self, provider: str, status: int | None, detail: str) -> None:
        self.provider = provider
        self.status = status
        super().__init__(f"{provider}: {detail}")


def chat_completion(provider: Provider, payload: dict, timeout: float = 60.0) -> dict:
    """POST /chat/completions to one provider, returning the raw JSON body."""
    req = urllib.request.Request(
        f"{provider.base_url}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {provider.api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:300]
        raise UpstreamError(provider.name, exc.code, f"HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise UpstreamError(provider.name, None, str(exc)) from exc


def chat_with_fallback(providers: list[Provider], payload: dict,
                       timeout: float = 60.0) -> tuple[Provider, dict]:
    """Try each provider in order; return the first success.

    4xx errors other than 429 are client problems, not provider problems,
    so they are raised immediately instead of falling through.
    """
    if not providers:
        raise UpstreamError("gateway", None, "no provider serves this model")
    last_error: UpstreamError | None = None
    for provider in providers:
        try:
            return provider, chat_completion(provider, payload, timeout=timeout)
        except UpstreamError as exc:
            if exc.status is not None and 400 <= exc.status < 500 and exc.status != 429:
                raise
            last_error = exc
    assert last_error is not None
    raise last_error
