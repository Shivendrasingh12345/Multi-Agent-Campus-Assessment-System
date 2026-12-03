"""
Configurable AI Provider Abstraction supporting OpenAI, Google Gemini, Ollama,
and an explicit deterministic fallback for offline/CI execution.
Implements timeouts, bounded retries, token usage tracking, and PII/secret redaction.
"""

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..core.config import get_settings


@dataclass
class ProviderCallResult:
    content: str
    provider: str
    model_id: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: Optional[float] = None
    latency_ms: float = 0.0
    is_deterministic_fallback: bool = False


_PII_PATTERNS = [
    (re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"), "[REDACTED_EMAIL]"),
    (re.compile(r"\+?\d[\d\-\s]{8,}\d"), "[REDACTED_PHONE]"),
]


def redact_sensitive_text(text: str) -> str:
    out = text
    for pat, repl in _PII_PATTERNS:
        out = pat.sub(repl, out)
    return out


class AIProviderClient:
    def __init__(self, provider: Optional[str] = None, model_id: Optional[str] = None):
        s = get_settings()
        self.provider = (provider or s.ai_provider or "deterministic").lower()
        self.model_id = model_id or s.ai_model
        self.timeout = s.ai_request_timeout
        self.max_retries = max(1, s.ai_max_retries)
        self.openai_api_key = s.openai_api_key
        self.google_api_key = s.google_api_key
        self.ollama_base_url = s.ollama_base_url.rstrip("/")

    def is_live_llm_configured(self) -> bool:
        if self.provider == "openai":
            return bool(self.openai_api_key.strip())
        if self.provider == "gemini":
            return bool(self.google_api_key.strip())
        if self.provider == "ollama":
            return bool(self.ollama_base_url.strip())
        return False

    def complete_json(self, system_prompt: str, user_prompt: str) -> Optional[ProviderCallResult]:
        """
        Calls the configured LLM provider with bounded exponential backoff.
        Returns None if provider is 'deterministic' or credentials are unset
        (never silently switches to a different external provider).
        """
        if not self.is_live_llm_configured():
            return None

        safe_user = redact_sensitive_text(user_prompt)
        t0 = time.perf_counter()
        last_err: Optional[Exception] = None

        for attempt in range(self.max_retries):
            try:
                if self.provider == "openai":
                    raw, usage = self._call_openai(system_prompt, safe_user)
                elif self.provider == "gemini":
                    raw, usage = self._call_gemini(system_prompt, safe_user)
                elif self.provider == "ollama":
                    raw, usage = self._call_ollama(system_prompt, safe_user)
                else:
                    return None

                latency = round((time.perf_counter() - t0) * 1000.0, 2)
                return ProviderCallResult(
                    content=raw,
                    provider=self.provider,
                    model_id=self.model_id,
                    prompt_tokens=usage.get("prompt_tokens", 0),
                    completion_tokens=usage.get("completion_tokens", 0),
                    total_tokens=usage.get("total_tokens", 0),
                    estimated_cost_usd=None,
                    latency_ms=latency,
                    is_deterministic_fallback=False,
                )
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code == 429:
                    raise RuntimeError("AI provider quota exhausted (HTTP 429).") from exc
                if exc.code < 500:
                    raise RuntimeError(f"AI provider error HTTP {exc.code}.") from exc
            except Exception as exc:
                last_err = exc
            time.sleep(min(2.0, 0.25 * (2 ** attempt)))

        raise RuntimeError(f"AI provider request failed after {self.max_retries} attempts: {last_err}")

    def _call_openai(self, system_prompt: str, user_prompt: str) -> tuple[str, Dict[str, int]]:
        body = json.dumps({
            "model": self.model_id,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=body,
            headers={"Authorization": f"Bearer {self.openai_api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"], data.get("usage", {})

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> tuple[str, Dict[str, int]]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent?key={self.google_api_key}"
        body = json.dumps({
            "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
        }).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            meta = data.get("usageMetadata", {})
            return text, {
                "prompt_tokens": meta.get("promptTokenCount", 0),
                "completion_tokens": meta.get("candidatesTokenCount", 0),
                "total_tokens": meta.get("totalTokenCount", 0),
            }

    def _call_ollama(self, system_prompt: str, user_prompt: str) -> tuple[str, Dict[str, int]]:
        body = json.dumps({
            "model": self.model_id,
            "format": "json",
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{self.ollama_base_url}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["message"]["content"], {
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
                "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
            }
