"""Percakapan & chat streaming (SSE) dengan routing multi-model, lampiran file, dan integrasi workspace project."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..core import db
from ..core.deps import CurrentUser, current_user, get_system_setting, limiter
from ..core.config import settings
from ..services import context, projects
from ..services.llm import gateway, prompts
from ..services.llm.providers import ProviderError

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger("depai.chat")
STOP_FLAGS: set[str] = set()
MODES = {"chat", "code", "scraper", "project"}


class ConvIn(BaseModel):
    model_id: str = "depai-v2.0"
    mode: str = "chat"
    title: str | None = None
    project_id: str | None = None


class ConvPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    pinned: bool | None = None
    model_id: str | None = None
    mode: str | None = None
    project_id: str | None = None
    detach_project: bool = False


class ChatIn(BaseModel):
    conversation_id: str | None = None
    model_id: str = "depai-v2.0"
    mode: str = "chat"
    content: str = Field(default="", max_length=400_000)
    attachments: list[str] = Field(default_factory=list, max_length=20)
    regenerate: bool = False
    edit_message_id: str | None = None


async def _conv(user_id: str, conv_id: str) -> dict:
    try:
        row = await db.fetchrow("SELECT * FROM conversations WHERE id=$1 AND user_id=$2", conv_id, user_id)
    except Exception:  # noqa: BLE001
        row = None
    if not row:
        raise HTTPException(404, "Percakapan tidak ditemukan")
    return db.rec(row)


@router.get("/conversations")
async def list_conversations(q: str = "", model: str = "", limit: int = 100, user: CurrentUser = Depends(current_user)):
    limit = max(1, min(limit, 300))
    if q.strip():
        rows = await db.fetch(
            """SELECT DISTINCT c.id, c.title, c.model_id, c.mode, c.project_id, c.pinned, c.updated_at, c.created_at
               FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id
               WHERE c.user_id=$1 AND (c.title ILIKE $2 OR m.content ILIKE $2) AND ($3 = '' OR c.model_id = $3)
               ORDER BY c.updated_at DESC LIMIT $4""", user.id, f"%{q.strip()}%", model, limit)
    else:
        rows = await db.fetch(
            """SELECT id, title, model_id, mode, project_id, pinned, updated_at, created_at FROM conversations
               WHERE user_id=$1 AND ($2 = '' OR model_id = $2) ORDER BY pinned DESC, updated_at DESC LIMIT $3""",
            user.id, model, limit)
    return {"conversations": db.recs(rows)}


@router.post("/conversations")
async def create_conversation(body: ConvIn, user: CurrentUser = Depends(current_user)):
    await gateway.get_model(body.model_id)
    if body.mode not in MODES:
        raise HTTPException(422, "Mode tidak valid")
    if body.project_id and not await projects.get_project(user.id, body.project_id):
        raise HTTPException(404, "Project tidak ditemukan")
    row = await db.fetchrow("INSERT INTO conversations(user_id, title, model_id, mode, project_id) VALUES($1,$2,$3,$4,$5) RETURNING *",
                            user.id, body.title or "Percakapan baru", body.model_id, body.mode, body.project_id)
    return {"conversation": db.rec(row)}


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str, user: CurrentUser = Depends(current_user)):
    conv = await _conv(user.id, conv_id)
    msgs = await db.fetch("SELECT id, role, content, model_id, attachments, meta, status, created_at FROM messages "
                          "WHERE conversation_id=$1 ORDER BY created_at", conv_id)
    proj = await projects.get_project(user.id, conv["project_id"]) if conv["project_id"] else None
    return {"conversation": conv, "messages": db.recs(msgs), "project": proj}


@router.patch("/conversations/{conv_id}")
async def patch_conversation(conv_id: str, body: ConvPatch, user: CurrentUser = Depends(current_user)):
    await _conv(user.id, conv_id)
    if body.model_id:
        await gateway.get_model(body.model_id)
    if body.mode and body.mode not in MODES:
        raise HTTPException(422, "Mode tidak valid")
    if body.project_id and not await projects.get_project(user.id, body.project_id):
        raise HTTPException(404, "Project tidak ditemukan")
    row = await db.fetchrow(
        """UPDATE conversations SET title=COALESCE($3,title), pinned=COALESCE($4,pinned), model_id=COALESCE($5,model_id),
           mode=COALESCE($6,mode), project_id=CASE WHEN $8 THEN NULL ELSE COALESCE($7::uuid, project_id) END, updated_at=now()
           WHERE id=$1 AND user_id=$2 RETURNING *""",
        conv_id, user.id, body.title, body.pinned, body.model_id, body.mode, body.project_id, body.detach_project)
    return {"conversation": db.rec(row)}


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str, user: CurrentUser = Depends(current_user)):
    await _conv(user.id, conv_id)
    await db.execute("DELETE FROM conversations WHERE id=$1 AND user_id=$2", conv_id, user.id)
    return {"ok": True}


@router.post("/chat/stop/{message_id}")
async def stop(message_id: str, user: CurrentUser = Depends(current_user)):
    row = await db.fetchrow("""SELECT m.id FROM messages m JOIN conversations c ON c.id=m.conversation_id
                               WHERE m.id=$1 AND c.user_id=$2""", message_id, user.id)
    if row:
        STOP_FLAGS.add(message_id)
    return {"ok": bool(row)}


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


async def _check_quota(user_id: str) -> None:
    limits = await get_system_setting("limits", {"daily_message_limit": settings.daily_message_limit,
                                                 "rate_limit_per_minute": settings.rate_limit_per_minute})
    limiter.check(f"chat:{user_id}", int(limits.get("rate_limit_per_minute", 30)))
    used = await db.fetchval("SELECT count(*) FROM usage_logs WHERE user_id=$1 AND kind='chat' AND created_at > date_trunc('day', now())", user_id)
    if used >= int(limits.get("daily_message_limit", 500)):
        raise HTTPException(429, f"Batas harian {limits['daily_message_limit']} pesan tercapai. Coba lagi besok atau hubungi admin.")


async def _history(conv: dict) -> list[dict]:
    rows = await db.fetch("""SELECT id, role, content, attachments, created_at FROM messages
                             WHERE conversation_id=$1 AND status <> 'error' AND ($2::timestamptz IS NULL OR created_at > $2)
                             ORDER BY created_at""", conv["id"], conv.get("_summary_upto_raw"))
    return [{**dict(r), "id": str(r["id"])} for r in rows]


@router.post("/chat/stream")
async def chat_stream(body: ChatIn, request: Request, user: CurrentUser = Depends(current_user)):
    await _check_quota(user.id)
    model = await gateway.resolve(user.id, await gateway.get_model(body.model_id))
    mode = body.mode if body.mode in MODES else "chat"
    if not body.content.strip() and not body.attachments and not body.regenerate:
        raise HTTPException(422, "Pesan kosong")

    # --- siapkan percakapan ---
    if body.conversation_id:
        conv = await _conv(user.id, body.conversation_id)
    else:
        title = (body.content.strip().splitlines() or ["Percakapan baru"])[0][:70] or "Percakapan dengan lampiran"
        conv = db.rec(await db.fetchrow("INSERT INTO conversations(user_id, title, model_id, mode) VALUES($1,$2,$3,$4) RETURNING *",
                                        user.id, title, model["id"], mode))

    # --- lampiran (validasi kepemilikan) ---
    att_rows = []
    if body.attachments:
        att_rows = db.recs(await db.fetch("SELECT id, filename, ext, kind, size, project_id FROM uploaded_files WHERE user_id=$1 AND id = ANY($2::uuid[])",
                                          user.id, body.attachments))
        if len(att_rows) != len(set(body.attachments)):
            raise HTTPException(404, "Sebagian lampiran tidak ditemukan")
    zip_proj = next((a["project_id"] for a in att_rows if a["kind"] == "zip" and a["project_id"]), None)
    project_id = zip_proj or conv["project_id"]
    if mode == "project" and not project_id:
        p = await projects.create_project(user.id, (body.content.strip()[:60] or "Project baru"), "chat", body.content[:2000])
        project_id = p["id"]
    if project_id != conv["project_id"] or mode != conv["mode"] or model["id"] != conv["model_id"]:
        await db.execute("UPDATE conversations SET project_id=$2, mode=$3, model_id=$4 WHERE id=$1", conv["id"], project_id, mode, model["id"])
        conv.update(project_id=project_id, mode=mode, model_id=model["id"])
    for a in att_rows:
        await db.execute("UPDATE uploaded_files SET conversation_id=$2 WHERE id=$1", a["id"], conv["id"])

    # --- pesan user: baru / edit / regenerate ---
    async with db.tx(user.id) as c:
        if body.edit_message_id:
            m = await c.fetchrow("SELECT * FROM messages WHERE id=$1 AND conversation_id=$2 AND role='user'", body.edit_message_id, conv["id"])
            if not m:
                raise HTTPException(404, "Pesan yang akan diedit tidak ditemukan")
            await c.execute("DELETE FROM messages WHERE conversation_id=$1 AND created_at > $2", conv["id"], m["created_at"])
            await c.execute("UPDATE messages SET content=$2 WHERE id=$1", m["id"], body.content)
            user_msg_id = str(m["id"])
        elif body.regenerate:
            m = await c.fetchrow("SELECT * FROM messages WHERE conversation_id=$1 AND role='user' ORDER BY created_at DESC LIMIT 1", conv["id"])
            if not m:
                raise HTTPException(400, "Tidak ada pesan untuk di-regenerate")
            await c.execute("DELETE FROM messages WHERE conversation_id=$1 AND created_at > $2", conv["id"], m["created_at"])
            user_msg_id = str(m["id"])
        else:
            atts = [{"id": a["id"], "filename": a["filename"], "ext": a["ext"], "kind": a["kind"], "size": a["size"]} for a in att_rows]
            user_msg_id = str(await c.fetchval("INSERT INTO messages(conversation_id, role, content, model_id, attachments) VALUES($1,'user',$2,$3,$4) RETURNING id",
                                               conv["id"], body.content, model["id"], atts))
        asst_id = str(await c.fetchval("INSERT INTO messages(conversation_id, role, content, model_id, status) VALUES($1,'assistant','',$2,'streaming') RETURNING id",
                                       conv["id"], model["id"]))
        await c.execute("UPDATE conversations SET updated_at=now() WHERE id=$1", conv["id"])

    raw_conv = await db.fetchrow("SELECT summary, summary_upto FROM conversations WHERE id=$1", conv["id"])
    conv["summary"], conv["_summary_upto_raw"] = raw_conv["summary"], raw_conv["summary_upto"]

    async def gen():
        buf: list[str] = []
        status, meta = "complete", {"base_model": model["base_model"], "provider": model["provider"]}
        yield sse("meta", {"conversation_id": conv["id"], "user_message_id": user_msg_id, "assistant_message_id": asst_id,
                           "title": conv["title"], "project_id": conv["project_id"], "model": {"id": model["id"], "name": model["display_name"],
                                                    "base_model": model["base_model"], "provider": model["provider"]}})
        try:
            history = [h for h in await _history(conv) if h["id"] != asst_id]
            conv2, history = await context.maybe_summarize(user.id, conv, model, history)
            if conv2.get("summary") != conv.get("summary"):
                yield sse("status", {"text": "Percakapan panjang diringkas otomatis untuk menjaga konteks"})
            messages = await context.build_messages(user.id, conv2, history, bool(model["supports_vision"]))
            extra = ""
            if conv["project_id"]:
                proj = await projects.get_project(user.id, conv["project_id"])
                last_user = next((h["content"] for h in reversed(history) if h["role"] == "user"), "")
                yield sse("status", {"text": f"Membaca workspace project “{proj['name']}”…"})
                selected = None
                ctx_text, loaded, partial = projects.build_context(conv["project_id"], last_user)
                if partial and proj["file_count"] > 0:
                    # project besar: minta model memilih file relevan (pemrosesan bertahap)
                    yield sse("status", {"text": "Project besar — memilih file yang relevan…"})
                    from ..services import workspace as ws
                    tree = ws.tree_text(ws.list_tree(ws.workspace(conv["project_id"])), limit=3000)
                    pick = await gateway.complete(user.id, model, "Kamu memilih file yang relevan. Balas HANYA JSON array berisi path file.",
                                                  [{"role": "user", "content": f"Instruksi: {last_user[:4000]}\n\nStruktur:\n{tree}\n\nPilih maksimal 60 file paling relevan (termasuk file entry/config yang dibutuhkan)."}],
                                                  kind="planning", max_tokens=2000)
                    selected = projects.parse_json_list(pick) or None
                    if selected:
                        ctx_text, loaded, partial = projects.build_context(conv["project_id"], last_user, selected)
                extra = f"Project aktif: {proj['name']} (versi v{proj['version']}).\n\n{ctx_text}"
                yield sse("status", {"text": f"{len(loaded)} file dimuat ke konteks"})
            system = prompts.system_prompt_for(model, mode, with_file_ops=bool(conv["project_id"]), extra=extra)
            last_flush = asyncio.get_event_loop().time()
            async for ev in gateway.stream(user.id, model, system, messages, kind="chat"):
                if asst_id in STOP_FLAGS:
                    status = "stopped"
                    break
                if ev["type"] == "text":
                    buf.append(ev["text"])
                    yield sse("delta", {"text": ev["text"]})
                elif ev["type"] == "reasoning":
                    yield sse("reasoning", {"text": ev["text"]})
                elif ev["type"] == "usage":
                    meta["usage"] = {"input_tokens": ev["input_tokens"], "output_tokens": ev["output_tokens"]}
                elif ev["type"] == "stop":
                    meta["stop_reason"] = ev["reason"]
                now = asyncio.get_event_loop().time()
                if now - last_flush > 3:   # simpan progres berkala (tahan terhadap koneksi putus)
                    await db.execute("UPDATE messages SET content=$2 WHERE id=$1", asst_id, "".join(buf))
                    last_flush = now
            text = "".join(buf)
            if conv["project_id"] and text and status == "complete":
                yield sse("status", {"text": "Menerapkan perubahan ke workspace & memvalidasi…"})
                summary = await projects.apply_ai_output(user.id, conv["project_id"], text, (history[-1]["content"] if history else "")[:200])
                if summary["applied"] or summary["errors"]:
                    meta["files"] = summary
                    yield sse("files", summary)
            elif conv["project_id"] and status == "stopped":
                meta["files"] = {"applied": False, "changed": [], "errors": ["Generasi dihentikan — perubahan file tidak diterapkan."]}
        except ProviderError as e:
            status, meta["error"] = "error", e.user_message
            yield sse("error", {"message": e.user_message, "provider_status": e.status})
        except HTTPException as e:
            status, meta["error"] = "error", e.detail
            yield sse("error", {"message": e.detail})
        except (asyncio.CancelledError, GeneratorExit):
            status = "stopped"
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("chat stream error")
            status, meta["error"] = "error", f"Terjadi kesalahan server: {e.__class__.__name__}"
            yield sse("error", {"message": meta["error"]})
        finally:
            STOP_FLAGS.discard(asst_id)
            final = "".join(buf)
            save = db.execute("UPDATE messages SET content=$2, status=$3, meta=$4 WHERE id=$1", asst_id, final, status, meta)
            try:
                await asyncio.shield(save)
                await db.execute("UPDATE conversations SET updated_at=now() WHERE id=$1", conv["id"])
            except Exception:  # noqa: BLE001
                pass
        yield sse("done", {"status": status, "meta": meta, "assistant_message_id": asst_id})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})
