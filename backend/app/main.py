"""DEPAI AI — entry point FastAPI. Jalankan: uvicorn app.main:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .core import db
from .core.config import settings
from .core.security import RedactFilter
from .routers import auth, chat, files, projects, providers, system
from .services import jobs

logging.basicConfig(level=logging.DEBUG if settings.debug else logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for h in logging.getLogger().handlers:
    h.addFilter(RedactFilter())
log = logging.getLogger("depai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    applied = await db.migrate()
    if applied:
        log.info("Migrasi diterapkan: %s", applied)
    stop = asyncio.Event()
    worker_task = None
    if settings.embedded_worker:
        system.WORKER_STATE["running"] = True
        worker_task = asyncio.create_task(jobs.worker_loop(stop, settings.worker_concurrency))
    async def _warm_catalog():
        from .services.llm import openrouter
        try:
            await openrouter.catalog()
        except Exception as e:  # noqa: BLE001 — katalog akan dicoba lagi saat dibutuhkan
            log.warning("Katalog OpenRouter belum bisa diambil: %s", e.__class__.__name__)
    warm_task = asyncio.create_task(_warm_catalog())
    yield
    warm_task.cancel()
    stop.set()
    if worker_task:
        worker_task.cancel()
    await db.close()


app = FastAPI(title="DEPAI AI API", version="2.0.0", description="One AI. Unlimited Possibilities.",
              lifespan=lifespan, docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")

if settings.cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # Proteksi CSRF lapis kedua: tolak request state-changing dari Origin asing.
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin:
            allowed = {urlparse(settings.public_url).netloc, request.headers.get("host", "")} | \
                      {urlparse(o).netloc for o in settings.cors_origins}
            if urlparse(origin).netloc not in allowed:
                return JSONResponse({"detail": "Origin tidak diizinkan"}, status_code=403)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
    return resp


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(x) for x in first.get("loc", [])[1:])
    return JSONResponse({"detail": f"Input tidak valid ({field}): {first.get('msg', '')}", "errors": exc.errors()[:5]},
                        status_code=422)


for r in (auth.router, chat.router, files.router, projects.router, providers.router, system.router):
    app.include_router(r)


@app.get("/api/health")
async def health():
    st = await db.status()
    return JSONResponse({"status": "ok" if st["ok"] else "degraded", "database": st["ok"]}, status_code=200 if st["ok"] else 503)


# ---- Frontend statis (SPA) ----
if settings.frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=settings.frontend_dir), name="static")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Endpoint tidak ditemukan")
        candidate = (settings.frontend_dir / full_path).resolve()
        if full_path and candidate.is_file() and settings.frontend_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(settings.frontend_dir / "index.html")
