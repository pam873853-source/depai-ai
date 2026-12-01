"""Parser & applier untuk protokol file DEPAI (<depai_file> / <depai_delete>) dengan snapshot & rollback."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import workspace as ws

FILE_RE = re.compile(r'<depai_file\s+path="([^"]+)"\s*>\n?(.*?)\n?</depai_file>', re.S)
DELETE_RE = re.compile(r'<depai_delete\s+path="([^"]+)"\s*/?>(?:\s*</depai_delete>)?')
FENCE_RE = re.compile(r"^\s*```[\w.+-]*\n(.*)\n```\s*$", re.S)


@dataclass
class FileOp:
    action: str          # write | delete
    path: str
    content: str = ""


@dataclass
class ApplyResult:
    changed: list[dict] = field(default_factory=list)   # {"path", "action": created|modified|deleted, "size"}
    errors: list[str] = field(default_factory=list)
    version: int | None = None


def parse_ops(text: str) -> list[FileOp]:
    ops: list[tuple[int, FileOp]] = []
    for m in FILE_RE.finditer(text):
        content = m.group(2)
        fm = FENCE_RE.match(content)
        if fm:   # model terkadang membungkus isi file dengan code fence — buang pembungkusnya saja
            content = fm.group(1)
        if content and not content.endswith("\n"):
            content += "\n"
        ops.append((m.start(), FileOp("write", m.group(1).strip(), content)))
    for m in DELETE_RE.finditer(text):
        ops.append((m.start(), FileOp("delete", m.group(1).strip())))
    ops.sort(key=lambda t: t[0])
    return [o for _, o in ops]


def has_partial_block(text: str) -> bool:
    """True jika ada <depai_file> yang belum ditutup (respons terpotong / dihentikan)."""
    return text.count("<depai_file") > text.count("</depai_file>")


def strip_ops_for_display(text: str) -> str:
    """Ganti isi blok file dengan penanda ringkas untuk tampilan chat (isi lengkap ada di workspace)."""
    def rep(m: re.Match) -> str:
        lines = m.group(2).count("\n") + 1
        return f'\n<depai-file-card path="{m.group(1)}" lines="{lines}"></depai-file-card>\n'
    t = FILE_RE.sub(rep, text)
    return DELETE_RE.sub(lambda m: f'\n<depai-file-card path="{m.group(1)}" deleted="1"></depai-file-card>\n', t)


def apply_ops(project_id: str, ops: list[FileOp], new_version: int) -> ApplyResult:
    """Terapkan operasi secara atomik: snapshot dulu, jika ada kegagalan → rollback penuh."""
    res = ApplyResult()
    if not ops:
        return res
    root = ws.workspace(project_id)
    ws.make_snapshot(project_id, new_version - 1)   # snapshot kondisi SEBELUM perubahan
    try:
        seen: dict[str, dict] = {}
        for op in ops:
            rel = ws.clean_relpath(op.path)
            target = ws.safe_join(root, rel)
            if op.action == "write":
                existed = target.exists()
                ws.write_text(root, rel, op.content)
                prev = seen.get(rel)
                seen[rel] = {"path": rel, "action": prev["action"] if prev else ("modified" if existed else "created"),
                             "size": len(op.content.encode())}
            else:
                if ws.delete_path(root, rel):
                    seen[rel] = {"path": rel, "action": "deleted", "size": 0}
                else:
                    res.errors.append(f"Hapus dilewati, file tidak ada: {rel}")
        res.changed = list(seen.values())
        res.version = new_version
    except Exception as e:  # noqa: BLE001
        ws.restore_snapshot(project_id, new_version - 1)
        res.changed, res.version = [], None
        res.errors.append(f"Gagal menerapkan perubahan, workspace di-rollback: {e}")
    return res
