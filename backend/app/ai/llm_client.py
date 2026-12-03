"""Minimal LLM client for Gemini or Groq, using their REST APIs directly via httpx.

Both are asked for JSON output. Any failure (no key, HTTP error, timeout, invalid
JSON) raises LLMError, and callers fall back to rule-based text, so the audit never
depends on the LLM being available.
"""
from __future__ import annotations

import asyncio
import json
import re

import httpx

from ..config import settings


class LLMError(Exception):
    pass


def gemini_models() -> list[str]:
    """Primary model first, then fallbacks (used when a model is overloaded or retired)."""
    models = [settings.gemini_model] + settings.gemini_fallback_models
    return list(dict.fromkeys(m for m in models if m))  # de-duplicate, keep order


def provider_status() -> dict:
    p = settings.llm_provider
    if p == "gemini" and settings.gemini_api_key:
        return {"provider": "gemini", "model": settings.gemini_model, "fallback_models": gemini_models()[1:],
                "configured": True}
    if p == "groq" and settings.groq_api_key:
        return {"provider": "groq", "model": settings.groq_model, "configured": True}
    return {"provider": p, "model": None, "configured": False}


def _parse_json(text: str) -> dict:
    text = text.strip()
    # Models sometimes wrap JSON in ```json fences despite instructions
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError(f"LLM returned invalid JSON: {e}") from e
    if not isinstance(data, dict):
        raise LLMError("LLM JSON root is not an object")
    return data


RETRYABLE = {429, 500, 502, 503, 504}  # overload / rate limit: usually temporary
RETRY_WAITS = (2.0,)                   # one short retry per model, then try the next fallback model
FALLBACK_ON = RETRYABLE | {404}        # 404 = model retired / not available to this key


async def _post_with_retry(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """POST, retrying when the provider says it is overloaded or rate-limited."""
    r = await client.post(url, **kwargs)
    for wait in RETRY_WAITS:
        if r.status_code not in RETRYABLE:
            break
        await asyncio.sleep(wait)
        r = await client.post(url, **kwargs)
    return r


def _error_message(r: httpx.Response) -> str:
    try:
        return r.json()["error"]["message"][:200]
    except (ValueError, KeyError, TypeError):
        return r.text[:200]


async def _gemini(client: httpx.AsyncClient, system: str, prompt: str, usage: dict | None) -> str:
    """Try each Gemini model in order. Move to the next model only when the current one is
    overloaded, retired (404) or times out; other errors (e.g. invalid key) stop immediately."""
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
    }
    errors = []
    for model in gemini_models():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            r = await _post_with_retry(client, url, json=body, headers={"x-goog-api-key": settings.gemini_api_key})
        except httpx.TimeoutException:
            errors.append(f"{model}: timed out")
            continue
        if r.status_code == 200:
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError, ValueError) as e:
                raise LLMError(f"Unexpected Gemini response shape from {model}: {e}") from e
            if usage is not None:
                usage[model] = usage.get(model, 0) + 1
            return text
        if r.status_code not in FALLBACK_ON:
            raise LLMError(f"Gemini HTTP {r.status_code}: {_error_message(r)}")
        errors.append(f"{model}: HTTP {r.status_code}")
    raise LLMError("All Gemini models unavailable (" + "; ".join(errors) + ")")


async def generate_json(system: str, prompt: str, client: httpx.AsyncClient | None = None,
                        usage: dict | None = None) -> dict:
    """`usage` (optional) counts which model answered, so reports can say exactly which AI was used."""
    status = provider_status()
    if not status["configured"]:
        raise LLMError(f"LLM provider '{settings.llm_provider}' is not configured (missing API key).")
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=settings.llm_timeout)
    try:
        if status["provider"] == "gemini":
            text = await _gemini(client, system, prompt, usage)
        else:
            r = await _post_with_retry(
                client, "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                json={"model": settings.groq_model, "temperature": 0.3,
                      "response_format": {"type": "json_object"},
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
            )
            if r.status_code != 200:
                raise LLMError(f"Groq HTTP {r.status_code}: {_error_message(r)}")
            try:
                text = r.json()["choices"][0]["message"]["content"]
            except (KeyError, IndexError, ValueError) as e:
                raise LLMError(f"Unexpected Groq response shape: {e}") from e
            if usage is not None:
                usage[settings.groq_model] = usage.get(settings.groq_model, 0) + 1
        return _parse_json(text)
    except httpx.TimeoutException as e:
        raise LLMError("LLM request timed out") from e
    except httpx.HTTPError as e:
        raise LLMError(f"LLM network error: {type(e).__name__}") from e
    finally:
        if own_client:
            await client.aclose()
