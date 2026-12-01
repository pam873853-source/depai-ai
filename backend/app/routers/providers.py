"""AI Models & API Key Management (Claude, DeepSeek, OpenAI, OpenRouter). API key disimpan terenkripsi & tidak pernah dikirim balik."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..core import db
from ..core.deps import CurrentUser, admin_user, current_user, limiter, log_activity
from ..core.security import encrypt_secret, mask_key
from ..services.llm import gateway, openrouter, providers

router = APIRouter(prefix="/api", tags=["models"])


class KeyIn(BaseModel):
    api_key: str = Field(min_length=10, max_length=500)


class ModelPatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    base_model: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    max_tokens: int | None = Field(default=None, ge=256, le=128000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    clear_temperature: bool = False
    enabled: bool | None = None
    supports_vision: bool | None = None


class BaseIn(BaseModel):
    base_model: str | None = Field(default=None, max_length=160)   # None / "" = kembali ke default


def _check_provider(p: str) -> None:
    if p not in gateway.PROVIDERS:
        raise HTTPException(404, "Provider tidak dikenal")


@router.get("/models")
async def list_models(user: CurrentUser = Depends(current_user)):
    status = await gateway.provider_status(user.id)
    rows = db.recs(await db.fetch("SELECT * FROM model_configs ORDER BY sort_order, id"))
    overrides = await gateway.user_base_overrides(user.id)
    out = []
    for m in rows:
        m["switchable"] = gateway.switchable(m)
        m["default_base_model"], m["base_source"] = m["base_model"], "default"
        if m["switchable"]:
            if isinstance(overrides.get(m["id"]), str) and overrides[m["id"]]:
                m["base_model"], m["base_source"] = overrides[m["id"]], "user"
            info = openrouter.cached(m["base_model"])
            if info:
                m["base_model_name"], m["supports_vision"] = info["name"], info["vision"]
        ps = status[m["provider"]]
        if not m["enabled"]:
            avail, reason = "disabled", "Dinonaktifkan admin"
        elif not ps["configured"]:
            avail, reason = "no_key", f"API key {ps['label']} belum dikonfigurasi"
        elif ps["status"] == "error":
            avail, reason = "error", ps.get("last_error") or "Test koneksi gagal"
        elif ps["status"] == "ok":
            avail, reason = "online", "Terhubung"
        else:
            avail, reason = "untested", "Key tersimpan, belum dites"
        if not user.is_admin and not m["enabled"]:
            continue
        out.append({**m, "availability": avail, "availability_reason": reason, "provider_label": ps["label"]})
    return {"models": out, "providers": status}


async def _validate_or_id(model_id: str) -> dict:
    try:
        await openrouter.catalog()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Gagal mengambil daftar model OpenRouter: {e.__class__.__name__}") from e
    info = openrouter.cached(model_id)
    if not info:
        raise HTTPException(422, f"Model '{model_id}' tidak ada di katalog OpenRouter")
    return info


@router.get("/openrouter/models")
async def openrouter_models(q: str = "", vendor: str = "", refresh: bool = False, user: CurrentUser = Depends(current_user)):
    """Katalog model OpenRouter (proxy + cache). Dipakai pemilih model dasar DEPAI V2 / V2.0."""
    limiter.check(f"ormodels:{user.id}", 60)
    try:
        items = await openrouter.catalog(force=refresh and user.is_admin)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Gagal mengambil daftar model OpenRouter: {e.__class__.__name__}") from e
    ql = q.strip().lower()
    res = [m for m in items if (not vendor or m["vendor"] == vendor) and (not ql or ql in m["id"].lower() or ql in m["name"].lower())]
    vendors: dict[str, dict] = {}
    for m in items:
        v = vendors.setdefault(m["vendor"], {"id": m["vendor"], "label": m["vendor_label"], "count": 0})
        v["count"] += 1
    return {"models": res, "total": len(items), "vendors": sorted(vendors.values(), key=lambda v: -v["count"])}


@router.put("/models/{model_id}/base")
async def set_base_model(model_id: str, body: BaseIn, user: CurrentUser = Depends(current_user)):
    """User memilih model dasar untuk DEPAI V2 / V2.0 (disimpan di preferensi user)."""
    model = await gateway.get_model(model_id)
    if not gateway.switchable(model):
        raise HTTPException(400, "Model dasar hanya bisa diganti untuk model DEPAI yang berjalan via OpenRouter")
    base = (body.base_model or "").strip()
    info = await _validate_or_id(base) if base else None
    cur = await gateway.user_base_overrides(user.id)
    if base and base != model["base_model"]:
        cur[model_id] = base
    else:
        cur.pop(model_id, None)
    await db.execute(
        """INSERT INTO user_settings(user_id, preferences) VALUES($1, jsonb_build_object('depai_base', $2::jsonb))
           ON CONFLICT (user_id) DO UPDATE SET preferences = COALESCE(user_settings.preferences,'{}'::jsonb) || jsonb_build_object('depai_base', $2::jsonb),
           updated_at = now()""", user.id, cur)
    await log_activity(user.id, "model.base_changed", {"model": model_id, "base_model": base or model["base_model"]})
    eff = base or model["base_model"]
    return {"ok": True, "model_id": model_id, "base_model": eff, "base_source": "user" if model_id in cur else "default",
            "base_model_name": (info or openrouter.cached(eff) or {}).get("name", eff),
            "supports_vision": (info or openrouter.cached(eff) or {}).get("vision", model["supports_vision"])}


@router.patch("/models/{model_id}")
async def patch_model(model_id: str, body: ModelPatch, user: CurrentUser = Depends(admin_user)):
    if body.base_model:
        cur = await db.fetchrow("SELECT provider FROM model_configs WHERE id=$1", model_id)
        if cur and cur["provider"] == "openrouter":
            await _validate_or_id(body.base_model)
    row = await db.fetchrow(
        """UPDATE model_configs SET display_name=COALESCE($2,display_name), base_model=COALESCE($3,base_model),
           description=COALESCE($4,description), max_tokens=COALESCE($5,max_tokens),
           temperature=CASE WHEN $9 THEN NULL ELSE COALESCE($6,temperature) END, enabled=COALESCE($7,enabled),
           supports_vision=COALESCE($8,supports_vision), updated_at=now() WHERE id=$1 RETURNING *""",
        model_id, body.display_name, body.base_model, body.description, body.max_tokens, body.temperature, body.enabled,
        body.supports_vision, body.clear_temperature)
    if not row:
        raise HTTPException(404, "Model tidak ditemukan")
    await log_activity(user.id, "admin.model_update", {"model": model_id})
    return {"model": db.rec(row)}


@router.get("/providers")
async def get_providers(user: CurrentUser = Depends(current_user)):
    return {"providers": await gateway.provider_status(user.id)}


@router.put("/providers/{provider}")
async def save_key(provider: str, body: KeyIn, user: CurrentUser = Depends(current_user)):
    _check_provider(provider)
    limiter.check(f"keys:{user.id}", 20)
    key = body.api_key.strip()
    ok, msg, _ = await providers.test_key(provider, key)
    blob = encrypt_secret(key, f"{user.id}:{provider}")
    await db.execute(
        """INSERT INTO provider_keys(user_id, provider, encrypted_key, key_hint, status, last_error, last_tested_at)
           VALUES($1,$2,$3,$4,$5,$6, now())
           ON CONFLICT (user_id, provider) DO UPDATE SET encrypted_key=EXCLUDED.encrypted_key, key_hint=EXCLUDED.key_hint,
             status=EXCLUDED.status, last_error=EXCLUDED.last_error, last_tested_at=now(), updated_at=now()""",
        user.id, provider, blob, mask_key(key), "ok" if ok else "error", None if ok else msg[:300])
    await log_activity(user.id, "provider.key_saved", {"provider": provider, "test_ok": ok})
    return {"ok": True, "test": {"ok": ok, "message": msg}, "key_hint": mask_key(key)}


@router.delete("/providers/{provider}")
async def delete_key(provider: str, user: CurrentUser = Depends(current_user)):
    _check_provider(provider)
    await db.execute("DELETE FROM provider_keys WHERE user_id=$1 AND provider=$2", user.id, provider)
    await log_activity(user.id, "provider.key_removed", {"provider": provider})
    return {"ok": True}


@router.post("/providers/{provider}/test")
async def test_provider(provider: str, user: CurrentUser = Depends(current_user)):
    _check_provider(provider)
    limiter.check(f"keytest:{user.id}", 20)
    try:
        key, src = await gateway.get_api_key(user.id, provider)
    except gateway.NoKeyError as e:
        return {"ok": False, "message": str(e)}
    ok, msg, ids = await providers.test_key(provider, key)
    if src == "user":
        await db.execute("UPDATE provider_keys SET status=$3, last_error=$4, last_tested_at=now(), updated_at=now() WHERE user_id=$1 AND provider=$2",
                         user.id, provider, "ok" if ok else "error", None if ok else msg[:300])
    return {"ok": ok, "message": msg, "models": ids, "source": src}
