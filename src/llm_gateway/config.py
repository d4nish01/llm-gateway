"""Gateway configuration: providers, models, keys, pricing."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ModelPrice:
    """USD per 1M tokens."""
    input_per_million: float
    output_per_million: float


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str            # e.g. https://api.openai.com/v1
    api_key: str
    models: dict[str, ModelPrice]  # upstream model name -> price
    priority: int = 0        # lower = tried first on fallback chains


@dataclass
class GatewayConfig:
    providers: list[Provider]
    gateway_keys: set[str] = field(default_factory=set)  # client API keys; empty = open
    rate_limit_rpm: int = 60        # per client key, requests per minute
    cache_ttl_seconds: int = 3600

    def providers_for(self, model: str) -> list[Provider]:
        """Providers serving *model*, in fallback order."""
        matches = [p for p in self.providers if model in p.models]
        return sorted(matches, key=lambda p: p.priority)

    def price(self, provider: Provider, model: str) -> ModelPrice:
        return provider.models[model]


def load_config(path: str | Path) -> GatewayConfig:
    """Load config from JSON.

    Example:
    {
      "gateway_keys": ["gw-secret-1"],
      "rate_limit_rpm": 60,
      "cache_ttl_seconds": 3600,
      "providers": [
        {"name": "openai", "base_url": "https://api.openai.com/v1",
         "api_key": "sk-...", "priority": 0,
         "models": {"gpt-4o-mini": {"input_per_million": 0.15,
                                    "output_per_million": 0.60}}}
      ]
    }
    """
    data = json.loads(Path(path).read_text())
    providers = [
        Provider(
            name=p["name"],
            base_url=p["base_url"].rstrip("/"),
            api_key=p["api_key"],
            priority=p.get("priority", 0),
            models={m: ModelPrice(**price) for m, price in p["models"].items()},
        )
        for p in data["providers"]
    ]
    if not providers:
        raise ValueError("config must define at least one provider")
    return GatewayConfig(
        providers=providers,
        gateway_keys=set(data.get("gateway_keys", [])),
        rate_limit_rpm=data.get("rate_limit_rpm", 60),
        cache_ttl_seconds=data.get("cache_ttl_seconds", 3600),
    )
