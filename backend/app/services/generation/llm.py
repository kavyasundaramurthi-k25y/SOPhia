"""Provider-independent LLM interface.

Providers
  none    – no LLM; SOPhia answers in extractive mode (verbatim evidence
            sentences with citations) – the default, needs no API key
  openai  – any OpenAI-compatible /chat/completions endpoint: OpenAI, Groq,
            OpenRouter, Together, or local servers such as Ollama, vLLM and
            LM Studio (set SOPHIA_LLM_BASE_URL)
  gemini  – Google Gemini generateContent REST API
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    latency_ms: float


class LLMProvider:
    name = "none"
    model = ""

    @property
    def available(self) -> bool:
        return False

    def complete(self, system: str, user: str) -> LLMResponse:  # pragma: no cover - interface
        raise LLMError("No LLM provider configured")


class OpenAICompatible(LLMProvider):
    name = "openai"

    def __init__(self, model: str, api_key: str | None, base_url: str | None, temperature: float, timeout: float):
        self.model = model or "gpt-4o-mini"
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.temperature, self.timeout = temperature, timeout

    @property
    def available(self) -> bool:
        return bool(self.api_key) or "localhost" in self.base_url or "ollama" in self.base_url

    def complete(self, system: str, user: str) -> LLMResponse:
        t0 = time.perf_counter()
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            r = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={"model": self.model, "temperature": self.temperature,
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
                timeout=self.timeout,
            )
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"OpenAI-compatible call failed: {exc}") from exc
        return LLMResponse(text.strip(), self.name, self.model, (time.perf_counter() - t0) * 1000)


class Gemini(LLMProvider):
    name = "gemini"

    def __init__(self, model: str, api_key: str | None, temperature: float, timeout: float):
        self.model = model or "gemini-2.0-flash"
        self.api_key, self.temperature, self.timeout = api_key, temperature, timeout

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def complete(self, system: str, user: str) -> LLMResponse:
        t0 = time.perf_counter()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        try:
            r = httpx.post(
                url,
                params={"key": self.api_key},
                json={"systemInstruction": {"parts": [{"text": system}]},
                      "contents": [{"role": "user", "parts": [{"text": user}]}],
                      "generationConfig": {"temperature": self.temperature}},
                timeout=self.timeout,
            )
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"Gemini call failed: {exc}") from exc
        return LLMResponse(text.strip(), self.name, self.model, (time.perf_counter() - t0) * 1000)


def get_llm() -> LLMProvider:
    s = get_settings()
    if s.llm_provider == "openai":
        return OpenAICompatible(s.llm_model, s.llm_api_key, s.llm_base_url, s.llm_temperature, s.llm_timeout_s)
    if s.llm_provider == "gemini":
        return Gemini(s.llm_model, s.llm_api_key, s.llm_temperature, s.llm_timeout_s)
    return LLMProvider()
