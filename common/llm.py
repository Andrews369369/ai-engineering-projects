"""Tiny provider-agnostic LLM client.

Providers
---------
offline    no network, no key. Callers must supply their own deterministic fallback;
           `LLM.available` is False so pipelines choose their offline path.
anthropic  Messages API over HTTPS (needs ANTHROPIC_API_KEY).
openai     Chat Completions over HTTPS (needs OPENAI_API_KEY).

Select with LLM_PROVIDER=offline|anthropic|openai. If unset, the first provider
whose API key is present is used, otherwise offline.

NOTE: the anthropic/openai paths are plain HTTP calls and were NOT exercised
against the live APIs while this repo was built (no keys available). The
offline paths and all tests run without any key.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

import httpx

DEFAULT_MODELS = {
    "anthropic": os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
    "openai": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
}


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    provider: str = "offline"
    meta: dict = field(default_factory=dict)


class LLM:
    def __init__(self, provider: str | None = None, timeout: float = 60.0):
        provider = provider or os.getenv("LLM_PROVIDER")
        if not provider:
            if os.getenv("ANTHROPIC_API_KEY"):
                provider = "anthropic"
            elif os.getenv("OPENAI_API_KEY"):
                provider = "openai"
            else:
                provider = "offline"
        self.provider = provider
        self.timeout = timeout
        self.model = DEFAULT_MODELS.get(provider, "")

    @property
    def available(self) -> bool:
        return self.provider != "offline"

    def chat(self, system: str, user: str, max_tokens: int = 700, temperature: float = 0.0) -> LLMResult:
        if not self.available:
            raise RuntimeError("LLM is offline; caller should use its deterministic fallback")
        t0 = time.perf_counter()
        if self.provider == "anthropic":
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": os.environ["ANTHROPIC_API_KEY"],
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            d = r.json()
            text = "".join(b.get("text", "") for b in d.get("content", []))
            u = d.get("usage", {})
            return LLMResult(text, u.get("input_tokens", 0), u.get("output_tokens", 0),
                             time.perf_counter() - t0, "anthropic")
        if self.provider == "openai":
            r = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                json={
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            d = r.json()
            u = d.get("usage", {})
            return LLMResult(d["choices"][0]["message"]["content"], u.get("prompt_tokens", 0),
                             u.get("completion_tokens", 0), time.perf_counter() - t0, "openai")
        raise ValueError(f"unknown provider {self.provider}")
