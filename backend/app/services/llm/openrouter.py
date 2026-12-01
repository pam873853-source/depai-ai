"""Katalog model OpenRouter (https://openrouter.ai/api/v1/models).

DEPAI V2 / V2.0 berjalan lewat OpenRouter sehingga model dasarnya bisa diganti bebas
(Claude, ChatGPT, DeepSeek, Gemini, Grok, Qwen, dll) dengan satu API key.
Daftar model diambil langsung dari OpenRouter (endpoint publik) dan di-cache di memori.
"""
from __future__ import annotations

import asyncio
import time

import httpx

from ...core.config import settings

_CACHE: dict = {"at": 0.0, "models": [], "index": {}}
_LOCK = asyncio.Lock()

# Model dasar default (bisa diubah admin di AI Model Settings).
DEFAULT_BASE = {"depai-v2.0": "anthropic/claude-opus-5.5", "depai-v2": "anthropic/claude-sonnet-5.5"}

VENDOR_LABEL = {
    "anthropic": "Anthropic Claude", "openai": "OpenAI ChatGPT", "deepseek": "DeepSeek", "google": "Google Gemini",
    "x-ai": "xAI Grok", "qwen": "Qwen", "meta-llama": "Meta Llama", "meta": "Meta", "mistralai": "Mistral",
    "moonshotai": "Moonshot Kimi", "z-ai": "Z.ai GLM", "minimax": "MiniMax", "cohere": "Cohere", "amazon": "Amazon Nova",
    "nvidia": "NVIDIA", "perplexity": "Perplexity", "microsoft": "Microsoft",
}


def _price_per_m(v) -> float | None:
    try:
        return round(float(v) * 1_000_000, 4)
    except (TypeError, ValueError):
        return None


def _compact(m: dict) -> dict | None:
    mid = m.get("id") or ""
    if not mid or mid.endswith(":batch"):
        return None
    arch = m.get("architecture") or {}
    outs = arch.get("output_modalities") or ["text"]
    if "text" not in outs:
        return None
    eps = m.get("endpoints")
    if isinstance(eps, list) and eps and not any("chat/completions" in e for e in eps):
        return None
    vendor = mid.lstrip("~").split("/", 1)[0]
    pricing = m.get("pricing") or {}
    top = m.get("top_provider") or {}
    params = m.get("supported_parameters") or []
    return {
        "id": mid,
        "name": m.get("name") or mid,
        "vendor": vendor,
        "vendor_label": VENDOR_LABEL.get(vendor, vendor),
        "context_length": m.get("context_length") or top.get("context_length"),
        "max_output": top.get("max_completion_tokens"),
        "vision": "image" in (arch.get("input_modalities") or []),
        "reasoning": "reasoning" in params or "include_reasoning" in params,
        "prompt_per_m": _price_per_m(pricing.get("prompt")),
        "completion_per_m": _price_per_m(pricing.get("completion")),
        "free": mid.endswith(":free") or (pricing.get("prompt") in ("0", 0) and pricing.get("completion") in ("0", 0)),
        "created": m.get("created") or 0,
    }


async def catalog(force: bool = False) -> list[dict]:
    """Daftar model OpenRouter yang bisa dipakai untuk chat (cache TTL)."""
    if not force and _CACHE["models"] and time.time() - _CACHE["at"] < settings.openrouter_catalog_ttl:
        return _CACHE["models"]
    async with _LOCK:
        if not force and _CACHE["models"] and time.time() - _CACHE["at"] < settings.openrouter_catalog_ttl:
            return _CACHE["models"]
        url = settings.openrouter_base_url.rstrip("/") + "/models"
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as c:
            r = await c.get(url, headers={"accept": "application/json"})
            r.raise_for_status()
        items = [x for x in (_compact(m) for m in (r.json().get("data") or []) if isinstance(m, dict)) if x]
        items.sort(key=lambda x: (-(x["created"] or 0), x["id"]))
        _CACHE.update(at=time.time(), models=items, index={x["id"]: x for x in items})
        return items


async def get(model_id: str) -> dict | None:
    """Info satu model; None bila tidak ada di katalog. Bila katalog gagal diambil, kembalikan None juga."""
    try:
        await catalog()
    except Exception:  # noqa: BLE001
        return _CACHE["index"].get(model_id)
    return _CACHE["index"].get(model_id)


def cached(model_id: str) -> dict | None:
    return _CACHE["index"].get(model_id)
