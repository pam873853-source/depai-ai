"""AI Gateway: satu pintu untuk semua model. Routing berdasarkan model_configs, ambil API key terenkripsi,
streaming, pencatatan usage, dan penanganan error provider."""
from __future__ import annotations

import time
from typing import AsyncIterator

from ...core import db
from ...core.config import settings
from ...core.security import decrypt_secret
from . import openrouter, providers
from .providers import ProviderError

PROVIDERS = {
    "openrouter": {"label": "OpenRouter", "docs": "https://openrouter.ai/settings/keys",
                   "note": "Satu key untuk DEPAI V2 / V2.0 — model dasarnya bisa diganti bebas (Claude, ChatGPT, DeepSeek, Gemini, Grok, dll)."},
    "anthropic": {"label": "Anthropic Claude", "docs": "https://console.anthropic.com/settings/keys"},
    "deepseek": {"label": "DeepSeek", "docs": "https://platform.deepseek.com/api_keys"},
    "openai": {"label": "OpenAI", "docs": "https://platform.openai.com/api-keys"},
}


class NoKeyError(ProviderError):
    pass


async def get_model(model_id: str) -> dict:
    row = await db.fetchrow("SELECT * FROM model_configs WHERE id=$1", model_id)
    if not row:
        raise ProviderError("DEPAI", f"Model '{model_id}' tidak dikenal", 404)
    m = db.rec(row)
    if not m["enabled"]:
        raise ProviderError("DEPAI", f"Model {m['display_name']} sedang dinonaktifkan admin", 403)
    return m


def switchable(model: dict) -> bool:
    """Model DEPAI yang berjalan via OpenRouter boleh diganti model dasarnya oleh user."""
    return model.get("family") == "depai" and model.get("provider") == "openrouter"


async def user_base_overrides(user_id: str) -> dict:
    v = await db.fetchval("SELECT preferences->'depai_base' FROM user_settings WHERE user_id=$1", user_id)
    if isinstance(v, str):
        import json
        try:
            v = json.loads(v)
        except ValueError:
            v = None
    return v if isinstance(v, dict) else {}


async def resolve(user_id: str, model: dict) -> dict:
    """Terapkan model dasar pilihan user (OpenRouter) + kemampuan vision/max output dari katalog."""
    if model.get("_resolved"):
        return model
    m = dict(model)
    m["_resolved"] = True
    m["default_base_model"] = model["base_model"]
    m["base_source"] = "default"
    if switchable(model):
        chosen = (await user_base_overrides(user_id)).get(model["id"])
        if isinstance(chosen, str) and chosen:
            m["base_model"], m["base_source"] = chosen, "user"
        info = await openrouter.get(m["base_model"])
        if info:
            m["supports_vision"] = bool(info["vision"])
            m["base_model_name"] = info["name"]
            if info.get("max_output"):
                m["max_tokens"] = min(int(m["max_tokens"]), int(info["max_output"]))
    return m


def _server_key(provider: str) -> str:
    if not settings.allow_server_keys:
        return ""
    return {"anthropic": settings.server_anthropic_key, "openai": settings.server_openai_key,
            "deepseek": settings.server_deepseek_key, "openrouter": settings.server_openrouter_key}.get(provider, "")


async def get_api_key(user_id: str, provider: str) -> tuple[str, str]:
    row = await db.fetchrow("SELECT encrypted_key FROM provider_keys WHERE user_id=$1 AND provider=$2", user_id, provider)
    if row:
        return decrypt_secret(row["encrypted_key"], f"{user_id}:{provider}"), "user"
    sk = _server_key(provider)
    if sk:
        return sk, "server"
    raise NoKeyError(PROVIDERS[provider]["label"],
                     f"API key {PROVIDERS[provider]['label']} belum dikonfigurasi. Buka Settings → AI Providers untuk menambahkan.", 401)


async def provider_status(user_id: str) -> dict[str, dict]:
    rows = {r["provider"]: db.rec(r) for r in await db.fetch(
        "SELECT provider, key_hint, status, last_error, last_tested_at, updated_at FROM provider_keys WHERE user_id=$1", user_id)}
    out = {}
    for p, meta in PROVIDERS.items():
        r = rows.get(p)
        if r:
            out[p] = {"configured": True, "source": "user", **r, **meta}
        elif _server_key(p):
            out[p] = {"configured": True, "source": "server", "key_hint": "server key", "status": "untested", **meta}
        else:
            out[p] = {"configured": False, "status": "missing", **meta}
    return out


async def log_usage(user_id: str, model: dict | None, kind: str, inp: int, outp: int, ms: int, ok: bool, err: str | None = None):
    await db.execute(
        "INSERT INTO usage_logs(user_id, model_id, provider, kind, input_tokens, output_tokens, latency_ms, success, error, base_model) "
        "VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)",
        user_id, model["id"] if model else None, model["provider"] if model else None, kind, inp, outp, ms, ok,
        (err or "")[:500] or None, model.get("base_model") if model else None)


async def stream(user_id: str, model: dict, system: str, messages: list[dict], kind: str = "chat",
                 max_tokens: int | None = None) -> AsyncIterator[dict]:
    model = await resolve(user_id, model)
    key, _src = await get_api_key(user_id, model["provider"])
    mt = int(max_tokens or model["max_tokens"])
    if model.get("base_source") and switchable(model):
        info = openrouter.cached(model["base_model"])
        if info and info.get("max_output"):
            mt = min(mt, int(info["max_output"]))
    t0 = time.perf_counter()
    usage = {"input_tokens": 0, "output_tokens": 0}
    ok, err = True, None
    try:
        if model["provider"] == "anthropic":
            gen = providers.stream_anthropic(key, model["base_model"], system, messages, mt, model["temperature"])
        else:
            base = {"openai": settings.openai_base_url, "deepseek": settings.deepseek_base_url,
                    "openrouter": settings.openrouter_base_url}[model["provider"]]
            gen = providers.stream_openai_compat(model["provider"], base, key, model["base_model"], system, messages, mt,
                                                 model["temperature"], bool(model["supports_vision"]))
        async for ev in gen:
            if ev["type"] == "usage":
                usage = ev
            yield ev
    except ProviderError as e:
        ok, err = False, str(e)
        if e.status in (401, 403):
            await db.execute("UPDATE provider_keys SET status='error', last_error=$3, updated_at=now() WHERE user_id=$1 AND provider=$2",
                             user_id, model["provider"], e.user_message[:300])
        raise
    finally:
        await log_usage(user_id, model, kind, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                        int((time.perf_counter() - t0) * 1000), ok, err)


async def complete(user_id: str, model: dict, system: str, messages: list[dict], kind: str = "chat",
                   max_tokens: int | None = None) -> str:
    buf: list[str] = []
    async for ev in stream(user_id, model, system, messages, kind, max_tokens):
        if ev["type"] == "text":
            buf.append(ev["text"])
    return "".join(buf)
