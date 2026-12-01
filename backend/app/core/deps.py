"""Dependency FastAPI: user saat ini, CSRF, admin guard, rate limit, dan pencatatan aktivitas."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request

from . import db
from .security import safe_equals, sha256

SESSION_COOKIE = "depai_session"
CSRF_COOKIE = "depai_csrf"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class CurrentUser(dict):
    @property
    def id(self) -> str:
        return self["id"]

    @property
    def is_admin(self) -> bool:
        return self.get("role") == "admin"


async def get_session(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    row = await db.fetchrow(
        """SELECT s.id AS sid, s.csrf_token, s.expires_at, u.id, u.email, u.name, u.role, u.is_active, u.created_at
           FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.id = $1 AND s.expires_at > now()""", sha256(token))
    if not row or not row["is_active"]:
        return None
    # update last_seen maksimal tiap 5 menit agar hemat write
    await db.execute("UPDATE sessions SET last_seen_at = now() WHERE id = $1 AND last_seen_at < now() - interval '5 minutes'", row["sid"])
    return db.rec(row)


async def current_user(request: Request) -> CurrentUser:
    sess = await get_session(request)
    if not sess:
        raise HTTPException(401, "Silakan login terlebih dahulu")
    if request.method not in SAFE_METHODS:
        header = request.headers.get("x-csrf-token", "")
        if not header or not safe_equals(header, sess["csrf_token"]):
            raise HTTPException(403, "CSRF token tidak valid. Muat ulang halaman.")
    request.state.user_id = sess["id"]
    return CurrentUser(sess)


async def admin_user(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    if not user.is_admin:
        raise HTTPException(403, "Hanya admin yang dapat mengakses fitur ini")
    return user


# ---------- Rate limiting (sliding window in-memory, per user/IP) ----------
class RateLimiter:
    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window: float = 60.0) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            retry = int(window - (now - q[0])) + 1
            raise HTTPException(429, f"Terlalu banyak permintaan. Coba lagi dalam {retry} detik.", headers={"Retry-After": str(retry)})
        q.append(now)


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def get_system_setting(key: str, default: dict | None = None) -> dict:
    v = await db.fetchval("SELECT value FROM system_settings WHERE key = $1", key)
    merged = dict(default or {})
    merged.update(v or {})
    return merged


async def log_activity(user_id: str | None, action: str, detail: dict[str, Any] | None = None, ip: str | None = None) -> None:
    await db.execute("INSERT INTO activity_logs(user_id, action, detail, ip) VALUES($1,$2,$3,$4)",
                     user_id, action, detail or {}, ip)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def in_days(days: int) -> datetime:
    return utcnow() + timedelta(days=days)
