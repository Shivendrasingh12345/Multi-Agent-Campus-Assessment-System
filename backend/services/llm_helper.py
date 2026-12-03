"""
Optional, configurable LLM narrative enhancement with automatic rule-based fallback.
Uses standard-library urllib so no extra SDK is required, and never exposes keys to the frontend.
"""

import json
import os
import urllib.request
from typing import Any, Dict, Optional


def enhance_executive_summary(report: Dict[str, Any], fallback_summary: str) -> str:
    """
    If OPENAI_API_KEY is configured in the environment, requests a concise executive
    narrative from the configured LLM_MODEL. Otherwise returns fallback_summary immediately.
    """
    api_key: Optional[str] = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return fallback_summary

    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    prompt = (
        "You are a Chief University Assessment Officer. Write a concise 2-sentence executive summary "
        f"for {report.get('campus_name')} ({report.get('department')}) with overall score "
        f"{report.get('overall_score')}/100 ({report.get('classification')}) and domain scores "
        f"{report.get('domain_scores')}."
    )
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 140,
        "temperature": 0.2,
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"].strip()
            return content or fallback_summary
    except Exception:
        return fallback_summary
