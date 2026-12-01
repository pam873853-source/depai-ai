# DEPAI AI — Dokumentasi API

Base URL: `https://<domain>/api`. Spesifikasi OpenAPI lengkap: `/api/openapi.json` (UI: `/api/docs`, `/api/redoc`).

## Konvensi

- **Autentikasi**: cookie sesi `depai_session` (HttpOnly, SameSite=Lax, Secure di production) diset oleh `/auth/login` atau `/auth/register`.
- **CSRF**: semua request yang mengubah data (POST/PUT/PATCH/DELETE) wajib mengirim header `X-CSRF-Token` berisi nilai cookie `depai_csrf` (juga dikembalikan sebagai `csrf_token` saat login).
- **Format**: JSON (`Content-Type: application/json`), kecuali upload (`multipart/form-data`) dan streaming (`text/event-stream`).
- **Error**: `{"detail": "pesan"}` dengan status 400/401/403/404/409/413/422/429/5xx.
- **Rate limit**: per user per menit (default 30 request AI) dan kuota pesan harian — status `429` bila terlampaui.

## Auth — `/api/auth`

| Method | Path | Body | Keterangan |
|---|---|---|---|
| POST | `/register` | `{name, email, password}` | User pertama menjadi admin |
| POST | `/login` | `{email, password, remember}` | Set cookie sesi + CSRF |
| POST | `/logout` | — | Hapus sesi |
| GET | `/me` | — | User aktif + pengaturan |
| POST | `/forgot-password` | `{email}` | Kirim link reset (SMTP). Di development tanpa SMTP, link dikembalikan di respons |
| POST | `/reset-password` | `{token, password}` | Token sekali pakai, berlaku 1 jam; semua sesi lain dicabut |
| PATCH | `/profile` | `{name?, email?}` | Ubah profil |
| POST | `/change-password` | `{current_password, new_password}` | |
| GET | `/sessions` | — | Daftar sesi aktif (device, IP, waktu) |
| DELETE | `/sessions/{sid_prefix}` | — | Cabut sesi tertentu |

## Model & Provider

| Method | Path | Keterangan |
|---|---|---|
| GET | `/models` | Daftar model + `provider`, `provider_model`, `available` (key tersedia), `based_on` |
| PATCH | `/models/{model_id}` | (admin) aktif/nonaktif, ubah model provider, default parameter. Untuk model OpenRouter, `base_model` divalidasi ke katalog |
| PUT | `/models/{model_id}/base` | `{base_model}` → pilih model dasar OpenRouter untuk DEPAI V2 / V2.0 (per user). `null`/`""` = kembali ke default. 422 bila ID tidak ada di katalog, 400 untuk model non-DEPAI |
| GET | `/openrouter/models?q=&vendor=` | Katalog model OpenRouter (proxy + cache): `id`, `name`, `vendor`, `context_length`, `max_output`, `vision`, `reasoning`, `prompt_per_m`, `completion_per_m` (USD per 1 juta token), plus daftar `vendors` |
| GET | `/providers` | Status provider user: `configured`, `masked_key` (mis. `sk-a••••3456`), `last_test_ok`, `last_tested_at` — key asli **tidak pernah** dikembalikan |
| PUT | `/providers/{provider}` | `{api_key}` → dites ke provider, lalu disimpan terenkripsi bersama status tesnya (`test.ok`, `test.message`). `provider` = `openrouter` \| `anthropic` \| `openai` \| `deepseek` |
| DELETE | `/providers/{provider}` | Hapus key |
| POST | `/providers/{provider}/test` | Tes ulang koneksi |

## Chat

| Method | Path | Keterangan |
|---|---|---|
| GET | `/conversations?q=&limit=` | Riwayat + pencarian judul/isi |
| POST | `/conversations` | `{model_id, mode, title?, project_id?}` |
| GET | `/conversations/{id}` | Percakapan + pesan + project terkait |
| PATCH | `/conversations/{id}` | `{title?, pinned?, model_id?, mode?, project_id?, detach_project?}` |
| DELETE | `/conversations/{id}` | |
| POST | `/chat/stream` | SSE — lihat di bawah |
| POST | `/chat/stop/{message_id}` | Hentikan generasi berjalan |

### `POST /api/chat/stream`

Body:

```json
{
  "conversation_id": null,
  "model_id": "depai-v2.0",
  "mode": "chat",               // chat | code | project | scraper
  "content": "Tambahkan pagination",
  "attachments": ["<file_id>"],
  "regenerate": false,
  "edit_message_id": null
}
```

Event SSE (`event: <nama>` + `data: <json>`):

| Event | Data |
|---|---|
| `meta` | `{conversation_id, user_message_id, assistant_message_id, title, project_id}` |
| `status` | `{text}` — progres (membaca workspace, meringkas konteks, memvalidasi) |
| `reasoning` | `{text}` — bila model mengirim proses berpikir |
| `delta` | `{text}` — potongan jawaban |
| `files` | `{applied, version, changed:[{path, action, size}], checks, summary}` — perubahan workspace project |
| `error` | `{message, provider_status}` |
| `done` | `{status: complete\|stopped\|error, meta: {usage, ...}}` |

Contoh dengan curl:

```bash
curl -N -b cookies.txt -H "X-CSRF-Token: $CSRF" -H "Content-Type: application/json" \
  -d '{"model_id":"depai-v2.0","content":"Halo"}' https://depai.example.com/api/chat/stream
```

## File — `/api/files`

| Method | Path | Keterangan |
|---|---|---|
| POST | `/upload` | multipart: `file` (bisa berulang) + `conversation_id?`. ZIP otomatis divalidasi & diekstrak menjadi workspace project. Respons: `{files:[{id, name, kind, size, meta, preview, zip?}]}` |
| GET | `/api/files` | File Library (`?q=&kind=`) + `storage_used` |
| GET | `/{id}` | Metadata + preview teks |
| GET | `/{id}/download` | Unduh file asli |
| DELETE | `/{id}` | Hapus |

Format didukung: ZIP, TXT, PDF, DOCX, XLSX, CSV, JSON, XML, HTML, CSS, JS, PY, PHP, SQL, MD, PNG, JPG, JPEG, WEBP. Validasi berdasarkan ekstensi **dan** isi (magic bytes).

## Project, Builder, Scraper, Job

| Method | Path | Keterangan |
|---|---|---|
| GET/POST | `/projects` | Daftar / buat project kosong `{name, description, stack}` |
| GET/PATCH/DELETE | `/projects/{pid}` | Detail (tree, versi, job) / ubah / hapus |
| GET | `/projects/{pid}/file?path=` | Baca file |
| PUT | `/projects/{pid}/file` | `{path, content}` simpan (membuat versi baru) |
| DELETE | `/projects/{pid}/file?path=` | Hapus file |
| POST | `/projects/{pid}/check` | Validasi sintaks/struktur statis (tidak mengeksekusi kode) |
| POST | `/projects/{pid}/rollback/{version}` | Kembalikan ke snapshot versi |
| GET | `/projects/{pid}/export` | Download ZIP versi terbaru (rollback dulu untuk versi lama) |
| POST | `/projects/{pid}/jobs` | `{type: "edit", prompt, model_id, auto_fix, run_tests}` — tugas AI di worker |
| POST | `/builder/generate` | `{prompt, name?, stack?, model_id, auto_fix, run_tests}` → `{job, project}` |
| POST | `/scraper/robots` | `{url}` → `{allowed, robots_url, status, crawl_delay, sitemaps, notes}` |
| POST | `/scraper/generate` | `{config:{url, language, library, fields, pagination, export[], timeout, delay, retries, max_requests}, prompt, name?, model_id}` |
| GET | `/jobs` | Daftar job |
| GET | `/jobs/{id}` | Status, progres, log, hasil |
| POST | `/jobs/{id}/cancel` | Batalkan |

## System

| Method | Path | Keterangan |
|---|---|---|
| GET | `/health` | `{status, database}` (tanpa auth) |
| GET | `/system/status` | Latensi DB, provider aktif, worker, storage, sandbox |
| GET | `/dashboard/stats?days=30` | Statistik nyata: totals, daily, monthly, model_usage, recent_activity |
| GET/PATCH | `/settings` | Preferensi user (tema, model default, bahasa, dll.) |
| GET/PATCH | `/admin/settings` | (admin) registrasi, limit, keamanan, storage |
| GET | `/admin/users` · PATCH `/admin/users/{uid}` | (admin) kelola user (role, aktif) |
| GET | `/activity` | Log aktivitas user |
