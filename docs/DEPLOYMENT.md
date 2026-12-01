# Panduan Deployment DEPAI AI

DEPAI terdiri dari tiga komponen:

1. **Frontend statis**: `frontend/` (HTML/CSS/JS, tanpa build)
2. **API**: FastAPI (`backend/app/main.py`), melayani REST + SSE streaming dan juga bisa menyajikan frontend
3. **Worker**: `python -m app.worker`, memproses job berat (Project Builder, edit ZIP, Scraper)

Database: Neon PostgreSQL. Storage file/workspace: disk lokal di `STORAGE_DIR`, dipakai bersama oleh API dan worker.

## Checklist production

- `APP_ENV=production`, `COOKIE_SECURE=true`, HTTPS aktif
- `DEPAI_MASTER_KEY` diisi dan dicadangkan di secret manager
- `DATABASE_URL` Neon dengan `sslmode=require`
- `EMBEDDED_WORKER=false` di API bila worker dijalankan terpisah
- `STORAGE_DIR` di volume persisten dan di-backup
- Jangan pernah commit `.env`

## Opsi A: Server sendiri (VPS) + Nginx + systemd

```bash
sudo useradd -r -m depai
sudo mkdir -p /opt/depai-ai && sudo chown depai /opt/depai-ai
# salin source ke /opt/depai-ai
cd /opt/depai-ai
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env

sudo cp deploy/depai-api.service deploy/depai-worker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now depai-api depai-worker

sudo cp deploy/nginx.conf /etc/nginx/sites-available/depai
sudo ln -s /etc/nginx/sites-available/depai /etc/nginx/sites-enabled/
sudo certbot --nginx -d depai.example.com
sudo nginx -t && sudo systemctl reload nginx
```

`deploy/nginx.conf` menonaktifkan buffering untuk `/api/chat/stream` agar token SSE langsung terkirim, dan mengatur `client_max_body_size` untuk upload.

Log: `journalctl -u depai-api -f` dan `journalctl -u depai-worker -f`.

## Opsi B: Docker Compose

```bash
cp .env.example .env    # isi nilainya
docker compose up -d --build
docker compose logs -f api worker
```

Compose menjalankan `api` (port 8000) dan `worker` dengan volume `depai_storage` yang sama. Letakkan Nginx/Caddy di depannya untuk HTTPS. Sandbox test (`SANDBOX_DOCKER=true`) membutuhkan akses ke Docker daemon; aktifkan hanya bila Anda memahami risikonya.

## Opsi C: Frontend di Vercel + backend di server sendiri

Vercel cocok untuk frontend statis. Backend tetap berjalan di server/container sendiri, karena streaming panjang, worker, dan storage workspace ZIP butuh proses yang berjalan terus dan disk persisten.

1. Deploy backend dengan Opsi A atau B, misalnya di `https://api.depai.example.com`.
2. Edit `vercel.json`, ganti `https://api.depai.example.com` dengan URL backend Anda.
3. Import repository ke Vercel. Framework preset: **Other**. `vercel.json` sudah mengatur `outputDirectory: frontend`.
4. Rewrite `/api/*` ke backend membuat browser melihat API di domain yang sama, sehingga cookie sesi dan CSRF tetap first-party dan `CORS_ORIGINS` tidak perlu diisi.
5. Rewrite `/static/*` → `/*` menyesuaikan path aset yang di backend disajikan di bawah `/static`.

Jika API dipanggil langsung lintas domain tanpa rewrite, isi `CORS_ORIGINS=https://<app>.vercel.app` dan pastikan cookie `SameSite`/domain sesuai. Cara rewrite lebih disarankan.

## Skala & operasional

- **Pooling**: atur `DB_POOL_MIN`/`DB_POOL_MAX`; gunakan endpoint pooled Neon.
- **Multi instance API**: rate limit bawaan bersifat in-memory per proses. Untuk banyak instance, pasang rate limit tambahan di Nginx/load balancer. Storage harus berupa volume bersama (NFS/EFS) atau satu node.
- **Worker**: tambah `WORKER_CONCURRENCY` atau jalankan beberapa worker; job diambil dengan `FOR UPDATE SKIP LOCKED` sehingga aman paralel.
- **Backup**: Neon menyediakan point-in-time restore; backup `STORAGE_DIR` secara berkala.
- **Monitoring**: `GET /api/health` untuk health check; Settings → Database Status untuk latensi dan status worker.
