"""Workspace project terisolasi + ZIP manager yang aman.

Keamanan ekstraksi:
- ZIP Slip / path traversal: path absolut, '..', drive letter, dan symlink ditolak.
- ZIP bomb: batas jumlah file, total ukuran hasil ekstraksi (dihitung dari byte yang BENAR-BENAR dibaca,
  bukan dari header), rasio kompresi, dan kedalaman folder.
- File di dalam ZIP TIDAK PERNAH dieksekusi. ZIP bersarang tidak diekstrak rekursif.
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..core.config import settings

IGNORED_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "env", ".cache", ".pytest_cache", ".mypy_cache",
                ".next", ".nuxt", ".idea", ".vscode", "__MACOSX", ".parcel-cache", ".turbo", "vendor", ".gradle", "target"}
IGNORED_FILES = {".DS_Store", "Thumbs.db"}

LANG_BY_EXT = {
    ".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "jsx", ".ts": "typescript",
    ".tsx": "tsx", ".html": "html", ".htm": "html", ".css": "css", ".scss": "scss", ".json": "json", ".php": "php",
    ".java": "java", ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp", ".cs": "csharp", ".go": "go",
    ".rs": "rust", ".sql": "sql", ".sh": "bash", ".bash": "bash", ".yml": "yaml", ".yaml": "yaml", ".md": "markdown",
    ".txt": "text", ".xml": "xml", ".vue": "vue", ".toml": "toml", ".ini": "ini", ".env": "dotenv", ".rb": "ruby",
    ".kt": "kotlin", ".swift": "swift", ".dart": "dart", ".svelte": "svelte", ".csv": "csv", ".cfg": "ini",
    ".gitignore": "text", ".dockerfile": "dockerfile", ".lock": "text", ".blade.php": "php", ".twig": "twig",
}
SPECIAL_NAMES = {"Dockerfile": "dockerfile", "Makefile": "makefile", "Procfile": "text", ".env.example": "dotenv",
                 ".gitignore": "text", "requirements.txt": "text", "composer.json": "json", "package.json": "json"}
MAX_TEXT_FILE = 1_500_000  # file > 1.5 MB dianggap biner/besar untuk konteks AI


class ZipError(ValueError):
    pass


@dataclass
class ZipLimits:
    max_files: int = settings.zip_max_files
    max_total: int = settings.zip_max_uncompressed_mb * 1024 * 1024
    max_ratio: int = settings.zip_max_ratio
    max_depth: int = settings.zip_max_depth
    skip_ignored: bool = True


def project_root(project_id: str) -> Path:
    return settings.storage_dir / "projects" / str(project_id)


def workspace(project_id: str) -> Path:
    p = project_root(project_id) / "current"
    p.mkdir(parents=True, exist_ok=True)
    return p


def detect_language(path: str) -> str:
    name = PurePosixPath(path).name
    if name in SPECIAL_NAMES:
        return SPECIAL_NAMES[name]
    lower = name.lower()
    if lower.endswith(".blade.php"):
        return "php"
    return LANG_BY_EXT.get(PurePosixPath(lower).suffix, "")


def is_probably_text(data: bytes) -> bool:
    if not data:
        return True
    if b"\x00" in data[:8192]:
        return False
    try:
        data[:8192].decode("utf-8")
        return True
    except UnicodeDecodeError:
        try:
            data[:8190].decode("utf-8")  # mungkin terpotong di tengah karakter multibyte
            return True
        except UnicodeDecodeError:
            return False


def clean_relpath(raw: str) -> str:
    """Normalisasi & validasi path relatif. Melempar ZipError bila berbahaya."""
    p = raw.replace("\\", "/").strip()
    if not p or p.startswith("/") or (len(p) > 1 and p[1] == ":") or "\x00" in p:
        raise ZipError(f"Path tidak aman: {raw!r}")
    parts = [x for x in p.split("/") if x not in ("", ".")]
    if any(x == ".." for x in parts) or not parts:
        raise ZipError(f"Path traversal terdeteksi: {raw!r}")
    return "/".join(parts)


def safe_join(root: Path, rel: str) -> Path:
    rel = clean_relpath(rel)
    target = (root / rel).resolve()
    root_r = root.resolve()
    if target != root_r and root_r not in target.parents:
        raise ZipError(f"Path keluar dari workspace: {rel!r}")
    return target


def _ignored(rel: str) -> bool:
    parts = rel.split("/")
    return any(p in IGNORED_DIRS for p in parts[:-1]) or parts[-1] in IGNORED_FILES


def safe_extract(zip_path: Path, dest: Path, limits: ZipLimits | None = None) -> dict:
    limits = limits or ZipLimits()
    if not zipfile.is_zipfile(zip_path):
        raise ZipError("File bukan ZIP yang valid")
    dest.mkdir(parents=True, exist_ok=True)
    total = 0
    extracted, skipped = 0, []
    compressed_size = max(zip_path.stat().st_size, 1)
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > limits.max_files * 2:
            raise ZipError(f"ZIP berisi terlalu banyak entri ({len(infos)})")
        declared = sum(i.file_size for i in infos)
        if declared > limits.max_total:
            raise ZipError(f"Ukuran hasil ekstraksi ({declared // 1048576} MB) melebihi batas {limits.max_total // 1048576} MB")
        if declared / compressed_size > limits.max_ratio * 1.0 and declared > 10 * 1024 * 1024:
            raise ZipError("Rasio kompresi mencurigakan (indikasi ZIP bomb)")
        # Jika semua file dibungkus satu folder induk (mis. "myapp/..."), folder itu dilepas agar path
        # workspace konsisten dengan path yang ditulis AI. Saat export, ZIP dibungkus lagi dengan nama project.
        names = [clean_relpath(i.filename) for i in infos if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
        tops = {n.split("/", 1)[0] for n in names if n}
        strip = ""
        if len(tops) == 1 and all("/" in n for n in names):
            strip = next(iter(tops)) + "/"
        for info in infos:
            if info.is_dir():
                continue
            if info.filename.startswith("__MACOSX/"):
                skipped.append({"path": info.filename, "reason": "ignored"})
                continue
            if info.flag_bits & 0x1:
                raise ZipError("ZIP terenkripsi/berpassword tidak didukung")
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                skipped.append({"path": info.filename, "reason": "symlink"})
                continue
            rel = clean_relpath(info.filename)
            if strip and rel.startswith(strip):
                rel = rel[len(strip):]
            if rel.count("/") >= limits.max_depth:
                raise ZipError(f"Struktur folder terlalu dalam: {rel}")
            if limits.skip_ignored and _ignored(rel):
                skipped.append({"path": rel, "reason": "ignored"})
                continue
            if extracted >= limits.max_files:
                raise ZipError(f"Jumlah file melebihi batas {limits.max_files}")
            if info.compress_size and info.file_size / max(info.compress_size, 1) > limits.max_ratio and info.file_size > 5 * 1024 * 1024:
                raise ZipError(f"Rasio kompresi file {rel} mencurigakan (ZIP bomb)")
            target = safe_join(dest, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with zf.open(info) as src, open(target, "wb") as out:
                while chunk := src.read(65536):
                    written += len(chunk)
                    total += len(chunk)
                    if total > limits.max_total:
                        raise ZipError("Ukuran hasil ekstraksi melebihi batas (ZIP bomb?)")
                    out.write(chunk)
            os.chmod(target, 0o644)  # buang bit executable — tidak ada yang dijalankan
            extracted += 1
    if extracted == 0:
        raise ZipError("ZIP tidak berisi file yang bisa diproses")
    return {"extracted": extracted, "total_bytes": total, "root_folder": strip.rstrip("/") or None, "skipped": skipped[:200], "skipped_count": len(skipped)}


def list_tree(root: Path) -> list[dict]:
    files = []
    if not root.exists():
        return files
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            if full.is_symlink():
                continue
            rel = full.relative_to(root).as_posix()
            size = full.stat().st_size
            with open(full, "rb") as fh:
                head = fh.read(8192)
            files.append({"path": rel, "size": size, "language": detect_language(rel),
                          "is_text": size <= MAX_TEXT_FILE and is_probably_text(head)})
    return files


def tree_text(files: list[dict], limit: int = 800) -> str:
    lines = [f"{f['path']}  ({f['size']} B{'' if f['is_text'] else ', biner'})" for f in files[:limit]]
    if len(files) > limit:
        lines.append(f"... dan {len(files) - limit} file lainnya")
    return "\n".join(lines)


def read_text(root: Path, rel: str, max_bytes: int = MAX_TEXT_FILE) -> str:
    p = safe_join(root, rel)
    if not p.is_file():
        raise FileNotFoundError(rel)
    data = p.read_bytes()[:max_bytes]
    return data.decode("utf-8", errors="replace")


def write_text(root: Path, rel: str, content: str) -> Path:
    p = safe_join(root, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


def delete_path(root: Path, rel: str) -> bool:
    p = safe_join(root, rel)
    if p.is_file():
        p.unlink()
        # bersihkan folder kosong
        parent = p.parent
        while parent != root.resolve() and parent.exists() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
        return True
    return False


def file_sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


# ---------------- Snapshot & rollback ----------------
def snapshot_dir(project_id: str, version: int) -> Path:
    return project_root(project_id) / "snapshots" / f"v{version}"


def make_snapshot(project_id: str, version: int) -> Path:
    src, dst = workspace(project_id), snapshot_dir(project_id, version)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=False)
    prune_snapshots(project_id, keep=15)
    return dst


def restore_snapshot(project_id: str, version: int) -> None:
    snap = snapshot_dir(project_id, version)
    if not snap.exists():
        raise FileNotFoundError(f"Snapshot v{version} tidak ditemukan")
    ws = project_root(project_id) / "current"
    tmp = project_root(project_id) / "current.restoring"
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(snap, tmp)
    if ws.exists():
        shutil.rmtree(ws)
    tmp.rename(ws)


def list_snapshots(project_id: str) -> list[int]:
    d = project_root(project_id) / "snapshots"
    if not d.exists():
        return []
    return sorted(int(p.name[1:]) for p in d.iterdir() if p.name.startswith("v") and p.name[1:].isdigit())


def prune_snapshots(project_id: str, keep: int) -> None:
    vs = list_snapshots(project_id)
    for v in vs[:-keep]:
        shutil.rmtree(snapshot_dir(project_id, v), ignore_errors=True)


# ---------------- Export ----------------
def export_zip(project_id: str, name: str, version: int) -> Path:
    root = workspace(project_id)
    out_dir = project_root(project_id) / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in name).strip("-")[:60] or "project"
    out = out_dir / f"{safe_name}-v{version}.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in list_tree(root):
            zf.write(root / f["path"], arcname=f"{safe_name}/{f['path']}")
    out.write_bytes(buf.getvalue())
    return out


def delete_project_storage(project_id: str) -> None:
    shutil.rmtree(project_root(project_id), ignore_errors=True)
