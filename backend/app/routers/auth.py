"""Autentikasi: register, login, logout, lupa/reset password, profil, dan manajemen sesi."""
from __future__ import annotations

import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..core import db
from ..core.config import settings
from ..core.deps import (CSRF_COOKIE, SESSION_COOKIE, CurrentUser, client_ip, current_user, get_session,
                         get_system_setting, in_days, limiter, log_activity, utcnow)
from ..core.security import hash_password, new_token, password_problems, sha256, verify_password
from ..services.mailer import send_mail, smtp_configured

router = APIRouter(prefix="/api/auth", tags=["auth"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=200)
    password: str = Field(max_length=256)


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=256)
    remember: bool = True


class ForgotIn(BaseModel):
    email: str = Field(max_length=200)


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(max_length=256)


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    email: str | None = Field(default=None, max_length=200)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


def _user_out(u: dict) -> dict:
    return {"id": str(u["id"]), "email": u["email"], "name": u["name"], "role": u["role"],
            "created_at": u["created_at"] if isinstance(u["created_at"], str) else u["created_at"].isoformat()}


async def _create_session(response: Response, request: Request, user_id: str, remember: bool) -> str:
    sec = await get_system_setting("security", {"session_days": settings.session_days})
    days = int(sec.get("session_days", settings.session_days)) if remember else 1
    token, csrf = new_token(), new_token(24)
    await db.execute(
        "INSERT INTO sessions(id, user_id, csrf_token, user_agent, ip, expires_at) VALUES($1,$2,$3,$4,$5,$6)",
        sha256(token), user_id, csrf, (request.headers.get("user-agent") or "")[:300], client_ip(request), in_days(days))
    max_age = days * 86400 if remember else None
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=settings.cookie_secure,
                        samesite="lax", path="/")
    response.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=settings.cookie_secure,
                        samesite="lax", path="/")
    return csrf


@router.post("/register")
async def register(body: RegisterIn, request: Request, response: Response):
    limiter.check(f"register:{client_ip(request)}", 5)
    general = await get_system_setting("general", {"allow_registration": True})
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Format email tidak valid")
    sec = await get_system_setting("security", {"min_password_length": 8})
    if (p := password_problems(body.password, int(sec.get("min_password_length", 8)))):
        raise HTTPException(422, p)
    async with db.tx() as c:
        count = await c.fetchval("SELECT count(*) FROM users")
        if count > 0 and not general.get("allow_registration", True):
            raise HTTPException(403, "Registrasi sedang ditutup oleh admin")
        if await c.fetchval("SELECT 1 FROM users WHERE lower(email) = $1", email):
            raise HTTPException(409, "Email sudah terdaftar")
        role = "admin" if count == 0 else "user"   # user pertama otomatis menjadi admin
        user = await c.fetchrow(
            "INSERT INTO users(email, name, password_hash, role) VALUES($1,$2,$3,$4) RETURNING *",
            email, body.name.strip(), hash_password(body.password), role)
        await c.execute("INSERT INTO user_settings(user_id, default_model) VALUES($1, $2)",
                        user["id"], general.get("default_model", "depai-v2.0"))
    csrf = await _create_session(response, request, str(user["id"]), True)
    await log_activity(str(user["id"]), "auth.register", {}, client_ip(request))
    return {"user": _user_out(dict(user)), "csrf_token": csrf}


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response):
    limiter.check(f"login:{client_ip(request)}", 10)
    user = await db.fetchrow("SELECT * FROM users WHERE lower(email) = $1", body.email.strip().lower())
    if not user or not verify_password(user["password_hash"], body.password):
        await log_activity(str(user["id"]) if user else None, "auth.login_failed", {"email": body.email[:100]}, client_ip(request))
        raise HTTPException(401, "Email atau password salah")
    if not user["is_active"]:
        raise HTTPException(403, "Akun dinonaktifkan")
    await db.execute("UPDATE users SET last_login_at = now() WHERE id = $1", user["id"])
    await db.execute("DELETE FROM sessions WHERE expires_at < now()")
    csrf = await _create_session(response, request, str(user["id"]), body.remember)
    await log_activity(str(user["id"]), "auth.login", {}, client_ip(request))
    return {"user": _user_out(dict(user)), "csrf_token": csrf}


@router.post("/logout")
async def logout(request: Request, response: Response, user: CurrentUser = Depends(current_user)):
    await db.execute("DELETE FROM sessions WHERE id = $1", user["sid"])
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    await log_activity(user.id, "auth.logout", {}, client_ip(request))
    return {"ok": True}


@router.get("/me")
async def me(request: Request):
    sess = await get_session(request)
    if not sess:
        raise HTTPException(401, "Belum login")
    st = await db.fetchrow("SELECT theme, language, default_model, preferences FROM user_settings WHERE user_id=$1", sess["id"])
    return {"user": _user_out(sess), "csrf_token": sess["csrf_token"], "settings": db.rec(st) or {}}


@router.post("/forgot-password")
async def forgot(body: ForgotIn, request: Request):
    limiter.check(f"forgot:{client_ip(request)}", 5)
    user = await db.fetchrow("SELECT id, email FROM users WHERE lower(email) = $1", body.email.strip().lower())
    resp: dict = {"ok": True, "message": "Jika email terdaftar, link reset password telah dikirim."}
    if user:
        token = new_token()
        await db.execute("INSERT INTO password_resets(user_id, token_hash, expires_at) VALUES($1,$2,$3)",
                         user["id"], sha256(token), utcnow() + timedelta(hours=1))
        link = f"{settings.public_url.rstrip('/')}/#/reset?token={token}"
        sent = await send_mail(user["email"], "Reset password DEPAI AI",
                               f"Klik link berikut untuk mengatur ulang password (berlaku 1 jam):\n\n{link}\n\nAbaikan jika Anda tidak memintanya.")
        if not sent and settings.is_dev and not smtp_configured():
            # Hanya di development tanpa SMTP: tampilkan link agar alur bisa diuji.
            resp["dev_reset_link"] = link
        await log_activity(str(user["id"]), "auth.forgot_password", {"email_sent": sent}, client_ip(request))
    return resp


@router.post("/reset-password")
async def reset(body: ResetIn, request: Request):
    limiter.check(f"reset:{client_ip(request)}", 10)
    sec = await get_system_setting("security", {"min_password_length": 8})
    if (p := password_problems(body.password, int(sec.get("min_password_length", 8)))):
        raise HTTPException(422, p)
    async with db.tx() as c:
        row = await c.fetchrow("SELECT * FROM password_resets WHERE token_hash=$1 AND used_at IS NULL AND expires_at > now() FOR UPDATE",
                               sha256(body.token))
        if not row:
            raise HTTPException(400, "Token reset tidak valid atau sudah kedaluwarsa")
        await c.execute("UPDATE users SET password_hash=$1, updated_at=now() WHERE id=$2", hash_password(body.password), row["user_id"])
        await c.execute("UPDATE password_resets SET used_at=now() WHERE id=$1", row["id"])
        await c.execute("DELETE FROM sessions WHERE user_id=$1", row["user_id"])   # paksa login ulang di semua perangkat
    await log_activity(str(row["user_id"]), "auth.reset_password", {}, client_ip(request))
    return {"ok": True}


@router.patch("/profile")
async def update_profile(body: ProfileIn, user: CurrentUser = Depends(current_user)):
    if body.email is not None:
        email = body.email.strip().lower()
        if not EMAIL_RE.match(email):
            raise HTTPException(422, "Format email tidak valid")
        if await db.fetchval("SELECT 1 FROM users WHERE lower(email)=$1 AND id<>$2", email, user.id):
            raise HTTPException(409, "Email sudah dipakai akun lain")
    row = await db.fetchrow(
        "UPDATE users SET name=COALESCE($1,name), email=COALESCE($2,email), updated_at=now() WHERE id=$3 RETURNING *",
        body.name.strip() if body.name else None, body.email.strip().lower() if body.email else None, user.id)
    return {"user": _user_out(dict(row))}


@router.post("/change-password")
async def change_password(body: PasswordIn, user: CurrentUser = Depends(current_user)):
    row = await db.fetchrow("SELECT password_hash FROM users WHERE id=$1", user.id)
    if not verify_password(row["password_hash"], body.current_password):
        raise HTTPException(400, "Password saat ini salah")
    if (p := password_problems(body.new_password)):
        raise HTTPException(422, p)
    async with db.tx() as c:
        await c.execute("UPDATE users SET password_hash=$1, updated_at=now() WHERE id=$2", hash_password(body.new_password), user.id)
        await c.execute("DELETE FROM sessions WHERE user_id=$1 AND id<>$2", user.id, user["sid"])
    await log_activity(user.id, "auth.change_password")
    return {"ok": True}


@router.get("/sessions")
async def list_sessions(user: CurrentUser = Depends(current_user)):
    rows = await db.fetch("SELECT id, user_agent, ip, created_at, last_seen_at, expires_at FROM sessions WHERE user_id=$1 AND expires_at>now() ORDER BY last_seen_at DESC", user.id)
    out = []
    for r in db.recs(rows):
        r["current"] = r["id"] == user["sid"]
        r["id"] = r["id"][:16]
        out.append(r)
    return {"sessions": out}


@router.delete("/sessions/{sid_prefix}")
async def revoke_session(sid_prefix: str, user: CurrentUser = Depends(current_user)):
    if len(sid_prefix) != 16 or not sid_prefix.isalnum():
        raise HTTPException(400, "ID sesi tidak valid")
    await db.execute("DELETE FROM sessions WHERE user_id=$1 AND left(id,16)=$2 AND id<>$3", user.id, sid_prefix, user["sid"])
    return {"ok": True}
