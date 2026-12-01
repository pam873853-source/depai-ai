"""Upload file (multi-file, drag & drop dari frontend), File Library, preview, dan download."""
from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..core import db
from ..core.config import settings
from ..core.deps import CurrentUser, current_user, get_system_setting, limiter, log_activity
from ..services import docparse, projects
from ..services import workspace as ws

router = APIRouter(prefix="/api/files", tags=["files"])


def user_upload_dir(user_id: str) -> Path:
    p = settings.storage_dir / "users" / user_id / "uploads"
    p.mkdir(parents=True, exist_ok=True)
    return p


async def storage_used(user_id: str) -> int:
    return int(await db.fetchval("SELECT COALESCE(sum(size),0) FROM uploaded_files WHERE user_id=$1", user_id) or 0) + \
        int(await db.fetchval("SELECT COALESCE(sum(total_size),0) FROM projects WHERE user_id=$1", user_id) or 0)


async def import_zip(user_id: str, zip_path: Path, filename: str, file_id: str | None = None) -> dict:
    """Validasi + ekstrak ZIP ke workspace project baru (terisolasi). Dicatat sebagai processing_job."""
    name = Path(filename).stem[:100] or "project"
    proj = await projects.create_project(user_id, name, "zip", f"Diimpor dari {filename}")
    job_id = await db.fetchval("INSERT INTO processing_jobs(user_id, project_id, type, status, payload, started_at) "
                               "VALUES($1,$2,'zip_import','running',$3, now()) RETURNING id", user_id, proj["id"], {"filename": filename})
    try:
        report = ws.safe_extract(zip_path, ws.workspace(proj["id"]))
        info = await projects.sync_files(proj["id"])
        stack = projects.detect_stack(info["files"])
        await db.execute("UPDATE projects SET stack=$2 WHERE id=$1", proj["id"], stack)
        result = {**report, "file_count": info["file_count"], "stack": stack}
        await db.execute("UPDATE processing_jobs SET status='succeeded', progress=100, result=$2, finished_at=now(), "
                         "logs=$3 WHERE id=$1", job_id, result,
                         [f"Validasi ZIP OK", f"{report['extracted']} file diekstrak", f"{report['skipped_count']} entri dilewati (node_modules/cache/symlink)"])
        if file_id:
            await db.execute("UPDATE uploaded_files SET project_id=$2 WHERE id=$1", file_id, proj["id"])
        return {"project": {**proj, "stack": stack, "file_count": info["file_count"], "total_size": info["total_size"]},
                "tree": info["files"][:2000], "report": report, "job_id": str(job_id)}
    except ws.ZipError as e:
        await db.execute("UPDATE processing_jobs SET status='failed', error=$2, finished_at=now() WHERE id=$1", job_id, str(e))
        await db.execute("DELETE FROM projects WHERE id=$1", proj["id"])
        ws.delete_project_storage(proj["id"])
        raise HTTPException(422, f"ZIP ditolak: {e}")


@router.post("/upload")
async def upload(files: list[UploadFile] = File(...), conversation_id: str | None = Form(default=None),
                 user: CurrentUser = Depends(current_user)):
    limiter.check(f"upload:{user.id}", 30)
    limits = await get_system_setting("limits", {"max_upload_mb": settings.max_upload_mb, "storage_quota_mb": 2048})
    max_bytes = int(limits.get("max_upload_mb", settings.max_upload_mb)) * 1024 * 1024
    quota = int(limits.get("storage_quota_mb", 2048)) * 1024 * 1024
    if len(files) > 10:
        raise HTTPException(422, "Maksimal 10 file per upload")
    used = await storage_used(user.id)
    out = []
    for up in files:
        fname = Path(up.filename or "file").name[:200]
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        kind = docparse.ALLOWED_EXT.get(ext)
        if not kind:
            raise HTTPException(415, f"Format .{ext or '?'} tidak didukung ({fname})")
        fid = str(uuid.uuid4())
        dest = user_upload_dir(user.id) / f"{fid}.{ext}"
        size, h = 0, hashlib.sha256()
        head = b""
        with open(dest, "wb") as fh:
            while chunk := await up.read(1024 * 1024):
                if not head:
                    head = chunk[:8192]
                size += len(chunk)
                if size > max_bytes:
                    fh.close()
                    dest.unlink(missing_ok=True)
                    raise HTTPException(413, f"{fname} melebihi batas {max_bytes // 1048576} MB")
                h.update(chunk)
                fh.write(chunk)
        if used + size > quota:
            dest.unlink(missing_ok=True)
            raise HTTPException(413, "Kuota penyimpanan habis. Hapus file/project lama di File Library.")
        if not docparse.validate_magic(ext, head):
            dest.unlink(missing_ok=True)
            raise HTTPException(415, f"Isi {fname} tidak sesuai dengan ekstensi .{ext}")
        used += size
        text, meta = (None, {}) if kind in {"image", "zip"} else docparse.extract_text(dest, ext)
        mime = docparse.MIME.get(ext, "text/plain" if kind in {"text", "code"} else "application/octet-stream")
        await db.execute(
            "INSERT INTO uploaded_files(id, user_id, conversation_id, filename, ext, mime, kind, size, sha256, storage_path, extracted_text, meta) "
            "VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)",
            fid, user.id, conversation_id, fname, ext, mime, kind, size, h.hexdigest(), str(dest), text, meta)
        item = {"id": fid, "filename": fname, "ext": ext, "kind": kind, "size": size, "mime": mime, "meta": meta,
                "preview": (text or "")[:1500]}
        if kind == "zip":
            item["zip"] = await import_zip(user.id, dest, fname, fid)
            item["project_id"] = item["zip"]["project"]["id"]
        out.append(item)
    await log_activity(user.id, "files.upload", {"count": len(out), "names": [o["filename"] for o in out][:10]})
    return {"files": out}


@router.get("")
async def library(kind: str = "", q: str = "", user: CurrentUser = Depends(current_user)):
    rows = await db.fetch("""SELECT id, filename, ext, mime, kind, size, conversation_id, project_id, meta, created_at
                             FROM uploaded_files WHERE user_id=$1 AND ($2='' OR kind=$2) AND ($3='' OR filename ILIKE $4)
                             ORDER BY created_at DESC LIMIT 500""", user.id, kind, q, f"%{q}%")
    return {"files": db.recs(rows), "storage_used": await storage_used(user.id)}


async def _file(user_id: str, file_id: str) -> dict:
    try:
        r = await db.fetchrow("SELECT * FROM uploaded_files WHERE id=$1 AND user_id=$2", file_id, user_id)
    except Exception:  # noqa: BLE001
        r = None
    if not r:
        raise HTTPException(404, "File tidak ditemukan")
    return db.rec(r)


@router.get("/{file_id}")
async def file_detail(file_id: str, user: CurrentUser = Depends(current_user)):
    f = await _file(user.id, file_id)
    f["preview"] = (f.pop("extracted_text") or "")[:20000]
    f.pop("storage_path", None)
    return {"file": f}


@router.get("/{file_id}/download")
async def download(file_id: str, inline: bool = False, user: CurrentUser = Depends(current_user)):
    f = await _file(user.id, file_id)
    p = Path(f["storage_path"])
    if not p.exists():
        raise HTTPException(410, "File sudah tidak tersedia di storage")
    disp = "inline" if inline and f["kind"] == "image" else "attachment"
    return FileResponse(p, media_type=f["mime"] if disp == "inline" else "application/octet-stream",
                        filename=f["filename"], content_disposition_type=disp)


@router.delete("/{file_id}")
async def delete(file_id: str, user: CurrentUser = Depends(current_user)):
    f = await _file(user.id, file_id)
    Path(f["storage_path"]).unlink(missing_ok=True)
    await db.execute("DELETE FROM uploaded_files WHERE id=$1 AND user_id=$2", file_id, user.id)
    return {"ok": True}


def cleanup_user_storage(user_id: str) -> None:
    shutil.rmtree(settings.storage_dir / "users" / user_id, ignore_errors=True)
