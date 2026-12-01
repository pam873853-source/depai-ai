"""Ekstraksi teks dari dokumen yang diunggah (PDF, DOCX, XLSX, CSV, teks/kode)."""
from __future__ import annotations

import csv
import io
from pathlib import Path

ALLOWED_EXT = {
    "zip": "zip", "txt": "text", "md": "text", "pdf": "document", "docx": "document", "xlsx": "spreadsheet",
    "csv": "spreadsheet", "json": "code", "xml": "code", "html": "code", "htm": "code", "css": "code", "js": "code",
    "py": "code", "php": "code", "sql": "code", "ts": "code", "tsx": "code", "jsx": "code", "yml": "code", "yaml": "code",
    "java": "code", "c": "code", "cpp": "code", "cs": "code", "go": "code", "rs": "code", "sh": "code", "vue": "code",
    "png": "image", "jpg": "image", "jpeg": "image", "webp": "image",
}
MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "pdf": "application/pdf",
        "zip": "application/zip", "json": "application/json", "csv": "text/csv", "html": "text/html",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
MAGIC = {"zip": [b"PK\x03\x04", b"PK\x05\x06"], "docx": [b"PK\x03\x04"], "xlsx": [b"PK\x03\x04"], "pdf": [b"%PDF"],
         "png": [b"\x89PNG"], "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"], "webp": [b"RIFF"]}
MAX_EXTRACT_CHARS = 400_000


def validate_magic(ext: str, head: bytes) -> bool:
    sigs = MAGIC.get(ext)
    if not sigs:
        return b"\x00" not in head[:4096]   # file teks tidak boleh berisi null byte
    return any(head.startswith(s) for s in sigs)


def extract_text(path: Path, ext: str) -> tuple[str | None, dict]:
    meta: dict = {}
    try:
        if ext == "pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            meta["pages"] = len(reader.pages)
            parts = []
            for i, page in enumerate(reader.pages[:300]):
                parts.append(f"--- Halaman {i + 1} ---\n{page.extract_text() or ''}")
            text = "\n".join(parts)
        elif ext == "docx":
            import docx
            d = docx.Document(str(path))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text.strip() for c in row.cells))
            meta["paragraphs"] = len(d.paragraphs)
            text = "\n".join(parts)
        elif ext == "xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            parts = []
            meta["sheets"] = wb.sheetnames
            for ws in wb.worksheets[:20]:
                parts.append(f"### Sheet: {ws.title}")
                for i, row in enumerate(ws.iter_rows(values_only=True)):
                    if i >= 2000:
                        parts.append("... (dipotong)")
                        break
                    parts.append(",".join("" if v is None else str(v) for v in row))
            text = "\n".join(parts)
        elif ext == "csv":
            raw = path.read_bytes().decode("utf-8", errors="replace")
            rows = list(csv.reader(io.StringIO(raw)))
            meta["rows"] = len(rows)
            meta["columns"] = rows[0] if rows else []
            text = raw
        elif ALLOWED_EXT.get(ext) in {"text", "code"}:
            text = path.read_bytes().decode("utf-8", errors="replace")
            meta["lines"] = text.count("\n") + 1
        else:
            return None, meta
    except Exception as e:  # noqa: BLE001
        meta["extract_error"] = str(e)[:300]
        return None, meta
    if len(text) > MAX_EXTRACT_CHARS:
        meta["truncated"] = True
        text = text[:MAX_EXTRACT_CHARS]
    meta["chars"] = len(text)
    return text, meta
