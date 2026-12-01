"""Dashboard statistik (data asli DB), pengaturan user, pengaturan admin/sistem, dan status real-time."""
from __future__ import annotations

import shutil
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..core import db
from ..core.config import settings
from ..core.deps import CurrentUser, admin_user, current_user, get_system_setting, log_activity
from ..services import checks
from ..services.llm import gateway
from .files import storage_used

router = APIRouter(prefix="/api", tags=["system"])
STARTED = time.time()
WORKER_STATE = {"running": False, "mode": "embedded" if settings.embedded_worker else "external"}


class UserSettingsIn(BaseModel):
    theme: str | None = Field(default=None, pattern="^(dark|light|system)$")
    language: str | None = Field(default=None, pattern="^(id|en)$")
    default_model: str | None = None
    preferences: dict | None = None


class AdminSettingsIn(BaseModel):
    limits: dict | None = None
    general: dict | None = None
    security: dict | None = None


class UserAdminPatch(BaseModel):
    role: str | None = Field(default=None, pattern="^(user|admin)$")
    is_active: bool | None = None


@router.get("/dashboard/stats")
async def stats(days: int = 30, user: CurrentUser = Depends(current_user)):
    days = max(7, min(days, 365))
    uid = user.id
    totals = await db.fetchrow(
        """SELECT (SELECT count(*) FROM conversations WHERE user_id=$1) AS conversations,
                  (SELECT count(*) FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE c.user_id=$1) AS messages,
                  (SELECT count(*) FROM projects WHERE user_id=$1) AS projects,
                  (SELECT count(*) FROM uploaded_files WHERE user_id=$1) AS files_processed,
                  (SELECT count(*) FROM projects WHERE user_id=$1 AND source='zip') AS zip_projects,
                  (SELECT count(*) FROM processing_jobs WHERE user_id=$1) AS jobs,
                  (SELECT COALESCE(sum(input_tokens),0) FROM usage_logs WHERE user_id=$1) AS input_tokens,
                  (SELECT COALESCE(sum(output_tokens),0) FROM usage_logs WHERE user_id=$1) AS output_tokens""", uid)
    model_usage = await db.fetch(
        """SELECT u.model_id, COALESCE(mc.display_name, u.model_id) AS name, count(*) AS requests,
                  sum(u.input_tokens + u.output_tokens) AS tokens, sum(CASE WHEN u.success THEN 0 ELSE 1 END) AS errors
           FROM usage_logs u LEFT JOIN model_configs mc ON mc.id=u.model_id WHERE u.user_id=$1 GROUP BY 1,2 ORDER BY 3 DESC""", uid)
    daily = await db.fetch(
        """WITH d AS (SELECT generate_series(date_trunc('day', now()) - ($2::int - 1) * interval '1 day', date_trunc('day', now()), interval '1 day') AS day)
           SELECT to_char(d.day, 'YYYY-MM-DD') AS day,
             (SELECT count(*) FROM messages m JOIN conversations c ON c.id=m.conversation_id
                WHERE c.user_id=$1 AND m.role='user' AND date_trunc('day', m.created_at)=d.day) AS messages,
             (SELECT count(*) FROM usage_logs u WHERE u.user_id=$1 AND date_trunc('day', u.created_at)=d.day) AS ai_requests,
             (SELECT count(*) FROM uploaded_files f WHERE f.user_id=$1 AND date_trunc('day', f.created_at)=d.day) AS files
           FROM d ORDER BY d.day""", uid, days)
    monthly = await db.fetch(
        """WITH mth AS (SELECT generate_series(date_trunc('month', now()) - interval '11 months', date_trunc('month', now()), interval '1 month') AS m)
           SELECT to_char(mth.m, 'YYYY-MM') AS month,
             (SELECT count(*) FROM conversations c WHERE c.user_id=$1 AND date_trunc('month', c.created_at)=mth.m) AS conversations,
             (SELECT count(*) FROM messages m JOIN conversations c ON c.id=m.conversation_id
                WHERE c.user_id=$1 AND date_trunc('month', m.created_at)=mth.m) AS messages,
             (SELECT count(*) FROM projects p WHERE p.user_id=$1 AND date_trunc('month', p.created_at)=mth.m) AS projects
           FROM mth ORDER BY mth.m""", uid)
    recent = await db.fetch("SELECT action, detail, created_at FROM activity_logs WHERE user_id=$1 ORDER BY created_at DESC LIMIT 15", uid)
    return {"totals": db.rec(totals), "model_usage": db.recs(model_usage), "daily": db.recs(daily),
            "monthly": db.recs(monthly), "recent_activity": db.recs(recent)}


@router.get("/settings")
async def get_settings(user: CurrentUser = Depends(current_user)):
    row = await db.fetchrow("SELECT theme, language, default_model, preferences FROM user_settings WHERE user_id=$1", user.id)
    limits = await get_system_setting("limits", {})
    used_today = await db.fetchval("SELECT count(*) FROM usage_logs WHERE user_id=$1 AND kind='chat' AND created_at > date_trunc('day', now())", user.id)
    return {"settings": db.rec(row) or {}, "limits": limits, "usage_today": used_today, "storage_used": await storage_used(user.id)}


@router.patch("/settings")
async def patch_settings(body: UserSettingsIn, user: CurrentUser = Depends(current_user)):
    if body.default_model:
        await gateway.get_model(body.default_model)
    row = await db.fetchrow(
        """INSERT INTO user_settings(user_id, theme, language, default_model, preferences) VALUES($1, COALESCE($2,'dark'), COALESCE($3,'id'),
             COALESCE($4,'depai-v2.0'), COALESCE($5,'{}'::jsonb))
           ON CONFLICT (user_id) DO UPDATE SET theme=COALESCE($2,user_settings.theme), language=COALESCE($3,user_settings.language),
             default_model=COALESCE($4,user_settings.default_model), preferences=COALESCE(user_settings.preferences,'{}'::jsonb) || COALESCE($5::jsonb,'{}'::jsonb), updated_at=now()
           RETURNING theme, language, default_model, preferences""",
        user.id, body.theme, body.language, body.default_model, body.preferences)
    return {"settings": db.rec(row)}


@router.get("/system/status")
async def system_status(user: CurrentUser = Depends(current_user)):
    disk = shutil.disk_usage(settings.storage_dir)
    return {
        "app": {"name": "DEPAI AI", "version": "2.0.0", "env": settings.env, "uptime_s": int(time.time() - STARTED)},
        "database": await db.status(),
        "providers": await gateway.provider_status(user.id),
        "worker": {"mode": WORKER_STATE["mode"], "alive": WORKER_STATE["running"], "queued": await db.fetchval("SELECT count(*) FROM processing_jobs WHERE status='queued'"),
                   "running": await db.fetchval("SELECT count(*) FROM processing_jobs WHERE status='running'")},
        "storage": {"dir": str(settings.storage_dir) if user.is_admin else None, "user_used": await storage_used(user.id),
                    "disk_free": disk.free, "disk_total": disk.total},
        "tools": {"node_check": bool(checks.NODE), "php_lint": bool(checks.PHP), "bash_check": bool(checks.BASH),
                  "sandbox_docker": checks.SANDBOX_DOCKER and bool(checks.DOCKER)},
        "limits": await get_system_setting("limits", {}),
    }


@router.get("/admin/settings")
async def admin_get(user: CurrentUser = Depends(admin_user)):
    rows = await db.fetch("SELECT key, value, updated_at FROM system_settings ORDER BY key")
    return {"settings": {r["key"]: r["value"] for r in rows}}


@router.patch("/admin/settings")
async def admin_patch(body: AdminSettingsIn, user: CurrentUser = Depends(admin_user)):
    allowed = {"limits": {"daily_message_limit", "rate_limit_per_minute", "max_upload_mb", "storage_quota_mb"},
               "general": {"allow_registration", "default_model"},
               "security": {"session_days", "min_password_length"}}
    async with db.tx() as c:
        for key in allowed:
            val = getattr(body, key)
            if not val:
                continue
            bad = set(val) - allowed[key]
            if bad:
                raise HTTPException(422, f"Field tidak dikenal di {key}: {sorted(bad)}")
            for k, v in val.items():
                if k in {"daily_message_limit", "rate_limit_per_minute", "max_upload_mb", "storage_quota_mb", "session_days", "min_password_length"}:
                    if not isinstance(v, int) or v < 1 or v > 1_000_000:
                        raise HTTPException(422, f"{k} harus bilangan bulat positif")
            await c.execute("""INSERT INTO system_settings(key, value) VALUES($1,$2)
                               ON CONFLICT (key) DO UPDATE SET value = system_settings.value || EXCLUDED.value, updated_at=now()""", key, val)
    await log_activity(user.id, "admin.settings_update", body.model_dump(exclude_none=True))
    return await admin_get(user)


@router.get("/admin/users")
async def admin_users(user: CurrentUser = Depends(admin_user)):
    rows = await db.fetch("""SELECT u.id, u.email, u.name, u.role, u.is_active, u.created_at, u.last_login_at,
                               (SELECT count(*) FROM conversations c WHERE c.user_id=u.id) AS conversations
                             FROM users u ORDER BY u.created_at""")
    return {"users": db.recs(rows)}


@router.patch("/admin/users/{uid}")
async def admin_user_patch(uid: str, body: UserAdminPatch, user: CurrentUser = Depends(admin_user)):
    if uid == user.id:
        raise HTTPException(400, "Tidak dapat mengubah role/status akun sendiri")
    row = await db.fetchrow("UPDATE users SET role=COALESCE($2,role), is_active=COALESCE($3,is_active), updated_at=now() WHERE id=$1 RETURNING id, role, is_active",
                            uid, body.role, body.is_active)
    if body.is_active is False:
        await db.execute("DELETE FROM sessions WHERE user_id=$1", uid)
    return {"user": db.rec(row)}


@router.get("/activity")
async def activity(user: CurrentUser = Depends(current_user)):
    rows = await db.fetch("SELECT action, detail, ip, created_at FROM activity_logs WHERE user_id=$1 ORDER BY created_at DESC LIMIT 100", user.id)
    return {"activity": db.recs(rows)}
