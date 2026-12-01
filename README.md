# DEPAI AI

**One AI. Unlimited Possibilities.**

DEPAI AI adalah platform AI all-in-one: chat streaming, coding assistant, analisis dokumen, editor project ZIP, Project Builder multi-file, dan Scraper Studio. Semua fitur terhubung ke backend FastAPI + PostgreSQL (Neon) dan ke API provider AI sungguhan.

> **Transparansi model.** DEPAI V2 dan DEPAI V2.0 **bukan foundation model buatan sendiri**. Keduanya adalah lapisan konfigurasi DEPAI (system prompt, mode kerja, pipeline file/ZIP, validasi) yang berjalan di atas model dasar pihak ketiga melalui **OpenRouter** (default Claude Opus 5.5 / Sonnet 5.5). Model dasarnya bisa diganti bebas oleh tiap user (Claude, ChatGPT, DeepSeek, Gemini, Grok, Qwen, dll) dan model dasar yang menjawab ditampilkan di setiap pesan. Model yang dipakai selalu ditampilkan di halaman AI Models dan Settings → AI Model Settings. Model yang API key-nya belum dikonfigurasi ditandai jelas dan tidak bisa dipakai — tidak ada model palsu.

## Fitur

| Area | Yang berfungsi |
|---|---|
| Chat | Streaming SSE, Markdown, syntax highlight, rumus (KaTeX), tabel, copy/download kode, regenerate, edit prompt, stop, voice input (Web Speech API), riwayat, pencarian, pin, rename, hapus |
| Tampilan | Halaman pembuka (landing) untuk pengunjung sebelum login, mode gelap & terang (toggle di landing, halaman login, dan topbar aplikasi; tersimpan di akun), tombol mata untuk menampilkan/menyembunyikan password |
| Model | DEPAI V2.0, DEPAI V2 (via OpenRouter, model dasar bisa diganti dari chat), Claude Opus/Sonnet, DeepSeek V4 Pro/Flash, ChatGPT GPT‑6.2 Sol/Astra — status koneksi nyata per provider |
| File | Upload drag & drop / tombol / paste, multi-file, progress, preview, hapus sebelum kirim, File Library; ekstraksi teks PDF/DOCX/XLSX/CSV/JSON/XML/HTML/kode; gambar dikirim ke model vision |
| ZIP editor | Validasi, ekstraksi terisolasi, anti ZIP Slip & ZIP bomb, abaikan `node_modules`/cache, file tree, AI membaca & mengedit, daftar file berubah, validasi sintaks statis, versi + rollback, export ZIP baru |
| Project Builder | Prompt → rencana → file multi-folder → validasi → auto-fix → ZIP siap download (job di worker) |
| Scraper Studio | Python / Node.js / PHP, Requests+BeautifulSoup / Playwright / Selenium / Axios+Cheerio, export JSON/CSV/XLSX, timeout, rate limit, retry, logging, batas request, cek robots.txt sungguhan |
| Dashboard | Statistik nyata dari database (percakapan, pesan, project, file, job, token, penggunaan model, aktivitas) |
| Settings | General, AI Model Settings, Provider Settings, API Configuration, Database Status, Storage Settings, Usage Limits, Security Settings, Appearance, About DEPAI |
| Keamanan | Argon2id, cookie HttpOnly + CSRF double-submit, rate limit, API key AES‑256‑GCM (tidak pernah dikirim ke browser, ditampilkan tersamar, tidak di-log), query terparameter, file upload tidak pernah dieksekusi |

## Struktur folder

```
depai-ai/
├── backend/
│   ├── app/
│   │   ├── core/          config, db (pool + migrasi), security (hash, enkripsi, CSRF, rate limit), deps
│   │   ├── routers/       auth, chat (SSE), files, projects (ZIP/builder/scraper/jobs), providers, system
│   │   ├── services/
│   │   │   ├── llm/       prompts (system prompt DEPAI), providers (Anthropic/OpenAI/DeepSeek/OpenRouter), openrouter (katalog model), gateway
│   │   │   ├── workspace.py   ekstraksi ZIP aman, tree, snapshot, export
│   │   │   ├── fileops.py     parsing blok <depai_file> dari AI → tulis ke workspace
│   │   │   ├── checks.py      validasi sintaks statis (+ sandbox Docker opsional)
│   │   │   ├── docparse.py    ekstraksi teks dokumen
│   │   │   ├── jobs.py        antrean job (builder, ZIP edit, scraper)
│   │   │   └── ...
│   │   ├── main.py        aplikasi FastAPI (API + file frontend)
│   │   └── worker.py      worker terpisah: python -m app.worker
│   ├── migrations/        001_init.sql, 002_seed_models.sql, optional_rls.sql
│   └── tests/             test_integration.py, mock_provider.py
├── frontend/              index.html, css/app.css, js/*.js, assets/
├── deploy/                nginx.conf, depai-api.service, depai-worker.service
├── docs/                  API.md, INSTALL.md, DEPLOYMENT.md, API_KEYS.md
├── Dockerfile, docker-compose.yml, vercel.json
├── requirements.txt, package.json, .env.example
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # isi DATABASE_URL (Neon) dan DEPAI_MASTER_KEY
cd backend
uvicorn app.main:app --reload --port 8000
```

Buka http://localhost:8000 → daftar (user pertama otomatis **admin**) → Settings → Provider Settings → tempel API key OpenRouter (https://openrouter.ai/settings/keys) → mulai chat. Ganti model dasar DEPAI lewat tombol **Ganti** di pemilih model. Migrasi database berjalan otomatis saat startup.

## Dokumentasi

- [Panduan instalasi](docs/INSTALL.md)
- [Panduan deployment](docs/DEPLOYMENT.md) (server sendiri, Docker, Vercel)
- [Konfigurasi API key](docs/API_KEYS.md)
- [Dokumentasi API](docs/API.md) — versi interaktif (OpenAPI) tersedia di `/api/docs` dan `/api/redoc`

## Pengujian

```bash
# terminal 1 — provider tiruan (hanya untuk testing; meniru format Anthropic, OpenAI & OpenRouter)
cd backend && uvicorn tests.mock_provider:app --port 9100
# terminal 2 — server diarahkan ke mock
ANTHROPIC_BASE_URL=http://127.0.0.1:9100 OPENAI_BASE_URL=http://127.0.0.1:9100/v1 \
DEEPSEEK_BASE_URL=http://127.0.0.1:9100 OPENROUTER_BASE_URL=http://127.0.0.1:9100/api/v1 uvicorn app.main:app --port 8000
# terminal 3
python tests/test_integration.py
```

Tes mencakup auth (register/login/logout/reset/sesi/CSRF), enkripsi & masking API key, koneksi provider, streaming chat ketiga provider, stop, regenerate, upload semua format, ekstraksi dokumen, ZIP Slip, ZIP bomb, edit project oleh AI, validasi, rollback, export ZIP, builder, scraper, dashboard, dan settings. Untuk menguji provider asli, isi `REAL_ANTHROPIC_KEY`, `REAL_OPENAI_KEY`, `REAL_DEEPSEEK_KEY`, `REAL_OPENROUTER_KEY` dan jalankan server tanpa override base URL.

## Lisensi

Proprietary — © DEPAI AI.
