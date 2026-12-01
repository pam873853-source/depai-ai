"""Logika project: impor ZIP, sinkronisasi metadata file, konteks AI, penerapan perubahan, versi & export."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from ..core import db
from . import checks, fileops
from . import workspace as ws

CONTEXT_CHAR_BUDGET = int(os.getenv("CONTEXT_CHAR_BUDGET", "400000"))
ENTRY_HINTS = ("readme", "package.json", "requirements.txt", "pyproject.toml", "composer.json", "main.", "app.", "index.",
               "server.", "config", "settings.", "manage.py", "routes", ".env.example", "docker")


async def sync_files(project_id: str) -> dict:
    root = ws.workspace(project_id)
    files = ws.list_tree(root)
    total = sum(f["size"] for f in files)
    async with db.tx() as c:
        await c.execute("DELETE FROM project_files WHERE project_id=$1", project_id)
        if files:
            await c.executemany(
                "INSERT INTO project_files(project_id, path, size, sha256, language, is_text) VALUES($1,$2,$3,$4,$5,$6)",
                [(project_id, f["path"], f["size"], ws.file_sha(root / f["path"]), f["language"], f["is_text"]) for f in files])
        await c.execute("UPDATE projects SET file_count=$2, total_size=$3, updated_at=now() WHERE id=$1", project_id, len(files), total)
    return {"files": files, "file_count": len(files), "total_size": total}


async def create_project(user_id: str, name: str, source: str, description: str = "", stack: str = "") -> dict:
    row = await db.fetchrow(
        "INSERT INTO projects(user_id, name, source, description, stack, version) VALUES($1,$2,$3,$4,$5,1) RETURNING *",
        user_id, name[:120], source, description[:2000], stack[:200])
    ws.workspace(str(row["id"]))
    await db.execute("INSERT INTO project_versions(project_id, version, note) VALUES($1,1,$2)", row["id"], "Project dibuat")
    return db.rec(row)


async def get_project(user_id: str, project_id: str) -> dict | None:
    try:
        return db.rec(await db.fetchrow("SELECT * FROM projects WHERE id=$1 AND user_id=$2", project_id, user_id))
    except Exception:  # noqa: BLE001  (UUID tidak valid)
        return None


def detect_stack(files: list[dict]) -> str:
    names = {Path(f["path"]).name.lower() for f in files}
    langs: dict[str, int] = {}
    for f in files:
        if f["language"]:
            langs[f["language"]] = langs.get(f["language"], 0) + 1
    tags = []
    if "package.json" in names: tags.append("Node.js")
    if "requirements.txt" in names or "pyproject.toml" in names: tags.append("Python")
    if "composer.json" in names: tags.append("PHP/Composer")
    if "artisan" in names: tags.append("Laravel")
    if "manage.py" in names: tags.append("Django")
    if "next.config.js" in names or "next.config.mjs" in names: tags.append("Next.js")
    if "go.mod" in names: tags.append("Go")
    if "cargo.toml" in names: tags.append("Rust")
    top = sorted(langs.items(), key=lambda x: -x[1])[:4]
    tags += [l for l, _ in top if l not in {"text", "markdown", "json"}]
    seen, out = set(), []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return ", ".join(out)


def _score(path: str, words: set[str]) -> int:
    p = path.lower()
    s = sum(5 for w in words if len(w) > 2 and w in p)
    if any(h in Path(p).name for h in ENTRY_HINTS):
        s += 3
    s -= p.count("/")
    return s


def build_context(project_id: str, instruction: str, selected: list[str] | None = None,
                  budget: int = CONTEXT_CHAR_BUDGET) -> tuple[str, list[str], bool]:
    """Kembalikan (teks konteks, file yang dimuat, apakah dipotong)."""
    root = ws.workspace(project_id)
    files = ws.list_tree(root)
    text_files = [f for f in files if f["is_text"]]
    total = sum(f["size"] for f in text_files)
    if selected:
        chosen = [f for f in text_files if f["path"] in set(selected)]
    elif total <= budget:
        chosen = text_files
    else:
        words = set(re.findall(r"[a-zA-Z_]{3,}", instruction.lower()))
        chosen = sorted(text_files, key=lambda f: -_score(f["path"], words))
    parts, loaded, used, truncated = [], [], 0, False
    for f in chosen:
        if used + f["size"] > budget:
            truncated = True
            continue
        try:
            content = ws.read_text(root, f["path"])
        except (FileNotFoundError, ws.ZipError):
            continue
        parts.append(f'<file path="{f["path"]}">\n{content}\n</file>')
        loaded.append(f["path"])
        used += len(content)
    header = (f"# WORKSPACE PROJECT\nStack terdeteksi: {detect_stack(files) or '-'}\nJumlah file: {len(files)}\n\n"
              f"## Struktur file\n{ws.tree_text(files)}\n\n## Isi file ({len(loaded)} dari {len(text_files)} file teks dimuat"
              f"{'; sebagian file tidak dimuat karena batas konteks' if truncated or len(loaded) < len(text_files) else ''})\n")
    return header + "\n\n".join(parts), loaded, truncated or len(loaded) < len(text_files)


async def apply_ai_output(user_id: str, project_id: str, text: str, note: str) -> dict:
    """Terapkan blok <depai_file> dari jawaban AI ke workspace → versi baru → validasi."""
    ops = fileops.parse_ops(text)
    summary = await apply_ops_versioned(user_id, project_id, ops, note)
    if fileops.has_partial_block(text):
        summary["errors"].append("Respons terpotong: ada blok file yang belum selesai sehingga diabaikan.")
    return summary


async def apply_ops_versioned(user_id: str, project_id: str, ops: list[fileops.FileOp], note: str) -> dict:
    summary: dict = {"applied": False, "changed": [], "errors": [], "checks": None, "warnings": []}
    if not ops:
        return summary
    async with db.tx(user_id) as c:
        proj = await c.fetchrow("SELECT * FROM projects WHERE id=$1 AND user_id=$2 FOR UPDATE", project_id, user_id)
        if not proj:
            summary["errors"].append("Project tidak ditemukan")
            return summary
        new_version = proj["version"] + 1
        res = fileops.apply_ops(project_id, ops, new_version)
        summary["errors"] += res.errors
        if res.version is None:
            return summary
        await c.execute("UPDATE projects SET version=$2, updated_at=now() WHERE id=$1", project_id, new_version)
        await c.execute("INSERT INTO project_versions(project_id, version, note, changed_files) VALUES($1,$2,$3,$4) "
                        "ON CONFLICT (project_id, version) DO UPDATE SET note=EXCLUDED.note, changed_files=EXCLUDED.changed_files",
                        project_id, new_version, note[:300], res.changed)
    await sync_files(project_id)
    root = ws.workspace(project_id)
    targets = [c["path"] for c in res.changed if c["action"] != "deleted"]
    summary.update(applied=True, changed=res.changed, version=new_version,
                   checks=checks.check_files(root, targets),
                   warnings=checks.validate_structure(ws.list_tree(root)))
    return summary


async def rollback(user_id: str, project_id: str, to_version: int) -> dict:
    async with db.tx(user_id) as c:
        proj = await c.fetchrow("SELECT * FROM projects WHERE id=$1 AND user_id=$2 FOR UPDATE", project_id, user_id)
        if not proj:
            raise FileNotFoundError("Project tidak ditemukan")
        cur = proj["version"]
        if to_version >= cur or to_version not in ws.list_snapshots(project_id):
            raise FileNotFoundError(f"Snapshot v{to_version} tidak tersedia")
        new_version = cur + 1
        ws.make_snapshot(project_id, cur)          # simpan kondisi sekarang agar rollback juga bisa di-undo
        ws.restore_snapshot(project_id, to_version)
        await c.execute("UPDATE projects SET version=$2, updated_at=now() WHERE id=$1", project_id, new_version)
        await c.execute("INSERT INTO project_versions(project_id, version, note) VALUES($1,$2,$3) "
                        "ON CONFLICT (project_id, version) DO UPDATE SET note=EXCLUDED.note",
                        project_id, new_version, f"Rollback ke v{to_version}")
    await sync_files(project_id)
    return {"version": new_version, "restored_from": to_version}


def parse_json_list(text: str) -> list[str]:
    m = re.search(r"\[[\s\S]*?\]", text)
    if not m:
        return []
    try:
        v = json.loads(m.group(0))
        return [str(x) for x in v if isinstance(x, str)][:200]
    except json.JSONDecodeError:
        return []
