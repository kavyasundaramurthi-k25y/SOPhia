"""Provider-independent LLM interface.

Providers
  none    – no LLM; SOPhia answers in extractive mode (verbatim evidence
            sentences with citations) – the default, needs no API key
  groq    – Groq's OpenAI-compatible API (https://api.groq.com/openai/v1)
  gemini  – Google Gemini generateContent REST API
  openai  – any OpenAI-compatible /chat/completions endpoint: OpenAI,
            OpenRouter, Together, or local servers such as Ollama, vLLM and
            LM Studio (set SOPHIA_LLM_BASE_URL)

API keys come only from the environment (SOPHIA_LLM_API_KEY). They are sent in
request headers (never in URLs) and are scrubbed from every error message, so
they cannot leak into logs, API responses or the UI.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Outcome of the most recent call, shown on the System Health page.
last_call: dict = {}

RETRY_STATUS = {408, 429, 500, 502, 503, 504}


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
    api_key: str | None = None

    @property
    def available(self) -> bool:
        return False

    def complete(self, system: str, user: str) -> LLMResponse:  # pragma: no cover - interface
        raise LLMError("No LLM provider configured")

    # ------------------------------------------------------------ helpers
    def _redact(self, text: str) -> str:
        if self.api_key:
            text = text.replace(self.api_key, "***")
        return text

    def _post(self, url: str, **kw) -> dict:
        try:
            data = self._request(url, **kw)
        except LLMError as exc:
            last_call.update(ok=False, at=time.time(), error=str(exc)[:200])
            raise
        last_call.update(ok=True, at=time.time(), error=None)
        return data

    def _request(self, url: str, *, headers: dict, payload: dict, timeout: float, retries: int) -> dict:
        """POST with a bounded timeout and retries on rate limits / transient
        server errors. Errors never contain the API key."""
        last = ""
        for attempt in range(retries + 1):
            try:
                r = httpx.post(url, headers=headers, json=payload,
                               timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)))
            except httpx.TimeoutException:
                last = f"timed out after {timeout:.0f}s"
            except httpx.HTTPError as exc:
                last = f"{type(exc).__name__}: {exc}"
            else:
                if r.status_code < 400:
                    try:
                        return r.json()
                    except ValueError as exc:
                        raise LLMError(f"{self.name}: invalid JSON response") from exc
                body = r.text[:300]
                last = f"HTTP {r.status_code}: {body}"
                if r.status_code not in RETRY_STATUS:
                    break
                wait = _retry_after(r) if r.status_code == 429 else None
                if attempt < retries:
                    time.sleep(min(wait if wait is not None else 1.5 * (2**attempt), 20.0))
                    continue
                break
            if attempt < retries:
                time.sleep(1.5 * (2**attempt))
        raise LLMError(self._redact(f"{self.name} call failed: {last}"))


def _retry_after(r: httpx.Response) -> float | None:
    v = r.headers.get("retry-after")
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


class OpenAICompatible(LLMProvider):
    name = "openai"
    default_base_url = "https://api.openai.com/v1"
    default_model = "gpt-4o-mini"
    max_tokens_field = "max_tokens"  # understood by every OpenAI-compatible server

    def extra_payload(self) -> dict:
        return {}

    def __init__(self, model: str, api_key: str | None, base_url: str | None, temperature: float, timeout: float,
                 retries: int = 2, max_tokens: int = 2000):
        self.model = model or self.default_model
        self.api_key = api_key or None
        self.base_url = (base_url or self.default_base_url).rstrip("/")
        self.temperature, self.timeout, self.retries, self.max_tokens = temperature, timeout, retries, max_tokens

    @property
    def available(self) -> bool:
        return bool(self.api_key) or "localhost" in self.base_url or "ollama" in self.base_url

    def complete(self, system: str, user: str) -> LLMResponse:
        t0 = time.perf_counter()
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        payload = {"model": self.model, "temperature": self.temperature, self.max_tokens_field: self.max_tokens,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "response_format": {"type": "json_object"}, **self.extra_payload()}
        kw = {"headers": headers, "timeout": self.timeout, "retries": self.retries}
        url = f"{self.base_url}/chat/completions"
        try:
            data = self._post(url, payload=payload, **kw)
        except LLMError as exc:
            # a model or server without JSON mode rejects response_format with a 400
            if "HTTP 400" not in str(exc) or not re.search(r"response_format|json", str(exc), re.I):
                raise
            payload.pop("response_format")
            data = self._post(url, payload=payload, **kw)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{self.name}: unexpected response shape") from exc
        if not text.strip():
            raise LLMError(f"{self.name}: empty completion")
        return LLMResponse(text.strip(), self.name, self.model, (time.perf_counter() - t0) * 1000)


class Groq(OpenAICompatible):
    name = "groq"
    default_base_url = "https://api.groq.com/openai/v1"
    # llama-3.3-70b-versatile was shut down by Groq on 2026-08-16
    default_model = "openai/gpt-oss-120b"
    max_tokens_field = "max_completion_tokens"

    def extra_payload(self) -> dict:
        # rephrasing supplied evidence needs little reasoning
        return {"reasoning_effort": "low"} if "gpt-oss" in self.model else {}

    @property
    def available(self) -> bool:
        return bool(self.api_key)


class Gemini(LLMProvider):
    name = "gemini"

    def __init__(self, model: str, api_key: str | None, temperature: float, timeout: float, retries: int = 2,
                 max_tokens: int = 2000):
        self.model = model or "gemini-3.6-flash"  # 2.0-flash was retired on 2026-06-01
        self.api_key = api_key or None
        self.temperature, self.timeout, self.retries, self.max_tokens = temperature, timeout, retries, max_tokens

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def complete(self, system: str, user: str) -> LLMResponse:
        t0 = time.perf_counter()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        data = self._post(
            url, headers={"x-goog-api-key": self.api_key or ""}, timeout=self.timeout, retries=self.retries,
            payload={"systemInstruction": {"parts": [{"text": system}]},
                     "contents": [{"role": "user", "parts": [{"text": user}]}],
                     "generationConfig": {"temperature": self.temperature, "maxOutputTokens": self.max_tokens,
                                          "responseMimeType": "application/json"}},
        )
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError) as exc:
            reason = (data.get("promptFeedback") or {}).get("blockReason") if isinstance(data, dict) else None
            raise LLMError(f"gemini: no answer in response{f' (blocked: {reason})' if reason else ''}") from exc
        if not text.strip():
            raise LLMError("gemini: empty completion")
        return LLMResponse(text.strip(), self.name, self.model, (time.perf_counter() - t0) * 1000)


def get_llm() -> LLMProvider:
    s = get_settings()
    p = s.llm_provider.lower().strip()
    if p == "groq":
        return Groq(s.llm_model, s.llm_api_key, s.llm_base_url, s.llm_temperature, s.llm_timeout_s, s.llm_max_retries,
                    s.llm_max_tokens)
    if p == "openai":
        return OpenAICompatible(s.llm_model, s.llm_api_key, s.llm_base_url, s.llm_temperature, s.llm_timeout_s,
                                s.llm_max_retries, s.llm_max_tokens)
    if p == "gemini":
        return Gemini(s.llm_model, s.llm_api_key, s.llm_temperature, s.llm_timeout_s, s.llm_max_retries, s.llm_max_tokens)
    return LLMProvider()
