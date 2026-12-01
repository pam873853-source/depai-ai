# Konfigurasi API Key Provider

DEPAI tidak menyediakan model sendiri. Semua jawaban dihasilkan oleh provider berikut melalui backend DEPAI:

| Model DEPAI | Provider | Model provider (default, bisa diubah admin) |
|---|---|---|
| DEPAI V2.0 | **OpenRouter** | `anthropic/claude-opus-5.5` + system prompt DEPAI V2.0 — **bisa diganti tiap user** |
| DEPAI V2 | **OpenRouter** | `anthropic/claude-sonnet-5.5` + system prompt DEPAI V2 — **bisa diganti tiap user** |
| Claude Opus 5.5 / Claude Sonnet 5.5 | Anthropic | `claude-opus-5-5` / `claude-sonnet-5-5` |
| DeepSeek V4 Pro / DeepSeek Flash | DeepSeek | `deepseek-v4-pro` / `deepseek-flash` |
| ChatGPT · GPT‑6.2 Sol / Astra | OpenAI | `gpt-6.2-sol` / `gpt-6.2-astra` |

ID model provider bisa berubah. Admin dapat menyesuaikannya di **Settings → AI Model Settings** tanpa mengubah kode. Cek daftar resmi:

- Anthropic: https://docs.anthropic.com/en/docs/about-claude/models/overview
- OpenAI: https://platform.openai.com/docs/models
- DeepSeek: https://api-docs.deepseek.com/
- OpenRouter: https://openrouter.ai/models (katalog), https://openrouter.ai/docs/api-reference/overview

## OpenRouter: ganti model dasar DEPAI V2 / V2.0

DEPAI V2 dan V2.0 dipanggil lewat [OpenRouter](https://openrouter.ai), satu API yang kompatibel dengan format OpenAI dan menyediakan ratusan model (Claude, ChatGPT/GPT, DeepSeek, Gemini, Grok, Qwen, Kimi, Llama, Mistral, dll) dengan **satu API key**.

1. Buat key di https://openrouter.ai/settings/keys dan isi kredit di https://openrouter.ai/settings/credits.
2. Tempel di **Settings → Provider Settings → OpenRouter → Simpan & tes**. Tes memanggil `GET /api/v1/key` (tanpa biaya token) dan menampilkan sisa limit kredit.
3. Ganti model dasar kapan saja:
   - dari chat: klik nama model di atas → tombol **Ganti** di DEPAI V2 / V2.0, atau **Ganti model dasar …**;
   - dari **AI Models** atau **Settings → AI Model Settings** → **Ganti model dasar**.
   Pemilih menampilkan katalog resmi OpenRouter (`GET /api/v1/models`, di-cache 1 jam) dengan pencarian, filter vendor, panjang konteks, harga per 1 juta token, serta dukungan vision.
4. Pilihan disimpan per user (`user_settings.preferences.depai_base`). Admin mengatur model dasar **default** lewat Edit model; ID divalidasi ke katalog OpenRouter.

System prompt, mode kerja, dan tools DEPAI (ZIP editor, file ops, validator) tetap sama, yang berganti hanya model AI dasarnya. Model dasar yang benar-benar menjawab dicatat di setiap pesan (`messages.meta.base_model`) dan di `usage_logs.base_model`, lalu ditampilkan di samping nama model pada chat. Dukungan gambar (vision) dan batas output token mengikuti data katalog model yang dipilih. Error `402` dari OpenRouter berarti kredit habis.

## Mendapatkan API key

| Provider | Halaman API key | Format |
|---|---|---|
| Anthropic | https://console.anthropic.com/settings/keys | `sk-ant-...` |
| OpenAI | https://platform.openai.com/api-keys | `sk-...` / `sk-proj-...` |
| DeepSeek | https://platform.deepseek.com/api_keys | `sk-...` |
| OpenRouter | https://openrouter.ai/settings/keys | `sk-or-v1-...` |

## Cara 1 (disarankan): per user lewat UI

1. Login → **Settings → Provider Settings**.
2. Tempel key di kartu provider → **Simpan & tes**.
3. Backend memanggil endpoint ringan milik provider untuk memverifikasi key. Key disimpan bersama hasil tesnya: jika tes gagal (key salah atau jaringan bermasalah), status ditandai **error** beserta pesannya, sehingga Anda bisa tes ulang atau mengganti key.
4. Setelah tersimpan, UI hanya menampilkan versi tersamar (`sk-a••••3456`) beserta status dan waktu tes terakhir.

## Cara 2: key level server (fallback)

Untuk instalasi internal, satu key bisa dipakai semua user:

```env
ALLOW_SERVER_KEYS=true
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
DEEPSEEK_API_KEY=sk-...
OPENROUTER_API_KEY=sk-or-v1-...
```

Key milik user selalu diprioritaskan. Key server dipakai hanya bila user belum menyimpan key sendiri.

## Keamanan

- Key dienkripsi **AES‑256‑GCM** (nonce acak per key) dengan `DEPAI_MASTER_KEY` sebelum masuk ke tabel `provider_keys`. Database hanya menyimpan ciphertext dan petunjuk tersamar (beberapa karakter awal/akhir) untuk ditampilkan.
- Key **tidak pernah** dikirim ke frontend dan tidak ditulis ke log. Pesan error dari provider disaring sebelum dicatat.
- Semua request AI diproksikan lewat backend. Browser tidak pernah berbicara langsung dengan provider.
- Rate limit per user dan kuota harian mencegah penyalahgunaan (Settings → Usage Limits).
- Rotasi `DEPAI_MASTER_KEY`: key lama tidak bisa didekripsi lagi, jadi user perlu memasukkan ulang key provider.

## Base URL kustom

Untuk proxy perusahaan atau gateway kompatibel:

```env
ANTHROPIC_BASE_URL=https://api.anthropic.com
OPENAI_BASE_URL=https://api.openai.com/v1
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

`backend/tests/mock_provider.py` adalah server tiruan **khusus pengujian** (menerima key berawalan `sk-test-`). Jangan dipakai di production.
