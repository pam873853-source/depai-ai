"""Koneksi Neon PostgreSQL: connection pooling (asyncpg), migrasi, dan helper transaksi.

Semua query memakai parameter ($1, $2, ...) — tidak ada string-concatenation nilai user ke SQL.
"""
from __future__ import annotations

import json
import logging
import os
import ssl
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import asyncpg

from .config import BASE_DIR, settings

log = logging.getLogger("depai.db")
_pool: asyncpg.Pool | None = None
MIGRATIONS_DIR = BASE_DIR / "migrations"
USE_RLS = os.getenv("DB_RLS", "false").lower() in {"1", "true", "yes"}


def _prepare_dsn(dsn: str) -> tuple[str, Any]:
    """Neon memberi DSN dengan sslmode/channel_binding. asyncpg tidak mengenal channel_binding,
    jadi parameter itu dibuang dan SSL dikonfigurasi lewat argumen `ssl`."""
    parsed = urlparse(dsn)
    params = dict(parse_qsl(parsed.query))
    sslmode = params.pop("sslmode", None)
    params.pop("channel_binding", None)
    clean = urlunparse(parsed._replace(query=urlencode(params)))
    ssl_arg: Any = None
    host = parsed.hostname or ""
    if sslmode in {"require", "verify-ca", "verify-full"} or host.endswith(".neon.tech"):
        ctx = ssl.create_default_context()
        ssl_arg = ctx
    elif sslmode == "disable":
        ssl_arg = False
    return clean, ssl_arg


async def _init_conn(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    await conn.set_type_codec("json", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def connect() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL belum diisi. Salin .env.example ke .env lalu isi connection string Neon.")
        dsn, ssl_arg = _prepare_dsn(settings.database_url)
        _pool = await asyncpg.create_pool(
            dsn, ssl=ssl_arg, min_size=settings.db_pool_min, max_size=settings.db_pool_max,
            init=_init_conn, command_timeout=60,
            # Neon pooler (PgBouncer, mode transaction) tidak mendukung prepared statement cache
            statement_cache_size=0 if "-pooler" in dsn else 100,
        )
    return _pool


async def close() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database pool belum diinisialisasi")
    return _pool


async def fetch(sql: str, *args: Any) -> list[asyncpg.Record]:
    async with pool().acquire() as c:
        return await c.fetch(sql, *args)


async def fetchrow(sql: str, *args: Any) -> asyncpg.Record | None:
    async with pool().acquire() as c:
        return await c.fetchrow(sql, *args)


async def fetchval(sql: str, *args: Any) -> Any:
    async with pool().acquire() as c:
        return await c.fetchval(sql, *args)


async def execute(sql: str, *args: Any) -> str:
    async with pool().acquire() as c:
        return await c.execute(sql, *args)


@asynccontextmanager
async def tx(user_id: str | None = None) -> AsyncIterator[asyncpg.Connection]:
    """Transaksi atomik. Jika DB_RLS aktif, set app.user_id untuk Row-Level Security."""
    async with pool().acquire() as c:
        async with c.transaction():
            if USE_RLS and user_id:
                await c.execute("SELECT set_config('app.user_id', $1, true)", str(user_id))
            yield c


def rec(r: asyncpg.Record | None) -> dict | None:
    if r is None:
        return None
    out = {}
    for k, v in dict(r).items():
        if hasattr(v, "isoformat"):
            v = v.isoformat()
        elif v.__class__.__name__ == "UUID":
            v = str(v)
        out[k] = v
    return out


def recs(rows: list[asyncpg.Record]) -> list[dict]:
    return [rec(r) for r in rows]  # type: ignore[misc]


async def migrate() -> list[str]:
    """Jalankan file migrations/NNN_*.sql yang belum tercatat. Aman dipanggil berulang."""
    applied: list[str] = []
    async with pool().acquire() as c:
        await c.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
        # advisory lock: mencegah dua instance menjalankan migrasi bersamaan
        await c.execute("SELECT pg_advisory_lock(727274)")
        try:
            done = {r["version"] for r in await c.fetch("SELECT version FROM schema_migrations")}
            for f in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql")):
                if f.name in done:
                    continue
                async with c.transaction():
                    await c.execute(f.read_text(encoding="utf-8"))
                    await c.execute("INSERT INTO schema_migrations(version) VALUES($1)", f.name)
                applied.append(f.name)
                log.info("migration applied: %s", f.name)
        finally:
            await c.execute("SELECT pg_advisory_unlock(727274)")
    return applied


async def status() -> dict:
    t0 = time.perf_counter()
    try:
        async with pool().acquire() as c:
            version = await c.fetchval("SHOW server_version")
            mig = await c.fetchval("SELECT max(version) FROM schema_migrations")
            size = await c.fetchval("SELECT pg_database_size(current_database())")
        p = pool()
        return {"ok": True, "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "server_version": version,
                "migration": mig, "db_size_bytes": size, "pool_size": p.get_size(), "pool_idle": p.get_idle_size(),
                "host": urlparse(settings.database_url).hostname}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:300]}
