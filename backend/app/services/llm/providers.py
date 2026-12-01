"""Adapter provider AI dengan streaming nyata (SSE) via httpx.

Event yang di-yield:
  {"type": "text", "text": "..."}
  {"type": "reasoning", "text": "..."}          (DeepSeek / model reasoning, bila ada)
  {"type": "usage", "input_tokens": n, "output_tokens": m}
  {"type": "stop", "reason": "..."}
Format pesan internal: [{"role": "user"|"assistant", "content": str | [parts]}]
  part = {"type": "text", "text": str} | {"type": "image", "media_type": str, "data": base64}
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from ...core.config import settings
from ...core.security import redact

TIMEOUT = httpx.Timeout(connect=15.0, read=300.0, write=60.0, pool=15.0)


class ProviderError(Exception):
    def __init__(self, provider: str, message: str, status: int | None = None):
        self.provider, self.status = provider, status
        super().__init__(redact(message))

    @property
    def user_message(self) -> str:
        hint = {401: "API key tidak valid atau sudah dicabut.", 403: "API key tidak memiliki akses ke model ini.",
                402: "Kredit OpenRouter habis — isi ulang di https://openrouter.ai/settings/credits.",
                404: "Model tidak ditemukan pada provider. Periksa base model di AI Model Settings.",
                429: "Rate limit / kuota provider habis.", 529: "Provider sedang overload."}.get(self.status or 0, "")
        if self.status and self.status >= 500 and not hint:
            hint = "Provider sedang tidak tersedia."
        return f"[{self.provider}] {hint} {self}".strip()


def _err_text(provider: str, status: int, body: bytes) -> ProviderError:
    try:
        j = json.loads(body)
        msg = (j.get("error") or {}).get("message") if isinstance(j.get("error"), dict) else j.get("error") or j.get("message")
        msg = msg or body.decode(errors="ignore")
    except Exception:  # noqa: BLE001
        msg = body.decode(errors="ignore")[:500]
    return ProviderError(provider, f"HTTP {status}: {str(msg)[:400]}", status)


async def _sse_lines(resp: httpx.Response) -> AsyncIterator[tuple[str | None, str]]:
    event = None
    async for line in resp.aiter_lines():
        if not line:
            event = None
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            yield event, line[5:].strip()


# ---------------- Anthropic ----------------
def _to_anthropic(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        c = m["content"]
        if isinstance(c, list):
            parts = []
            for p in c:
                if p["type"] == "text":
                    parts.append({"type": "text", "text": p["text"]})
                elif p["type"] == "image":
                    parts.append({"type": "image", "source": {"type": "base64", "media_type": p["media_type"], "data": p["data"]}})
            c = parts
        out.append({"role": m["role"], "content": c})
    return out


async def stream_anthropic(api_key: str, model: str, system: str, messages: list[dict], max_tokens: int,
                           temperature: float | None) -> AsyncIterator[dict]:
    body: dict[str, Any] = {"model": model, "system": system, "messages": _to_anthropic(messages),
                            "max_tokens": max_tokens, "stream": True}
    if temperature is not None:
        body["temperature"] = temperature
    headers = {"x-api-key": api_key, "anthropic-version": settings.anthropic_version, "content-type": "application/json"}
    url = settings.anthropic_base_url.rstrip("/") + "/v1/messages"
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            async with client.stream("POST", url, headers=headers, json=body) as resp:
                if resp.status_code != 200:
                    raise _err_text("Claude", resp.status_code, await resp.aread())
                in_tok = out_tok = 0
                async for event, data in _sse_lines(resp):
                    if not data or data == "[DONE]":
                        continue
                    try:
                        j = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    t = j.get("type") or event
                    if t == "message_start":
                        in_tok = j.get("message", {}).get("usage", {}).get("input_tokens", 0)
                    elif t == "content_block_delta":
                        d = j.get("delta", {})
                        if d.get("type") == "text_delta":
                            yield {"type": "text", "text": d.get("text", "")}
                        elif d.get("type") == "thinking_delta":
                            yield {"type": "reasoning", "text": d.get("thinking", "")}
                    elif t == "message_delta":
                        out_tok = j.get("usage", {}).get("output_tokens", out_tok)
                        if j.get("delta", {}).get("stop_reason"):
                            yield {"type": "stop", "reason": j["delta"]["stop_reason"]}
                    elif t == "error":
                        raise ProviderError("Claude", j.get("error", {}).get("message", "stream error"), 500)
                yield {"type": "usage", "input_tokens": in_tok, "output_tokens": out_tok}
        except httpx.HTTPError as e:
            raise ProviderError("Claude", f"Koneksi gagal: {e.__class__.__name__}", 503) from e


# ---------------- OpenAI-compatible (OpenAI & DeepSeek) ----------------
def _to_openai(system: str, messages: list[dict], vision: bool) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}]
    for m in messages:
        c = m["content"]
        if isinstance(c, list):
            if vision:
                parts = []
                for p in c:
                    if p["type"] == "text":
                        parts.append({"type": "text", "text": p["text"]})
                    elif p["type"] == "image":
                        parts.append({"type": "image_url", "image_url": {"url": f"data:{p['media_type']};base64,{p['data']}"}})
                c = parts
            else:
                c = "\n\n".join(p["text"] if p["type"] == "text" else "[gambar dilampirkan — model ini tidak mendukung input gambar]" for p in c)
        out.append({"role": m["role"], "content": c})
    return out


async def stream_openai_compat(provider: str, base_url: str, api_key: str, model: str, system: str,
                               messages: list[dict], max_tokens: int, temperature: float | None,
                               vision: bool) -> AsyncIterator[dict]:
    label = {"openai": "OpenAI", "deepseek": "DeepSeek", "openrouter": "OpenRouter"}.get(provider, provider)
    body: dict[str, Any] = {"model": model, "messages": _to_openai(system, messages, vision), "stream": True,
                            "stream_options": {"include_usage": True}}
    # Model OpenAI terbaru memakai max_completion_tokens; DeepSeek memakai max_tokens.
    body["max_completion_tokens" if provider == "openai" else "max_tokens"] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    headers = {"authorization": f"Bearer {api_key}", "content-type": "application/json"}
    if provider == "openrouter":
        # Header atribusi opsional OpenRouter (https://openrouter.ai/docs/api-reference/overview)
        headers["HTTP-Referer"] = settings.public_url
        headers["X-OpenRouter-Title"] = "DEPAI AI"
        headers["X-Title"] = "DEPAI AI"
    url = base_url.rstrip("/") + "/chat/completions"
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            async with client.stream("POST", url, headers=headers, json=body) as resp:
                if resp.status_code != 200:
                    raise _err_text(label, resp.status_code, await resp.aread())
                usage, stopped = None, False
                async for _event, data in _sse_lines(resp):
                    if data == "[DONE]":
                        break
                    try:
                        j = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if j.get("error"):
                        err = j["error"] if isinstance(j["error"], dict) else {"message": j["error"]}
                        code = err.get("code") if isinstance(err.get("code"), int) else 500
                        raise ProviderError(label, str(err.get("message", err)), code)
                    if j.get("usage"):
                        usage = j["usage"]
                    for ch in j.get("choices") or []:
                        d = ch.get("delta") or {}
                        rtxt = d.get("reasoning_content") or d.get("reasoning")
                        if rtxt and isinstance(rtxt, str):
                            yield {"type": "reasoning", "text": rtxt}
                        if d.get("content"):
                            yield {"type": "text", "text": d["content"]}
                        if ch.get("finish_reason") and not stopped:
                            stopped = True
                            yield {"type": "stop", "reason": ch["finish_reason"]}
                if usage:
                    yield {"type": "usage", "input_tokens": usage.get("prompt_tokens", 0),
                           "output_tokens": usage.get("completion_tokens", 0)}
        except httpx.HTTPError as e:
            raise ProviderError(label, f"Koneksi gagal: {e.__class__.__name__}", 503) from e


# ---------------- Test koneksi ----------------
async def test_key(provider: str, api_key: str) -> tuple[bool, str, list[str]]:
    """Validasi API key dengan endpoint daftar model (tanpa biaya token)."""
    if provider == "anthropic":
        url = settings.anthropic_base_url.rstrip("/") + "/v1/models"
        headers = {"x-api-key": api_key, "anthropic-version": settings.anthropic_version}
    elif provider == "openrouter":
        url = settings.openrouter_base_url.rstrip("/") + "/key"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as c:
                r = await c.get(url, headers={"authorization": f"Bearer {api_key}"})
            if r.status_code == 200:
                d = r.json().get("data") or {}
                rem = d.get("limit_remaining")
                info = "tanpa batas kredit" if rem is None else f"sisa limit ${float(rem):.2f}"
                used = d.get("usage")
                if used is not None:
                    info += f", terpakai ${float(used):.2f}"
                if d.get("is_free_tier"):
                    info += " (free tier)"
                return True, f"Terhubung ke OpenRouter — {info}", []
            return False, _err_text("OpenRouter", r.status_code, r.content).user_message, []
        except httpx.HTTPError as e:
            return False, f"Koneksi gagal: {e.__class__.__name__}", []
    else:
        base = settings.openai_base_url if provider == "openai" else settings.deepseek_base_url
        url = base.rstrip("/") + "/models"
        headers = {"authorization": f"Bearer {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as c:
            r = await c.get(url, headers=headers)
        if r.status_code == 200:
            ids = [m.get("id") for m in (r.json().get("data") or []) if isinstance(m, dict)]
            return True, f"Terhubung — {len(ids)} model tersedia", ids[:50]
        e = _err_text(provider, r.status_code, r.content)
        return False, e.user_message, []
    except httpx.HTTPError as e:
        return False, f"Koneksi gagal: {e.__class__.__name__}", []
