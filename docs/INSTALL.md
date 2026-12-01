# Panduan Instalasi DEPAI AI

## Prasyarat

- Python 3.11 atau lebih baru
- PostgreSQL 14+ — disarankan **Neon** (serverless PostgreSQL), atau PostgreSQL lokal
- Node.js 18+ (opsional, untuk cek sintaks file JavaScript di project ZIP)
- PHP CLI (opsional, untuk cek sintaks file PHP); Docker (opsional, untuk menjalankan test project di sandbox)

## 1. Siapkan database Neon

1. Buat project di [Neon Console](https://console.neon.tech).
2. Buat database, misalnya `depai`.
3. Salin connection string (pilih endpoint **pooled**), contoh:
   `postgresql://user:pass@ep-xxx-pooler.ap-southeast-1.aws.neon.tech/depai?sslmode=require`

Tabel, index, foreign key, dan data model awal dibuat otomatis oleh migrasi saat aplikasi pertama kali berjalan (`backend/migrations/*.sql`, dicatat di tabel `schema_migrations`). Migrasi juga bisa dijalankan manual:

```bash
psql "$DATABASE_URL" -f backend/migrations/001_init.sql
psql "$DATABASE_URL" -f backend/migrations/002_seed_models.sql
```

`optional_rls.sql` berisi Row Level Security untuk deployment yang mengakses database dengan role per-tenant. Tidak dijalankan otomatis karena backend sudah memfilter setiap query berdasarkan `user_id`.

## 2. Install backend

```bash
git clone <repo> depai-ai && cd depai-ai
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Isi `.env` minimal:

```env
APP_ENV=development
DATABASE_URL=postgresql://...neon.tech/depai?sslmode=require
DEPAI_MASTER_KEY=<hasil perintah di bawah>
COOKIE_SECURE=false                 # true bila sudah HTTPS
```

Buat master key enkripsi:

```bash
python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"
```

Simpan master key di tempat aman. Jika hilang, API key provider yang tersimpan harus dimasukkan ulang.

## 3. Jalankan

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

Buka http://localhost:8000. Frontend (HTML/CSS/JS) disajikan langsung oleh FastAPI, jadi tidak perlu build step.

Worker job (Project Builder, ZIP editor, Scraper) berjalan di dalam proses API secara default (`EMBEDDED_WORKER=true`). Untuk worker terpisah:

```bash
EMBEDDED_WORKER=false uvicorn app.main:app --port 8000   # terminal 1
python -m app.worker                                     # terminal 2
```

## 4. Penggunaan pertama

1. Klik **Daftar**. Akun pertama otomatis menjadi **admin**.
2. Buka **Settings → Provider Settings**, tempel API key **OpenRouter** (wajib untuk DEPAI V2/V2.0, model dasarnya bisa diganti bebas: Claude, ChatGPT, DeepSeek, Gemini, Grok, dll), dan opsional Anthropic, OpenAI, serta DeepSeek untuk model eksternal langsung. Key langsung dites ke provider sebelum disimpan. Lihat [API_KEYS.md](API_KEYS.md).
3. Mulai chat, upload ZIP, atau buka Project Builder / Scraper Studio.
4. Admin bisa menutup registrasi, mengubah limit, dan mengatur model di Settings.

## 5. Verifikasi

```bash
curl http://localhost:8000/api/health        # {"status":"ok","database":true}
cd backend && python tests/test_integration.py   # lihat README bagian Pengujian
```

## Troubleshooting

| Masalah | Solusi |
|---|---|
| `DATABASE_URL belum diisi` | Pastikan `.env` ada di root project atau di `backend/` |
| `DEPAI_MASTER_KEY wajib diisi di production` | Isi dengan base64 32 byte (disarankan). String lain diturunkan via HKDF. Di development, kunci dibuat otomatis di `STORAGE_DIR/.dev_master_key` |
| Login berhasil tapi langsung logout | Di HTTP lokal set `COOKIE_SECURE=false` |
| Chat tidak streaming di balik Nginx | Pakai `deploy/nginx.conf` (`proxy_buffering off`) |
| Model "belum ada API key" | Tambahkan key provider di Settings → Provider Settings |
| Upload ditolak | Cek ekstensi yang didukung dan `MAX_UPLOAD_MB` |
