"""Context management: susun riwayat percakapan untuk model + ringkasan otomatis untuk percakapan panjang."""
from __future__ import annotations

import base64
import logging
import os
from pathlib import Path

from ..core import db
from . import fileops
from .llm import gateway

log = logging.getLogger("depai.context")
HISTORY_CHAR_BUDGET = int(os.getenv("HISTORY_CHAR_BUDGET", "160000"))
KEEP_RECENT = 12
ATTACH_CHARS_CURRENT = 200_000
ATTACH_CHARS_PAST = 12_000

SUMMARY_PROMPT = """Ringkas percakapan berikut menjadi catatan konteks yang padat untuk melanjutkan pekerjaan.
Wajib pertahankan: tujuan pengguna, keputusan teknis, stack/teknologi, nama file & struktur project, bug yang ditemukan, status pekerjaan, preferensi pengguna, dan hal yang belum selesai. Tulis dalam bahasa yang sama dengan percakapan. Maksimal 600 kata."""


async def attachment_parts(user_id: str, att: list[dict], current: bool, vision: bool) -> list[dict]:
    parts: list[dict] = []
    if not att:
        return parts
    ids = [a["id"] for a in att if a.get("id")]
    rows = await db.fetch("SELECT * FROM uploaded_files WHERE user_id=$1 AND id = ANY($2::uuid[])", user_id, ids)
    for r in rows:
        if r["kind"] == "image":
            if current and vision and Path(r["storage_path"]).exists() and r["size"] <= 5 * 1024 * 1024:
                parts.append({"type": "image", "media_type": r["mime"], "data": base64.b64encode(Path(r["storage_path"]).read_bytes()).decode()})
            else:
                parts.append({"type": "text", "text": f"[Gambar terlampir: {r['filename']}{'' if vision else ' — model ini tidak mendukung input gambar'}]"})
        elif r["kind"] == "zip":
            parts.append({"type": "text", "text": f"[ZIP terlampir: {r['filename']} — telah diekstrak ke workspace project; struktur & isi file tersedia di konteks WORKSPACE PROJECT]"})
        elif r["extracted_text"]:
            limit = ATTACH_CHARS_CURRENT if current else ATTACH_CHARS_PAST
            txt = r["extracted_text"]
            cut = len(txt) > limit
            parts.append({"type": "text", "text": f'<attachment name="{r["filename"]}" type="{r["ext"]}">\n{txt[:limit]}\n{"[... dipotong]" if cut else ""}</attachment>'})
        else:
            parts.append({"type": "text", "text": f"[File terlampir: {r['filename']} — isi tidak dapat diekstrak]"})
    return parts


async def build_messages(user_id: str, conv: dict, history: list[dict], vision: bool) -> list[dict]:
    """history: pesan DB (urut waktu) termasuk pesan user terakhir. Pesan sebelum summary_upto dilewati."""
    msgs: list[dict] = []
    if conv.get("summary"):
        msgs.append({"role": "user", "content": f"[Ringkasan percakapan sebelumnya]\n{conv['summary']}"})
        msgs.append({"role": "assistant", "content": "Baik, saya memahami konteks sebelumnya dan akan melanjutkan."})
    last_idx = len(history) - 1
    for i, m in enumerate(history):
        if m["role"] not in ("user", "assistant") or (m["role"] == "assistant" and not m["content"].strip()):
            continue
        text = m["content"] if m["role"] == "user" else fileops.strip_ops_for_display(m["content"])
        if m["role"] == "user" and m.get("attachments"):
            parts = await attachment_parts(user_id, m["attachments"], current=(i == last_idx), vision=vision)
            parts.append({"type": "text", "text": text or "(lihat lampiran)"})
            content: str | list = parts
        else:
            content = text
        # API mensyaratkan role bergantian; gabungkan pesan berurutan dengan role sama
        if msgs and msgs[-1]["role"] == m["role"]:
            prev = msgs[-1]["content"]
            a = prev if isinstance(prev, list) else [{"type": "text", "text": prev}]
            b = content if isinstance(content, list) else [{"type": "text", "text": content}]
            msgs[-1]["content"] = a + b
        else:
            msgs.append({"role": m["role"], "content": content})
    if msgs and msgs[0]["role"] == "assistant":
        msgs.insert(0, {"role": "user", "content": "(lanjutan percakapan)"})
    return msgs


def _chars(history: list[dict]) -> int:
    return sum(len(m["content"]) for m in history)


async def maybe_summarize(user_id: str, conv: dict, model: dict, history: list[dict]) -> tuple[dict, list[dict]]:
    """Jika riwayat melebihi budget, ringkas pesan lama dan simpan ke conversations.summary."""
    if _chars(history) <= HISTORY_CHAR_BUDGET or len(history) <= KEEP_RECENT + 2:
        return conv, history
    old, recent = history[:-KEEP_RECENT], history[-KEEP_RECENT:]
    transcript = "\n\n".join(f"{m['role'].upper()}: {fileops.strip_ops_for_display(m['content'])[:6000]}" for m in old)
    if conv.get("summary"):
        transcript = f"RINGKASAN SEBELUMNYA:\n{conv['summary']}\n\n{transcript}"
    try:
        summary = await gateway.complete(user_id, model, SUMMARY_PROMPT, [{"role": "user", "content": transcript[-300_000:]}],
                                         kind="summary", max_tokens=1500)
    except Exception as e:  # noqa: BLE001
        log.warning("summarize gagal: %s", e)
        return conv, recent   # fallback: potong saja
    upto = old[-1]["created_at"]
    await db.execute("UPDATE conversations SET summary=$2, summary_upto=$3 WHERE id=$1", conv["id"], summary, upto)
    conv = {**conv, "summary": summary, "summary_upto": upto}
    return conv, recent
