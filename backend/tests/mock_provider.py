"""Mock provider (HANYA UNTUK TESTING INTEGRASI) — meniru format SSE Anthropic Messages API dan
OpenAI Chat Completions agar alur gateway/streaming/ZIP editor bisa diuji tanpa API key sungguhan.

Jalankan: uvicorn tests.mock_provider:app --port 9100
Lalu set ANTHROPIC_BASE_URL=http://127.0.0.1:9100, OPENAI_BASE_URL=http://127.0.0.1:9100/v1, DEEPSEEK_BASE_URL=http://127.0.0.1:9100,
OPENROUTER_BASE_URL=http://127.0.0.1:9100/api/v1
Key valid untuk mock: diawali "sk-test-". Key lain → 401.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()
CALLS: list[dict] = []


def _auth_ok(req: Request) -> bool:
    k = req.headers.get("x-api-key") or req.headers.get("authorization", "").removeprefix("Bearer ")
    return k.startswith("sk-test-")


def _text_of(messages) -> str:
    out = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            out.append(c)
        else:
            for p in c or []:
                if p.get("type") == "text":
                    out.append(p["text"])
                elif p.get("type") in ("image", "image_url"):
                    out.append("[IMAGE]")
    return "\n".join(out)


def respond(system: str, messages: list) -> str:
    last = _text_of(messages[-1:])
    allt = _text_of(messages)
    if "Balas HANYA JSON array" in system:
        return '["app.py", "README.md"]'
    if "Ringkas percakapan" in system:
        return "Ringkasan: pengguna sedang menguji DEPAI."
    if "Pemeriksaan sintaks DEPAI menemukan error" in last:
        return ('Memperbaiki error sintaks.\n<depai_file path="app/main.py">\nfrom fastapi import FastAPI\n\napp = FastAPI()\n\n\n'
                '@app.get("/health")\ndef health():\n    return {"ok": True}\n</depai_file>\nSelesai.')
    if "DEPAI Project Builder" in system:
        return ('Rencana: FastAPI + PostgreSQL.\n\n<depai_file path="app/main.py">\nfrom fastapi import FastAPI\n\napp = FastAPI(\n\n'
                '@app.get("/health")\ndef health():\n    return {"ok": True}\n</depai_file>\n'
                '<depai_file path="requirements.txt">\nfastapi\nuvicorn\npsycopg[binary]\n</depai_file>\n'
                '<depai_file path="package.json">\n{"name": "demo", "version": "1.0.0"}\n</depai_file>\n'
                '<depai_file path="static/app.js">\nconst x = () => { return 1 };\nconsole.log(x());\n</depai_file>\n'
                '<depai_file path="README.md">\n# Demo\nJalankan `uvicorn app.main:app`.\n</depai_file>\n'
                '<depai_file path=".env.example">\nDATABASE_URL=postgresql://user:pass@host/db\n</depai_file>\nSelesai.')
    if "WORKSPACE PROJECT" in system and "JANGAN menulis blok" not in last and "jelaskan" not in last.lower():
        return ('Saya sudah membaca project. Menambahkan pagination ke scraper.\n\n'
                '<depai_file path="scraper.py">\nimport requests\n\n\ndef scrape(page=1):\n    return requests.get(f"https://example.com/?page={page}", timeout=10).text\n\n\n'
                'if __name__ == "__main__":\n    for p in range(1, 3):\n        print(len(scrape(p)))\n</depai_file>\n'
                '<depai_file path="export_csv.py">\nimport csv\n\n\ndef export(rows, path="out.csv"):\n    with open(path, "w", newline="") as f:\n        csv.writer(f).writerows(rows)\n</depai_file>\n'
                'Ringkasan: scraper.py (pagination), export_csv.py (baru).')
    if "WORKSPACE PROJECT" in system:
        return "## Penjelasan Project\nProject ini berisi scraper sederhana. File utama: `scraper.py`."
    img = " Saya menerima gambar." if "[IMAGE]" in allt else ""
    return f"Halo! Saya DEPAI (mock).{img} Anda menulis: **{last[:80]}**\n\n```python\nprint('hello')\n```\n\nRumus: $E=mc^2$"


async def _chunks(text: str):
    for i in range(0, len(text), 24):
        yield text[i:i + 24]
        await asyncio.sleep(0.005)


@app.get("/v1/models")
async def models(req: Request):
    if not _auth_ok(req):
        return JSONResponse({"error": {"type": "authentication_error", "message": "invalid x-api-key"}}, status_code=401)
    return {"data": [{"id": "claude-opus-5-5"}, {"id": "gpt-6.2-sol"}, {"id": "deepseek-v4-pro"}]}


@app.get("/models")
async def models2(req: Request):
    return await models(req)


@app.post("/v1/messages")
async def anthropic(req: Request):
    if not _auth_ok(req):
        return JSONResponse({"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}, status_code=401)
    body = await req.json()
    CALLS.append({"provider": "anthropic", "model": body["model"], "max_tokens": body.get("max_tokens")})
    text = respond(body.get("system", ""), body["messages"])

    async def gen():
        yield f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': {'usage': {'input_tokens': 42}}})}\n\n"
        yield f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}})}\n\n"
        async for ch in _chunks(text):
            yield f"event: content_block_delta\ndata: {json.dumps({'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': ch}})}\n\n"
        yield f"event: message_delta\ndata: {json.dumps({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}, 'usage': {'output_tokens': len(text) // 4}})}\n\n"
        yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/v1/chat/completions")
@app.post("/chat/completions")
async def openai(req: Request):
    if not _auth_ok(req):
        return JSONResponse({"error": {"message": "Incorrect API key provided", "type": "invalid_request_error"}}, status_code=401)
    body = await req.json()
    CALLS.append({"provider": "openai-compat", "model": body["model"], "keys": sorted(body.keys())})
    system = body["messages"][0]["content"]
    text = respond(system, body["messages"][1:])

    async def gen():
        if body["model"].startswith("deepseek"):
            yield f"data: {json.dumps({'choices': [{'delta': {'reasoning_content': 'berpikir... '}}]})}\n\n"
        async for ch in _chunks(text):
            yield f"data: {json.dumps({'choices': [{'delta': {'content': ch}}]})}\n\n"
        yield f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': 'stop'}]})}\n\n"
        yield f"data: {json.dumps({'choices': [], 'usage': {'prompt_tokens': 30, 'completion_tokens': 20}})}\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


# ---------------- OpenRouter (format https://openrouter.ai/docs/api-reference/overview) ----------------
OR_MODELS = [
    ("anthropic/claude-opus-5.5", "Anthropic: Claude Opus 5.5", ["text", "image", "file"], 128000, "0.000004", "0.00002"),
    ("anthropic/claude-sonnet-5.5", "Anthropic: Claude Sonnet 5.5", ["text", "image", "file"], 64000, "0.000003", "0.000015"),
    ("openai/gpt-6.2-sol", "OpenAI: GPT-6.2 Sol", ["text", "image", "file"], 128000, "0.000005", "0.00003"),
    ("deepseek/deepseek-v4-pro-0813", "DeepSeek: DeepSeek V4 Pro", ["text"], 8192, "0.0000005", "0.000002"),
    ("google/gemini-4-carbon", "Google: Gemini 4 Carbon", ["text", "image", "audio"], 65536, "0.000002", "0.000012"),
    ("x-ai/grok-4.7", "xAI: Grok 4.7", ["text", "image"], 32000, "0.000003", "0.000015"),
    ("openai/gpt-6.2-sol:batch", "OpenAI: GPT-6.2 Sol (batch)", ["text"], 128000, "0.0000025", "0.000015"),
    ("openai/image-gen-x", "OpenAI: Image Gen", ["text"], 4096, "0", "0"),
]


@app.get("/api/v1/models")
async def or_models():
    data = []
    for mid, name, inp, mo, pp, cp in OR_MODELS:
        data.append({"id": mid, "name": name, "created": 1790000000, "context_length": 200000,
                     "architecture": {"input_modalities": inp, "output_modalities": ["image"] if "image-gen" in mid else ["text"]},
                     "pricing": {"prompt": pp, "completion": cp}, "top_provider": {"max_completion_tokens": mo},
                     "supported_parameters": ["max_tokens", "temperature", "reasoning"],
                     "endpoints": ["/api/v1/chat/completions"]})
    return {"data": data}


@app.get("/api/v1/key")
async def or_key(req: Request):
    if not _auth_ok(req):
        return JSONResponse({"error": {"code": 401, "message": "No auth credentials found"}}, status_code=401)
    return {"data": {"label": "sk-or-v1-tes...", "limit": 10, "limit_remaining": 7.5, "usage": 2.5, "is_free_tier": False}}


@app.post("/api/v1/chat/completions")
async def or_chat(req: Request):
    if not _auth_ok(req):
        return JSONResponse({"error": {"code": 401, "message": "No auth credentials found"}}, status_code=401)
    body = await req.json()
    CALLS.append({"provider": "openrouter", "model": body["model"], "keys": sorted(body.keys()),
                  "max_tokens": body.get("max_tokens"), "referer": req.headers.get("http-referer"),
                  "title": req.headers.get("x-openrouter-title")})
    if body["model"] not in {m[0] for m in OR_MODELS}:
        return JSONResponse({"error": {"code": 404, "message": f"{body['model']} is not a valid model ID"}}, status_code=404)
    if "KREDIT_HABIS" in json.dumps(body["messages"][-1:]):
        return JSONResponse({"error": {"code": 402, "message": "Insufficient credits"}}, status_code=402)
    system = body["messages"][0]["content"]
    text = respond(system, body["messages"][1:]) + f"\n\n(model dasar: {body['model']})"

    async def gen():
        yield ": OPENROUTER PROCESSING\n\n"
        yield f"data: {json.dumps({'choices': [{'delta': {'role': 'assistant', 'reasoning': 'menimbang... '}}]})}\n\n"
        async for ch in _chunks(text):
            yield f"data: {json.dumps({'choices': [{'delta': {'content': ch}, 'finish_reason': None}]})}\n\n"
        yield f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': 'stop'}]})}\n\n"
        # OpenRouter: chunk usage terakhir punya choices tidak kosong + finish_reason diulang
        yield f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 31, 'completion_tokens': 21}})}\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/calls")
async def calls():
    return CALLS
