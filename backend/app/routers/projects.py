"""Projects, Project Builder, job pemrosesan, editor file workspace, versi/rollback, dan export ZIP."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..core import db
from ..core.deps import CurrentUser, current_user, limiter, log_activity
from ..services import checks, fileops, projects, scraper_tools
from ..services import workspace as ws
from ..services.llm import gateway

router = APIRouter(prefix="/api", tags=["projects"])
JOB_TYPES = {"edit", "fix", "optimize", "explain"}


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    stack: str = Field(default="", max_length=200)


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class FileWrite(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=3_000_000)


class JobIn(BaseModel):
    type: str
    prompt: str = Field(default="", max_length=100_000)
    model_id: str = "depai-v2.0"
    auto_fix: bool = True
    run_tests: bool = False


class GenerateIn(BaseModel):
    prompt: str = Field(min_length=5, max_length=100_000)
    name: str = Field(default="", max_length=120)
    stack: str = Field(default="", max_length=300)
    model_id: str = "depai-v2.0"
    auto_fix: bool = True
    run_tests: bool = False


class ScraperCfg(BaseModel):
    url: str = Field(max_length=2000)
    language: str = Field(default="python", pattern="^(python|nodejs|php)$")
    library: str = Field(default="requests+beautifulsoup4", max_length=100)
    fields: str = Field(default="", max_length=3000)
    pagination: str = Field(default="", max_length=500)
    export: list[str] = Field(default_factory=lambda: ["json", "csv"])
    timeout: int = Field(default=20, ge=1, le=300)
    delay: float = Field(default=1.5, ge=0.2, le=120)
    retries: int = Field(default=3, ge=0, le=10)
    max_requests: int = Field(default=100, ge=1, le=100000)


class ScraperIn(BaseModel):
    config: ScraperCfg
    prompt: str = Field(default="", max_length=20000)
    name: str = Field(default="", max_length=120)
    model_id: str = "depai-v2.0"
    auto_fix: bool = True


class RobotsIn(BaseModel):
    url: str = Field(max_length=2000)


async def _proj(user_id: str, pid: str) -> dict:
    p = await projects.get_project(user_id, pid)
    if not p:
        raise HTTPException(404, "Project tidak ditemukan")
    return p


async def _enqueue(user_id: str, pid: str, jtype: str, model_id: str, payload: dict) -> dict:
    await gateway.get_model(model_id)
    model = await gateway.get_model(model_id)
    await gateway.get_api_key(user_id, model["provider"])   # gagal cepat jika key belum ada
    busy = await db.fetchval("SELECT 1 FROM processing_jobs WHERE project_id=$1 AND status IN ('queued','running')", pid)
    if busy:
        raise HTTPException(409, "Project ini masih memiliki job yang berjalan")
    row = await db.fetchrow("INSERT INTO processing_jobs(user_id, project_id, type, model_id, payload) VALUES($1,$2,$3,$4,$5) RETURNING *",
                            user_id, pid, jtype, model_id, payload)
    await db.execute("UPDATE projects SET status='processing' WHERE id=$1", pid)
    await log_activity(user_id, f"job.{jtype}", {"project_id": pid})
    return db.rec(row)


# ---------------- Projects ----------------
@router.get("/projects")
async def list_projects(user: CurrentUser = Depends(current_user)):
    rows = await db.fetch("SELECT * FROM projects WHERE user_id=$1 ORDER BY updated_at DESC LIMIT 300", user.id)
    return {"projects": db.recs(rows)}


@router.post("/projects")
async def create(body: ProjectIn, user: CurrentUser = Depends(current_user)):
    p = await projects.create_project(user.id, body.name, "builder", body.description, body.stack)
    return {"project": p}


@router.get("/projects/{pid}")
async def detail(pid: str, user: CurrentUser = Depends(current_user)):
    p = await _proj(user.id, pid)
    files = db.recs(await db.fetch("SELECT path, size, language, is_text, updated_at FROM project_files WHERE project_id=$1 ORDER BY path", pid))
    versions = db.recs(await db.fetch("SELECT version, note, changed_files, created_at FROM project_versions WHERE project_id=$1 ORDER BY version DESC LIMIT 50", pid))
    snaps = set(ws.list_snapshots(pid))
    for v in versions:
        v["can_rollback"] = v["version"] in snaps and v["version"] < p["version"]
    jobs = db.recs(await db.fetch("SELECT id, type, status, progress, error, created_at, finished_at FROM processing_jobs WHERE project_id=$1 ORDER BY created_at DESC LIMIT 20", pid))
    convs = db.recs(await db.fetch("SELECT id, title, updated_at FROM conversations WHERE project_id=$1 AND user_id=$2 ORDER BY updated_at DESC LIMIT 10", pid, user.id))
    return {"project": p, "files": files, "versions": versions, "jobs": jobs, "conversations": convs}


@router.patch("/projects/{pid}")
async def patch(pid: str, body: ProjectPatch, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    row = await db.fetchrow("UPDATE projects SET name=COALESCE($3,name), description=COALESCE($4,description), updated_at=now() "
                            "WHERE id=$1 AND user_id=$2 RETURNING *", pid, user.id, body.name, body.description)
    return {"project": db.rec(row)}


@router.delete("/projects/{pid}")
async def delete(pid: str, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    await db.execute("DELETE FROM projects WHERE id=$1 AND user_id=$2", pid, user.id)
    ws.delete_project_storage(pid)
    return {"ok": True}


@router.get("/projects/{pid}/file")
async def read_file(pid: str, path: str, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    root = ws.workspace(pid)
    try:
        p = ws.safe_join(root, path)
    except ws.ZipError as e:
        raise HTTPException(400, str(e))
    if not p.is_file():
        raise HTTPException(404, "File tidak ditemukan")
    head = p.read_bytes()[:8192]
    if p.stat().st_size > ws.MAX_TEXT_FILE or not ws.is_probably_text(head):
        return {"path": path, "binary": True, "size": p.stat().st_size, "content": None}
    return {"path": path, "binary": False, "size": p.stat().st_size, "language": ws.detect_language(path),
            "content": ws.read_text(root, path)}


@router.put("/projects/{pid}/file")
async def write_file(pid: str, body: FileWrite, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    try:
        rel = ws.clean_relpath(body.path)
    except ws.ZipError as e:
        raise HTTPException(400, str(e))
    s = await projects.apply_ops_versioned(user.id, pid, [fileops.FileOp("write", rel, body.content)], f"Edit manual: {rel}")
    if not s["applied"]:
        raise HTTPException(400, "; ".join(s["errors"]) or "Gagal menyimpan")
    return s


@router.delete("/projects/{pid}/file")
async def delete_file(pid: str, path: str, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    s = await projects.apply_ops_versioned(user.id, pid, [fileops.FileOp("delete", path)], f"Hapus file: {path}")
    return s


@router.post("/projects/{pid}/check")
async def check(pid: str, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    root = ws.workspace(pid)
    files = ws.list_tree(root)
    res = checks.check_files(root, [f["path"] for f in files if f["is_text"]][:2000])
    res["warnings"] = checks.validate_structure(files)
    return res


@router.post("/projects/{pid}/rollback/{version}")
async def rollback(pid: str, version: int, user: CurrentUser = Depends(current_user)):
    await _proj(user.id, pid)
    try:
        return await projects.rollback(user.id, pid, version)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))


@router.get("/projects/{pid}/export")
async def export(pid: str, user: CurrentUser = Depends(current_user)):
    p = await _proj(user.id, pid)
    if p["file_count"] == 0:
        raise HTTPException(400, "Project masih kosong")
    out = ws.export_zip(pid, p["name"], p["version"])
    await log_activity(user.id, "project.export", {"project_id": pid, "version": p["version"]})
    return FileResponse(out, media_type="application/zip", filename=out.name)


@router.post("/projects/{pid}/jobs")
async def create_job(pid: str, body: JobIn, user: CurrentUser = Depends(current_user)):
    limiter.check(f"jobs:{user.id}", 10)
    if body.type not in JOB_TYPES:
        raise HTTPException(422, f"Tipe job harus salah satu dari {sorted(JOB_TYPES)}")
    p = await _proj(user.id, pid)
    if p["file_count"] == 0:
        raise HTTPException(400, "Project kosong — gunakan Generate Project atau upload ZIP")
    job = await _enqueue(user.id, pid, body.type, body.model_id, {"prompt": body.prompt, "auto_fix": body.auto_fix, "run_tests": body.run_tests})
    return {"job": job}


# ---------------- Project Builder ----------------
@router.post("/builder/generate")
async def generate(body: GenerateIn, user: CurrentUser = Depends(current_user)):
    limiter.check(f"jobs:{user.id}", 10)
    model = await gateway.get_model(body.model_id)
    await gateway.get_api_key(user.id, model["provider"])
    name = body.name.strip() or body.prompt.strip().splitlines()[0][:60]
    p = await projects.create_project(user.id, name, "builder", body.prompt[:2000], body.stack)
    job = await _enqueue(user.id, p["id"], "generate", body.model_id,
                         {"prompt": body.prompt, "stack": body.stack, "auto_fix": body.auto_fix, "run_tests": body.run_tests})
    return {"project": p, "job": job}


@router.post("/scraper/robots")
async def robots(body: RobotsIn, user: CurrentUser = Depends(current_user)):
    limiter.check(f"robots:{user.id}", 20)
    try:
        return await scraper_tools.check_robots(body.url)
    except scraper_tools.UnsafeURL as e:
        raise HTTPException(400, str(e))


@router.post("/scraper/generate")
async def scraper_generate(body: ScraperIn, user: CurrentUser = Depends(current_user)):
    limiter.check(f"jobs:{user.id}", 10)
    if (w := scraper_tools.personal_data_warning(body.config.fields + " " + body.prompt)):
        raise HTTPException(422, w)
    try:
        rob = await scraper_tools.check_robots(body.config.url)
    except scraper_tools.UnsafeURL as e:
        raise HTTPException(400, str(e))
    if not rob["allowed"]:
        raise HTTPException(403, f"robots.txt situs ini melarang akses otomatis ke URL tersebut ({rob['robots_url']}). Scraper tidak dibuat.")
    model = await gateway.get_model(body.model_id)
    await gateway.get_api_key(user.id, model["provider"])
    cfg = body.config.model_dump()
    cfg["robots_report"] = f"allowed={rob['allowed']}, crawl_delay={rob['crawl_delay']}, status={rob['status']}"
    if rob["crawl_delay"]:
        cfg["delay"] = max(cfg["delay"], float(rob["crawl_delay"]))
    name = body.name.strip() or f"scraper-{(body.config.url.split('//')[-1].split('/')[0])[:40]}"
    p = await projects.create_project(user.id, name, "scraper", f"Scraper untuk {body.config.url}", f"{body.config.language} · {body.config.library}")
    job = await _enqueue(user.id, p["id"], "scraper", body.model_id, {"prompt": body.prompt, "scraper": cfg, "auto_fix": body.auto_fix})
    return {"project": p, "job": job, "robots": rob}


# ---------------- Jobs ----------------
@router.get("/jobs")
async def list_jobs(user: CurrentUser = Depends(current_user)):
    rows = await db.fetch("""SELECT j.id, j.type, j.status, j.progress, j.error, j.created_at, j.finished_at, j.project_id, p.name AS project_name
                             FROM processing_jobs j LEFT JOIN projects p ON p.id=j.project_id WHERE j.user_id=$1 ORDER BY j.created_at DESC LIMIT 100""", user.id)
    return {"jobs": db.recs(rows)}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, user: CurrentUser = Depends(current_user)):
    try:
        row = await db.fetchrow("SELECT * FROM processing_jobs WHERE id=$1 AND user_id=$2", job_id, user.id)
    except Exception:  # noqa: BLE001
        row = None
    if not row:
        raise HTTPException(404, "Job tidak ditemukan")
    return {"job": db.rec(row)}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, user: CurrentUser = Depends(current_user)):
    st = await db.fetchval("UPDATE processing_jobs SET status='cancelled', error='Dibatalkan pengguna', finished_at=now() "
                           "WHERE id=$1 AND user_id=$2 AND status IN ('queued','running') RETURNING project_id", job_id, user.id)
    if st:
        await db.execute("UPDATE projects SET status='ready' WHERE id=$1", st)
    return {"ok": bool(st)}
