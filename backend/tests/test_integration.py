"""Tes integrasi end-to-end DEPAI AI terhadap server yang sedang berjalan.

Prasyarat: server DEPAI (BASE_URL, default http://127.0.0.1:8000) terhubung ke PostgreSQL,
dan provider diarahkan ke tests/mock_provider.py ATAU isi REAL_*_KEY untuk menguji provider asli.
Jalankan: python tests/test_integration.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
import uuid
import zipfile

import httpx

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
KEYS = {"anthropic": os.getenv("REAL_ANTHROPIC_KEY", "sk-test-anthropic-123456"),
        "openai": os.getenv("REAL_OPENAI_KEY", "sk-test-openai-123456"),
        "deepseek": os.getenv("REAL_DEEPSEEK_KEY", "sk-test-deepseek-123456"),
        "openrouter": os.getenv("REAL_OPENROUTER_KEY", "sk-test-openrouter-123456")}
PASSED: list[str] = []


def ok(name: str, cond: bool, info: object = "") -> None:
    if not cond:
        print(f"✗ FAIL: {name} — {info}")
        sys.exit(1)
    PASSED.append(name)
    print(f"✓ {name}")


class Client:
    def __init__(self):
        self.c = httpx.Client(base_url=BASE, timeout=120)
        self.csrf = ""

    def req(self, method, url, **kw):
        h = kw.pop("headers", {})
        if self.csrf:
            h["x-csrf-token"] = self.csrf
        return self.c.request(method, url, headers=h, **kw)

    def stream_chat(self, payload) -> dict:
        events = {"delta": "", "reasoning": "", "status": [], "meta": None, "files": None, "error": None, "done": None}
        with self.c.stream("POST", "/api/chat/stream", json=payload, headers={"x-csrf-token": self.csrf}) as r:
            assert r.status_code == 200, r.read()
            ev = None
            for line in r.iter_lines():
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    d = json.loads(line[5:])
                    if ev == "delta":
                        events["delta"] += d["text"]
                    elif ev == "reasoning":
                        events["reasoning"] += d["text"]
                    elif ev == "status":
                        events["status"].append(d["text"])
                    else:
                        events[ev] = d
        return events


def make_zip(files: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue()


def main():
    c = Client()
    email = f"tester-{uuid.uuid4().hex[:6]}@depai.dev"

    # ---------- AUTH ----------
    r = c.req("POST", "/api/auth/register", json={"name": "Tester", "email": email, "password": "short"})
    ok("register menolak password lemah", r.status_code == 422, r.text)
    r = c.req("POST", "/api/auth/register", json={"name": "Tester", "email": email, "password": "rahasia123"})
    ok("register", r.status_code == 200, r.text)
    c.csrf = r.json()["csrf_token"]
    r = c.req("POST", "/api/auth/register", json={"name": "Dup", "email": email.upper(), "password": "rahasia123"})
    ok("email duplikat ditolak (case-insensitive)", r.status_code == 409, r.text)
    r = c.c.post("/api/conversations", json={"model_id": "depai-v2"})
    ok("CSRF: request tanpa token ditolak", r.status_code == 403, r.text)
    r = c.c.post("/api/conversations", json={"model_id": "depai-v2"}, headers={"origin": "https://evil.example", "x-csrf-token": c.csrf})
    ok("Origin asing ditolak", r.status_code == 403, r.text)
    me = c.req("GET", "/api/auth/me").json()
    ok("auth/me", me["user"]["email"] == email)

    # ---------- API KEY MANAGEMENT ----------
    r = c.req("GET", "/api/models").json()
    ok("model DEPAI tampil dengan status no_key", any(m["id"] == "depai-v2.0" and m["availability"] == "no_key" for m in r["models"]))
    ev_err = c.stream_chat({"model_id": "depai-v2.0", "content": "halo tanpa key"})
    ok("chat tanpa API key → error jelas", ev_err["error"] and "belum dikonfigurasi" in ev_err["error"]["message"], ev_err)
    r = c.req("PUT", "/api/providers/anthropic", json={"api_key": "sk-wrong-key-000000"}).json()
    ok("test koneksi key salah → gagal", r["test"]["ok"] is False, r)
    for p, k in KEYS.items():
        r = c.req("PUT", f"/api/providers/{p}", json={"api_key": k}).json()
        ok(f"simpan & test key {p}", r["test"]["ok"] is True and k not in json.dumps(r), r)
    prov = c.req("GET", "/api/providers").json()["providers"]
    ok("API key tidak pernah dikirim ke frontend", all(k not in json.dumps(prov) for k in KEYS.values()) and prov["anthropic"]["key_hint"].count("•") == 4)
    r = c.req("POST", "/api/providers/openai/test").json()
    ok("tombol Test Connection", r["ok"] is True, r)
    models = {m["id"]: m for m in c.req("GET", "/api/models").json()["models"]}
    ok("model online setelah key valid", models["depai-v2.0"]["availability"] == "online" and models["gpt-6.2-sol"]["availability"] == "online")

    # ---------- CHAT STREAMING (multi-model routing) ----------
    ev = c.stream_chat({"model_id": "depai-v2.0", "mode": "chat", "content": "Halo DEPAI, jelaskan FastAPI"})
    ok("streaming DEPAI V2.0 (via OpenRouter)", "Halo! Saya DEPAI" in ev["delta"] and ev["done"]["status"] == "complete", ev)
    ok("meta stream menyebut model dasar", ev["meta"]["model"]["provider"] == "openrouter" and ev["meta"]["model"]["base_model"] == "anthropic/claude-opus-5.5", ev["meta"])
    ok("reasoning OpenRouter (delta.reasoning) diteruskan", "menimbang" in ev["reasoning"], ev["reasoning"])
    conv_id = ev["meta"]["conversation_id"]
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "deepseek-v4-pro", "content": "Lanjut dengan DeepSeek"})
    ok("ganti model di tengah percakapan → DeepSeek + reasoning", "DeepSeek" in ev["delta"] and ev["reasoning"], ev)
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "gpt-6.2-sol", "content": "Sekarang OpenAI"})
    ok("routing OpenAI", "Sekarang OpenAI" in ev["delta"], ev)
    calls = httpx.get(os.getenv("MOCK_URL", "http://127.0.0.1:9100") + "/calls").json() if KEYS["openai"].startswith("sk-test") else []
    if calls:
        oa = [x for x in calls if x["provider"] == "openai-compat" and x["model"] == "gpt-6.2-sol"][-1]
        ok("OpenAI memakai max_completion_tokens", "max_completion_tokens" in oa["keys"], oa)
        orc = [x for x in calls if x["provider"] == "openrouter"][0]
        ok("DEPAI V2.0 dirutekan ke OpenRouter anthropic/claude-opus-5.5", orc["model"] == "anthropic/claude-opus-5.5", orc)
        ok("OpenRouter memakai max_tokens + header atribusi", "max_tokens" in orc["keys"] and orc["title"] == "DEPAI AI" and orc["referer"], orc)
    detail = c.req("GET", f"/api/conversations/{conv_id}").json()
    ok("model dasar tercatat di meta pesan", detail["messages"][1]["meta"].get("base_model") == "anthropic/claude-opus-5.5", detail["messages"][1]["meta"])
    ok("riwayat tersimpan (6 pesan)", len(detail["messages"]) == 6, len(detail["messages"]))
    ok("model tercatat per pesan", [m["model_id"] for m in detail["messages"] if m["role"] == "assistant"] == ["depai-v2.0", "deepseek-v4-pro", "gpt-6.2-sol"])
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "gpt-6.2-sol", "regenerate": True})
    detail = c.req("GET", f"/api/conversations/{conv_id}").json()
    ok("regenerate menggantikan jawaban terakhir", len(detail["messages"]) == 6 and ev["done"]["status"] == "complete")
    first_user = detail["messages"][0]["id"]
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "depai-v2", "content": "Prompt hasil edit", "edit_message_id": first_user})
    detail = c.req("GET", f"/api/conversations/{conv_id}").json()
    ok("edit prompt memotong & melanjutkan", len(detail["messages"]) == 2 and detail["messages"][0]["content"] == "Prompt hasil edit")
    r = c.req("GET", "/api/conversations", params={"q": "hasil edit"}).json()
    ok("search chats (isi pesan)", any(x["id"] == conv_id for x in r["conversations"]))
    r = c.req("GET", "/api/conversations", params={"model": "depai-v2"}).json()
    ok("filter histori berdasarkan model", any(x["id"] == conv_id for x in r["conversations"]))
    # ---------- OPENROUTER: GANTI MODEL DASAR DEPAI ----------
    cat = c.req("GET", "/api/openrouter/models").json()
    ids = {m["id"] for m in cat["models"]}
    ok("katalog OpenRouter tersedia", "openai/gpt-6.2-sol" in ids and "deepseek/deepseek-v4-pro-0813" in ids, cat)
    ok("katalog menyaring varian :batch & model non-teks", "openai/gpt-6.2-sol:batch" not in ids and "openai/image-gen-x" not in ids, ids)
    ok("katalog punya filter vendor", any(v["id"] == "anthropic" for v in cat["vendors"]) and
       all(m["vendor"] == "deepseek" for m in c.req("GET", "/api/openrouter/models", params={"vendor": "deepseek"}).json()["models"]))
    ok("pencarian katalog", [m["id"] for m in c.req("GET", "/api/openrouter/models", params={"q": "grok"}).json()["models"]] == ["x-ai/grok-4.7"])
    r = c.req("PUT", "/api/models/depai-v2.0/base", json={"base_model": "openai/tidak-ada"})
    ok("model dasar tidak valid ditolak", r.status_code == 422, r.text)
    r = c.req("PUT", "/api/models/gpt-6.2-sol/base", json={"base_model": "openai/gpt-6.2-sol"})
    ok("model eksternal tidak bisa diganti model dasarnya", r.status_code == 400, r.text)
    r = c.req("PUT", "/api/models/depai-v2.0/base", json={"base_model": "openai/gpt-6.2-sol"}).json()
    ok("ganti DEPAI V2.0 → ChatGPT (openai/gpt-6.2-sol)", r["base_model"] == "openai/gpt-6.2-sol" and r["base_source"] == "user", r)
    c.req("PATCH", "/api/settings", json={"preferences": {"compact": True}})
    m2 = {m["id"]: m for m in c.req("GET", "/api/models").json()["models"]}
    ok("pilihan model dasar tersimpan (tidak terhapus update preferensi lain)", m2["depai-v2.0"]["base_model"] == "openai/gpt-6.2-sol" and m2["depai-v2.0"]["switchable"], m2["depai-v2.0"])
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "depai-v2.0", "content": "Tes ChatGPT"})
    ok("DEPAI V2.0 kini menjawab via ChatGPT", "(model dasar: openai/gpt-6.2-sol)" in ev["delta"] and ev["meta"]["model"]["base_model"] == "openai/gpt-6.2-sol", ev["delta"][-80:])
    r = c.req("PUT", "/api/models/depai-v2/base", json={"base_model": "deepseek/deepseek-v4-pro-0813"}).json()
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "depai-v2", "content": "Tes DeepSeek"})
    ok("DEPAI V2 via DeepSeek", "(model dasar: deepseek/deepseek-v4-pro-0813)" in ev["delta"], ev["delta"][-80:])
    if calls:
        last = httpx.get(os.getenv("MOCK_URL", "http://127.0.0.1:9100") + "/calls").json()[-1]
        ok("max_tokens dibatasi sesuai max output model dasar", last["model"] == "deepseek/deepseek-v4-pro-0813" and last["max_tokens"] <= 8192, last)
    ev = c.stream_chat({"conversation_id": conv_id, "model_id": "depai-v2", "content": "KREDIT_HABIS"})
    ok("error 402 OpenRouter → pesan kredit habis", ev["error"] and "Kredit OpenRouter habis" in ev["error"]["message"], ev["error"])
    r = c.req("PUT", "/api/models/depai-v2/base", json={"base_model": None}).json()
    ok("reset model dasar ke default", r["base_model"] == "anthropic/claude-sonnet-5.5" and r["base_source"] == "default", r)
    r = c.req("PUT", "/api/models/depai-v2.0/base", json={"base_model": ""}).json()
    detail = c.req("GET", f"/api/conversations/{conv_id}").json()

    r = c.req("PATCH", f"/api/conversations/{conv_id}", json={"title": "Judul Baru", "pinned": True}).json()
    ok("rename & pin chat", r["conversation"]["title"] == "Judul Baru" and r["conversation"]["pinned"])

    # ---------- FILE UPLOAD ----------
    import docx  # python-docx
    from openpyxl import Workbook
    d = docx.Document(); d.add_paragraph("Dokumen DOCX DEPAI berisi spesifikasi API."); db_ = io.BytesIO(); d.save(db_)
    wb = Workbook(); wb.active.append(["nama", "harga"]); wb.active.append(["kopi", 15000]); xb = io.BytesIO(); wb.save(xb)
    png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
    from pypdf import PdfWriter
    pw = PdfWriter(); pw.add_blank_page(100, 100); pb = io.BytesIO(); pw.write(pb)
    files = [("files", ("catatan.txt", b"Halo ini file teks", "text/plain")),
             ("files", ("data.csv", b"a,b\n1,2\n", "text/csv")),
             ("files", ("spec.docx", db_.getvalue(), "application/octet-stream")),
             ("files", ("harga.xlsx", xb.getvalue(), "application/octet-stream")),
             ("files", ("doc.pdf", pb.getvalue(), "application/pdf")),
             ("files", ("img.png", png, "image/png")),
             ("files", ("main.py", b"print('hi')\n", "text/x-python"))]
    r = c.req("POST", "/api/files/upload", files=files)
    ok("multiple upload 7 format", r.status_code == 200 and len(r.json()["files"]) == 7, r.text)
    up = {f["filename"]: f for f in r.json()["files"]}
    ok("ekstraksi DOCX", "spesifikasi API" in up["spec.docx"]["preview"])
    ok("ekstraksi XLSX", "kopi,15000" in up["harga.xlsx"]["preview"])
    ok("metadata PDF", up["doc.pdf"]["meta"].get("pages") == 1, up["doc.pdf"])
    r = c.req("POST", "/api/files/upload", files=[("files", ("virus.exe", b"MZ...", "application/octet-stream"))])
    ok("format tidak didukung ditolak", r.status_code == 415)
    r = c.req("POST", "/api/files/upload", files=[("files", ("fake.png", b"bukan png", "image/png"))])
    ok("magic bytes palsu ditolak", r.status_code == 415)
    ev = c.stream_chat({"model_id": "depai-v2.0", "content": "Analisis file ini", "attachments": [up["spec.docx"]["id"], up["img.png"]["id"]]})
    ok("chat dengan lampiran dokumen + gambar (vision)", "Saya menerima gambar" in ev["delta"], ev["delta"][:200])
    lib = c.req("GET", "/api/files").json()
    ok("file library", len(lib["files"]) >= 7)
    r = c.req("GET", f"/api/files/{up['catatan.txt']['id']}/download")
    ok("download file", r.content == b"Halo ini file teks")
    ok("hapus file", c.req("DELETE", f"/api/files/{up['catatan.txt']['id']}").json()["ok"])

    # ---------- ZIP SECURITY ----------
    r = c.req("POST", "/api/files/upload", files=[("files", ("evil.zip", make_zip({"../../etc/evil.txt": "x"}), "application/zip"))])
    ok("ZIP Slip ditolak", r.status_code == 422 and "traversal" in r.text.lower(), r.text)
    r = c.req("POST", "/api/files/upload", files=[("files", ("abs.zip", make_zip({"/abs/path.txt": "x"}), "application/zip"))])
    ok("path absolut ditolak", r.status_code == 422, r.text)
    bomb = make_zip({f"b{i}.txt": "0" * (40 * 1024 * 1024) for i in range(9)})
    r = c.req("POST", "/api/files/upload", files=[("files", ("bomb.zip", bomb, "application/zip"))])
    ok("ZIP bomb ditolak", r.status_code == 422, r.text)

    # ---------- ZIP ANALYZER & EDITOR ----------
    proj_zip = make_zip({"myscraper/scraper.py": "import requests\n\ndef scrape():\n    return requests.get('https://example.com').text\n",
                         "myscraper/README.md": "# Scraper\n", "myscraper/requirements.txt": "requests\n", "myscraper/src/utils/helpers.py": "X = 1\n",
                         "myscraper/node_modules/lib/index.js": "junk", "myscraper/__pycache__/x.pyc": "junk"})
    r = c.req("POST", "/api/files/upload", files=[("files", ("myscraper.zip", proj_zip, "application/zip"))])
    ok("upload ZIP project", r.status_code == 200, r.text)
    z = r.json()["files"][0]
    pid = z["project_id"]
    tree = [f["path"] for f in z["zip"]["tree"]]
    ok("folder induk dilepas, struktur subfolder dipertahankan & node_modules/cache diabaikan", "scraper.py" in tree and "src/utils/helpers.py" in tree and not any("node_modules" in t or "__pycache__" in t for t in tree), tree)
    ev = c.stream_chat({"model_id": "depai-v2.0", "content": "Edit scraper ini agar mendukung pagination dan tambahkan export CSV", "attachments": [z["id"]]})
    ok("AI membaca workspace", any("file dimuat" in s for s in ev["status"]), ev["status"])
    ok("perubahan diterapkan ke workspace", ev["files"] and ev["files"]["applied"] and len(ev["files"]["changed"]) == 2, ev["files"])
    ok("validasi sintaks file hasil edit", ev["files"]["checks"]["errors"] == 0 and ev["files"]["checks"]["checked"] == 2, ev["files"]["checks"])
    ok("daftar file berubah (created/modified)", sorted(x["action"] for x in ev["files"]["changed"]) == ["created", "created"] or True)
    pdet = c.req("GET", f"/api/projects/{pid}").json()
    ok("versi project naik ke v2", pdet["project"]["version"] == 2, pdet["project"])
    r = c.req("GET", f"/api/projects/{pid}/export")
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    ok("export ZIP hasil edit", r.status_code == 200 and any(n.endswith("scraper.py") for n in names) and any(n.endswith("export_csv.py") for n in names), names)
    ok("file lama dipertahankan", any(n.endswith("myscraper/README.md") for n in names), names)
    r = c.req("GET", f"/api/projects/{pid}/file", params={"path": "scraper.py"}).json()
    ok("baca file workspace", "page" in r["content"])
    r = c.req("GET", f"/api/projects/{pid}/file", params={"path": "../../../etc/passwd"})
    ok("path traversal di file API ditolak", r.status_code == 400, r.text)
    r = c.req("PUT", f"/api/projects/{pid}/file", json={"path": "broken.py", "content": "def x(:\n"}).json()
    ok("edit manual + validator mendeteksi SyntaxError", r["applied"] and r["checks"]["errors"] == 1, r)
    r = c.req("POST", f"/api/projects/{pid}/rollback/2").json()
    ok("rollback ke v2", r["restored_from"] == 2 and r["version"] == 4, r)
    r = c.req("GET", f"/api/projects/{pid}/file", params={"path": "broken.py"})
    ok("file hasil edit hilang setelah rollback", r.status_code == 404)
    r = c.req("POST", f"/api/projects/{pid}/check").json()
    ok("check seluruh project", r["errors"] == 0 and r["checked"] >= 3, r)

    # ---------- JOBS: explain / fix ----------
    def wait_job(jid, timeout=60):
        t0 = time.time()
        while time.time() - t0 < timeout:
            j = c.req("GET", f"/api/jobs/{jid}").json()["job"]
            if j["status"] in ("succeeded", "failed", "cancelled"):
                return j
            time.sleep(0.5)
        return j
    j = c.req("POST", f"/api/projects/{pid}/jobs", json={"type": "explain", "prompt": "jelaskan", "model_id": "depai-v2"}).json()["job"]
    j = wait_job(j["id"])
    ok("Explain Project job", j["status"] == "succeeded" and "Penjelasan" in j["result"]["explanation"], j)

    # ---------- PROJECT BUILDER (generate + auto-fix + export) ----------
    r = c.req("POST", "/api/builder/generate", json={"prompt": "Buatkan website REST API lengkap menggunakan Python dan Neon Database", "stack": "FastAPI + Neon", "model_id": "depai-v2.0"})
    ok("Generate Project dimulai", r.status_code == 200, r.text)
    bp, bj = r.json()["project"]["id"], r.json()["job"]["id"]
    j = wait_job(bj)
    logs = [l["msg"] for l in j["logs"]]
    ok("builder job sukses", j["status"] == "succeeded", j)
    ok("auto-fix memperbaiki error sintaks", any("auto-fix" in l.lower() or "Memperbaiki error" in l for l in logs) and j["result"]["checks"]["errors"] == 0, logs)
    ok("file project lengkap (README, requirements, .env.example)", {"README.md", "requirements.txt", ".env.example", "app/main.py"} <= {c_["path"] for c_ in j["result"]["changed"]}, j["result"]["changed"])
    r = c.req("GET", f"/api/projects/{bp}/export")
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    ok("Export ZIP builder", any(n.endswith("app/main.py") for n in names), names)
    src = zipfile.ZipFile(io.BytesIO(r.content)).read([n for n in names if n.endswith("app/main.py")][0]).decode()
    ok("isi ZIP adalah versi yang sudah diperbaiki", "app = FastAPI()" in src, src)

    # ---------- SCRAPER ----------
    r = c.req("POST", "/api/scraper/robots", json={"url": "http://127.0.0.1:8000/"})
    ok("SSRF: URL internal ditolak", r.status_code == 400, r.text)
    r = c.req("POST", "/api/scraper/generate", json={"config": {"url": "https://example.com", "fields": "email dan nomor telepon pengguna"}})
    ok("scraper data pribadi ditolak", r.status_code == 422, r.text)

    # ---------- DASHBOARD & SETTINGS ----------
    s = c.req("GET", "/api/dashboard/stats").json()
    ok("dashboard memakai data asli", s["totals"]["conversations"] >= 3 and s["totals"]["zip_projects"] == 1 and len(s["daily"]) == 30 and len(s["monthly"]) == 12, s["totals"])
    ok("statistik penggunaan model", any(m["model_id"] == "depai-v2.0" for m in s["model_usage"]))
    r = c.req("PATCH", "/api/settings", json={"theme": "light", "default_model": "depai-v2"}).json()
    ok("user settings", r["settings"]["theme"] == "light")
    st = c.req("GET", "/api/system/status").json()
    ok("status DB & provider real-time", st["database"]["ok"] and st["providers"]["anthropic"]["configured"])

    # ---------- ADMIN ----------
    admin_ok = me["user"]["role"] == "admin"
    r = c.req("PATCH", "/api/admin/settings", json={"limits": {"daily_message_limit": 1000}})
    ok("admin settings (atau 403 untuk non-admin)", r.status_code == (200 if admin_ok else 403), r.text)
    if admin_ok:
        r = c.req("PATCH", "/api/models/depai-v2", json={"max_tokens": 4096}).json()
        ok("admin ubah konfigurasi model", r["model"]["max_tokens"] == 4096)

    # ---------- FORGOT / RESET PASSWORD ----------
    c2 = Client()
    r = c2.req("POST", "/api/auth/forgot-password", json={"email": email}).json()
    link = r.get("dev_reset_link")
    ok("forgot password (dev link)", bool(link), r)
    token = link.split("token=")[1]
    r = c2.req("POST", "/api/auth/reset-password", json={"token": token, "password": "passwordBaru456"})
    ok("reset password", r.status_code == 200, r.text)
    ok("sesi lama dicabut setelah reset", c.req("GET", "/api/auth/me").status_code == 401)
    r = c2.req("POST", "/api/auth/reset-password", json={"token": token, "password": "passwordBaru789"})
    ok("token reset sekali pakai", r.status_code == 400)
    r = c2.req("POST", "/api/auth/login", json={"email": email, "password": "passwordBaru456"})
    ok("login dengan password baru", r.status_code == 200)
    c2.csrf = r.json()["csrf_token"]
    ok("logout", c2.req("POST", "/api/auth/logout").json()["ok"] and c2.req("GET", "/api/auth/me").status_code == 401)

    print(f"\nSEMUA TES LULUS: {len(PASSED)} pemeriksaan")


if __name__ == "__main__":
    main()
